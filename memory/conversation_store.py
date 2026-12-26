import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from config import DATA_DIR


class ConversationStore:
    """Persists the conversation locally in a versioned JSON file."""

    def __init__(self, filename: str = "conversation.json") -> None:
        self.path = Path(DATA_DIR) / filename

    def load(self) -> list[dict[str, str]]:
        if not self.path.exists():
            return []

        try:
            data: Any = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return []

        # Accept the original v0.1 list format as well as the v0.2 format.
        messages = data.get("messages", []) if isinstance(data, dict) else data
        if not isinstance(messages, list):
            return []

        history: list[dict[str, str]] = []
        for item in messages:
            if not isinstance(item, dict):
                continue

            role = item.get("role")
            content = item.get("content")
            if role in {"user", "assistant"} and isinstance(content, str):
                history.append({"role": role, "content": content})

        return history

    def save(self, history: list[dict[str, str]]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)

        messages = [
            {"role": item["role"], "content": item["content"]}
            for item in history
            if isinstance(item, dict)
            and item.get("role") in {"user", "assistant"}
            and isinstance(item.get("content"), str)
        ]

        payload = {
            "version": 1,
            "updated_at": datetime.now(timezone.utc).isoformat(),
            "messages": messages,
        }

        # Write to a temporary file first so an interrupted save is less likely
        # to leave the conversation file partially written.
        temporary_path = self.path.with_suffix(self.path.suffix + ".tmp")
        temporary_path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        temporary_path.replace(self.path)
