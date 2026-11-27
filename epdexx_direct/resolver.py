"""Short-link decoding and URL normalization."""

from __future__ import annotations

import base64
import binascii
import http.cookiejar
import urllib.request
from dataclasses import dataclass
from urllib.parse import urlparse

from .errors import ShortLinkError

SHORTLINK_HOST = "shortsync.epdexx.com"


@dataclass(frozen=True)
class Target:
    """A decoded epdexx index URL split into origin and raw path."""

    url: str
    origin: str
    path: str


def _is_shortlink(host: str) -> bool:
    return host == SHORTLINK_HOST or host.endswith("." + SHORTLINK_HOST)


def _follow_redirects(url: str, timeout: float) -> str:
    """Follow server-side redirects and return the final URL."""
    jar = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36"},
    )
    with opener.open(request, timeout=timeout) as response:
        return response.geturl()


def _looks_like_index(url: str) -> bool:
    parsed = urlparse(url)
    host = parsed.hostname or ""
    return (
        parsed.scheme in ("http", "https")
        and (host == "las.epdexx.com" or (host.endswith(".epdexx.com") and ":" in parsed.path))
    )


def decode_shortlink(url: str, timeout: float = 20.0) -> str:
    """Return the destination URL for a shortsync link, or ``url`` unchanged.

    Short links normally use ``/go/<base64 of destination>`` (both base64
    alphabets are accepted). Opaque payloads fall back to following the
    server-side redirect chain.
    """
    parsed = urlparse(url)
    host = parsed.hostname or ""
    if not _is_shortlink(host):
        return url

    prefix = "/go/"
    if not parsed.path.startswith(prefix):
        raise ShortLinkError(f"Unrecognized short link path: {parsed.path!r}")

    encoded = parsed.path[len(prefix) :].strip()
    if not encoded:
        raise ShortLinkError("Short link contains no encoded destination")

    try:
        padded = encoded + "=" * (-len(encoded) % 4)
        raw = base64.b64decode(padded, altchars=b"-_", validate=True)
        decoded = raw.decode("utf-8")
    except (binascii.Error, UnicodeDecodeError, ValueError) as exc:
        try:
            final = _follow_redirects(url, timeout)
        except Exception:
            raise ShortLinkError(
                "Short link payload is not base64-encoded and its redirect "
                "chain could not be followed."
            ) from exc
        if _looks_like_index(final):
            return final
        raise ShortLinkError(
            f"Short link payload is not decodable and redirects to "
            f"{final!r}, which is not an epdexx index URL."
        ) from exc

    destination = urlparse(decoded)
    if destination.scheme not in ("http", "https") or not destination.netloc:
        raise ShortLinkError(f"Decoded short link is not an HTTP(S) URL: {decoded!r}")
    return decoded


def normalize_url(url: str, timeout: float = 20.0) -> Target:
    """Validate and split a short link or direct index URL."""
    decoded = decode_shortlink(url, timeout=timeout)
    parsed = urlparse(decoded)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ShortLinkError(f"Not a valid HTTP(S) URL: {decoded!r}")

    origin = f"{parsed.scheme}://{parsed.netloc}"
    path = parsed.path or "/"
    # Directory listings require a trailing slash; without one the server
    # returns metadata for the folder itself. Treat extension-less final
    # segments as directories.
    last_segment = path.rsplit("/", 1)[-1]
    if not path.endswith("/") and "." not in last_segment:
        path += "/"
    return Target(url=f"{origin}{path}", origin=origin, path=path)
