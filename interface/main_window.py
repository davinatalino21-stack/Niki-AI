import base64
import ctypes
import html
import os
import re
import threading
import time
import unicodedata

from PySide6.QtCore import (
    QByteArray,
    QBuffer,
    QIODevice,
    QObject,
    QThread,
    Qt,
    QTimer,
    Signal,
)
from PySide6.QtGui import QGuiApplication, QImage
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from brain.llm_client import AssistantReply, LLMClient
from memory.conversation_store import ConversationStore
from memory.semantic_store import SemanticMemoryStore
from tools.audio import (
    FRAME_SAMPLES,
    SAMPLE_RATE,
    RECORD_SECONDS,
    VoiceActivityDetector,
    pcm16_to_wav,
    record_microphone_wav,
)
from tools.screen_capture import (
    DEFAULT_SCREEN_QUESTION,
    VIDEO_IDENTIFICATION_PROMPT,
    extract_screen_question,
    extract_screen_video_request,
)
from security.permissions import PermissionStore
from tools.launcher import (
    execute_launch,
    is_launch_command,
    launch_request_from_id,
    parse_launch_request,
    record_action,
    youtube_search_request,
)

MAX_CONTEXT_MESSAGES = 40
SUGGESTION_CONFIDENCE_THRESHOLD = 0.70


class ReplyWorker(QObject):
    finished = Signal(object)
    failed = Signal(str)

    def __init__(
        self,
        client: LLMClient,
        history: list[dict[str, str]],
        memory_context: str = "",
    ) -> None:
        super().__init__()
        self.client = client
        self.history = history
        self.memory_context = memory_context

    def run(self) -> None:
        try:
            self.finished.emit(
                self.client.reply(self.history, self.memory_context)
            )
        except Exception as exc:
            self.failed.emit(str(exc))


class VisionWorker(QObject):
    finished = Signal(str)
    failed = Signal(str)

    def __init__(
        self,
        client: LLMClient,
        image_data_uri: str,
        question: str,
    ) -> None:
        super().__init__()
        self.client = client
        self.image_data_uri = image_data_uri
        self.question = question

    def run(self) -> None:
        try:
            self.finished.emit(
                self.client.analyze_image(self.image_data_uri, self.question)
            )
        except Exception as exc:
            self.failed.emit(str(exc))


class VideoTargetWorker(QObject):
    finished = Signal(str)
    failed = Signal(str)

    def __init__(self, client: LLMClient, image_data_uri: str) -> None:
        super().__init__()
        self.client = client
        self.image_data_uri = image_data_uri

    def run(self) -> None:
        try:
            self.finished.emit(
                self.client.identify_visible_video(self.image_data_uri)
            )
        except Exception as exc:
            self.failed.emit(str(exc))


class VoiceInputWorker(QObject):
    transcribed = Signal(str)
    failed = Signal(str)
    finished = Signal()

    def __init__(self, client: LLMClient) -> None:
        super().__init__()
        self.client = client

    def run(self) -> None:
        try:
            wav_data = record_microphone_wav(RECORD_SECONDS)
            transcript = self.client.transcribe_audio(wav_data)
            self.transcribed.emit(transcript)
        except Exception as exc:
            self.failed.emit(str(exc))
        finally:
            self.finished.emit()


class VoiceCallWorker(QObject):
    """Continuously listen and emit speech segments after a short silence."""

    utterance_ready = Signal(bytes)
    speech_started = Signal()
    failed = Signal(str)
    finished = Signal()

    def __init__(self) -> None:
        super().__init__()
        self._stop_event = threading.Event()
        self._state_lock = threading.Lock()
        self._busy = False
        self._assistant_speaking = False

    def stop(self) -> None:
        self._stop_event.set()

    def set_busy(self, busy: bool = True) -> None:
        with self._state_lock:
            self._busy = bool(busy)
            if busy:
                self._assistant_speaking = False

    def set_assistant_speaking(self, speaking: bool) -> None:
        with self._state_lock:
            self._busy = False
            self._assistant_speaking = bool(speaking)

    def resume_listening(self) -> None:
        with self._state_lock:
            self._busy = False
            self._assistant_speaking = False

    def _state(self) -> tuple[bool, bool]:
        with self._state_lock:
            return self._busy, self._assistant_speaking

    def run(self) -> None:
        try:
            import sounddevice as sd

            detector = VoiceActivityDetector()
            with sd.RawInputStream(
                samplerate=SAMPLE_RATE,
                channels=1,
                dtype="int16",
                blocksize=FRAME_SAMPLES,
                latency="low",
            ) as stream:
                was_busy = False
                while not self._stop_event.is_set():
                    frame, overflowed = stream.read(FRAME_SAMPLES)
                    if overflowed:
                        continue

                    busy, assistant_speaking = self._state()
                    if busy:
                        if not was_busy:
                            detector.reset()
                        was_busy = True
                        continue

                    if was_busy:
                        detector.reset()
                        was_busy = False

                    speech_started, pcm_segment = detector.process(bytes(frame))
                    if speech_started and assistant_speaking:
                        self.speech_started.emit()

                    if pcm_segment:
                        with self._state_lock:
                            self._busy = True
                            self._assistant_speaking = False
                        self.utterance_ready.emit(pcm16_to_wav(pcm_segment))

        except ImportError:
            self.failed.emit(
                "O módulo sounddevice não está instalado. Rode "
                "python -m pip install -r requirements.txt."
            )
        except Exception as exc:
            if not self._stop_event.is_set():
                self.failed.emit(
                    "Não consegui manter o microfone ativo. Verifique o "
                    "dispositivo de entrada e as permissões do Windows. "
                    f"Detalhe: {exc}"
                )
        finally:
            self.finished.emit()


class CallTranscriptionWorker(QObject):
    transcribed = Signal(str)
    failed = Signal(str)
    finished = Signal()

    def __init__(self, client: LLMClient, wav_data: bytes) -> None:
        super().__init__()
        self.client = client
        self.wav_data = wav_data

    def run(self) -> None:
        try:
            self.transcribed.emit(self.client.transcribe_audio(self.wav_data))
        except Exception as exc:
            self.failed.emit(str(exc))
        finally:
            self.finished.emit()


