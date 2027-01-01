"""Downloads, against a local test server. Nothing here reaches the FDJ."""

import gzip
import threading
import time
from datetime import date, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from zoneinfo import ZoneInfo

import pytest

from dontstop.catalog.rules import Schedule
from dontstop.games.loto import Loto, Prices
from dontstop.history.client import (
    LARGEST,
    Client,
    ClientClosedError,
    DownloadError,
    RefusedError,
)
from dontstop.history.reading import HistoryError
from dontstop.history.store import Histories
from dontstop.history.update import Updater
from dontstop.storage.database import Database
from dontstop.storage.folder import DataFolder
from tests.history.files import csv_bytes, fake_file, fake_rows, loto_days, zip_bytes

NOW = datetime(2026, 12, 31, 12, tzinfo=ZoneInfo("Europe/Paris"))
SVG = b'<svg xmlns="http://www.w3.org/2000/svg"></svg>'
LINK = '<a class="block" download="{name}" title="Historique" href="{url}"><b>zip</b></a>'


class Site:
    """A small site whose answers are set by the test, and which counts its requests."""

    def __init__(self):
        self.answers = {}
        self.requests = []
        self.accepted = []
        """What each request says it can decompress."""
        site = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                site.requests.append(self.path)
                site.accepted.append(self.headers.get("Accept-Encoding"))
                answer = site.answers.get(self.path, (404, b"missing"))
                if callable(answer):
                    answer = answer()
                status, body, *headers = answer
                self.send_response(status)
                for name, value in headers:
                    self.send_header(name, value)
                if "Content-Length" not in dict(headers):
                    self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, args=(0.02,), daemon=True).start()

    def page(self, *names):
        """Publish the official page with a link to each file."""
        links = (LINK.format(name=name, url=f"{self.url}/file/{name}") for name in names)
        self.answers["/page"] = (200, f"<html><body>{''.join(links)}</body></html>".encode())

    def file(self, name, rows):
        self.answers[f"/file/{name}"] = (200, zip_bytes(csv_bytes(rows)))

    def close(self):
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture
def site():
    site = Site()
    site.answers["/logo.svg"] = (200, SVG)
    yield site
    site.close()


@pytest.fixture
def updater(tmp_path):
    folder = DataFolder(tmp_path)
    database = Database(folder.database)
    yield Updater(database, folder)
    database.close()


@pytest.fixture
def game(site):
    """A fictional game that derives from the Loto and only declares what makes it different."""

    class Derived(Loto):
        key = "fake-derived"
        name = "Dérivé fictif"
        VERSION = 1
        HISTORY_NAME = "fakeloto_"
        HISTORY_URL = f"{site.url}/known"
        HAS_SECOND_DRAW = False
        first_date = date(2026, 12, 2)
        RULES = Schedule((date(2026, 12, 2), Prices(300, 0)))
        source_page = f"{site.url}/page"
        source_hosts = ("127.0.0.1",)
        logo = f"{site.url}/logo.svg"

    return Derived()


def client(game, **options):
    return Client(game.source_hosts, delays=(0, 0, 0), **options)


def test_a_successful_download(site, updater, game):
    site.page("fakeloto_202612", "loto_201911")
    site.file("fakeloto_202612", fake_rows(count=12))

    with client(game) as network:
        report = updater.download(game, network, NOW)

    assert (report.added, report.version.game) == (12, "fake-derived")
    assert site.requests == ["/page", "/file/fakeloto_202612", "/logo.svg"]
    assert updater.logo(game).read_bytes() == SVG
    assert Histories(updater.database).current("loto") is None


def test_a_logo_already_there_is_not_asked_again(site, updater, game):
    site.page("fakeloto_202612")
    site.file("fakeloto_202612", fake_rows(count=12))
    for _ in range(2):
        with client(game) as network:
            updater.download(game, network, NOW)

    assert site.requests.count("/logo.svg") == 1


