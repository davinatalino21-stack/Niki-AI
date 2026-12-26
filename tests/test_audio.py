import io
import wave
import unittest

from tools.audio import pcm16_to_wav


class AudioFormatTests(unittest.TestCase):
    def test_pcm_is_wrapped_as_mono_16khz_wav(self):
        pcm = b"\x01\x00" * 1600
        wav_bytes = pcm16_to_wav(pcm)

        with wave.open(io.BytesIO(wav_bytes), "rb") as wav_file:
            self.assertEqual(wav_file.getnchannels(), 1)
            self.assertEqual(wav_file.getsampwidth(), 2)
            self.assertEqual(wav_file.getframerate(), 16000)
            self.assertEqual(wav_file.getnframes(), 1600)
            self.assertEqual(wav_file.readframes(1600), pcm)

    def test_rejects_empty_audio(self):
        with self.assertRaises(ValueError):
            pcm16_to_wav(b"")

    def test_rejects_incomplete_pcm_sample(self):
        with self.assertRaises(ValueError):
            pcm16_to_wav(b"\x01")

    def test_rejects_unsupported_channel_count(self):
        with self.assertRaises(ValueError):
            pcm16_to_wav(b"\x00\x00", channels=3)


if __name__ == "__main__":
    unittest.main()
