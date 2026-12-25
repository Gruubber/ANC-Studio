# ANC Studio

**For your Render update, start with [RENDER-SETUP.md](RENDER-SETUP.md).** The live app uses a free static site for the demo and your existing Python service for new experiments. The same project also runs locally.

Compare least mean squares (LMS) and normalized least mean squares (NLMS) on an identical noisy speech signal. The app runs with Python, FastAPI and a plain HTML, CSS and JavaScript front end. All plots are drawn locally. There is no Node build step.

## Start the app

Use Python 3.12 for the tested setup. Extract the entire folder first. On Windows, double-click **Start-Windows.bat**. It creates a local virtual environment, installs the requirements on first use and runs the app. The first installation needs internet access. Keep the terminal open while using the app. Press Ctrl+C to stop it.

For manual setup, open a terminal in the directory containing this README.

### Windows PowerShell

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe run.py
```

### macOS or Linux

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python run.py
```

The launcher opens http://127.0.0.1:8000/ or prints a different local address if that port is occupied. Open the printed address in a browser if needed. The HTML depends on FastAPI, so opening it as a local file will fail. The server binds to the local machine. For development, activate the virtual environment and run `python -m uvicorn main:app --reload`.

## Use your own noise recording

1. Choose a clean speech clip in **Audio input**, or keep the built-in demo.
2. Under **Noise**, choose **My recording**. Click **Upload** for a file or **Record** for the microphone. Record a few seconds of a fan, traffic or another background sound without talking. Preview it before running.
3. Set **Target SNR** to 0 dB to start. Click **Run experiment** and compare Noisy, LMS and NLMS. Listen to the gaps between words.
4. Keep the original clips if you want to repeat the test later. The server processes them when you click Run. History saves settings and scores only.

Each recording must be 0.1–30 seconds and at most 20 MiB. WAV is recommended. Short noise clips repeat from the beginning. Longer clips are trimmed to match the speech. For an uninterrupted example, record at least as much background sound as speech. Seed is hidden because this mode uses the actual noise samples. The same simulated eight-tap path and target SNR scaling apply to both filters. The experiment measures removal of the noise the app adds. A separate recording of a room cannot remove existing background noise from an earlier speech clip.

For Render, upload the **extracted contents** so that main.py and requirements.txt are together in the service root. Use `pip install -r requirements.txt` to build and `python -m uvicorn main:app --host 0.0.0.0 --port $PORT` to start. Update the Python and static files together.

## First experiment

1. Listen to the noisy track and switch to LMS or NLMS mid-sentence. Click a waveform to seek. The built-in six-second example uses an AI-generated spoken recording.
2. Keep the default seed of 2025. Set 4 taps, run, then repeat at 16 taps. The simulated path has 8 coefficients, so 4 taps cannot model the entire path.
3. Check the Coefficients and Convergence tabs. The clean signal is used to create and evaluate the mixture. The filters receive only the reference and the mixture.
4. Switch to Pink noise and rerun. Repeat with several seeds before drawing a conclusion. Tonal signals have fixed phase and ignore the seed.
5. Export CSV for a spreadsheet or JSON for the parameters, scores and plotted data. Download a WAV from each track. The last 30 manual runs keep settings and scores in browser local storage. Restoring an uploaded clip's settings requires choosing the original audio again.

### Example results

Measured output SNR in dB on the included recording, 0 dB input SNR, 16 taps, automatic LMS step, NLMS step 0.05 and automatic epsilon. The sinusoid and hum in this table use 50 Hz. The initial sinusoid setting in the UI is 440 Hz.

| Noise | LMS | NLMS |
| --- | ---: | ---: |
| White Gaussian | 15.87 | 15.30 |
| Pink | 7.90 | 8.91 |
| Brownian | 9.59 | 9.05 |
| Sinusoidal | 7.83 | 5.96 |
| Electrical hum | 7.45 | 6.50 |
| Impulse | 18.32 | 12.34 |

These are single-clip results. Which method wins depends on the input, noise, step sizes, regularization and observation period. A negative gain means the output is farther from the clean signal. High input SNR can make this more likely.

## Signal model and limits

This is an offline controlled simulation. Existing background sounds in your upload are treated as part of the desired recording. To cancel real ambient noise with these filters you would also need a synchronized, correlated reference with minimal speech leakage. This app does not implement real-time headphone cancellation.

