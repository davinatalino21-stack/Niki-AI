"""Short, push-to-talk audio capture helpers.

Audio is captured only after an explicit button press and kept in memory.
"""

from __future__ import annotations

import io
import wave


SAMPLE_RATE = 16_000
CHANNELS = 1
SAMPLE_WIDTH_BYTES = 2
RECORD_SECONDS = 10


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
