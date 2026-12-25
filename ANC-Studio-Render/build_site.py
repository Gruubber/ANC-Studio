"""Create a static frontend for the existing FastAPI service. No dependencies."""

import html
import os
import shutil
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent


def build(url, output):
    api = url.strip().rstrip("/")
    parsed = urlsplit(api)
    if not (
        parsed.hostname
        and (
            parsed.scheme == "https"
            or (
                parsed.scheme == "http"
                and parsed.hostname in ("localhost", "127.0.0.1")
            )
        )
        and not (
            parsed.path
            or parsed.username
            or parsed.password
            or parsed.query
            or parsed.fragment
        )
    ):
        raise ValueError(
            "Set ANC_API_URL to the web service origin, such as https://your-service.onrender.com"
        )
    source = ROOT / "static"
    if not (source / "example/summary.json").exists():
        raise FileNotFoundError(
            "Include static/example or run python prepare_demo.py before building."
        )
    output.mkdir(parents=True, exist_ok=True)
    shutil.copytree(source, output / "static", dirs_exist_ok=True)
    (output / "static/index.html").unlink()
    template = (source / "index.html").read_text(encoding="utf-8")
    page = template.replace('data-api=""', f'data-api="{html.escape(api, quote=True)}"')
    (output / "index.html").write_text(page, encoding="utf-8")


if __name__ == "__main__":
    build(os.getenv("ANC_API_URL", "https://anc-studio.onrender.com"), ROOT / "dist")
