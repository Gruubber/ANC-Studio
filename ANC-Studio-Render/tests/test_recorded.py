"""Exercise recorded references using excerpts of the included test fixture."""

import unittest
from io import BytesIO

import numpy as np
import soundfile as sf
from fastapi.testclient import TestClient

from analysis import calculate_snr
from audio_processing import (
    FS_TARGET,
    H_TRUE,
    RECORDED,
    create_noisy_signal,
    read_audio,
)
from main import STATIC, app


def wav(samples, rate=FS_TARGET):
    buffer = BytesIO()
    sf.write(buffer, samples, rate, format="WAV", subtype="FLOAT")
    return buffer.getvalue()


class RecordedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)
        clip = read_audio((STATIC / "demo.wav").read_bytes())
        cls.speech = clip[4000:12000]
        cls.source = clip[20000:36000]

    def submit(self, noise=None, seed=12, kind=RECORDED):
        files = {"file": ("speech.wav", wav(self.speech))}
        if noise is not None:
            files["noise_file"] = ("background.wav", noise)
        return self.client.post(
            "/api/process/compare",
            data={"noise_type": kind, "target_snr_db": -3, "seed": seed},
            files=files,
        )

    def test_length_and_mixture(self):
        for count, fit in [(4000, "looped"), (8000, "matched"), (16000, "trimmed")]:
            with self.subTest(fit=fit):
                raw = self.source[:count]
                reference, primary, mixture = create_noisy_signal(
                    self.speech, FS_TARGET, RECORDED, -3, recorded_noise=raw
                )
                expected = np.tile(raw, 2)[: len(self.speech)]
                expected -= expected.mean()
                np.testing.assert_allclose(
                    reference / reference.std(), expected / expected.std(), atol=1e-10
                )
                np.testing.assert_allclose(
                    primary, np.convolve(reference, H_TRUE)[:8000], atol=1e-12
                )
                np.testing.assert_allclose(mixture, self.speech + primary)
                self.assertAlmostEqual(calculate_snr(self.speech, primary), -3)
                response = self.submit(wav(raw))
                self.assertEqual(response.status_code, 200, response.text[:150])
                report = response.json()
                self.assertEqual(report["parameters"]["noise_fit"], fit)
                self.assertAlmostEqual(report["metrics"]["input_snr_db"], -3)
                self.assertEqual(
                    set(report["audio"]), {"clean", "noisy", "lms", "nlms"}
                )

    def test_stereo_resampled_seed_independent(self):
        blob = wav(np.column_stack((self.source, self.source)), 32000)
        a = self.submit(blob).json()
        b = self.submit(blob, 1234).json()
        self.assertIsNone(a["parameters"]["seed"])
        self.assertEqual(a["parameters"]["noise_fit"], "matched")
        self.assertEqual(a["audio"], b["audio"])
        self.assertEqual(a["metrics"], b["metrics"])

    def test_errors(self):
        for data in [
            None,
            b"bad",
            wav(np.zeros(8000)),
            wav(np.r_[np.zeros(9000), self.source]),
            wav(np.zeros(FS_TARGET * 31)),
        ]:
            reply = self.submit(data)
            self.assertEqual(reply.status_code, 400, reply.text[:120])
            self.assertIn("noise", reply.json()["detail"].lower())

    def test_other_modes_do_not_use_noise_upload(self):
        self.assertEqual(self.submit(b"bad", kind="Pink").status_code, 200)
