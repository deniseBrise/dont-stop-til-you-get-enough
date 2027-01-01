"""The only way to the network. A client serves one action of the user, then closes."""

import http.client
import time
import urllib.error
import urllib.request
import zlib
from collections.abc import Callable, Sequence
from urllib.parse import urlsplit

DELAYS = (1, 2, 4)
"""Seconds to wait before each new attempt."""
TIMEOUT = 30.0
LARGEST = 20 * 1024 * 1024
REFUSALS = (401, 403, 429)
DAMAGED = "La réponse du site est incomplète ou abîmée."
AGENT = "Mozilla/5.0 (compatible; lottery-history)"


class ClientClosedError(RuntimeError):
    """Some code tried to use the network outside an action of the user."""


class DownloadError(Exception):
    """The site cannot be reached, or its answer cannot be used."""


class RefusedError(DownloadError):
    """The site refuses the request. Trying again, or around, would be out of place."""


class _ForeignSiteError(DownloadError):
    pass


def _unpacker(encoding: str | None) -> Callable[[bytes | None], bytes]:
    """Return what decompresses an answer, piece by piece. None checks that it is whole.

    A piece never grows beyond the largest size, whatever it was compressed from.
    """
    if (encoding or "").strip().lower() != "gzip":
        return lambda packed: packed or b""
    decoder = zlib.decompressobj(wbits=31)

    def unpack(packed: bytes | None) -> bytes:
        if packed is None:
            if not decoder.eof:
                raise DownloadError(DAMAGED)
            return b""
        try:
            return decoder.decompress(packed, LARGEST + 1)
        except zlib.error as error:
            raise DownloadError(DAMAGED) from error

    return unpack


class Client:
    """Reads pages and files of the official site, within `with Client(...) as client`."""

    def __init__(
        self,
        hosts: Sequence[str],
        timeout: float = TIMEOUT,
        delays: Sequence[float] = DELAYS,
        sleep: Callable[[float], None] = time.sleep,
    ):
        self.hosts = tuple(hosts)
        self.timeout = timeout
        self.delays = tuple(delays)
        self._sleep = sleep
        self._open = False
        client = self

        class SameSite(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, request, fp, code, msg, headers, newurl):
                client._check(newurl)
                return super().redirect_request(request, fp, code, msg, headers, newurl)

        self._opener = urllib.request.build_opener(SameSite)

    def __enter__(self) -> "Client":
        self._open = True
        return self

    def __exit__(self, *error) -> None:
        self._open = False

    def get(self, url: str) -> bytes:
        """Return the content of an address, after a few attempts if the site fails."""
        if not self._open:
            raise ClientClosedError("Une mise à jour ne part que d'une action de l'utilisateur.")
        self._check(url)
        for delay in (*self.delays, None):
            try:
                return self._read(url)
            except (RefusedError, _ForeignSiteError):
                raise
            except DownloadError:
                if delay is None:
                    raise
                self._sleep(delay)
        raise AssertionError("unreachable")

    def _check(self, url: str) -> None:
        parts = urlsplit(url)
        host = parts.hostname or ""
        known = any(host == name or host.endswith(f".{name}") for name in self.hosts)
        secure = parts.scheme == "https" or (parts.scheme == "http" and host == "127.0.0.1")
        if not known or not secure:
            raise _ForeignSiteError("La page officielle mène vers un autre site : rien n'a été lu.")

    def _read(self, url: str) -> bytes:
        headers = {"User-Agent": AGENT, "Accept-Encoding": "gzip"}
        request = urllib.request.Request(url, headers=headers)
        deadline = time.monotonic() + self.timeout
        chunks, size = [], 0
        try:
            with self._opener.open(request, timeout=self.timeout) as answer:
                unpack = _unpacker(answer.headers.get("Content-Encoding"))
                expected, received = answer.headers.get("Content-Length"), 0
                while packed := answer.read1(65536):
                    received += len(packed)
                    chunk = unpack(packed)
                    chunks.append(chunk)
                    size += len(chunk)
                    if size > LARGEST:
                        raise DownloadError("Le fichier dépasse 20 Mo.")
                    if time.monotonic() > deadline:
                        raise DownloadError("Le site met trop de temps à répondre.")
                unpack(None)
                # A connection that drops looks like the end of the answer.
                if expected is not None and expected.isdigit() and received < int(expected):
                    raise DownloadError(DAMAGED)
        except urllib.error.HTTPError as error:
            error.close()
            if error.code in REFUSALS:
                raise RefusedError("Le site de la source refuse la requête.") from error
            raise DownloadError(f"Le site répond par une erreur ({error.code}).") from error
        except (OSError, http.client.HTTPException) as error:
            raise DownloadError("Le site ne répond pas.") from error
        return b"".join(chunks)