@pytest.mark.parametrize("answer", [(404, b""), (200, b"<html>not an image</html>")])
def test_a_missing_logo_does_not_matter(site, updater, game, answer):
    site.page("fakeloto_202612")
    site.file("fakeloto_202612", fake_rows(count=12))
    site.answers["/logo.svg"] = answer

    with client(game) as network:
        report = updater.download(game, network, NOW)

    assert report.added == 12
    assert updater.logo(game) is None


def test_a_failure_is_tried_again_three_times(site, game):
    site.answers["/page"] = (503, b"")

    with client(game) as network, pytest.raises(DownloadError):
        network.get(f"{site.url}/page")

    assert len(site.requests) == 4


def test_the_waits_grow():
    waits = []
    network = Client(("127.0.0.1",), sleep=waits.append)

    with network, pytest.raises(DownloadError):
        network.get("http://127.0.0.1:9/nothing-listens-here")

    assert waits == [1, 2, 4]


def test_a_passing_failure_is_forgotten(site, game):
    answers = iter([(503, b""), (200, b"ok")])
    site.answers["/page"] = lambda: next(answers)

    with client(game) as network:
        assert network.get(f"{site.url}/page") == b"ok"


def test_an_unavailable_site_keeps_the_previous_history(site, updater, game):
    site.page("fakeloto_202612")
    site.file("fakeloto_202612", fake_rows(count=12))
    with client(game) as network:
        before = updater.download(game, network, NOW).version
    site.answers = {path: (503, b"") for path in ("/page", "/known")}

    with client(game) as network, pytest.raises(DownloadError) as error:
        updater.download(game, network, NOW)

    assert "importer" in str(error.value)
    assert game.source_page in str(error.value)
    assert Histories(updater.database).current(game.key).id == before.id


@pytest.mark.parametrize("status", [401, 403, 429])
def test_a_refused_request_is_not_tried_again(site, updater, game, status):
    site.answers["/page"] = (status, b"robot?")

    with client(game) as network, pytest.raises(RefusedError, match="importer"):
        updater.download(game, network, NOW)

    assert site.requests == ["/page"]


def test_a_changed_page_falls_back_on_the_known_address(site, updater, game):
    site.answers["/page"] = (200, b"<html>new design, no link</html>")
    site.answers["/known"] = (200, zip_bytes(csv_bytes(fake_rows(count=12))))

    with client(game) as network:
        assert updater.download(game, network, NOW).added == 12


def test_a_file_that_is_not_one_is_refused(site, updater, game):
    site.page("fakeloto_202612")
    site.answers["/file/fakeloto_202612"] = (200, b"<html>robot?</html>")

    with client(game) as network, pytest.raises(HistoryError):
        updater.download(game, network, NOW)


def test_only_the_files_of_the_kept_period_are_downloaded(site, updater, game):
    site.page("fakeloto_202607", "fakeloto_201807", "fakeloto_202612")
    site.file("fakeloto_202612", fake_rows(count=12))

    with client(game) as network:
        updater.download(game, network, NOW)

    assert site.requests == ["/page", "/file/fakeloto_202612", "/logo.svg"]


@pytest.mark.parametrize(
    "broken", [(503, b""), (200, b"<html></html>"), (403, b"")], ids=["fails", "wrong", "refused"]
)
def test_one_refused_file_out_of_two(site, updater, game, broken):
    game.__class__.first_date = date(2026, 11, 2)
    game.__class__.RULES = Schedule((date(2026, 11, 2), Prices(300, 0)))
    site.page("fakeloto_202611", "fakeloto_202612")
    site.answers["/file/fakeloto_202611"] = broken
    site.file("fakeloto_202612", fake_rows(count=12))

    with client(game) as network:
        report = updater.download(game, network, NOW)

    assert report.added == 12
    assert [refused.file for refused in report.refused] == ["fakeloto_202611"]
    (missing,) = updater.missing_periods(game, NOW)
    assert (missing.first, missing.last) == (date(2026, 11, 2), date(2026, 11, 30))
    assert updater.proposal(game, NOW) is not None

    site.file("fakeloto_202611", fake_rows(date(2026, 11, 2), 13))
    with client(game) as network:
        updater.download(game, network, NOW)

    assert updater.missing_periods(game, NOW) == []
    assert updater.proposal(game, NOW) is None


