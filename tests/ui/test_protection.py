"""What the local server accepts. Another site, open in the same browser, gets nothing."""

import pytest

from tests.ui.stage import Stage


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    stage = Stage(tmp_path_factory.mktemp("fake"))
    stage.add_history()
    yield stage
    stage.close()


def ask(site, path="/", method="GET", **headers):
    """Send a request as a browser would, with these headers in addition."""
    client = site.app.server.test_client()
    port = site.server.server_port
    sent = {"Host": f"127.0.0.1:{port}"}
    sent |= {name.replace("_", "-"): value.format(port=port) for name, value in headers.items()}
    return client.open(
        path,
        method=method,
        headers=sent,
        environ_overrides={"SERVER_PORT": str(port)},
        buffered=True,
    )


@pytest.mark.parametrize(
    "headers",
    [
        {},
        {"Host": "localhost:{port}"},
        {"Origin": "http://127.0.0.1:{port}"},
        {"Sec_Fetch_Site": "same-origin"},
        {"Sec_Fetch_Site": "none"},
    ],
)
def test_the_interface_itself_is_answered(site, headers):
    assert ask(site, **headers).status_code == 200


@pytest.mark.parametrize(
    "headers",
    [
        {"Host": "fake.invalid"},  # a name that leads to this computer
        {"Host": "fake.invalid:{port}"},
        {"Host": "127.0.0.1:1"},
        {"Origin": "http://fake.invalid"},
        {"Origin": "null"},
        {"Origin": "http://127.0.0.1:1"},
        {"Sec_Fetch_Site": "cross-site"},
        {"Sec_Fetch_Site": "same-site"},
    ],
)
@pytest.mark.parametrize("path", ["/", "/_dash-layout", "/_dash-update-component", "/logo/fake"])
def test_another_site_is_refused(site, headers, path):
    method = "POST" if path.endswith("component") else "GET"

    answer = ask(site, path, method, **headers)

    assert answer.status_code == 403


def test_the_app_cannot_be_shown_in_a_frame(site):
    for path in ("/", "/_dash-layout", "/assets/style.css", "/logo/missing"):
        policy = ask(site, path).headers["Content-Security-Policy"]
        assert "frame-ancestors 'none'" in policy or "default-src 'none'" in policy


def test_reading_a_page_never_changes_anything(site):
    """Another site can always make a browser send a GET."""
    before = list(site.session.database.connection.iterdump())

    rules = [rule.rule for rule in site.app.server.url_map.iter_rules() if "GET" in rule.methods]
    for path in [*rules, "/tester", "/comparer", "/predire", "/aide", "/_dash-update-component"]:
        ask(site, path.replace("<path:path>", "x").replace("<game>", "fake-quick"))

    assert list(site.session.database.connection.iterdump()) == before
    assert site.session.errand is None
    assert site.session.supervisor.current is None
    assert not site.session.quit_requested.is_set()


def test_the_server_only_listens_on_this_computer(site):
    assert site.server.server_address[0] == "127.0.0.1"
