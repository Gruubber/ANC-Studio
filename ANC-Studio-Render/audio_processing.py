"""Read bounded inputs and synthesize correlated noise for controlled experiments."""

from io import BytesIO
from math import gcd

import numpy as np
import soundfile as sf
from scipy.signal import lfilter, resample_poly

FS_TARGET = 16_000
MAX_SECONDS = 30
MAX_BYTES = 20 * 1024**2
H_TRUE = np.array([0.5, -0.32, 0.21, -0.13, 0.08, -0.05, 0.03, -0.02])
RECORDED = "My recording"
NOISE_TYPES = (
    "White Gaussian",
    "Pink",
    "Brownian",
    "Sinusoidal",
    "Electrical Hum",
    "Impulse",
)


def read_audio(data):
    if len(data) > MAX_BYTES:
        raise ValueError("Choose a file up to 20 MiB.")
    try:
        with sf.SoundFile(BytesIO(data)) as f:
            fs = f.samplerate
            if not 8000 <= fs <= 192000 or f.channels not in (1, 2):
                raise ValueError("Use mono or stereo audio sampled at 8–192 kHz.")
            if f.frames > MAX_SECONDS * fs:
                raise ValueError("Choose a clip up to 30 seconds long.")
            signal = f.read(MAX_SECONDS * fs + 1, always_2d=True).mean(axis=1) #changes stereo audio to mono by taking the mean of both channels
    except (sf.SoundFileError, OSError) as exc:
        raise ValueError(
            "Could not decode this file. Try a PCM WAV recording."
        ) from exc
    if not 0.1 * fs <= len(signal) <= MAX_SECONDS * fs:
        raise ValueError("Use a recording between 0.1 and 30 seconds long.")
    if not np.isfinite(signal).all() or np.max(np.abs(signal)) > 100:
        raise ValueError("Audio contains invalid or out-of-range samples.")
    if fs != FS_TARGET:
        common = gcd(FS_TARGET, fs)
        signal = resample_poly(
            signal - signal.mean(), FS_TARGET // common, fs // common
        )
    signal -= signal.mean()
    if np.mean(signal**2) < 1e-12:
        raise ValueError(
            "The recording is silent after conversion. Try a different clip."
        )
    return signal


def generate_noise(noise_type, n_samples, fs, frequency=50, seed=None):
    rng = np.random.default_rng(seed)
    if noise_type == "White Gaussian":
        noise = rng.standard_normal(n_samples)
    elif noise_type == "Pink":
        # 1/sqrt(f) amplitude weighting gives an expected 1/f power spectrum.
        spec = np.fft.rfft(rng.standard_normal(n_samples))
        spec[0] = 0
        spec[1:] /= np.sqrt(np.arange(1, len(spec)))
        noise = np.fft.irfft(spec, n=n_samples)
    elif noise_type == "Brownian":
        noise = rng.standard_normal(n_samples).cumsum() #cummalive sum of the white noise
    elif noise_type in ("Sinusoidal", "Electrical Hum"):
        if not 0 < frequency < fs / 2:
            raise ValueError("Frequency must be below half the sampling rate.")
        phase = 2 * np.pi * frequency * np.arange(n_samples) / fs
        noise = np.sin(phase)
        if noise_type == "Electrical Hum":
            if frequency not in (50, 60):
                raise ValueError("Select 50 or 60 Hz for electrical hum.")
            noise += 0.5 * np.sin(2 * phase)
    elif noise_type == "Impulse":
        noise = np.zeros(n_samples)
        indices = rng.choice(n_samples, size=max(1, n_samples // 100), replace=False)
        noise[indices] = rng.standard_normal(len(indices))
        # Preserve exact zeros between impulses for NLMS.
        if len(indices) > 1:
            noise[indices] -= noise[indices].mean()
    else:
        raise ValueError("Unknown noise type.")
    if noise_type != "Impulse":
        noise -= noise.mean() #removing the DC offset 
    rms = np.sqrt(np.mean(noise**2)) #root mean sqaure
    if rms < 1e-12:
        raise ValueError("Reference has insufficient power.")
    return noise / rms #RMS normalization (gives different noise recordings a consistent starting level)


def create_noisy_signal(
    clean_signal,
    fs,
    noise_type,
    target_snr_db,
    frequency=50,
    seed=None,
    recorded_noise=None,
):
    if noise_type == RECORDED:
        if recorded_noise is None:
            raise ValueError("Upload or record a separate noise clip first.")
        # Repeat from the start or trim to the speech length, then remove any DC
        # offset left by taking just part of the recording.
        reference = np.resize(recorded_noise, len(clean_signal))
        reference = reference - reference.mean() # removing the DC offset
        rms = np.sqrt(np.mean(reference**2))
        if not np.isfinite(rms) or rms < 1e-8:
            raise ValueError(
                "The selected part of the noise clip is silent. Trim leading silence."
            )
        reference /= rms
    else:
        reference = generate_noise(noise_type, len(clean_signal), fs, frequency, seed)
    primary = lfilter(H_TRUE, [1.0], reference) #FIR filter, [1.0] for non recursive terms
    #setting the target SNR
    signal_power, noise_power = np.mean(clean_signal**2), np.mean(primary**2)
    if signal_power < 1e-12 or noise_power < 1e-12:
        raise ValueError("Insufficient signal or noise power.")
    scale = np.sqrt(signal_power / (noise_power * 10 ** (target_snr_db / 10))) #scale factor for the noise. this tells us how much noise will be present in the clean signal
    primary *= scale
    return reference * scale, primary, clean_signal + primary
