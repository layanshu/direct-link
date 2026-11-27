"""HTTP client and response codec for @googledrive/index servers."""

from __future__ import annotations

import base64
import binascii
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional

from .errors import (
    DecodeError,
    EpdexxError,
    FetchError,
    PasswordRequiredError,
    ReferrerBlockedError,
)

DEFAULT_REFERER = "https://shortsync.epdexx.com/"
DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
RETRYABLE_STATUS = {429, 500, 502, 503, 504}

FOLDER_MIME = "application/vnd.google-apps.folder"


def decode_payload(body: bytes) -> Dict[str, Any]:
    """Decode the obfuscated response used by the index server.

    The site's JavaScript performs, in order: reverse the response text,
    drop its first 24 and last 20 characters, base64-decode it, then
    UTF-8/percent decode the result into JSON.
    """
    text = body.decode("utf-8", errors="replace").strip()
    if not text:
        raise DecodeError("Server returned an empty response")

    if text.startswith("{"):
        try:
            return json.loads(text)
        except json.JSONDecodeError as exc:
            raise DecodeError(f"Server returned invalid JSON: {exc}") from exc

    payload = text[::-1][24:-20]
    if len(payload) < 4:
        raise DecodeError("Server response is too short to decode")

    try:
        raw = base64.b64decode(payload, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise DecodeError(f"Server response is not valid base64: {exc}") from exc

    try:
        decoded = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise DecodeError(f"Decoded response is not valid UTF-8: {exc}") from exc

    try:
        parsed = json.loads(decoded)
    except json.JSONDecodeError as exc:
        raise DecodeError(f"Decoded response is not valid JSON: {exc}") from exc
    if not isinstance(parsed, dict):
        raise DecodeError("Decoded response is not a JSON object")
    return parsed


class IndexClient:
    """Minimal client for the LAS / Google Drive index protocol."""

    def __init__(
        self,
        origin: str,
        referer: str = DEFAULT_REFERER,
        timeout: float = 20.0,
        retries: int = 2,
        user_agent: str = DEFAULT_USER_AGENT,
    ) -> None:
        self.origin = origin.rstrip("/")
        self.referer = referer
        self.timeout = timeout
        self.retries = max(0, retries)
        self.user_agent = user_agent

    def _request(
        self,
        url: str,
        method: str = "GET",
        data: Optional[bytes] = None,
        content_type: Optional[str] = None,
    ) -> bytes:
        headers = {
            "Referer": self.referer,
            "Origin": self.origin,
            "User-Agent": self.user_agent,
            "Accept": "*/*",
        }
        if content_type:
            headers["Content-Type"] = content_type
        request = urllib.request.Request(url, data=data, headers=headers, method=method)

        last_error: Optional[BaseException] = None
        for attempt in range(self.retries + 1):
            try:
                with urllib.request.urlopen(request, timeout=self.timeout) as response:
                    final_url = response.geturl()
                    body = response.read()
                if urllib.parse.urlparse(final_url).hostname == "error.epdexx.com":
                    raise ReferrerBlockedError(
                        "Server redirected to error.epdexx.com; the request was "
                        f"rejected by its referrer check (Referer: {self.referer}). "
                        "Try a different --referer value."
                    )
                if b"error.epdexx.com" in body[:2048]:
                    raise ReferrerBlockedError(
                        "Server returned its referrer-error page. "
                        f"Try a different --referer value (current: {self.referer})."
                    )
                return body
            except urllib.error.HTTPError as exc:
                last_error = exc
                if exc.code in (401, 403):
                    raise FetchError(f"HTTP {exc.code} for {url}") from exc
                if exc.code not in RETRYABLE_STATUS or attempt == self.retries:
                    raise FetchError(f"HTTP {exc.code} for {url}") from exc
            except urllib.error.URLError as exc:
                last_error = exc
                if attempt == self.retries:
                    raise FetchError(f"Network error for {url}: {exc.reason}") from exc
            time.sleep(0.5 * (2**attempt))
        raise FetchError(f"Request failed for {url}: {last_error}")

    def post_form(self, path: str, fields: Dict[str, Any]) -> Dict[str, Any]:
        data = urllib.parse.urlencode(fields).encode("utf-8")
        body = self._request(
            self.origin + path,
            method="POST",
            data=data,
            content_type="application/x-www-form-urlencoded; charset=UTF-8",
        )
        return decode_payload(body)

    def post_empty(self, path: str) -> Dict[str, Any]:
        body = self._request(
            self.origin + path,
            method="POST",
            data=b"",
            content_type="application/x-www-form-urlencoded; charset=UTF-8",
        )
        return decode_payload(body)

    def list_directory(self, path: str) -> List[Dict[str, Any]]:
        """List every entry in a directory, following pagination tokens."""
        entries: List[Dict[str, Any]] = []
        page_token = ""
        page_index = 0

        while True:
            response = self.post_form(
                path,
                {
                    "password": "",
                    "page_token": page_token,
                    "page_index": page_index,
                },
            )
            error = response.get("error")
            if isinstance(error, dict) and str(error.get("code")) == "401":
                raise PasswordRequiredError(
                    f"Directory {path!r} is encrypted and requires a password"
                )
            data = response.get("data")
            if not isinstance(data, dict):
                raise FetchError(f"Server did not send directory data for {path!r}")
            files = data.get("files")
            if isinstance(files, list):
                entries.extend(item for item in files if isinstance(item, dict))

            next_token = response.get("nextPageToken")
            if not next_token:
                break
            page_index = int(response.get("curPageIndex", page_index)) + 1
            page_token = str(next_token)
        return entries

    def file_details(self, path: str) -> Dict[str, Any]:
        """Return metadata for a single file path."""
        response = self.post_empty(path)
        error = response.get("error")
        if isinstance(error, dict) and str(error.get("code")) == "401":
            raise PasswordRequiredError(
                f"File {path!r} is encrypted and requires a password"
            )
        return response

    def stream_url(self, path: str) -> str:
        return self.origin + path

    def view_url(self, path: str) -> str:
        return self.origin + path + "?a=view"


__all__ = [
    "DEFAULT_REFERER",
    "FOLDER_MIME",
    "IndexClient",
    "decode_payload",
    "EpdexxError",
]
