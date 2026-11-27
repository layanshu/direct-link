"""Data models returned by the public API."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Optional


@dataclass(frozen=True)
class FileEntry:
    """A resolvable file with its direct stream/download URL."""

    name: str
    id: Optional[str]
    size: Optional[int]
    mime_type: str
    path: str
    url: str
    view_url: str
    modified_time: Optional[str] = None
    thumbnail_link: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class FolderEntry:
    """A directory found while crawling."""

    name: str
    path: str
    url: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def human_size(num: Optional[int]) -> str:
    """Return a compact human-readable byte size."""
    if num is None:
        return "unknown"
    value = float(num)
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if value < 1024 or unit == "TiB":
            if unit == "B":
                return f"{int(value)} B"
            return f"{value:.2f} {unit}"
        value /= 1024
    return f"{value:.2f} TiB"
