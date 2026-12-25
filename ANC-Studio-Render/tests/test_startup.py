"""Test the static installation and the live service independently."""

import base64
import json
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi.testclient import TestClient

import main
from build_site import build


class StartupTests(unittest.TestCase):
    def test_no_filter_call_at_startup(self):
        main.demo_result.cache_clear()
        with patch.object(
            main, "compare", side_effect=AssertionError("unexpected calculation")
        ):
            client = TestClient(main.app)
            self.assertEqual(client.get("/").status_code, 200)
            self.assertEqual(client.get("/api/health").status_code, 200)
            old = client.get("/api/demo").json()
            example = client.get("/static/example/summary.json")
            self.assertEqual(example.json()["metrics"], old["metrics"])
            self.assertLess(len(example.content), len(main.demo_result()) * 0.20)

    def test_split_static_site(self):
        with TemporaryDirectory() as dest:
            site = Path(dest)
            build("https://anc-studio.onrender.com/", site)
            self.assertIn(
                'data-api="https://anc-studio.onrender.com"',
                (site / "index.html").read_text(),
            )
            self.assertFalse(list(site.rglob("*.py")))
            self.assertFalse((site / "static/index.html").exists())
            for name in ("script.js", "record.js", "style.css", "demo.wav", "plots.js"):
                self.assertTrue((site / "static" / name).is_file())
            demo = site / "static/example"
            old = json.loads(main.demo_result())
            start = json.loads((demo / "summary.json").read_text())
            start["graphs"].update(json.loads((demo / "plots.json").read_text()))
            self.assertEqual(start["graphs"], old["graphs"])
            for key, blob in old["audio"].items():
                self.assertEqual(
                    (demo / (key + ".wav")).read_bytes(), base64.b64decode(blob)
                )

    def test_invalid_api(self):
        with TemporaryDirectory() as dest:
            for invalid in (
                "",
                "http://example.com",
                "https://example.com/a",
                "https://user:secret@example.com",
            ):
                with self.assertRaises(ValueError):
                    build(invalid, Path(dest))

    def test_cross_origin(self):
        from runpy import run_path

        origin = "https://demo.example.org"
        with patch.dict(os.environ, ANC_FRONTEND_ORIGIN=origin):
            service = run_path(str(main.STATIC.parent / "main.py"))["app"]
        client = TestClient(service)
        headers = {"Origin": origin}
        ok = client.get("/api/health", headers=headers)
        self.assertEqual(ok.headers["access-control-allow-origin"], origin)
        blocked = client.get(
            "/api/health", headers={"Origin": "https://other.example.org"}
        )
        self.assertNotIn("access-control-allow-origin", blocked.headers)
        run = client.post(
            "/api/process/compare",
            files={"file": ("demo.wav", (main.STATIC / "demo.wav").read_bytes())},
            data={"noise_type": "Pink"},
            headers=headers,
        )
        self.assertEqual(run.status_code, 200)
        self.assertEqual(run.headers["access-control-allow-origin"], origin)
        self.assertEqual(run.headers["cache-control"], "no-store")
        self.assertAlmostEqual(
            run.json()["metrics"]["nlms_output_snr_db"], 8.91, places=2
        )