- The server accepts mono or stereo clips of 0.1–30 seconds, up to 20 MiB, sampled at 8–192 kHz. Use PCM WAV for maximum compatibility. MP3, OGG and FLAC support depends on the local libsndfile build. Microphone access requires localhost or HTTPS and permission. The browser converts recordings to mono WAV before submission.
- After downmixing, resampling to 16 kHz and DC removal, the source is s. For a reference x the primary noise is v = h ∗ x using the causal eight-tap path in audio_processing.py. Scaling x and v together sets the requested input SNR. The noisy input is d = s + v.
- Each filter starts at zero. Let u contain the newest M reference samples, newest first. Compute y = wᵀu and e = d − y before the update. The recovered signal is e. The weight update is w ← w + αeu.
- LMS uses a fixed α = μ. Auto selects min(0.05 / (M × mean(x²)), 0.9 / max(‖u‖²)) once per clip. The second term limits updates around impulsive peaks. Manual μ is sensitive to the signal scale.
- NLMS uses α = μ̃ / (ε + ‖u‖²), with 0 < μ̃ < 2. Auto ε = 0.01 × M × mean(x²) limits updates in low-energy windows. These automatic settings are heuristics. The whole clip is available for calibration.
- Metrics include startup and use floating-point samples. MSE = mean((e − s)²), RMSE = √MSE, output SNR = 10 log₁₀(mean(s²) / MSE). Gain equals output SNR minus input SNR before display limits. SNR is bounded at ±300 dB. WAV tracks use a shared gain of 0.97 divided by the largest absolute peak across all tracks, followed by 16-bit quantization.
- Convergence shows the trailing 256-sample residual MSE relative to s, with partial startup windows. Spectrum uses Welch averaging. Spectrograms use Hann windows of 256 samples, 50% overlap and up to 320 time bins. The coefficient plot compares the final weights to the known path. For tones, distinct coefficients can give the same prediction.
- Only the bundled example is saved in static/example. Run `python prepare_demo.py` after changing the demo, default settings or algorithms and commit the updated example files together. Uploads are handled by FastAPI's temporary upload mechanism. The application does not archive recordings. Two comparison jobs per worker can process concurrently. For public hosting, add request-size limits before multipart parsing, authentication, rate limiting and TLS.

## Project map

| File | Responsibility |
| --- | --- |
| main.py | FastAPI, comparison pipeline, PCM WAV encoding and static files |
| filters.py | Causal LMS and NLMS updates, optional coefficient history and automatic LMS step |
| audio_processing.py | Input validation, resampling, six noise models, recorded noise and SNR scaling |
| analysis.py | Metrics, waveforms, MSE curves, spectra and spectrograms |
| static/index.html, static/style.css | Responsive experiment workspace |
| static/script.js, static/plots.js, static/record.js | Audio controls, exports, history, charts and recording |
| tests/test_studio.py, browser_check.py | Numerical, API and browser regression checks |

### Changes from the prototype

The original Run buttons had placeholder handlers and the separate API script looked up missing IDs. The local app serves the UI and API on one origin and submits one comparison with a shared tap count. The unused intensity slider was removed because SNR already fixes the noise power. Pink noise now uses 1/√f amplitude shaping. Hum supports 50 and 60 Hz. The filter functions return (estimated_noise, output, final_weights, history). The fourth value is None unless you request `history=True`. Avoid full history for long clips. The web app uses only final weights.

### API and checks

Open /docs on the local server for all fields. GET /api/health checks readiness. GET /api/demo returns the default example. POST /api/process/compare accepts a multipart file and optional form parameters. The default input SNR is now 0 dB and the NLMS step is 0.05. Omit epsilon for auto and use lms_mu=0 for auto.

```sh
curl -F "file=@static/demo.wav" -F "noise_type=My recording" -F "noise_file=@fan.wav" http://127.0.0.1:8000/api/process/compare -o fan-results.json
curl -F "file=@static/demo.wav" -F "noise_type=Pink" -F "seed=2025" http://127.0.0.1:8000/api/process/compare -o results.json
```

Activate the virtual environment first. On Windows use `.venv\Scripts\activate.bat` in Command Prompt. On macOS or Linux use `source .venv/bin/activate`.

```sh
python -m pip install -r requirements-dev.txt
python -m unittest discover -s tests -v
```

Optional browser checks use port 8766 and a simulated microphone fed by the bundled WAV.

```sh
python -m pip install playwright
python -m playwright install chromium
python browser_check.py
```