def test_an_import_fills_the_missing_period(site, updater, game):
    game.__class__.first_date = date(2026, 11, 2)
    game.__class__.RULES = Schedule((date(2026, 11, 2), Prices(300, 0)))
    site.page("fakeloto_202611", "fakeloto_202612")
    site.answers["/file/fakeloto_202611"] = (403, b"")
    site.file("fakeloto_202612", fake_rows(count=12))
    with client(game) as network:
        updater.download(game, network, NOW)

    updater.import_file(game, fake_file(fake_rows(date(2026, 11, 2), 13)), NOW)

    assert updater.missing_periods(game, NOW) == []


def test_a_client_only_serves_the_action_it_was_made_for(site, game):
    with client(game) as network:
        pass

    with pytest.raises(ClientClosedError):
        network.get(f"{site.url}/page")
    with pytest.raises(ClientClosedError):
        game.fetch_history(client(game))  # never opened by an action of the user
    assert site.requests == []


def test_nothing_is_asked_to_another_site(site, game):
    site.answers["/page"] = (302, b"", ("Location", "http://localhost:9/elsewhere"))

    with client(game) as network:
        with pytest.raises(DownloadError, match="autre site"):
            network.get(f"{site.url}/page")
        with pytest.raises(DownloadError, match="autre site"):
            network.get("http://127.0.0.1.example.invalid/")
        with pytest.raises(DownloadError, match="autre site"):
            network.get("file:///etc/hostname")


def test_a_slow_site_does_not_hold_the_app_for_ever(site, game):
    def slow():
        time.sleep(0.5)
        return 200, b"late"

    site.answers["/page"] = slow

    with client(game, timeout=0.05) as network, pytest.raises(DownloadError):
        network.get(f"{site.url}/page")


GZIP = ("Content-Encoding", "gzip")


def test_a_compressed_answer_is_read_as_it_was(site, game):
    """The official page is large: compressed, it goes through a slow connection in time."""
    page = b"<html>fictional page</html>" * 40_000
    site.answers["/page"] = (200, gzip.compress(page), GZIP)
    site.answers["/plain"] = (200, page)

    with client(game) as network:
        assert network.get(f"{site.url}/page") == page
        assert network.get(f"{site.url}/plain") == page

    assert site.accepted == ["gzip", "gzip"]


@pytest.mark.parametrize(
    "body",
    [gzip.compress(b"fictional page" * 99)[:-20], b"not compressed"],
    ids=["cut short", "not compressed"],
)
def test_a_damaged_compressed_answer_is_refused(site, game, body):
    site.answers["/page"] = (200, body, GZIP)

    with client(game) as network, pytest.raises(DownloadError, match="incomplète ou abîmée"):
        network.get(f"{site.url}/page")


@pytest.mark.parametrize("body", [bytes(20_000), gzip.compress(bytes(20_000))])
def test_an_answer_cut_halfway_is_asked_again(site, game, body):
    headers = [("Content-Length", "50000"), *([GZIP] if body[:2] == b"\x1f\x8b" else [])]
    site.answers["/file"] = (200, body, *headers)

    with client(game) as network, pytest.raises(DownloadError, match="incomplète ou abîmée"):
        network.get(f"{site.url}/file")

    assert site.requests == ["/file"] * 4


def test_the_size_limit_holds_once_decompressed(site, game):
    small = gzip.compress(bytes(LARGEST + 1))
    assert len(small) < 100_000
    site.answers["/page"] = (200, small, GZIP)

    with client(game) as network, pytest.raises(DownloadError, match="dépasse 20 Mo"):
        network.get(f"{site.url}/page")


def test_looking_at_a_game_sends_no_request(site, updater, game):
    updater.proposal(game, NOW)
    updater.missing_periods(game, NOW)
    updater.questions(game.key)
    assert updater.logo(game) is None
    assert len(loto_days(date(2026, 12, 2), 3)) == 3
    assert site.requests == []
