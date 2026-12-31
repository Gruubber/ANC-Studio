"""Full-resolution metrics and bounded plot data. No playback gain is applied here."""

import base64

import numpy as np
from scipy.signal import spectrogram, welch


def calculate_mse(clean, output):
    return float(np.mean((clean - output) ** 2))


def calculate_rmse(clean, output):
    return float(np.sqrt(calculate_mse(clean, output)))


def calculate_snr(clean, noise):
    # Finite display range, including the exact zero-residual case.
    power, error = np.mean(clean**2), np.mean(noise**2) # calculate power for two signal
    if error == 0:
        return 300.0
    if power == 0:
        return -300.0
    return float(np.clip(10 * np.log10(power / error), -300, 300))


def calculate_noise_reduction(input_noise, output_noise):
    return calculate_snr(input_noise, output_noise)


def calculate_metrics(clean, noisy, lms_output, nlms_output, primary_noise):
    metrics = {
        "input_snr_db": calculate_snr(clean, primary_noise),
        "input_mse": calculate_mse(clean, noisy),
        "input_rmse": calculate_rmse(clean, noisy),
    }
    for key, signal in (("lms", lms_output), ("nlms", nlms_output)):
        residual = signal - clean # calculate the difference between recovered speech and original clean speech
        metrics.update(
            {
                f"{key}_output_snr_db": calculate_snr(clean, residual),
                f"{key}_mse": calculate_mse(clean, signal),
                f"{key}_rmse": calculate_rmse(clean, signal),
                f"{key}_noise_reduction_db": calculate_noise_reduction(
                    primary_noise, residual
                ),
            }
        )
    return metrics


def moving_average_db(err_signal, win_size=256):
    """Trailing mean square, with partial windows at startup."""
    # win_size = 256 represents 16ms of audio samples at 16khz
    power = np.cumsum(err_signal**2) #calculating energy
    power[win_size:] -= power[:-win_size] #calculating energy for win_size
    counts = np.minimum(np.arange(1, len(power) + 1), win_size) #calculate the number of samples accounting for beginning of the signal where full win_size is not available yet
    return 10 * np.log10(np.maximum(power / counts, 1e-12)) #power/counts = average power


def plot_data(signals, fs):
    plots = {"spectrum": {}, "spectrogram": {}, "envelopes": {}}
    n = len(signals["clean"])
    # Shared bucket boundaries preserve short peaks and align the four tracks.
    edges = np.linspace(0, n, min(n, 1800) + 1, dtype=int)[:-1]
    indices = np.linspace(0, n - 1, min(n, 1200), dtype=int)
    for name, values in signals.items():
        lo = np.minimum.reduceat(values, edges)
        hi = np.maximum.reduceat(values, edges)
        plots["envelopes"][name] = np.stack((lo, hi), axis=1).tolist()
        plots[name] = values[indices].tolist()  # original API's sampled series
        if name in ("lms", "nlms"):
            curve = moving_average_db(values - signals["clean"]) #Residual MSE in db between recovered speech and clean speech
            plots[name + "_mse"] = curve[indices].tolist()
        _, psd = welch(values, fs, nperseg=min(2048, n), nfft=2048) #power spectral density (db/Hz) -- tells us power of each freqeuency present in the signals
        plots["spectrum"][name] = (10 * np.log10(np.maximum(psd, 1e-16))).tolist()
        # Pool every frame into <=320 columns. All four images use the same scale.
        _, _, p = spectrogram(
            values,
            fs,
            window="hann",
            nperseg=256,
            noverlap=128,
            detrend=False,
            scaling="spectrum",
        )
        columns = np.linspace(0, p.shape[1], min(320, p.shape[1]) + 1, dtype=int)
        pooled = np.add.reduceat(p, columns[:-1], axis=1) / np.diff(columns)
        db = 10 * np.log10(np.maximum(pooled, 1e-10))
        pixels = np.clip((db + 100) * 2.55, 0, 255).astype(np.uint8)
        plots["spectrogram"][name] = {
            "width": pixels.shape[1],
            "height": pixels.shape[0],
            "data": base64.b64encode(pixels[::-1].tobytes()).decode("ascii"),
        }
    return plots
