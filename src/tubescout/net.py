"""HTTPS fetches pinned to allowlisted hosts, with redirect re-validation."""

from __future__ import annotations

import urllib.error
import urllib.request
from collections.abc import Callable
from typing import Any

UrlOpen = Callable[..., Any]
UrlValidator = Callable[[str], str]

DEFAULT_TIMEOUT = 20
USER_AGENT = "TubeScout/0.3 (+https://github.com/jerry1022/tubescout)"


class _AllowlistRedirectHandler(urllib.request.HTTPRedirectHandler):
    def __init__(self, validator: UrlValidator) -> None:
        super().__init__()
        self._validator = validator

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: ANN001
        self._validator(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def default_urlopen(validator: UrlValidator) -> UrlOpen:
    opener = urllib.request.build_opener(_AllowlistRedirectHandler(validator))

    def _open(request: urllib.request.Request, timeout: int = DEFAULT_TIMEOUT) -> Any:
        return opener.open(request, timeout=timeout)

    return _open


def fetch_https_bytes(
    url: str,
    *,
    validator: UrlValidator,
    urlopen: UrlOpen,
    timeout: int = DEFAULT_TIMEOUT,
    max_bytes: int,
    error_cls: type[Exception],
) -> bytes:
    safe_url = validator(url)
    request = urllib.request.Request(  # noqa: S310 - URL is validated against an HTTPS allowlist
        safe_url,
        method="GET",
        headers={"User-Agent": USER_AGENT, "Accept": "*/*"},
    )
    try:
        with urlopen(request, timeout=timeout) as response:
            final_url = getattr(response, "geturl", lambda: safe_url)()
            if final_url:
                validator(str(final_url))
            payload = response.read(max_bytes + 1)
    except error_cls:
        raise
    except urllib.error.HTTPError as exc:
        raise error_cls(f"HTTPS request failed with HTTP {exc.code}.") from None
    except Exception as exc:  # noqa: BLE001
        raise error_cls(f"HTTPS request failed: {exc}") from None
    if not isinstance(payload, (bytes, bytearray)):
        raise error_cls("HTTPS response was not bytes.")
    if len(payload) > max_bytes:
        raise error_cls("HTTPS response exceeded the size limit.")
    return bytes(payload)
