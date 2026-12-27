"""Audio capture and voice-activity detection helpers for Niki."""

from __future__ import annotations

import io
import wave
from collections import deque

import numpy as np


SAMPLE_RATE = 16_000
CHANNELS = 1
SAMPLE_WIDTH_BYTES = 2
RECORD_SECONDS = 10
FRAME_DURATION_MS = 30
FRAME_SAMPLES = SAMPLE_RATE * FRAME_DURATION_MS // 1000
FRAME_BYTES = FRAME_SAMPLES * SAMPLE_WIDTH_BYTES


def pcm16_to_wav(
    pcm_data: bytes,
    sample_rate: int = SAMPLE_RATE,
    channels: int = CHANNELS,
) -> bytes:
    if not pcm_data:
        raise ValueError("A gravação de áudio ficou vazia.")
    if sample_rate < 8_000 or sample_rate > 48_000:
        raise ValueError("A frequência de áudio não é suportada.")
    if channels not in (1, 2):
        raise ValueError("A quantidade de canais de áudio não é suportada.")
    if len(pcm_data) % (SAMPLE_WIDTH_BYTES * channels) != 0:
        raise ValueError("Os dados de áudio estão incompletos.")

    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav_file:
        wav_file.setnchannels(channels)
        wav_file.setsampwidth(SAMPLE_WIDTH_BYTES)
        wav_file.setframerate(sample_rate)
        wav_file.writeframes(pcm_data)
    return buffer.getvalue()


