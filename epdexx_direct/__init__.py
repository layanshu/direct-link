"""Resolve epdexx / @googledrive-index URLs into direct stream URLs."""

from __future__ import annotations

from typing import Dict, List, Optional, Set
from urllib.parse import quote

from .client import DEFAULT_REFERER, FOLDER_MIME, IndexClient
from .errors import (
    DecodeError,
    EpdexxError,
    FetchError,
    PasswordRequiredError,
    ReferrerBlockedError,
    ShortLinkError,
)
from .models import FileEntry, FolderEntry, human_size
from .resolver import Target, decode_shortlink, normalize_url

__version__ = "0.1.0"

__all__ = [
    "resolve",
    "normalize_url",
    "decode_shortlink",
    "IndexClient",
    "FileEntry",
    "FolderEntry",
    "human_size",
    "Target",
    "EpdexxError",
    "ShortLinkError",
    "FetchError",
    "ReferrerBlockedError",
    "DecodeError",
    "PasswordRequiredError",
]


def _join_path(directory: str, name: str) -> str:
    return directory.rstrip("/") + "/" + quote(name, safe="")


def _as_int(value: object) -> Optional[int]:
    if value in (None, ""):
        return None
    try:
        return int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None


def _crawl(
    client: IndexClient,
    directory: str,
    max_depth: int,
    depth: int,
    visited: Set[str],
    results: List[FileEntry],
) -> None:
    if directory in visited:
        return
    visited.add(directory)

    for item in client.list_directory(directory):
        name = item.get("name")
        if not isinstance(name, str) or not name:
            continue
        path = _join_path(directory, name)

        if item.get("mimeType") == FOLDER_MIME:
            # The site's folder hrefs always end in "/"; without it the
            # server returns folder metadata instead of a directory listing.
            child_directory = path + "/"
            if max_depth < 0 or depth < max_depth:
                _crawl(client, child_directory, max_depth, depth + 1, visited, results)
            continue

        metadata: Dict[str, object] = dict(item)
        if not metadata.get("id"):
            try:
                metadata = client.file_details(path)
            except EpdexxError:
                pass

        results.append(
            FileEntry(
                name=name,
                id=str(metadata["id"]) if metadata.get("id") else None,
                size=_as_int(metadata.get("size")),
                mime_type=str(metadata.get("mimeType") or ""),
                path=path,
                url=client.stream_url(path),
                view_url=client.view_url(path),
                modified_time=metadata.get("modifiedTime")
                if isinstance(metadata.get("modifiedTime"), str)
                else None,
                thumbnail_link=metadata.get("thumbnailLink")
                if isinstance(metadata.get("thumbnailLink"), str)
                else None,
            )
        )


def resolve(
    url: str,
    max_depth: int = 0,
    *,
    referer: str = DEFAULT_REFERER,
    timeout: float = 20.0,
    retries: int = 2,
) -> List[FileEntry]:
    """Return direct-URL entries for files under ``url``.

    Args:
        url: A shortsync link or a direct LAS directory URL.
        max_depth: ``0`` lists only the given directory, ``1`` includes one
            level of subfolders, and a negative value recurses without limit.
        referer: Referrer header accepted by the index server.
        timeout: Per-request timeout in seconds.
        retries: Number of retries for transient HTTP/network failures.
    """
    target: Target = normalize_url(url, timeout=timeout)
    client = IndexClient(
        origin=target.origin,
        referer=referer,
        timeout=timeout,
        retries=retries,
    )
    results: List[FileEntry] = []
    _crawl(client, target.path, max_depth, 0, set(), results)
    return results
