from PySide6.QtCore import QObject, QThread, Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QPushButton,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from brain.llm_client import LLMClient


class ReplyWorker(QObject):
    finished = Signal(str)
    failed = Signal(str)

    def __init__(self, client: LLMClient, history: list[dict[str, str]]) -> None:
        super().__init__()
        self.client = client
        self.history = history

    def run(self) -> None:
        try:
            self.finished.emit(self.client.reply(self.history))
        except Exception as exc:
            self.failed.emit(str(exc))


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Niki — Assistente pessoal")
        self.resize(850, 620)

        self.history: list[dict[str, str]] = []
        self.client: LLMClient | None = None
        self.thread: QThread | None = None

        root = QWidget()
        layout = QVBoxLayout(root)

        heading = QLabel("Niki")
        heading.setStyleSheet("font-size: 26px; font-weight: 600;")
        subtitle = QLabel("Seu assistente pessoal para Windows")
        subtitle.setStyleSheet("color: #888;")

        self.chat = QTextBrowser()
        self.chat.setOpenExternalLinks(True)
        self.chat.setPlaceholderText("Suas conversas aparecerão aqui.")

        input_row = QHBoxLayout()
        self.message_input = QLineEdit()
        self.message_input.setPlaceholderText("Digite uma mensagem...")
        self.send_button = QPushButton("Enviar")
        self.send_button.clicked.connect(self.send_message)
        self.message_input.returnPressed.connect(self.send_message)

        input_row.addWidget(self.message_input, 1)
        input_row.addWidget(self.send_button)

        layout.addWidget(heading)
        layout.addWidget(subtitle)
        layout.addWidget(self.chat, 1)
        layout.addLayout(input_row)
        self.setCentralWidget(root)

    def send_message(self) -> None:
        text = self.message_input.text().strip()
        if not text or self.thread is not None:
            return

        self.message_input.clear()
        self.history.append({"role": "user", "content": text})
        self.chat.append(f"<b>Você:</b> {self._escape(text)}")
        self.send_button.setEnabled(False)
        self.message_input.setEnabled(False)

        try:
            if self.client is None:
                self.client = LLMClient()
            self.thread = QThread(self)
            self.worker = ReplyWorker(self.client, self.history.copy())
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

    def on_reply(self, answer: str) -> None:
        self.history.append({"role": "assistant", "content": answer})
        self.chat.append(f"<b>Niki:</b> {self._escape(answer)}")

    def on_error(self, error: str) -> None:
        self.chat.append(
            f"<span style='color:#c55;'><b>Erro:</b> {self._escape(error)}</span>"
        )

    def on_thread_finished(self) -> None:
        self.thread = None
        self.send_button.setEnabled(True)
        self.message_input.setEnabled(True)
        self.message_input.setFocus()

    @staticmethod
    def _escape(value: str) -> str:
        return (
            value.replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
            .replace('"', "&quot;")
            .replace("'", "&#x27;")
        )
