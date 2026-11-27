"""Command-line interface: ``python -m epdexx_direct <url>``."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Optional, Sequence

from . import __version__, human_size, resolve
from .client import DEFAULT_REFERER
from .errors import EpdexxError


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m epdexx_direct",
        description="Extract direct stream/download URLs from epdexx index links.",
    )
    parser.add_argument("url", help="Shortsync link or direct LAS directory URL")
    parser.add_argument(
        "--json", action="store_true", help="Emit JSON instead of a text table"
    )
    parser.add_argument(
        "--pretty", action="store_true", help="Indent JSON output"
    )
    parser.add_argument(
        "--max-depth",
        type=int,
        default=0,
        metavar="N",
        help="Recurse N folder levels (0 = none, negative = unlimited, default: 0)",
    )
    parser.add_argument(
        "--referer",
        default=DEFAULT_REFERER,
        help=f"Referer header accepted by the server (default: {DEFAULT_REFERER})",
    )
    parser.add_argument(
        "--timeout", type=float, default=20.0, help="Request timeout in seconds"
    )
    parser.add_argument(
        "--retries", type=int, default=2, help="Retries for transient failures"
    )
    parser.add_argument(
        "--version", action="version", version=f"%(prog)s {__version__}"
    )
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        entries = resolve(
            args.url,
            max_depth=args.max_depth,
            referer=args.referer,
            timeout=args.timeout,
            retries=args.retries,
        )
    except EpdexxError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    if args.json:
        payload = [entry.to_dict() for entry in entries]
        indent = 2 if args.pretty else None
        print(json.dumps(payload, indent=indent, ensure_ascii=False))
        return 0

    if not entries:
        print("No files found.")
        return 0

    for index, entry in enumerate(entries, 1):
        print(f"{index}. {entry.name}")
        print(f"   size: {human_size(entry.size)}   id: {entry.id or '-'}")
        print(f"   url:  {entry.url}")
        if index != len(entries):
            print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
