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
    """Small energy-based VAD for 30 ms mono PCM frames.

    It calibrates ambient noise briefly, keeps a short pre-roll, and returns
    complete speech segments after a configurable silence interval. Audio is
    held only in memory.
    """

    def __init__(
        self,
        calibration_frames: int = 32,
        silence_frames: int = 26,
        minimum_voiced_frames: int = 8,
        maximum_segment_frames: int = 600,
        pre_roll_frames: int = 8,
    ) -> None:
        self.calibration_frames = calibration_frames
        self.silence_frames = silence_frames
        self.minimum_voiced_frames = minimum_voiced_frames
        self.maximum_segment_frames = maximum_segment_frames
        self._pre_roll = deque(maxlen=pre_roll_frames)
        self._calibration_levels: list[float] = []
        self._noise_floor = 80.0
        self._speech_hits = 0
        self._in_speech = False
        self._frames: list[bytes] = []
        self._silence_count = 0
        self._voiced_count = 0

    def _reset_segment(self) -> None:
        self._speech_hits = 0
        self._in_speech = False
        self._frames = []
        self._silence_count = 0
        self._voiced_count = 0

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
                    30.0, float(np.median(self._calibration_levels))
                )
            return False, None

        threshold = max(
            420.0,
            self._noise_floor * 2.6,
            self._noise_floor + 280.0,
        )
        voiced = level >= threshold

        if not self._in_speech:
            if voiced:
                self._speech_hits += 1
                self._pre_roll.append(pcm_frame)
                if self._speech_hits >= 3:
                    self._in_speech = True
                    self._frames = list(self._pre_roll)
                    self._pre_roll.clear()
                    self._voiced_count = self._speech_hits
                    self._silence_count = 0
                    return True, None
            else:
                self._speech_hits = 0
                self._pre_roll.append(pcm_frame)
                self._noise_floor = (
                    self._noise_floor * 0.98 + level * 0.02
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
