import json
from pathlib import Path

from config import DATA_DIR


class ConversationStore:
    """Small JSON-backed conversation store for the first prototype."""

    def __init__(self, filename: str = "conversation.json") -> None:
        self.path = Path(DATA_DIR) / filename

    def load(self) -> list[dict[str, str]]:
        if not self.path.exists():
            return []
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            return data if isinstance(data, list) else []
        except (OSError, json.JSONDecodeError):
            return []

    def save(self, history: list[dict[str, str]]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            json.dumps(history, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
