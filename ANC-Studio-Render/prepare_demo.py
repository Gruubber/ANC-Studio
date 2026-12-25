"""Rebuild only the public, bundled example after DSP or demo changes."""

import base64
import json

from main import STATIC, compare


def generate():
    folder = STATIC / "example"
    folder.mkdir(exist_ok=True)
    result = compare((STATIC / "demo.wav").read_bytes())
    for key, audio in result.pop("audio").items():
        (folder / f"{key}.wav").write_bytes(base64.b64decode(audio))
    # Defer the heavier graphs until the main waveforms and scores are visible.
    graphs = result["graphs"]
    details = {key: graphs.pop(key) for key in list(graphs) if key != "envelopes"}
    for name, data in [("summary", result), ("plots", details)]:
        (folder / f"{name}.json").write_text(
            json.dumps(data, allow_nan=False, separators=(",", ":")), encoding="utf-8"
        )


if __name__ == "__main__":
    generate()