class SpeechWorker(QObject):
    failed = Signal(str)
    finished = Signal()

    def __init__(self, text: str) -> None:
        super().__init__()
        self.text = text
        self.stop_event = threading.Event()

    def stop(self) -> None:
        self.stop_event.set()

    def run(self) -> None:
        engine = None
        loop_started = False
        try:
            import pyttsx3

            if self.stop_event.is_set():
                return

            engine = pyttsx3.init(driverName="sapi5")
            voices = engine.getProperty("voices") or []
            for voice in voices:
                metadata = " ".join(
                    [
                        str(getattr(voice, "id", "")),
                        str(getattr(voice, "name", "")),
                        str(getattr(voice, "languages", "")),
                    ]
                ).casefold()
                if any(
                    tag in metadata
                    for tag in ("pt-br", "pt_br", "portuguese", "brazil")
                ):
                    engine.setProperty("voice", voice.id)
                    break

            engine.setProperty("rate", 178)
            engine.setProperty("volume", 0.9)
            engine.say(self.text)
            engine.startLoop(False)
            loop_started = True

            while engine.isBusy() and not self.stop_event.is_set():
                engine.iterate()
                time.sleep(0.01)

            if self.stop_event.is_set():
                engine.stop()

        except Exception as exc:
            self.failed.emit(str(exc))
        finally:
            if engine is not None:
                try:
                    engine.stop()
                    if loop_started:
                        engine.endLoop()
                except Exception:
                    pass
            self.finished.emit()


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Niki — Assistente pessoal")
        self.resize(1120, 760)
        self.setMinimumSize(860, 600)

        self.store = ConversationStore()
        self.memory_store = SemanticMemoryStore()
        self.permissions = PermissionStore()
        self._pending_screen_action = "analysis"
        self.history = self.store.load()
        self.client: LLMClient | None = None
        self.thread: QThread | None = None
        self.worker = None
        self.speech_thread: QThread | None = None
        self.speech_worker: SpeechWorker | None = None
        self.voice_output_enabled = True
        self.pending_speech_text: str | None = None
        self.call_active = False
        self.call_thread: QThread | None = None
        self.call_worker: VoiceCallWorker | None = None
        self.call_transcription_thread: QThread | None = None
        self.call_transcription_worker: CallTranscriptionWorker | None = None
        self.welcome_card: QFrame | None = None

        self._build_interface()
        self._apply_theme()

        if self.history:
            self.messages_layout.addWidget(self._history_note())
            for message in self.history:
                self._append_message(message["role"], message["content"])
        else:
            self.welcome_card = self._welcome_card()
            self.messages_layout.insertWidget(0, self.welcome_card)

        QTimer.singleShot(80, self._scroll_to_bottom)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if os.name == "nt":
            QTimer.singleShot(0, self._apply_windows_titlebar_theme)

    def _apply_windows_titlebar_theme(self) -> None:
        """Apply the app's dark palette to the native Windows title bar."""
        if os.name != "nt":
            return

        try:
            dwmapi = ctypes.WinDLL("dwmapi")
            set_attribute = dwmapi.DwmSetWindowAttribute
            set_attribute.argtypes = [
                ctypes.c_void_p,
                ctypes.c_uint,
                ctypes.c_void_p,
                ctypes.c_uint,
            ]
            set_attribute.restype = ctypes.c_long
            hwnd = ctypes.c_void_p(int(self.winId()))

            dark_mode = ctypes.c_int(1)
            result = set_attribute(
                hwnd, 20, ctypes.byref(dark_mode), ctypes.sizeof(dark_mode)
            )
            if result != 0:
                set_attribute(
                    hwnd, 19, ctypes.byref(dark_mode), ctypes.sizeof(dark_mode)
                )

            native_colors = {
                35: 0x002B1710,
                36: 0x00FFEFF1,
                34: 0x00492D25,
            }
            for attribute, color in native_colors.items():
                value = ctypes.c_int(color)
                set_attribute(
                    hwnd, attribute, ctypes.byref(value), ctypes.sizeof(value)
                )
        except (AttributeError, OSError):
            pass

    def _build_interface(self) -> None:
        root = QWidget()
        root.setObjectName("appRoot")
        root_layout = QHBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(238)
        side_layout = QVBoxLayout(sidebar)
        side_layout.setContentsMargins(20, 24, 20, 20)
        side_layout.setSpacing(0)

        brand_row = QHBoxLayout()
        brand_mark = QLabel("ニ")
        brand_mark.setObjectName("brandMark")
        brand_mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
        brand_mark.setFixedSize(48, 48)

        brand_text = QVBoxLayout()
        brand_text.setSpacing(1)
        brand_name = QLabel("N I K I")
        brand_name.setObjectName("brandName")
        brand_subtitle = QLabel("PERSONAL AI")
        brand_subtitle.setObjectName("brandSubtitle")
        brand_text.addWidget(brand_name)
        brand_text.addWidget(brand_subtitle)
        brand_row.addWidget(brand_mark)
        brand_row.addSpacing(11)
        brand_row.addLayout(brand_text)
        brand_row.addStretch(1)
        side_layout.addLayout(brand_row)
        side_layout.addSpacing(34)

        section_label = QLabel("YOUR SPACE  /  あなたの空間")
        section_label.setObjectName("sectionLabel")
        side_layout.addWidget(section_label)
        side_layout.addSpacing(12)

        memory_card = self._sidebar_card(
            "◈", "MEMÓRIA LOCAL", "Suas conversas ficam salvas neste PC."
        )
        actions_card = self._sidebar_card(
            "✦", "AÇÕES AUTORIZADAS", "Abertura controlada de apps e sites."
        )
        side_layout.addWidget(memory_card)
        side_layout.addSpacing(10)
        side_layout.addWidget(actions_card)
        side_layout.addStretch(1)

        sidebar_status = QFrame()
        sidebar_status.setObjectName("sidebarStatus")
        status_layout = QVBoxLayout(sidebar_status)
        status_layout.setContentsMargins(13, 13, 13, 13)
        status_layout.setSpacing(5)
        status_top = QLabel("●  SISTEMA PRONTO")
        status_top.setObjectName("statusOnline")
        status_detail = QLabel("さくらの夜  •  v0.9.0")
        status_detail.setObjectName("statusDetail")
        status_layout.addWidget(status_top)
        status_layout.addWidget(status_detail)
        side_layout.addWidget(sidebar_status)

        workspace = QFrame()
        workspace.setObjectName("workspace")
        work_layout = QVBoxLayout(workspace)
        work_layout.setContentsMargins(0, 0, 0, 0)
        work_layout.setSpacing(0)

        header = QFrame()
        header.setObjectName("topHeader")
        header.setFixedHeight(92)
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(30, 15, 30, 15)

        header_titles = QVBoxLayout()
        header_titles.setSpacing(3)
        eyebrow = QLabel("YOUR PERSONAL ASSISTANT")
        eyebrow.setObjectName("eyebrow")
        title = QLabel("こんにちは。")
        title.setObjectName("pageTitle")
        subtitle = QLabel("Sou a Niki. O que vamos fazer hoje?")
        subtitle.setObjectName("pageSubtitle")
        header_titles.addWidget(eyebrow)
        header_titles.addWidget(title)
        header_titles.addWidget(subtitle)

        self.permissions_button = QPushButton("Permissões")
        self.permissions_button.setObjectName("screenButton")
        self.permissions_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.permissions_button.setToolTip(
            "Gerencia autorizações persistentes e limitadas da Niki."
        )
        self.permissions_button.clicked.connect(self.open_permissions_dialog)

        self.screen_button = QPushButton("◎  Analisar tela")
        self.screen_button.setObjectName("screenButton")
        self.screen_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.screen_button.setToolTip(
            "Captura a tela principal após confirmação e pede análise à Groq."
        )
        self.screen_button.clicked.connect(self.request_screen_analysis)

        self.voice_toggle_button = QPushButton("Voz ligada")
        self.voice_toggle_button.setObjectName("voiceToggleButton")
        self.voice_toggle_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.voice_toggle_button.setToolTip(
            "Ativa ou desativa as respostas faladas pela voz do Windows."
        )
        self.voice_toggle_button.clicked.connect(self._toggle_voice_output)

        version_pill = QLabel("WINDOWS  •  v0.9.0")
        version_pill.setObjectName("versionPill")
        version_pill.setAlignment(Qt.AlignmentFlag.AlignCenter)
        header_layout.addLayout(header_titles)
        header_layout.addStretch(1)
        header_layout.addWidget(self.permissions_button)
        header_layout.addSpacing(8)
        header_layout.addWidget(self.voice_toggle_button)
        header_layout.addSpacing(8)
        header_layout.addWidget(self.screen_button)
        header_layout.addSpacing(10)
        header_layout.addWidget(version_pill)
        work_layout.addWidget(header)

        self.chat_scroll = QScrollArea()
        self.chat_scroll.setObjectName("chatScroll")
        self.chat_scroll.setWidgetResizable(True)
        self.chat_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.chat_scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self.chat_content = QWidget()
        self.chat_content.setObjectName("chatContent")
        self.messages_layout = QVBoxLayout(self.chat_content)
        self.messages_layout.setContentsMargins(30, 24, 30, 22)
        self.messages_layout.setSpacing(15)
        self.messages_layout.addStretch(1)
        self.chat_scroll.setWidget(self.chat_content)
        work_layout.addWidget(self.chat_scroll, 1)

        composer_zone = QFrame()
        composer_zone.setObjectName("composerZone")
        composer_layout = QVBoxLayout(composer_zone)
        composer_layout.setContentsMargins(24, 13, 24, 17)
        composer_layout.setSpacing(8)

        composer_card = QFrame()
        composer_card.setObjectName("composerCard")
        composer_row = QHBoxLayout(composer_card)
        composer_row.setContentsMargins(16, 9, 9, 9)
        composer_row.setSpacing(10)

        self.message_input = QLineEdit()
        self.message_input.setObjectName("messageInput")
        self.message_input.setPlaceholderText(
            "Escreva uma mensagem para a Niki..."
        )
        self.message_input.setClearButtonEnabled(True)
        self.message_input.returnPressed.connect(self.send_message)

        self.send_button = QPushButton("Enviar  ↗")
        self.send_button.setObjectName("sendButton")
        self.send_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.send_button.clicked.connect(self.send_message)
        self.send_button.setMinimumWidth(112)
        self.send_button.setFixedHeight(43)

        self.voice_input_button = QPushButton("Falar · 10s")
        self.voice_input_button.setObjectName("voiceInputButton")
        self.voice_input_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.voice_input_button.setToolTip(
            "Grava 10 segundos após o clique e transcreve em português."
        )
        self.voice_input_button.setFixedHeight(43)
        self.voice_input_button.clicked.connect(self.start_voice_input)

        self.voice_call_button = QPushButton("Iniciar chamada")
        self.voice_call_button.setObjectName("voiceCallButton")
        self.voice_call_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.voice_call_button.setToolTip(
            "Inicia uma conversa contínua por voz. O microfone fica ativo até encerrar."
        )
        self.voice_call_button.setFixedHeight(43)
        self.voice_call_button.clicked.connect(self.toggle_voice_call)

        composer_row.addWidget(self.message_input, 1)
        composer_row.addWidget(self.voice_input_button)
        composer_row.addWidget(self.voice_call_button)
        composer_row.addWidget(self.send_button)
        composer_layout.addWidget(composer_card)

        self.composer_hint = QLabel(
            "MICROFONE: ATÉ 10s  •  REVISE A TRANSCRIÇÃO ANTES DE ENVIAR"
        )
        self.composer_hint.setObjectName("composerHint")
        composer_layout.addWidget(self.composer_hint)
        work_layout.addWidget(composer_zone)

        root_layout.addWidget(sidebar)
        root_layout.addWidget(workspace, 1)
        self.setCentralWidget(root)

    def _sidebar_card(self, symbol: str, title: str, detail: str) -> QFrame:
        card = QFrame()
        card.setObjectName("sidebarCard")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(13, 13, 13, 13)
        layout.setSpacing(7)

        top = QHBoxLayout()
        icon = QLabel(symbol)
        icon.setObjectName("sidebarCardIcon")
        heading = QLabel(title)
        heading.setObjectName("sidebarCardTitle")
        top.addWidget(icon)
        top.addWidget(heading)
        top.addStretch(1)

        description = QLabel(detail)
        description.setObjectName("sidebarCardDetail")
        description.setWordWrap(True)
        layout.addLayout(top)
        layout.addWidget(description)
        return card

    def _welcome_card(self) -> QFrame:
        card = QFrame()
        card.setObjectName("welcomeCard")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(24, 22, 24, 22)
        layout.setSpacing(9)

        tiny = QLabel("✿  はじめまして  /  NICE TO SEE YOU")
        tiny.setObjectName("welcomeEyebrow")
        heading = QLabel("Vamos tornar seu dia mais simples.")
        heading.setObjectName("welcomeTitle")
        description = QLabel(
            "Pode conversar comigo normalmente. Posso ajudar com ideias, "
            "organização e, quando você pedir, abrir aplicativos e sites "
            "autorizados no Windows."
        )
        description.setObjectName("welcomeDescription")
        description.setWordWrap(True)

        suggestions = QLabel(
            "EXPERIMENTE:  “Preciso fazer uma conta”   ·   “Quero assistir a vídeos”"
        )
        suggestions.setObjectName("suggestionText")
        suggestions.setWordWrap(True)

        layout.addWidget(tiny)
        layout.addWidget(heading)
        layout.addWidget(description)
        layout.addSpacing(3)
        layout.addWidget(suggestions)
        return card

    def _history_note(self) -> QFrame:
        note = QFrame()
        note.setObjectName("historyNote")
        layout = QHBoxLayout(note)
        layout.setContentsMargins(0, 0, 0, 5)
        label = QLabel("◈  CONVERSA RETOMADA")
        label.setObjectName("historyNoteText")
        layout.addWidget(label)
        layout.addStretch(1)
        return note

    def _apply_theme(self) -> None:
        self.setStyleSheet(
            """
            QMainWindow, QWidget#appRoot {
                background: #0c1020; color: #eef0ff;
                font-family: "Segoe UI"; font-size: 10pt;
            }
            QFrame#sidebar {
                background: #11172b; border-right: 1px solid #252d49;
            }
            QLabel#brandMark {
                color: #17152b;
                background: qlineargradient(x1:0,y1:0,x2:1,y2:1,
                    stop:0 #f4b7cf, stop:1 #b8a8f4);
                border-radius: 15px; font-size: 22pt; font-weight: 700;
            }
            QLabel#brandName {
                color: #f3f1ff; font-size: 12pt; font-weight: 800;
                letter-spacing: 2px;
            }
            QLabel#brandSubtitle, QLabel#sectionLabel, QLabel#eyebrow,
            QLabel#composerHint {
                color: #818ba9; font-size: 8pt; font-weight: 700;
                letter-spacing: 1px;
            }
            QLabel#sectionLabel { color: #a7abc5; font-size: 7.5pt; }
            QFrame#sidebarCard {
                background: #171f38; border: 1px solid #293452;
                border-radius: 13px;
            }
            QLabel#sidebarCardIcon {
                color: #e9a9c9; font-size: 13pt; font-weight: 700;
            }
            QLabel#sidebarCardTitle {
                color: #d9dcef; font-size: 8pt; font-weight: 700;
                letter-spacing: 0.5px;
            }
            QLabel#sidebarCardDetail { color: #8993b1; font-size: 8.5pt; }
            QFrame#sidebarStatus {
                background: #1b2940; border: 1px solid #304b5a;
                border-radius: 12px;
            }
            QLabel#statusOnline {
                color: #9cdbbf; font-size: 8pt; font-weight: 700;
            }
            QLabel#statusDetail { color: #8794b1; font-size: 8pt; }
            QFrame#workspace { background: #0c1020; }
            QFrame#topHeader {
                background: #10172b; border-bottom: 1px solid #252d49;
            }
            QLabel#eyebrow { color: #d79bbb; font-size: 7.5pt; }
            QLabel#pageTitle {
                color: #f1efff; font-size: 19pt; font-weight: 700;
            }
            QLabel#pageSubtitle { color: #929bb8; font-size: 9pt; }
            QLabel#versionPill {
                color: #d8cafa; background: #292647;
                border: 1px solid #49416c; border-radius: 10px;
                padding: 8px 12px; font-size: 8pt; font-weight: 700;
            }


            QPushButton#voiceToggleButton, QPushButton#voiceInputButton,
            QPushButton#voiceCallButton {
                color: #e4dafa; background: #252744;
                border: 1px solid #51466f; border-radius: 10px;
                padding: 0 12px; font-size: 8pt; font-weight: 700;
            }
            QPushButton#voiceToggleButton:hover, QPushButton#voiceInputButton:hover,
            QPushButton#voiceCallButton:hover {
                background: #363053;
            }
            QPushButton#voiceToggleButton:disabled, QPushButton#voiceInputButton:disabled,
            QPushButton#voiceCallButton:disabled {
                color: #77738d; background: #23263b;
            }
            QPushButton#screenButton {
                color: #e4dafa; background: #252744;
                border: 1px solid #51466f; border-radius: 10px;
                padding: 8px 13px; font-size: 8pt; font-weight: 700;
            }
            QPushButton#screenButton:hover { background: #363053; }
            QPushButton#screenButton:disabled {
                color: #77738d; background: #23263b;
            }
            QScrollArea#chatScroll { background: #0c1020; border: none; }
            QWidget#chatContent { background: #0c1020; }
            QFrame#historyNote { background: transparent; }
            QLabel#historyNoteText {
                color: #818ba9; font-size: 8pt; font-weight: 700;
                letter-spacing: 1px;
            }
            QFrame#messageAssistant {
                background: #18213a; border: 1px solid #2b3658;
                border-radius: 16px;
            }
            QFrame#messageUser {
                background: #30284d; border: 1px solid #554474;
                border-radius: 16px;
            }
            QFrame#messageNotice {
                background: #332738; border: 1px solid #74485f;
                border-radius: 14px;
            }
            QLabel#messageAuthorAssistant {
                color: #e9a9c9; font-size: 8pt; font-weight: 700;
                letter-spacing: 0.6px;
            }
            QLabel#messageAuthorUser {
                color: #c6b6ff; font-size: 8pt; font-weight: 700;
                letter-spacing: 0.6px;
            }
            QLabel#messageBody { color: #eef0ff; font-size: 10pt; }
            QFrame#welcomeCard {
                background: qlineargradient(x1:0,y1:0,x2:1,y2:1,
                    stop:0 #1b2540, stop:1 #28213e);
                border: 1px solid #443d65; border-radius: 18px;
            }
            QLabel#welcomeEyebrow {
                color: #e8a9c8; font-size: 8pt; font-weight: 700;
                letter-spacing: 0.7px;
            }
            QLabel#welcomeTitle {
                color: #f5f0ff; font-size: 17pt; font-weight: 700;
            }
            QLabel#welcomeDescription { color: #b4bad1; font-size: 9.5pt; }
            QLabel#suggestionText {
                color: #c9b9f4; font-size: 8pt; font-weight: 600;
            }
            QFrame#composerZone {
                background: #10172b; border-top: 1px solid #252d49;
            }
            QFrame#composerCard {
                background: #1a2340; border: 1px solid #3b4568;
                border-radius: 15px;
            }
            QLineEdit#messageInput {
                color: #f0f1ff; background: transparent; border: none;
                padding: 9px 5px; selection-background-color: #735b9b;
                font-size: 10pt;
            }
            QLineEdit#messageInput::placeholder { color: #818ba9; }
            QPushButton#sendButton {
                color: #17152b;
                background: qlineargradient(x1:0,y1:0,x2:1,y2:0,
                    stop:0 #f0b1cc, stop:1 #b8a8f4);
                border: none; border-radius: 11px; padding: 0 16px;
                font-weight: 700; font-size: 9pt;
            }
            QPushButton#sendButton:hover { background: #f5c4d9; }
            QPushButton#sendButton:pressed { background: #b7a3e8; }
            QPushButton#sendButton:disabled {
                color: #77738d; background: #3c3853;
            }
            QScrollBar:vertical {
                background: #0c1020; width: 9px; margin: 3px;
            }
            QScrollBar::handle:vertical {
                background: #394362; border-radius: 4px; min-height: 28px;
            }
            QScrollBar::handle:vertical:hover { background: #596487; }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
                height: 0;
            }
            """
        )

    def _remove_welcome(self) -> None:
        if self.welcome_card is not None:
            self.messages_layout.removeWidget(self.welcome_card)
            self.welcome_card.deleteLater()
            self.welcome_card = None

    def _append_message(self, role: str, content: str) -> None:
        self._remove_welcome()

        if role == "user":
            bubble_name = "messageUser"
            author_name = "VOCÊ  /  あなた"
            author_style = "messageAuthorUser"
        elif role == "notice":
            bubble_name = "messageNotice"
            author_name = "NIKI  /  AVISO"
            author_style = "messageAuthorAssistant"
        else:
            bubble_name = "messageAssistant"
            author_name = "ニキ  /  NIKI"
            author_style = "messageAuthorAssistant"

        bubble = QFrame()
        bubble.setObjectName(bubble_name)
        bubble.setMaximumWidth(730)
        bubble.setSizePolicy(
            QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum
        )

        bubble_layout = QVBoxLayout(bubble)
        bubble_layout.setContentsMargins(16, 12, 16, 13)
        bubble_layout.setSpacing(7)

        author = QLabel(author_name)
        author.setObjectName(author_style)

        body = QLabel(content)
        body.setObjectName("messageBody")
        body.setTextFormat(Qt.TextFormat.MarkdownText)
        body.setWordWrap(True)
        body.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
            | Qt.TextInteractionFlag.LinksAccessibleByMouse
        )
        body.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred
        )

        bubble_layout.addWidget(author)
        bubble_layout.addWidget(body)

        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        if role == "user":
            row.addStretch(1)
            row.addWidget(bubble, 0, Qt.AlignmentFlag.AlignRight)
        else:
            row.addWidget(bubble, 0, Qt.AlignmentFlag.AlignLeft)
            row.addStretch(1)

        row_widget = QWidget()
        row_widget.setObjectName("messageRow")
        row_widget.setLayout(row)
        self.messages_layout.insertWidget(
            self.messages_layout.count() - 1, row_widget
        )
        QTimer.singleShot(60, self._scroll_to_bottom)

    @staticmethod
    def _normalize_memory_command(value: str) -> str:
        decomposed = unicodedata.normalize("NFKD", value.casefold())
        plain = "".join(
            char for char in decomposed if not unicodedata.combining(char)
        )
        return re.sub(r"\s+", " ", plain).strip(" \t\r\n?.!;,:")

    def _save_local_assistant_message(self, content: str) -> None:
        self.history.append({"role": "assistant", "content": content})
        self._append_message("assistant", content)
        self._save_history()
        self._speak_text(content)

    def _show_memories(self) -> None:
        total = self.memory_store.count()
        memories = self.memory_store.list_recent(limit=40)
        if not memories:
            self._save_local_assistant_message(
                "Ainda não tenho memórias inteligentes salvas. "
                "Você pode dizer **“lembre que prefiro respostas curtas”** "
                "ou conversar normalmente para eu aprender preferências e projetos."
            )
            return

        labels = {
            "profile": "Perfil",
            "project": "Projeto",
            "preference": "Preferência",
        }
        lines = [f"**Tenho {total} memória(s) salva(s):**"]
        for item in memories:
            category = labels.get(item.category, item.category)
            lines.append(
                f"- `#{item.id}` **{category} — {item.key}:** {item.value}"
            )
        if total > len(memories):
            lines.append(f"Mostrando as {len(memories)} mais recentes.")
        lines.append(
            "\nPara corrigir: `corrija memória #ID para novo texto`. "
            "Para apagar: `esqueça memória #ID`."
        )
        self._save_local_assistant_message("\n".join(lines))

    def _handle_memory_command(self, text: str) -> bool:
        normalized = self._normalize_memory_command(text)
        command_text = text.strip().rstrip(" .!?;:,")

        list_commands = {
            "o que voce lembra de mim",
            "o que voce lembra",
            "quais memorias voce tem",
            "quais sao minhas memorias",
            "mostrar memorias",
            "mostre memorias",
            "mostra memorias",
            "mostrar minhas memorias",
            "listar memorias",
            "minhas memorias",
            "ver memorias",
            "memorias salvas",
        }
        if normalized in list_commands:
            self._show_memories()
            return True

        if normalized in {
            "apague todas as memorias",
            "apagar todas as memorias",
            "limpe todas as memorias",
            "limpar todas as memorias",
            "esqueca todas as memorias",
        }:
            count = self.memory_store.count()
            if count == 0:
                self._save_local_assistant_message(
                    "Não há memórias inteligentes salvas para apagar. "
                    "O histórico da conversa é separado e continuará intacto."
                )
                return True
            choice = QMessageBox.question(
                self,
                "Apagar todas as memórias?",
                f"Isso apagará {count} memória(s) inteligente(s) local(is). "
                "O histórico da conversa não será apagado. Deseja continuar?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if choice == QMessageBox.StandardButton.Yes:
                removed = self.memory_store.clear()
                answer = (
                    f"Apaguei {removed} memória(s) inteligente(s). "
                    "O histórico da conversa continua salvo."
                )
            else:
                answer = "Certo. Mantive todas as memórias."
            self._save_local_assistant_message(answer)
            return True

        update_match = re.match(
            r"^(?:corrija|atualize|edite)\s+(?:a\s+)?mem[oó]ria\s+#?(\d+)\s+(?:para|como)\s+(.+)$",
            command_text,
            re.IGNORECASE,
        )
        if update_match:
            memory_id = int(update_match.group(1))
            new_value = update_match.group(2).strip()
            updated, reason = self.memory_store.update(
                memory_id, new_value, source_text=new_value
            )
            if updated:
                answer = f"Atualizei a memória **#{updated.id} — {updated.key}**."
            else:
                answer = reason or "Não consegui atualizar essa memória."
            self._save_local_assistant_message(answer)
            return True

        delete_id_match = re.match(
            r"^(?:esque[cç]a|apague|remova|delete)\s+(?:a\s+)?mem[oó]ria\s+#?(\d+)$",
            command_text,
            re.IGNORECASE,
        )
        if delete_id_match:
            memory_id = int(delete_id_match.group(1))
            item = self.memory_store.get(memory_id)
            if item is None:
                self._save_local_assistant_message(
                    f"Não encontrei uma memória com o ID #{memory_id}."
                )
                return True
            choice = QMessageBox.question(
                self,
                "Apagar memória?",
                f"Apagar esta memória?\n\n{item.key}: {item.value}",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if choice == QMessageBox.StandardButton.Yes:
                self.memory_store.delete(memory_id)
                answer = f"Apaguei a memória **#{memory_id}**."
            else:
                answer = "Tudo bem. Mantive essa memória."
            self._save_local_assistant_message(answer)
            return True

        delete_match = re.match(
            r"^(?:esque[cç]a|apague|remova|delete)\s+(?:a\s+)?mem[oó]ria(?:\s+(?:sobre|de))?\s+(.+)$",
            command_text,
            re.IGNORECASE,
        )
        if delete_match:
            query = delete_match.group(1).strip()
            matches = self.memory_store.search(query, limit=8)
            if not matches:
                answer = "Não encontrei nenhuma memória relacionada a esse assunto."
            elif len(matches) > 1:
                lines = [
                    "Encontrei mais de uma memória relacionada. "
                    "Diga qual ID deseja apagar:"
                ]
                lines.extend(
                    f"- `#{item.id}` **{item.key}:** {item.value}"
                    for item in matches
                )
                answer = "\n".join(lines)
            else:
                item = matches[0]
                choice = QMessageBox.question(
                    self,
                    "Apagar memória?",
                    f"Apagar esta memória?\n\n{item.key}: {item.value}",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No,
                )
                if choice == QMessageBox.StandardButton.Yes:
                    self.memory_store.delete(item.id)
                    answer = f"Apaguei a memória **#{item.id} — {item.key}**."
                else:
                    answer = "Tudo bem. Mantive essa memória."
            self._save_local_assistant_message(answer)
            return True

        remember_match = re.match(
            r"^lembre(?:-se)?\s+que\s+(.+)$",
            command_text,
            re.IGNORECASE,
        )
        if remember_match:
            fact = remember_match.group(1).strip()
            category = "profile"
            normalized_fact = self._normalize_memory_command(fact)
            if any(
                word in normalized_fact
                for word in (
                    "prefiro", "gosto de", "nao gosto", "minha preferencia"
                )
            ):
                category = "preference"
            elif any(
                word in normalized_fact
                for word in (
                    "projeto", "estou desenvolvendo", "estou construindo"
                )
            ):
                category = "project"

            saved, reason, changed = self.memory_store.save(
                category, fact[:100], fact, source_text=fact
            )
            if saved:
                answer = (
                    f"Salvei essa informação como memória **{category}**."
                    if changed
                    else "Essa informação já estava salva."
                )
            else:
                answer = reason or "Não consegui salvar essa informação."
            self._save_local_assistant_message(answer)
            return True

        return False

    def request_screen_analysis(self) -> None:
        self._begin_screen_analysis(
            DEFAULT_SCREEN_QUESTION,
            user_message="Analise minha tela.",
            record_user_message=True,
        )

    def open_permissions_dialog(self) -> None:
        dialog = QDialog(self)
        dialog.setWindowTitle("Permissões da Niki")
        dialog.setMinimumWidth(470)
        layout = QVBoxLayout(dialog)
        layout.setSpacing(10)

        explanation = QLabel(
            "Autorize somente ações específicas. As opções ficam salvas "
            "neste computador e podem ser revogadas aqui."
        )
        explanation.setWordWrap(True)
        layout.addWidget(explanation)

        screen_permission = QCheckBox(
            "Permitir análise da tela sem confirmação adicional"
        )
        screen_permission.setChecked(
            self.permissions.get("screen_analysis")
        )
        layout.addWidget(screen_permission)
        screen_detail = QLabel(
            "A captura só acontece quando você pedir explicitamente por voz "
            "ou texto. A imagem será enviada à Groq para análise."
        )
        screen_detail.setWordWrap(True)
        layout.addWidget(screen_detail)

        video_permission = QCheckBox(
            "Abrir buscas de vídeos identificados sem confirmação"
        )
        video_permission.setChecked(
            self.permissions.get("auto_open_screen_video_search")
        )
        layout.addWidget(video_permission)
        video_detail = QLabel(
            "Quando você pedir para abrir um vídeo visível, a Niki identifica "
            "o título e abre uma busca no YouTube. Você escolhe o resultado."
        )
        video_detail.setWordWrap(True)
        layout.addWidget(video_detail)

        privacy_note = QLabel(
            "A Niki não captura a tela em segundo plano. O microfone continua "
            "exigindo confirmação ao iniciar cada chamada. Essas opções não "
            "autorizam comandos arbitrários, cliques, downloads ou exclusão de arquivos."
        )
        privacy_note.setWordWrap(True)
        layout.addWidget(privacy_note)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save
            | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)

        if dialog.exec() == QDialog.DialogCode.Accepted:
            try:
                self.permissions.set_many(
                    {
                        "screen_analysis": screen_permission.isChecked(),
                        "auto_open_screen_video_search": video_permission.isChecked(),
                    }
                )
                self._append_message(
                    "notice",
                    "Permissões atualizadas e salvas neste computador.",
                )
            except OSError as exc:
                QMessageBox.warning(
                    self, "Não foi possível salvar",
                    f"Erro ao salvar permissões: {exc}"
                )

    def request_screen_analysis(self) -> None:
        self._begin_screen_analysis(
            DEFAULT_SCREEN_QUESTION,
            user_message="Analise minha tela.",
            record_user_message=True,
        )

    def _begin_screen_analysis(
        self,
        question: str,
        user_message: str,
        record_user_message: bool,
        action: str = "analysis",
    ) -> None:
        if self.thread is not None:
            return

        if record_user_message:
            self.history.append({"role": "user", "content": user_message})
            self._append_message("user", user_message)
            self._save_history()

        self._pending_screen_action = action
        if self.permissions.get("screen_analysis"):
            choice = QMessageBox.StandardButton.Yes
        else:
            choice = QMessageBox.question(
                self,
                "Permitir análise da tela?",
                "A Niki vai ocultar a própria janela por um instante, capturar "
                "a tela principal e enviar a imagem à Groq usando o modelo "
                "qwen/qwen3.8-27b. A captura pode mostrar conversas, notificações "
                "ou dados particulares. Feche ou oculte informações que não queira "
                "compartilhar. A Niki não grava a captura em arquivo local. "
                "Deseja permitir esta captura?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )

        if choice != QMessageBox.StandardButton.Yes:
            if record_user_message:
                self._save_local_assistant_message(
                    "Tudo bem. Não capturei nem enviei nenhuma imagem."
                )
            else:
                self._save_local_assistant_message(
                    "Não capturei nem enviei nenhuma imagem."
                )
            return

        self._pending_screen_question = question.strip() or DEFAULT_SCREEN_QUESTION
        self._screen_was_maximized = self.isMaximized()
        self.send_button.setEnabled(False)
        self.screen_button.setEnabled(False)
        self.voice_input_button.setEnabled(False)
        self.message_input.setEnabled(False)
        notice = (
            "Permissão salva: vou analisar a tela após seu pedido explícito."
            if self.permissions.get("screen_analysis")
            else "Captura autorizada para este pedido."
        )
        self._append_message(
            "notice",
            notice + " Vou ocultar esta janela por um instante e analisar a tela principal.",
        )
        self.hide()
        QTimer.singleShot(450, self._capture_primary_screen)

    def _restore_window_after_capture(self) -> None:
        if getattr(self, "_screen_was_maximized", False):
            self.showMaximized()
        else:
            self.showNormal()
        self.raise_()
        self.activateWindow()

    def _capture_primary_screen(self) -> None:
        try:
            screen = QGuiApplication.primaryScreen()
            if screen is None:
                raise RuntimeError("Não encontrei a tela principal do Windows.")

            image = screen.grabWindow(0).toImage()
            if image.isNull():
                raise RuntimeError("O Windows não retornou uma captura válida.")

            if image.width() > 1600 or image.height() > 1600:
                image = image.scaled(
                    1600,
                    1600,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            image = image.convertToFormat(QImage.Format.Format_RGB32)

            image_bytes = QByteArray()
            buffer = QBuffer(image_bytes)
            if not buffer.open(QIODevice.OpenModeFlag.WriteOnly):
                raise RuntimeError("Não consegui preparar a imagem para envio.")
            try:
                if not image.save(buffer, "JPEG", 82):
                    raise RuntimeError("Não consegui compactar a captura.")
            finally:
                buffer.close()

            raw_image = bytes(image_bytes)
            if not raw_image:
                raise RuntimeError("A captura ficou vazia.")
            if len(raw_image) > 14 * 1024 * 1024:
                raise RuntimeError(
                    "A captura ficou maior que o limite seguro de envio."
                )

            encoded = base64.b64encode(raw_image).decode("ascii")
            image_data_uri = "data:image/jpeg;base64," + encoded
            question = self._pending_screen_question
            action = self._pending_screen_action
            self._pending_screen_action = "analysis"

            self._restore_window_after_capture()

            if self.client is None:
                self.client = LLMClient()

            self.thread = QThread(self)
            if action == "video":
                self.worker = VideoTargetWorker(self.client, image_data_uri)
                self.worker.finished.connect(self.on_video_target)
            else:
                self.worker = VisionWorker(
                    self.client,
                    image_data_uri,
                    question,
                )
                self.worker.finished.connect(self.on_reply)
            self.worker.moveToThread(self.thread)
            self.thread.started.connect(self.worker.run)
            self.worker.failed.connect(self.on_error)
            self.worker.finished.connect(self.thread.quit)
            self.worker.failed.connect(self.thread.quit)
            self.thread.finished.connect(self.on_thread_finished)
            self.thread.start()

            del image_data_uri
            del encoded
            del raw_image
        except Exception as exc:
            self._pending_screen_action = "analysis"
            if not self.isVisible():
                self._restore_window_after_capture()
            self.on_error(f"Não consegui analisar a tela: {exc}")
            self.on_thread_finished()

    def on_video_target(self, title: str) -> None:
        if not title:
            answer = (
                "Não consegui identificar com segurança um único vídeo na tela. "
                "Tente deixar o título visível e pedir novamente."
            )
            self.history.append({"role": "assistant", "content": answer})
            self._append_message("assistant", answer)
            self._save_history()
            self._speak_text(answer)
            return

        try:
            request = youtube_search_request(title)
        except ValueError as exc:
            self._save_local_assistant_message(str(exc))
            return

        if self.permissions.get("auto_open_screen_video_search"):
            try:
                answer = execute_launch(request)
                try:
                    record_action(request, "success")
                except OSError:
                    pass
            except (OSError, RuntimeError, ValueError) as exc:
                answer = f"Não consegui abrir a busca no YouTube: {exc}"
                try:
                    record_action(request, "error")
                except OSError:
                    pass
            self.history.append({"role": "assistant", "content": answer})
            self._append_message("assistant", answer)
            self._save_history()
            self._speak_text(answer)
        else:
            self._confirm_suggested_action(
                request,
                f"Identifiquei este título na tela: {title}",
            )

    def _toggle_voice_output(self) -> None:
        self.voice_output_enabled = not self.voice_output_enabled
        self.voice_toggle_button.setText(
            "Voz ligada" if self.voice_output_enabled else "Voz desligada"
        )
        state = "ativada" if self.voice_output_enabled else "desativada"
        self._append_message("notice", f"Voz de resposta {state}.")
        if not self.voice_output_enabled:
            self.pending_speech_text = None
            self._stop_speech()
            if self.call_active and self.call_worker is not None:
                if self.thread is None and self.call_transcription_thread is None:
                    self.call_worker.resume_listening()
                else:
                    self.call_worker.set_busy(True)

    @staticmethod
    def _prepare_speech_text(text: str) -> str:
        value = html.unescape(text)
        value = re.sub(r"!?\[([^\]]+)\]\([^)]+\)", r"\1", value)
        value = re.sub(r"https?://\S+", "link", value)
        value = re.sub(r"\x60{3}.*?\x60{3}", " bloco de código omitido ", value, flags=re.S)
        value = re.sub(r"[*_~#>]", "", value)
        value = re.sub(r"\s+", " ", value).strip()
        return value[:2200]

    def _stop_speech(self) -> None:
        if self.speech_worker is not None:
            self.speech_worker.stop()

    def _speak_text(self, text: str) -> None:
        spoken = self._prepare_speech_text(text)

        if self.call_active:
            if not self.voice_output_enabled or not spoken:
                self.pending_speech_text = None
                if self.call_worker is not None:
                    if self.thread is None:
                        self.call_worker.resume_listening()
                    else:
                        self.call_worker.set_busy(True)
                return

            if (
                self.speech_thread is not None
                and self.speech_thread.isRunning()
            ):
                self.pending_speech_text = spoken
                self._stop_speech()
                return

            if self.call_worker is not None:
                self.call_worker.set_assistant_speaking(True)
        elif not self.voice_output_enabled or not spoken:
            return
        elif (
            self.speech_thread is not None
            and self.speech_thread.isRunning()
        ):
            return

        self.speech_thread = QThread(self)
        self.speech_worker = SpeechWorker(spoken)
        self.speech_worker.moveToThread(self.speech_thread)
        self.speech_thread.started.connect(self.speech_worker.run)
        self.speech_worker.failed.connect(
            self.on_speech_error,
            Qt.ConnectionType.QueuedConnection,
        )
        self.speech_worker.finished.connect(self.speech_thread.quit)
        self.speech_thread.finished.connect(self._on_speech_finished)
        self.speech_thread.start()

    def on_speech_error(self, error: str) -> None:
        self._append_message(
            "notice", f"Não consegui reproduzir a voz local: {error}"
        )
        if self.call_active and self.call_worker is not None:
            if self.thread is None:
                self.call_worker.resume_listening()
            else:
                self.call_worker.set_busy(True)

    def _on_speech_finished(self) -> None:
        thread = self.speech_thread
        self.speech_thread = None
        self.speech_worker = None
        if thread is not None:
            thread.deleteLater()

        if self.call_active and self.call_worker is not None:
            if self.thread is None and self.call_transcription_thread is None:
                self.call_worker.resume_listening()
            else:
                self.call_worker.set_busy(True)

        pending = self.pending_speech_text
        self.pending_speech_text = None
        if pending and self.call_active and self.voice_output_enabled:
            QTimer.singleShot(0, lambda text=pending: self._speak_text(text))

    def toggle_voice_call(self) -> None:
        if self.call_active:
            self.stop_voice_call()
        else:
            self.start_voice_call()

    def start_voice_call(self) -> None:
        if self.call_thread is not None:
            return
        if self.thread is not None:
            self._append_message(
                "notice",
                "Aguarde a tarefa atual terminar antes de iniciar uma chamada.",
            )
            return

        choice = QMessageBox.question(
            self,
            "Iniciar chamada de voz?",
            "O microfone ficará ouvindo continuamente enquanto a chamada estiver ativa. "
            "Quando você fizer uma pausa, o trecho de fala será enviado à Groq para "
            "transcrição; o áudio não será salvo em arquivo local. O texto reconhecido "
            "será enviado ao modelo configurado e a resposta será falada localmente "
            "pelo Windows. Use fones para evitar que a Niki capte a própria voz. "
            "Você pode encerrar a chamada a qualquer momento. Deseja continuar?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if choice != QMessageBox.StandardButton.Yes:
            self._append_message(
                "notice", "Chamada cancelada. O microfone permaneceu desligado."
            )
            return

        try:
            if self.client is None:
                self.client = LLMClient()

            self.call_active = True
            self.voice_input_button.setEnabled(False)
            self.voice_call_button.setText("Encerrar chamada")
            self.composer_hint.setText(
                "CHAMADA ATIVA  •  FALE NORMALMENTE; A NIKI RESPONDE APÓS SUA PAUSA"
            )
            self._append_message(
                "notice",
                "Chamada iniciada. Estou ouvindo. Aguarde um instante para a "
                "calibração inicial do microfone.",
            )

            self.call_thread = QThread(self)
            self.call_worker = VoiceCallWorker()
            self.call_worker.moveToThread(self.call_thread)
            self.call_thread.started.connect(self.call_worker.run)
            self.call_worker.utterance_ready.connect(self.on_call_utterance)
            self.call_worker.speech_started.connect(self.on_call_speech_started)
            self.call_worker.failed.connect(self.on_call_error)
            self.call_worker.finished.connect(self.call_thread.quit)
            self.call_thread.finished.connect(self._on_call_thread_finished)
            self.call_thread.start()

        except Exception as exc:
            self.call_active = False
            self.voice_input_button.setEnabled(True)
            self.voice_call_button.setText("Iniciar chamada")
            self.composer_hint.setText(
                "MICROFONE: ATÉ 10s  •  REVISE A TRANSCRIÇÃO ANTES DE ENVIAR"
            )
            self._append_message("notice", f"Não consegui iniciar a chamada: {exc}")

    def stop_voice_call(self) -> None:
        if not self.call_active and self.call_thread is None:
            return

        self.call_active = False
        self.pending_speech_text = None
        self._stop_speech()
        if self.call_worker is not None:
            self.call_worker.stop()

        self.voice_call_button.setText("Encerrando...")
        self.voice_call_button.setEnabled(False)
        self._append_message(
            "notice", "Encerrando a chamada e desligando o microfone..."
        )

        if self.call_thread is None:
            self._on_call_thread_finished()

    def _on_call_thread_finished(self) -> None:
        thread = self.call_thread
        self.call_thread = None
        self.call_worker = None
        self.call_active = False
        self.voice_call_button.setText("Iniciar chamada")
        self.voice_call_button.setEnabled(True)
        self.voice_input_button.setEnabled(self.thread is None)
        self.composer_hint.setText(
            "MICROFONE: ATÉ 10s  •  REVISE A TRANSCRIÇÃO ANTES DE ENVIAR"
        )
        if thread is not None:
            thread.deleteLater()

    def on_call_speech_started(self) -> None:
        if not self.call_active:
            return
        self.pending_speech_text = None
        self._stop_speech()
        self._append_message(
            "notice", "Detectei sua fala e interrompi a resposta da Niki."
        )

    def on_call_utterance(self, wav_data: bytes) -> None:
        if not self.call_active:
            return
        if self.call_transcription_thread is not None:
            if self.call_worker is not None:
                self.call_worker.resume_listening()
            return
        if self.client is None:
            self.on_call_transcription_error(
                "O cliente da IA não está disponível."
            )
            return

        self._append_message("notice", "Entendi uma fala. Transcrevendo...")
        self.call_transcription_thread = QThread(self)
        self.call_transcription_worker = CallTranscriptionWorker(
            self.client, wav_data
        )
        self.call_transcription_worker.moveToThread(
            self.call_transcription_thread
        )
        self.call_transcription_thread.started.connect(
            self.call_transcription_worker.run
        )
        self.call_transcription_worker.transcribed.connect(
            self.on_call_transcription
        )
        self.call_transcription_worker.failed.connect(
            self.on_call_transcription_error
        )
        self.call_transcription_worker.finished.connect(
            self.call_transcription_thread.quit
        )
        self.call_transcription_thread.finished.connect(
            self._on_call_transcription_finished
        )
        self.call_transcription_thread.start()

    def on_call_transcription(self, transcript: str) -> None:
        if not self.call_active:
            return
        if not transcript.strip():
            if self.call_worker is not None:
                self.call_worker.resume_listening()
            return
        self.message_input.setText(transcript.strip())
        self.send_message()

    def on_call_transcription_error(self, error: str) -> None:
        self._append_message(
            "notice", f"Não consegui entender esse trecho de áudio: {error}"
        )
        if self.call_active and self.call_worker is not None:
            self.call_worker.resume_listening()

    def _on_call_transcription_finished(self) -> None:
        thread = self.call_transcription_thread
        self.call_transcription_thread = None
        self.call_transcription_worker = None
        if thread is not None:
            thread.deleteLater()

    def on_call_error(self, error: str) -> None:
        self._append_message("notice", f"**Erro na chamada:** {error}")
        self.stop_voice_call()

    def start_voice_input(self) -> None:
        if self.thread is not None or self.call_active:
            return

        choice = QMessageBox.question(
            self,
            "Permitir uso do microfone?",
            f"A Niki vai gravar {RECORD_SECONDS} segundos de áudio e enviar "
            "a gravação à Groq para transcrição em português. O áudio não será "
            "salvo em arquivo local. Só o texto reconhecido aparecerá no campo "
            "de mensagem, para você revisar antes de enviar. Deseja continuar?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if choice != QMessageBox.StandardButton.Yes:
            self._append_message("notice", "Não gravei nem enviei áudio.")
            return

        try:
            if self.client is None:
                self.client = LLMClient()

            self.send_button.setEnabled(False)
            self.screen_button.setEnabled(False)
            self.voice_input_button.setEnabled(False)
            self.message_input.setEnabled(False)
            self.voice_input_button.setText("Gravando...")
            self._append_message(
                "notice",
                f"Microfone ativo por {RECORD_SECONDS} segundos. "
                "Fale agora; a transcrição aparecerá no campo de mensagem para revisão.",
            )

            self.thread = QThread(self)
            self.worker = VoiceInputWorker(self.client)
            self.worker.moveToThread(self.thread)
            self.thread.started.connect(self.worker.run)
            self.worker.transcribed.connect(self.on_transcription)
            self.worker.failed.connect(self.on_error)
            self.worker.finished.connect(self.thread.quit)
            self.thread.finished.connect(self.on_thread_finished)
            self.thread.start()
        except Exception as exc:
            self.on_error(str(exc))
            self.on_thread_finished()

    def on_transcription(self, transcript: str) -> None:
        self.message_input.setText(transcript)
        self.message_input.setFocus()
        self._append_message(
            "notice",
            "Transcrição pronta. Revise o texto e pressione **Enviar** quando quiser.",
        )

    def send_message(self) -> None:
        text = self.message_input.text().strip()
        if not text or self.thread is not None:
            return

        self.message_input.clear()
        if self.call_active:
            self.pending_speech_text = None
            self._stop_speech()
            if self.call_worker is not None:
                self.call_worker.set_busy(True)
        self.history.append({"role": "user", "content": text})
        self._append_message("user", text)
        self._save_history()

        video_question = extract_screen_video_request(text)
        if video_question is not None:
            self._begin_screen_analysis(
                video_question,
                user_message=text,
                record_user_message=False,
                action="video",
            )
            return

        screen_question = extract_screen_question(text)
        if screen_question is not None:
            self._begin_screen_analysis(
                screen_question,
                user_message=text,
                record_user_message=False,
            )
            return

        if self._handle_memory_command(text):
            return

        # Direct opening commands remain local and deterministic.
        if is_launch_command(text):
            request = parse_launch_request(text)
            if request is None:
                answer = (
                    "Ainda não reconheço esse destino. Posso abrir Calculadora, "
                    "Bloco de Notas, Paint, Explorador de Arquivos, Gerenciador "
                    "de Tarefas, o navegador padrão, Google, YouTube, GitHub, "
                    "Gmail, ChatGPT, Roblox, Wikipedia ou um endereço HTTP/HTTPS."
                )
            else:
                try:
                    answer = execute_launch(request)
                    try:
                        record_action(request, "success")
                    except OSError as log_error:
                        answer += (
                            " (Aviso: não consegui registrar a ação localmente: "
                            f"{log_error})"
                        )
                except (OSError, RuntimeError, ValueError) as exc:
                    answer = f"Não consegui concluir a abertura: {exc}"
                    try:
                        record_action(request, "error")
                    except OSError:
                        pass

            self.history.append({"role": "assistant", "content": answer})
            self._append_message("assistant", answer)
            self._save_history()
            self._speak_text(answer)
            return

        self.send_button.setEnabled(False)
        self.message_input.setEnabled(False)

        try:
            if self.client is None:
                self.client = LLMClient()
            self.thread = QThread(self)
            recent_history = self.history[-MAX_CONTEXT_MESSAGES:]
            memory_context = self.memory_store.format_context(text)
            self.worker = ReplyWorker(
                self.client, recent_history.copy(), memory_context
            )
            self.worker.moveToThread(self.thread)
            self.thread.started.connect(self.worker.run)
            self.worker.finished.connect(self.on_reply)
            self.worker.failed.connect(self.on_error)
            self.worker.finished.connect(self.thread.quit)
            self.worker.failed.connect(self.thread.quit)
            self.thread.finished.connect(self.on_thread_finished)
            self.thread.start()
        except Exception as exc:
            self.on_error(str(exc))
            self.on_thread_finished()

    def on_reply(self, result: object) -> None:
        if isinstance(result, AssistantReply):
            answer = result.message
            suggestion = result
            candidates = result.memories
        else:
            answer = str(result)
            suggestion = AssistantReply(message=answer)
            candidates = ()

        self.history.append({"role": "assistant", "content": answer})
        self._append_message("assistant", answer)
        self._save_history()
        self._speak_text(answer)

        latest_user_message = next(
            (
                item["content"]
                for item in reversed(self.history[:-1])
                if item.get("role") == "user"
            ),
            "",
        )
        saved_count = 0
        for candidate in candidates[:4]:
            try:
                memory, reason, changed = self.memory_store.save(
                    candidate.category,
                    candidate.key,
                    candidate.value,
                    source_text=latest_user_message,
                )
            except Exception:
                # Memory storage must never prevent the assistant from replying.
                continue
            if memory is not None and changed:
                saved_count += 1
                self._append_message(
                    "notice",
                    f"**Memória atualizada:** {memory.key} — {memory.value}",
                )
        if saved_count:
            self._append_message(
                "notice",
                f"Salvei {saved_count} memória(s) útil(eis) para conversas futuras. "
                "Você pode consultar com **“mostrar memórias”**.",
            )

        if (
            suggestion.action == "open"
            and suggestion.target != "none"
            and suggestion.confidence >= SUGGESTION_CONFIDENCE_THRESHOLD
        ):
            request = launch_request_from_id(suggestion.target)
            if request is not None:
                self._confirm_suggested_action(request, suggestion.reason)

    def _confirm_suggested_action(self, request, reason: str) -> None:
        details = f"Acho que você quer abrir **{request.name}**."
        if reason:
            details += f"\n\nMotivo: {reason}"
        details += "\n\nDeseja abrir agora?"

        answer = QMessageBox.question(
            self,
            "Confirmar ação da Niki",
            details,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )

        if answer == QMessageBox.StandardButton.Yes:
            try:
                result = execute_launch(request)
                try:
                    record_action(request, "success")
                except OSError:
                    pass
            except (OSError, RuntimeError, ValueError) as exc:
                result = f"Não consegui concluir a abertura: {exc}"
                try:
                    record_action(request, "error")
                except OSError:
                    pass
        else:
            result = f"Tudo bem. Não abri {request.name}."
            try:
                record_action(request, "cancelled")
            except OSError:
                pass

        self.history.append({"role": "assistant", "content": result})
        self._append_message("assistant", result)
        self._save_history()
        self._speak_text(result)

    def on_error(self, error: str) -> None:
        self._append_message("notice", f"**Erro:** {error}")
        if self.call_active and self.call_worker is not None:
            self.call_worker.set_busy(True)

    def on_thread_finished(self) -> None:
        self.thread = None
        self.worker = None
        self.send_button.setEnabled(True)
        self.screen_button.setEnabled(True)
        self.voice_input_button.setEnabled(not self.call_active)
        self.voice_input_button.setText("Falar · 10s")
        self.voice_call_button.setEnabled(True)
        self.message_input.setEnabled(True)
        self.message_input.setFocus()
        if (
            self.call_active
            and self.call_worker is not None
            and self.speech_thread is None
            and self.call_transcription_thread is None
        ):
            self.call_worker.resume_listening()

    def closeEvent(self, event) -> None:
        self.pending_speech_text = None
        if self.call_worker is not None:
            self.call_worker.stop()
        if self.speech_worker is not None:
            self.speech_worker.stop()
        if self.call_thread is not None:
            self.call_thread.wait(1200)
        if self.speech_thread is not None:
            self.speech_thread.wait(1500)
        super().closeEvent(event)

    def _save_history(self) -> None:
        try:
            self.store.save(self.history)
        except OSError as exc:
            self._append_message(
                "notice",
                f"**Aviso:** não foi possível salvar o histórico: {exc}",
            )

    def _scroll_to_bottom(self) -> None:
        scrollbar = self.chat_scroll.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())