class VoiceActivityDetector:
    """Adaptive energy + WebRTC speech detector for 30 ms mono PCM frames.

    WebRTC VAD distinguishes speech-like frames from many non-speech sounds,
    including much background music. Adaptive energy detection is retained as
    a fallback when the WebRTC dependency is unavailable. Audio is held only
    in memory.
    """

    def __init__(
        self,
        calibration_frames: int = 32,
        silence_frames: int = 22,
        minimum_voiced_frames: int = 7,
        maximum_segment_frames: int = 600,
        pre_roll_frames: int = 10,
        start_confirmation_frames: int = 2,
        use_webrtcvad: bool = True,
        webrtc_mode: int = 2,
        speech_classifier=None,
    ) -> None:
        self.calibration_frames = max(1, calibration_frames)
        self.silence_frames = max(1, silence_frames)
        self.minimum_voiced_frames = max(1, minimum_voiced_frames)
        self.maximum_segment_frames = max(1, maximum_segment_frames)
        self.start_confirmation_frames = max(1, start_confirmation_frames)
        self._speech_classifier = speech_classifier
        if self._speech_classifier is None and use_webrtcvad:
            try:
                import webrtcvad

                self._speech_classifier = webrtcvad.Vad(
                    max(0, min(3, int(webrtc_mode)))
                )
            except ImportError:
                # Keep the app usable if dependencies were not reinstalled yet.
                self._speech_classifier = None
        self.speech_filter_available = self._speech_classifier is not None
        self._pre_roll = deque(maxlen=max(1, pre_roll_frames))
        self._calibration_levels: list[float] = []
        self._noise_floor = 20.0
        self._speech_hits = 0
        self._in_speech = False
        self._frames: list[bytes] = []
        self._silence_count = 0
        self._voiced_count = 0

    def _thresholds(self) -> tuple[float, float]:
        # A low absolute floor helps quiet microphones. The relative terms
        # adapt both limits to the measured room noise.
        start_threshold = max(
            125.0,
            self._noise_floor * 1.45,
            self._noise_floor + 55.0,
        )
        # Once speech has started, a lower threshold keeps softer syllables
        # from splitting one sentence into several segments.
        continue_threshold = max(
            85.0,
            self._noise_floor * 1.20,
            self._noise_floor + 30.0,
        )
        return start_threshold, min(start_threshold, continue_threshold)

    def _is_speech_frame(self, pcm_frame: bytes, energy_voiced: bool) -> bool:
        if self._speech_classifier is None:
            return energy_voiced

        try:
            # Let WebRTC evaluate even quieter frames: a loud music bed can
            # raise the room's energy floor while a person is still speaking.
            return bool(self._speech_classifier.is_speech(pcm_frame, SAMPLE_RATE))
        except Exception:
            # An unexpected VAD error should not permanently disable the call.
            self._speech_classifier = None
            self.speech_filter_available = False
            return energy_voiced

    def _reset_segment(self) -> None:
        self._speech_hits = 0
        self._in_speech = False
        self._frames = []
        self._silence_count = 0
        self._voiced_count = 0

    def reset(self) -> None:
        """Discard a partial utterance without losing the learned noise floor."""
        self._reset_segment()
        self._pre_roll.clear()

    def process(self, pcm_frame: bytes) -> tuple[bool, bytes | None]:
        """Return (speech_started, completed_pcm_segment)."""
        if len(pcm_frame) != FRAME_BYTES:
            raise ValueError(
                f"Cada quadro de áudio deve conter exatamente {FRAME_BYTES} bytes."
            )

        samples = np.frombuffer(pcm_frame, dtype=np.int16).astype(np.float32)
        level = float(np.sqrt(np.mean(samples * samples)))

        if len(self._calibration_levels) < self.calibration_frames:
            self._calibration_levels.append(level)
            self._pre_roll.append(pcm_frame)
            if len(self._calibration_levels) == self.calibration_frames:
                self._noise_floor = max(
                    20.0, float(np.median(self._calibration_levels))
                )
            return False, None

        start_threshold, continue_threshold = self._thresholds()
        threshold = continue_threshold if self._in_speech else start_threshold
        energy_voiced = level >= threshold
        voiced = self._is_speech_frame(pcm_frame, energy_voiced)

        if not self._in_speech:
            if voiced:
                self._speech_hits += 1
                self._pre_roll.append(pcm_frame)
                if self._speech_hits >= self.start_confirmation_frames:
                    self._in_speech = True
                    self._frames = list(self._pre_roll)
                    self._pre_roll.clear()
                    self._voiced_count = self._speech_hits
                    self._silence_count = 0
                    return True, None
            else:
                self._speech_hits = 0
                self._pre_roll.append(pcm_frame)
                # Slow tracking avoids treating a quiet syllable as new
                # background noise while still adapting to gradual changes.
                self._noise_floor = max(
                    20.0,
                    self._noise_floor * 0.995 + level * 0.005,
                )
            return False, None

        self._frames.append(pcm_frame)
        if voiced:
            self._silence_count = 0
            self._voiced_count += 1
        else:
            self._silence_count += 1

        segment_finished = (
            self._silence_count >= self.silence_frames
            or len(self._frames) >= self.maximum_segment_frames
        )
        if not segment_finished:
            return False, None

        trailing_silence = min(self._silence_count, len(self._frames))
        speech_frames = (
            self._frames[:-trailing_silence]
            if trailing_silence
            else self._frames
        )
        completed = b"".join(speech_frames)
        valid = self._voiced_count >= self.minimum_voiced_frames
        self._reset_segment()

        if valid and completed:
            return False, completed
        return False, None


def record_microphone_wav(duration_seconds: int = RECORD_SECONDS) -> bytes:
    """Record a fixed-length mono PCM clip from the default input device."""
    if not 1 <= duration_seconds <= 10:
        raise ValueError("A gravação deve durar entre 1 e 10 segundos.")

    try:
        import sounddevice as sd
    except ImportError as exc:
        raise RuntimeError(
            "O módulo de áudio não está instalado. Rode pip install -r requirements.txt."
        ) from exc

    frames = int(duration_seconds * SAMPLE_RATE)
    try:
        recording = sd.rec(
            frames,
            samplerate=SAMPLE_RATE,
            channels=CHANNELS,
            dtype="int16",
            blocking=True,
        )
    except Exception as exc:
        raise RuntimeError(
            "Não consegui acessar o microfone. Verifique se ele está conectado "
            "e se o Windows permite acesso ao microfone para aplicativos desktop."
        ) from exc

    pcm_data = recording.tobytes()
    if not pcm_data or not any(pcm_data):
        raise RuntimeError(
            "Não recebi áudio do microfone. Confira o dispositivo de entrada e tente novamente."
        )
    return pcm16_to_wav(pcm_data)
