import io
import unittest
import wave

import numpy as np

from tools.audio import (
    FRAME_BYTES,
    FRAME_SAMPLES,
    VoiceActivityDetector,
    pcm16_to_wav,
)


def frame_with_level(level: int) -> bytes:
    return np.full(FRAME_SAMPLES, level, dtype=np.int16).tobytes()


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

    def test_voice_detector_requires_exact_frame_size(self):
        detector = VoiceActivityDetector()
        with self.assertRaises(ValueError):
            detector.process(b"\x00" * (FRAME_BYTES - 1))

    def test_voice_detector_emits_segment_after_silence(self):
        detector = VoiceActivityDetector(use_webrtcvad=False)
        quiet = frame_with_level(0)
        voice = frame_with_level(3500)

        for _ in range(36):
            detector.process(quiet)

        started = False
        for _ in range(10):
            did_start, segment = detector.process(voice)
            started = started or did_start
            self.assertIsNone(segment)

        completed = None
        for _ in range(30):
            _, segment = detector.process(quiet)
            if segment is not None:
                completed = segment
                break

        self.assertTrue(started)
        self.assertIsNotNone(completed)
        self.assertGreater(len(completed), 0)

    def test_voice_detector_detects_quieter_microphone_signal(self):
        detector = VoiceActivityDetector(use_webrtcvad=False)
        quiet = frame_with_level(0)
        soft_voice = frame_with_level(220)

        for _ in range(36):
            detector.process(quiet)

        started = False
        for _ in range(8):
            did_start, _ = detector.process(soft_voice)
            started = started or did_start

        self.assertTrue(started)

    def test_voice_detector_ignores_single_frame_noise_spike(self):
        detector = VoiceActivityDetector(use_webrtcvad=False)
        quiet = frame_with_level(0)
        for _ in range(36):
            detector.process(quiet)

        detector.process(frame_with_level(5000))
        detector.process(quiet)
        detector.process(quiet)
        self.assertFalse(detector._in_speech)

    def test_reset_discards_partial_segment_and_keeps_calibration(self):
        detector = VoiceActivityDetector(use_webrtcvad=False)
        quiet = frame_with_level(0)
        voice = frame_with_level(3500)

        for _ in range(36):
            detector.process(quiet)
        for _ in range(5):
            detector.process(voice)

        self.assertTrue(detector._in_speech)
        learned_floor = detector._noise_floor
        detector.reset()

        self.assertFalse(detector._in_speech)
        self.assertEqual(detector._frames, [])
        self.assertEqual(detector._noise_floor, learned_floor)


class SpeechClassifierTests(unittest.TestCase):
    class RejectAllSpeech:
        def is_speech(self, frame: bytes, sample_rate: int) -> bool:
            return False

    class AcceptSpeech:
        def is_speech(self, frame: bytes, sample_rate: int) -> bool:
            return sample_rate == 16000 and len(frame) == FRAME_BYTES

    def test_classifier_rejects_loud_non_speech_frames(self):
        detector = VoiceActivityDetector(
            speech_classifier=self.RejectAllSpeech()
        )
        quiet = frame_with_level(0)
        loud_music_like_signal = frame_with_level(3500)

        for _ in range(36):
            detector.process(quiet)
        for _ in range(20):
            started, segment = detector.process(loud_music_like_signal)
            self.assertFalse(started)
            self.assertIsNone(segment)

        self.assertFalse(detector._in_speech)

    def test_classifier_receives_valid_pcm_and_can_start_speech(self):
        detector = VoiceActivityDetector(
            speech_classifier=self.AcceptSpeech()
        )
        quiet = frame_with_level(0)
        loud_frame = frame_with_level(3500)

        for _ in range(36):
            detector.process(quiet)
        started = False
        for _ in range(10):
            did_start, _ = detector.process(loud_frame)
            started = started or did_start

        self.assertTrue(started)
        self.assertTrue(detector.speech_filter_available)


if __name__ == "__main__":
    unittest.main()
