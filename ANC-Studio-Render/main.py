"""Run with python -m uvicorn main:app from this directory."""

import base64
import json
import os
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from threading import BoundedSemaphore

import numpy as np
import soundfile as sf
from fastapi import FastAPI, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from analysis import calculate_metrics, plot_data
from audio_processing import (
    FS_TARGET,
    H_TRUE,
    MAX_BYTES,
    NOISE_TYPES,
    RECORDED,
    create_noisy_signal,
    read_audio,
)
from filters import auto_step, lms_filter, nlms_filter

STATIC = Path(__file__).resolve().parent / "static"
app = FastAPI(title="ANC Studio", version="2.0")
# For a split deployment, serve only the nominated frontend origin.
frontend = os.getenv("ANC_FRONTEND_ORIGIN", "").strip().rstrip("/")
if frontend:
    if not frontend.startswith(("https://", "http://localhost:", "http://127.0.0.1:")):
        raise ValueError(
            "ANC_FRONTEND_ORIGIN must be the static site's full HTTPS origin."
        )
    app.add_middleware(
        CORSMiddleware, allow_origins=[frontend], allow_methods=["GET", "POST"]
    )
app.mount("/static", StaticFiles(directory=STATIC), name="static")
slots = BoundedSemaphore(2)


@app.get("/", include_in_schema=False)
def home():
    return FileResponse(STATIC / "index.html")


@app.get("/api/health")
def health():
    return {"status": "online", "sampling_rate": FS_TARGET}


def encode_audio(signal, fs):
    buffer = BytesIO()
    sf.write(buffer, signal, fs, format="WAV", subtype="PCM_16")
    return base64.b64encode(buffer.getvalue()).decode("ascii")


def compare(
    data,
    noise_type="White Gaussian",
    target_snr_db=0.0,
    frequency=50.0,
    num_taps=16,
    lms_mu=0.0,
    nlms_mu=0.05,
    epsilon=None,
    seed=2025,
    noise_data=None,
):
    if noise_type != RECORDED and noise_type not in NOISE_TYPES:
        raise ValueError("Select a supported noise type.")
    clean = read_audio(data)
    recorded = None
    extra = {}
    if noise_type == RECORDED:
        if noise_data is None:
            raise ValueError("Upload or record a separate noise clip first.")
        try:
            recorded = read_audio(noise_data)
        except ValueError as exc:
            raise ValueError(f"Noise recording — {exc}") from exc
        extra["noise_seconds"] = len(recorded) / FS_TARGET
        extra["noise_fit"] = (
            "looped"
            if len(recorded) < len(clean)
            else "trimmed"
            if len(recorded) > len(clean)
            else "matched"
        )
        seed = frequency = None
    reference, primary, noisy = create_noisy_signal(
        clean, FS_TARGET, noise_type, target_snr_db, frequency, seed, recorded
    )
    step = lms_mu or auto_step(reference, num_taps)
    auto_epsilon = epsilon is None
    if auto_epsilon:
        epsilon = float(0.01 * num_taps * np.mean(reference**2))
    _, lms, w_lms, _ = lms_filter(reference, noisy, num_taps, step)
    _, nlms, w_nlms, _ = nlms_filter(reference, noisy, num_taps, nlms_mu, epsilon)
    signals = {"clean": clean, "noisy": noisy, "lms": lms, "nlms": nlms}
    # One factor for every PCM track preserves relative levels and avoids clipping.
    peak = max(float(np.max(np.abs(v))) for v in signals.values())
    gain = 0.97 / peak
    plots = plot_data(signals, FS_TARGET)
    plots.update(
        lms_coefficients=w_lms.tolist(),
        nlms_coefficients=w_nlms.tolist(),
        actual_coefficients=H_TRUE.tolist(),
    )
    return {
        "status": "success",
        "sampling_rate": FS_TARGET,
        "duration_seconds": len(clean) / FS_TARGET,
        "playback_gain": gain,
        "parameters": {
            "noise_type": noise_type,
            "target_snr_db": target_snr_db,
            "frequency": frequency,
            "num_taps": num_taps,
            "seed": seed,
            **extra,
            "lms_mu": step,
            "lms_auto": lms_mu == 0,
            "nlms_mu": nlms_mu,
            "epsilon": epsilon,
            "epsilon_auto": auto_epsilon,
        },
        "metrics": calculate_metrics(clean, noisy, lms, nlms, primary),
        "audio": {
            key: encode_audio(signal * gain, FS_TARGET)
            for key, signal in signals.items()
        },
        "graphs": plots,
    }


@lru_cache(maxsize=1)
def demo_result():
    # Retain the original API for external clients without running either filter.
    folder = STATIC / "example"
    result = json.loads((folder / "summary.json").read_bytes())
    result["graphs"].update(json.loads((folder / "plots.json").read_bytes()))
    result["audio"] = {
        key: base64.b64encode((folder / f"{key}.wav").read_bytes()).decode("ascii")
        for key in ("clean", "noisy", "lms", "nlms")
    }
    return JSONResponse(result).body


@app.get("/api/demo")
def demo():
    from fastapi.responses import Response

    return Response(content=demo_result(), media_type="application/json")


@app.post("/api/process/compare")
def process_compare(
    file: UploadFile,
    noise_file: UploadFile | None = None,
    noise_type: str = Form("White Gaussian", max_length=32),
    target_snr_db: float = Form(0, ge=-10, le=40),
    frequency: float = Form(50, ge=1, lt=8000),
    num_taps: int = Form(16, ge=1, le=512),
    lms_mu: float = Form(0, ge=0, le=1e12),
    nlms_mu: float = Form(0.05, gt=0, lt=2),
    epsilon: float | None = Form(None, ge=1e-20, le=1),
    seed: int = Form(2025, ge=0, le=4294967295),
):
    # A sync route runs in FastAPI's threadpool so health checks stay responsive.
    if not slots.acquire(blocking=False):
        raise HTTPException(503, "Two experiments are running. Try again shortly.")
    try:
        if file.size is not None and file.size > MAX_BYTES:
            raise HTTPException(413, "Choose a file up to 20 MiB.")
        noise_data = None
        if noise_type == RECORDED and noise_file is not None:
            if noise_file.size is not None and noise_file.size > MAX_BYTES:
                raise HTTPException(413, "Choose a noise recording up to 20 MiB.")
            noise_data = noise_file.file.read(MAX_BYTES + 1)
        result = compare(
            file.file.read(MAX_BYTES + 1),
            noise_type,
            target_snr_db,
            frequency,
            num_taps,
            lms_mu,
            nlms_mu,
            epsilon,
            seed,
            noise_data,
        )
        return JSONResponse(result, headers={"Cache-Control": "no-store"})
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    finally:
        slots.release()
