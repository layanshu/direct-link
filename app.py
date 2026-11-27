"""Flask web GUI for :mod:`epdexx_direct`, ready to deploy on Render.

Run locally with ``python app.py`` and open http://localhost:5000.
"""

from __future__ import annotations

import ipaddress
import os
from typing import Any, Dict, List, Tuple
from urllib.parse import urlparse

from flask import Flask, jsonify, render_template, request

from epdexx_direct import EpdexxError, __version__, resolve
from epdexx_direct.client import DEFAULT_REFERER as BUILTIN_REFERER

app = Flask(__name__)

# Configuration can be overridden with environment variables (see .env.example).
DEFAULT_REFERER = os.getenv("EPDEXX_REFERER", BUILTIN_REFERER)
DEFAULT_TIMEOUT = float(os.getenv("DEFAULT_TIMEOUT", "20"))
DEFAULT_RETRIES = int(os.getenv("DEFAULT_RETRIES", "2"))
MAX_DEPTH_MAX = int(os.getenv("MAX_DEPTH", "3"))
TIMEOUT_MIN = float(os.getenv("MIN_TIMEOUT", "5"))
TIMEOUT_MAX = float(os.getenv("MAX_TIMEOUT", "30"))
RETRIES_MAX = int(os.getenv("MAX_RETRIES", "3"))
MAX_ENTRIES = int(os.getenv("MAX_ENTRIES", "2000"))


def _blocked_literal_host(url: str) -> bool:
    """Reject URLs that point at a literal private/special IP address.

    Hostnames are deliberately not blocked, so public index servers on any
    domain still work. This only prevents the obvious SSRF case of pasting a
    link to the server's own loopback address or cloud metadata service.
    """
    try:
        host = (urlparse(url).hostname or "").lower().strip("[]")
        address = ipaddress.ip_address(host)
    except ValueError:
        return False
    return (
        address.is_private
        or address.is_loopback
        or address.is_link_local
        or address.is_reserved
        or address.is_multicast
    )


def _as_int(value: Any, default: int, minimum: int, maximum: int) -> int:
    if value in (None, ""):
        return default
    number = int(value)  # raises ValueError/TypeError for bad input
    if not minimum <= number <= maximum:
        raise ValueError(f"must be between {minimum} and {maximum}")
    return number


def _as_float(value: Any, default: float, minimum: float, maximum: float) -> float:
    if value in (None, ""):
        return default
    number = float(value)
    if not minimum <= number <= maximum:
        raise ValueError(f"must be between {minimum:g} and {maximum:g}")
    return number


def _payload() -> Dict[str, Any]:
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


def _bad_request(message: str) -> Tuple[Any, int]:
    return jsonify({"ok": False, "entries": [], "error": message}), 400


@app.get("/")
def index() -> str:
    return render_template(
        "index.html",
        version=__version__,
        default_referer=DEFAULT_REFERER,
        max_depth_max=MAX_DEPTH_MAX,
        timeout_default=DEFAULT_TIMEOUT,
        timeout_min=TIMEOUT_MIN,
        timeout_max=TIMEOUT_MAX,
        retries_default=DEFAULT_RETRIES,
        retries_max=RETRIES_MAX,
    )


@app.get("/health")
def health() -> Any:
    return jsonify({"ok": True, "version": __version__})


@app.post("/api/resolve")
def api_resolve() -> Any:
    data = _payload()
    url = str(data.get("url") or "").strip()
    if not url:
        return _bad_request("Please enter a link to resolve.")
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return _bad_request("The link must be a full http:// or https:// URL.")
    if _blocked_literal_host(url):
        return _bad_request("Links pointing at private or local IP addresses are not allowed.")

    referer = str(data.get("referer") or DEFAULT_REFERER).strip()
    if not referer or len(referer) > 500 or urlparse(referer).scheme not in ("http", "https"):
        return _bad_request("Referer must be a valid http:// or https:// URL.")

    try:
        max_depth = _as_int(data.get("max_depth"), 0, 0, MAX_DEPTH_MAX)
        timeout = _as_float(data.get("timeout"), DEFAULT_TIMEOUT, TIMEOUT_MIN, TIMEOUT_MAX)
        retries = _as_int(data.get("retries"), DEFAULT_RETRIES, 0, RETRIES_MAX)
    except (TypeError, ValueError) as exc:
        return _bad_request(f"Invalid option: {exc}")

    try:
        entries = resolve(
            url,
            max_depth=max_depth,
            referer=referer,
            timeout=timeout,
            retries=retries,
        )
    except EpdexxError as exc:
        return _bad_request(str(exc))
    except Exception:
        app.logger.exception("Unexpected resolver failure")
        return jsonify(
            {"ok": False, "entries": [], "error": "The resolver failed unexpectedly."}
        ), 500

    entries = list(entries)
    truncated = len(entries) > MAX_ENTRIES
    payload: List[Dict[str, Any]] = [entry.to_dict() for entry in entries[:MAX_ENTRIES]]
    return jsonify(
        {
            "ok": True,
            "entries": payload,
            "count": len(payload),
            "truncated": truncated,
        }
    )


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "5000")), debug=False)
