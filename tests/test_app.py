"""Smoke tests for the Flask layer (no network calls)."""

from __future__ import annotations

import unittest
from unittest.mock import patch

from epdexx_direct.errors import FetchError
from epdexx_direct.models import FileEntry

import app as web_app

SAMPLE = FileEntry(
    name="episode.mkv",
    id="abc123",
    size=1048576,
    mime_type="video/x-matroska",
    path="/folder/episode.mkv",
    url="https://las.epdexx.com/folder/episode.mkv",
    view_url="https://las.epdexx.com/folder/episode.mkv?a=view",
)

URL = "https://shortsync.epdexx.com/go/ZXhhbXBsZQ"


class WebAppTests(unittest.TestCase):
    def setUp(self) -> None:
        web_app.app.config["TESTING"] = True
        self.client = web_app.app.test_client()

    def test_index_renders_form(self) -> None:
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'id="resolve-form"', response.data)
        self.assertIn(b"shortsync.epdexx.com", response.data)

    def test_health(self) -> None:
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.get_json()["ok"])

    @patch("app.resolve")
    def test_resolve_success(self, mock_resolve: object) -> None:
        mock_resolve.return_value = [SAMPLE]  # type: ignore[attr-defined]
        response = self.client.post(
            "/api/resolve",
            json={"url": URL, "max_depth": 1, "timeout": 12, "retries": 1},
        )
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertTrue(data["ok"])
        self.assertEqual(data["count"], 1)
        self.assertEqual(data["entries"][0]["name"], "episode.mkv")
        self.assertEqual(data["entries"][0]["url"], SAMPLE.url)
        self.assertFalse(data["truncated"])

    def test_missing_url_is_rejected(self) -> None:
        response = self.client.post("/api/resolve", json={})
        self.assertEqual(response.status_code, 400)
        self.assertIn("Please enter a link", response.get_json()["error"])

    def test_private_ip_is_rejected(self) -> None:
        response = self.client.post("/api/resolve", json={"url": "http://127.0.0.1/admin"})
        self.assertEqual(response.status_code, 400)

    def test_bad_option_is_rejected(self) -> None:
        response = self.client.post(
            "/api/resolve", json={"url": URL, "max_depth": 99}
        )
        self.assertEqual(response.status_code, 400)

    @patch("app.resolve")
    def test_resolver_error_is_returned_cleanly(self, mock_resolve: object) -> None:
        mock_resolve.side_effect = FetchError("HTTP 403 for " + URL)  # type: ignore[attr-defined]
        response = self.client.post("/api/resolve", json={"url": URL})
        self.assertEqual(response.status_code, 400)
        self.assertIn("HTTP 403", response.get_json()["error"])


if __name__ == "__main__":
    unittest.main()
