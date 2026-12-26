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
from memory.conversation_store import ConversationStore
from tools.launcher import (
    execute_launch,
    is_launch_command,
    parse_launch_request,
    record_action,
)

# Keep the local archive complete, but send only the latest messages to the
# model so the prompt does not grow without limit.
MAX_CONTEXT_MESSAGES = 40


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
        self.setWindowTitle("Niki — Assistente pessoal v0.3")
        self.resize(850, 620)

        self.store = ConversationStore()
        self.history = self.store.load()
        self.client: LLMClient | None = None
        self.thread: QThread | None = None

        root = QWidget()
        layout = QVBoxLayout(root)

        heading = QLabel("Niki")
        heading.setStyleSheet("font-size: 26px; font-weight: 600;")
        subtitle = QLabel(
            "Assistente pessoal para Windows • memória local • abertura controlada de apps e sites"
        )
        subtitle.setStyleSheet("color: #888;")

        self.chat = QTextBrowser()
        self.chat.setOpenExternalLinks(True)
        self.chat.setPlaceholderText("Suas conversas aparecerão aqui.")

        for message in self.history:
            self._append_message(message["role"], message["content"])

        if self.history:
            self.chat.append(
                "<hr><span style='color:#888;'><i>Histórico anterior restaurado.</i></span>"
            )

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
        self._append_message("user", text)
        self._save_history()

        # Opening apps/sites is handled locally through a strict allowlist.
        # The model never gets to invent or execute a command.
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
            return

        self.send_button.setEnabled(False)
        self.message_input.setEnabled(False)

        try:
            if self.client is None:
                self.client = LLMClient()
            self.thread = QThread(self)
            recent_history = self.history[-MAX_CONTEXT_MESSAGES:]
            self.worker = ReplyWorker(self.client, recent_history.copy())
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

    def on_reply(self, answer: str) -> None:
        self.history.append({"role": "assistant", "content": answer})
        self._append_message("assistant", answer)
        self._save_history()

    def on_error(self, error: str) -> None:
        self.chat.append(
            f"<span style='color:#c55;'><b>Erro:</b> {self._escape(error)}</span>"
        )

    def on_thread_finished(self) -> None:
        self.thread = None
        self.send_button.setEnabled(True)
        self.message_input.setEnabled(True)
        self.message_input.setFocus()

    def _save_history(self) -> None:
        try:
            self.store.save(self.history)
        except OSError as exc:
            self.chat.append(
                "<span style='color:#c80;'><b>Aviso:</b> "
                f"não foi possível salvar o histórico: {self._escape(str(exc))}</span>"
            )

    def _append_message(self, role: str, content: str) -> None:
        label = "Você" if role == "user" else "Niki"
        self.chat.append(f"<b>{label}:</b> {self._escape(content)}")

    @staticmethod
    def _escape(value: str) -> str:
        return (
            value.replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
            .replace('"', "&quot;")
            .replace("'", "&#x27;")
        )
