import argparse
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import audio_devices as a
import numpy as np
from scipy.signal import resample_poly


def endpoint(name="Chat [Loopback]", index=19, rate=48000, channels=2):
    return dict(name=name, index=index, defaultSampleRate=rate,
                maxInputChannels=channels, hostApi=2, isLoopbackDevice=True)


class AudioSourceTests(unittest.TestCase):
    def test_saved_name_survives_index_change(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "source.json"
            a.save_source(endpoint(index=19), path)
            self.assertNotIn("index", json.loads(path.read_text()))
            self.assertEqual(a.resolve_name([endpoint(index=27)], a.load_source(path))["index"], 27)

    def test_missing_or_duplicate_never_falls_back(self):
        for devices in ([endpoint("FxSound [Loopback]")], [], [endpoint(), endpoint(index=20)]):
            with self.subTest(devices=devices), self.assertRaises(a.AudioSourceError):
                a.resolve_name(devices, "Chat [Loopback]")

    def test_bad_config_requires_selection(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "source.json"
            with self.assertRaises(a.AudioSourceError):
                a.load_source(path)
            for value in ("{broken", "[]", '{"version": 1}', '{"version": 1, "loopback_name": 19}',
                          '{"version": 2, "loopback_name": "Chat"}'):
                path.write_text(value)
                with self.subTest(value=value), self.assertRaises(a.AudioSourceError):
                    a.load_source(path)

    def test_explicit_source_does_not_read_or_overwrite_config(self):
        class FakeAudio:
            def get_loopback_device_info_generator(self):
                return iter([endpoint()])
            def is_format_supported(self, *args, **kwargs):
                return True
        with patch.object(a, "save_source") as save, patch.object(a, "load_source") as load:
            device = a.choose_source(FakeAudio(), argparse.Namespace(select=False, device="Chat [Loopback]"))
            self.assertEqual(device["name"], "Chat [Loopback]")
            save.assert_not_called()
            load.assert_not_called()

    def test_unsupported_format_does_not_save(self):
        class FakeAudio:
            def get_loopback_device_info_generator(self):
                return iter([endpoint()])
            def is_format_supported(self, *args, **kwargs):
                raise ValueError("unsupported")
        with patch("builtins.input", return_value="19"), patch.object(a, "save_source") as save:
            with self.assertRaises(a.AudioSourceError):
                a.choose_source(FakeAudio(), argparse.Namespace(select=True, device=None))
            save.assert_not_called()

    def test_native_rates_do_not_accumulate_rounding_drift(self):
        for rate, channels in ((48000, 2), (44100, 2), (16000, 1), (96000, 6)):
            with self.subTest(rate=rate):
                actual_rate, actual_channels, frames, up, down = a.capture_format(
                    endpoint(rate=rate, channels=channels))
                self.assertEqual((actual_rate, actual_channels), (rate, channels))
                output = resample_poly(np.zeros(frames, np.float32), up, down)
                self.assertEqual(len(output) * rate, frames * 16000)
                pending = np.empty(0, np.float32)
                emitted = 0
                for _ in range(100):
                    pending = np.concatenate((pending, output))
                    while len(pending) >= 512:
                        emitted += 512
                        pending = pending[512:]
                self.assertLess(len(pending), 512)
                self.assertEqual((emitted + len(pending)) * rate, frames * 100 * 16000)
        self.assertEqual(a.capture_format(endpoint()), (48000, 2, 1536, 1, 3))


if __name__ == "__main__":
    unittest.main()

