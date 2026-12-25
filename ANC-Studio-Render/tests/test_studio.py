"""Run python -m unittest discover -s tests -v from the project root."""

import base64
import unittest
from io import BytesIO

import numpy as np
import soundfile as sf
from fastapi.testclient import TestClient

from analysis import calculate_snr, moving_average_db
from audio_processing import (
    FS_TARGET,
    H_TRUE,
    NOISE_TYPES,
    create_noisy_signal,
    generate_noise,
    read_audio,
)
from filters import lms_filter, nlms_filter
from main import STATIC, app


def wav(signal, rate=16000):
    data = BytesIO()
    sf.write(data, signal, rate, format="WAV", subtype="FLOAT")
    return data.getvalue()


class FilterTests(unittest.TestCase):
    def test_manual_updates(self):
        for method, expected in [(lms_filter, 0.5), (nlms_filter, 0.5 / (1 + 1e-8))]:
            y, e, _, hist = method([1, 2], [1, 1], 2, 0.5, history=True)
            np.testing.assert_allclose(y, [0, 2 * expected])
            np.testing.assert_allclose(hist[0], [expected, 0])
            np.testing.assert_allclose(e + y, [1, 1])

    def test_path_identification(self):
        x = np.random.default_rng(2).normal(size=4000)
        d = np.convolve(x, H_TRUE)[: len(x)]
        for method in (lms_filter, nlms_filter):
            _, _, coefficients, history = method(x, d, 8, 0.04)
            self.assertIsNone(history)
            np.testing.assert_allclose(coefficients, H_TRUE, atol=1e-6)

    def test_sparse_input(self):
        _, e, w, _ = nlms_filter(np.zeros(15), np.ones(15), 32, 0.1)
        np.testing.assert_array_equal(e, np.ones(15))
        self.assertTrue(np.all(w == 0))

    def test_unstable_lms(self):
        with self.assertRaisesRegex(ValueError, "diverged"):
            lms_filter(np.ones(100), np.ones(100), 1, 50)

    def test_causal_window(self):
        np.testing.assert_allclose(moving_average_db(np.ones(4)), np.zeros(4))
        np.testing.assert_allclose(
            moving_average_db(np.arange(1.0, 4), 2), 10 * np.log10([1, 2.5, 6.5])
        )

    def test_noise_and_seed(self):
        clean = read_audio((STATIC / "demo.wav").read_bytes())[:4001]
        for noise in NOISE_TYPES:
            x, primary, noisy = create_noisy_signal(
                clean, FS_TARGET, noise, -3, seed=123
            )
            self.assertAlmostEqual(calculate_snr(clean, primary), -3)
            np.testing.assert_allclose(noisy, clean + primary)
            np.testing.assert_allclose(
                primary, np.convolve(x, H_TRUE)[: len(x)], atol=1e-12
            )
            repeated = create_noisy_signal(clean, FS_TARGET, noise, -3, seed=123)[0]
            np.testing.assert_array_equal(x, repeated)

    def test_hum_frequency(self):
        for frequency in (50, 60):
            x = generate_noise("Electrical Hum", 16000, 16000, frequency)
            self.assertEqual(np.argmax(abs(np.fft.rfft(x))), frequency)

    def test_stereo_resampling(self):
        x = np.random.default_rng(10).normal(size=(4410, 2))
        result = read_audio(wav(x, 44100))
        self.assertEqual(result.shape, (1600,))
        self.assertAlmostEqual(result.mean(), 0)


class ApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)
        cls.data = (STATIC / "demo.wav").read_bytes()

    def send(self, audio=None, **params):
        return self.client.post(
            "/api/process/compare",
            data=params,
            files={"file": ("audio.wav", self.data if audio is None else audio)},
        )

    def test_routes(self):
        self.assertIn("ANC Studio", self.client.get("/").text)
        self.assertEqual(
            self.client.get("/api/health").json()["sampling_rate"], FS_TARGET
        )
        self.assertEqual(self.client.get("/static/script.js").status_code, 200)
        self.assertEqual(self.client.get("/main.py").status_code, 404)

    def test_invalid_parameters(self):
        for options in (
            {"num_taps": 513},
            {"lms_mu": -1},
            {"seed": -1},
            {"nlms_mu": 2},
            {"target_snr_db": "NaN"},
            {"frequency": 8000},
            {"epsilon": 0},
            {"noise_type": "other"},
            {"noise_type": "Electrical Hum", "frequency": 80},
        ):
            with self.subTest(**options):
                self.assertIn(self.send(**options).status_code, (400, 422))

    def test_invalid_audio(self):
        for data in (
            b"invalid",
            wav(np.ones(10)),
            wav(np.zeros(2000)),
            wav(np.full(2000, np.nan)),
            wav(np.ones(31 * 16000)),
        ):
            self.assertEqual(self.send(data).status_code, 400)

    def test_demo_matches_upload_and_pcm(self):
        demo = self.client.get("/api/demo").json()
        upload = self.send().json()
        self.assertEqual(demo["metrics"], upload["metrics"])
        self.assertEqual(demo["audio"], upload["audio"])
        for key in ("lms", "nlms"):
            self.assertGreater(upload["metrics"][key + "_noise_reduction_db"], 10)
            self.assertEqual(len(upload["graphs"][key + "_coefficients"]), 16)
        for key, encoded in upload["audio"].items():
            signal, rate = sf.read(BytesIO(base64.b64decode(encoded)))
            self.assertEqual(rate, FS_TARGET)
            self.assertEqual(len(signal), 96000)
            self.assertLess(np.max(abs(signal)), 0.971)
            if key == "clean":
                np.testing.assert_allclose(
                    signal,
                    read_audio(self.data) * upload["playback_gain"],
                    atol=1 / 32768,
                )
            self.assertEqual(len(upload["graphs"]["spectrum"][key]), 1025)
            image = upload["graphs"]["spectrogram"][key]
            self.assertEqual(
                len(base64.b64decode(image["data"])), image["width"] * image["height"]
            )

    def test_manual_overrides(self):
        data = self.send(
            wav(read_audio(self.data)[:2000]),
            num_taps=4,
            lms_mu=0.01,
            epsilon=1e-5,
            target_snr_db=5,
        ).json()
        self.assertFalse(data["parameters"]["epsilon_auto"])
        self.assertFalse(data["parameters"]["lms_auto"])
        self.assertAlmostEqual(data["metrics"]["input_snr_db"], 5)
        self.assertEqual(len(data["graphs"]["lms_coefficients"]), 4)


if __name__ == "__main__":
    unittest.main()
