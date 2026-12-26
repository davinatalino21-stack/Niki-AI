"""Persistent, narrowly scoped permissions for Niki."""

import json
from enum import Enum
from pathlib import Path

from config import DATA_DIR


class RiskLevel(str, Enum):
    LOW = "low"
    IMPORTANT = "important"
    CRITICAL = "critical"


def requires_confirmation(risk: RiskLevel) -> bool:
    """Conservative default: confirm every action above low risk."""
    return risk in {RiskLevel.IMPORTANT, RiskLevel.CRITICAL}


class PermissionStore:
    """Stores only explicit opt-ins for narrowly defined Niki actions."""

    DEFAULTS = {
        "screen_analysis": False,
        "auto_open_screen_video_search": False,
    }

    def __init__(self, path: Path | None = None) -> None:
        self.path = path or (DATA_DIR / "permissions.json")
        self._values = dict(self.DEFAULTS)
        self._load()

    def _load(self) -> None:
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError, TypeError):
            return
        if not isinstance(payload, dict):
            return
        for key in self.DEFAULTS:
            if isinstance(payload.get(key), bool):
                self._values[key] = payload[key]

    def get(self, permission: str) -> bool:
        if permission not in self.DEFAULTS:
            raise KeyError(f"Permissão desconhecida: {permission}")
        return self._values[permission]

    def set_many(self, values: dict[str, bool]) -> None:
        updated = dict(self._values)
        for key, value in values.items():
            if key not in self.DEFAULTS:
                raise KeyError(f"Permissão desconhecida: {key}")
            if not isinstance(value, bool):
                raise TypeError("As permissões devem ser booleanas.")
            updated[key] = value

        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(self.path.suffix + ".tmp")
        temporary.write_text(
            json.dumps(updated, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        temporary.replace(self.path)
        self._values = updated

    def all(self) -> dict[str, bool]:
        return dict(self._values)
