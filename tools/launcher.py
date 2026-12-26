"""Safe, allowlisted launch actions for Windows."""

from __future__ import annotations

import json
import os
import re
import subprocess
import unicodedata
import webbrowser
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote_plus, urlsplit

from config import DATA_DIR


@dataclass(frozen=True)
class LaunchRequest:
    kind: str
    name: str
    target: str


OPEN_PATTERN = re.compile(
    r"^\s*(?:por favor\s+)?(?:abra|abre|abrir|inicie|iniciar|execute|executar)"
    r"\s+(?:o\s+|a\s+)?(.+?)\s*[.!?]*\s*$",
    re.IGNORECASE,
)

APPLICATIONS: dict[str, tuple[str, str]] = {
    "calculadora": ("Calculadora", "calc.exe"),
    "bloco de notas": ("Bloco de Notas", "notepad.exe"),
    "notepad": ("Bloco de Notas", "notepad.exe"),
    "paint": ("Paint", "mspaint.exe"),
    "mspaint": ("Paint", "mspaint.exe"),
    "explorador": ("Explorador de Arquivos", "explorer.exe"),
    "explorador de arquivos": ("Explorador de Arquivos", "explorer.exe"),
    "gerenciador de tarefas": ("Gerenciador de Tarefas", "taskmgr.exe"),
    "navegador": ("Navegador padrão", "about:blank"),
    "browser": ("Navegador padrão", "about:blank"),
}

WEBSITES: dict[str, tuple[str, str]] = {
    "google": ("Google", "https://www.google.com"),
    "youtube": ("YouTube", "https://www.youtube.com"),
    "github": ("GitHub", "https://github.com"),
    "gmail": ("Gmail", "https://mail.google.com"),
    "chatgpt": ("ChatGPT", "https://chatgpt.com"),
    "roblox": ("Roblox", "https://www.roblox.com"),
    "wikipedia": ("Wikipedia", "https://pt.wikipedia.org"),
}


def _normalize(value: str) -> str:
    decomposed = unicodedata.normalize("NFKD", value.casefold())
    return "".join(char for char in decomposed if not unicodedata.combining(char)).strip()


def is_launch_command(text: str) -> bool:
    return OPEN_PATTERN.match(text) is not None


def _safe_http_url(value: str) -> str:
    candidate = value.strip().rstrip(".,!?)]}")
    if not candidate:
        raise ValueError("O endereço do site está vazio.")

    if "://" not in candidate:
        candidate = "https://" + candidate

    parsed = urlsplit(candidate)
    if parsed.scheme.lower() not in {"http", "https"}:
        raise ValueError("Por segurança, só posso abrir endereços HTTP ou HTTPS.")
    if not parsed.hostname or parsed.username or parsed.password:
        raise ValueError("Esse endereço não parece ser válido.")

    hostname = parsed.hostname
    if not re.fullmatch(r"[A-Za-z0-9.-]+", hostname):
        raise ValueError("O endereço contém caracteres não permitidos.")
    if hostname.startswith(".") or hostname.endswith(".") or ".." in hostname:
        raise ValueError("O domínio informado não é válido.")

    try:
        _ = parsed.port
    except ValueError as exc:
        raise ValueError("A porta informada no endereço é inválida.") from exc

    return candidate


def parse_launch_request(text: str) -> LaunchRequest | None:
    """Parse only explicit open/launch commands and known safe targets."""
    match = OPEN_PATTERN.match(text)
    if not match:
        return None

    target = match.group(1).strip().strip("\"'“”")
    target = re.sub(
        r"^(?:(?:o|a)\s+)?(?:site|website|pagina)\s+(?:(?:do|da|de)\s+)?",
        "",
        target,
        flags=re.IGNORECASE,
    ).strip()
    key = _normalize(target)

    if key in APPLICATIONS:
        name, command = APPLICATIONS[key]
        if command == "about:blank":
            return LaunchRequest("browser", name, command)
        return LaunchRequest("application", name, command)

    if key in WEBSITES:
        name, url = WEBSITES[key]
        return LaunchRequest("website", name, url)

    # A typed URL is accepted only after an explicit open command.
    if re.match(r"^(?:https?://|www\.)", target, re.IGNORECASE) or (
        "." in target and " " not in target
    ):
        url = _safe_http_url(target)
        host = urlsplit(url).hostname or url
        return LaunchRequest("website", host, url)

    return None


def execute_launch(request: LaunchRequest) -> str:
    """Execute one parsed request; never invokes a shell or arbitrary command."""
    if os.name != "nt":
        raise RuntimeError("A abertura de aplicativos está configurada para Windows.")

    if request.kind == "application":
        subprocess.Popen([request.target], shell=False, close_fds=True)
        return f"Abri {request.name}."

    if request.kind == "browser":
        if not webbrowser.open("about:blank", new=2):
            raise RuntimeError("Não consegui abrir o navegador padrão.")
        return "Abri o navegador padrão."

    if request.kind == "website":
        if not webbrowser.open(request.target, new=2):
            raise RuntimeError("O Windows não confirmou a abertura do navegador.")
        return f"Abri {request.name}: {request.target}"

    raise ValueError("Tipo de ação não reconhecido.")


def record_action(request: LaunchRequest, status: str) -> None:
    """Append a small local audit entry without recording conversation text."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    log_path: Path = DATA_DIR / "actions.jsonl"
    entry = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        **asdict(request),
        "status": status,
    }
    with log_path.open("a", encoding="utf-8") as log_file:
        log_file.write(json.dumps(entry, ensure_ascii=False) + "\n")


def launch_request_from_id(target_id: str) -> LaunchRequest | None:
    """Resolve a model-proposed ID through the same fixed local allowlist."""
    app_ids = {
        "calculator": "calculadora",
        "notepad": "bloco de notas",
        "paint": "paint",
        "file_explorer": "explorador de arquivos",
        "task_manager": "gerenciador de tarefas",
        "browser": "navegador",
    }
    website_ids = {
        "google": "google",
        "youtube": "youtube",
        "github": "github",
        "gmail": "gmail",
        "chatgpt": "chatgpt",
        "roblox": "roblox",
        "wikipedia": "wikipedia",
    }

    app_key = app_ids.get(target_id)
    if app_key:
        name, command = APPLICATIONS[app_key]
        if command == "about:blank":
            return LaunchRequest("browser", name, command)
        return LaunchRequest("application", name, command)

    website_key = website_ids.get(target_id)
    if website_key:
        name, url = WEBSITES[website_key]
        return LaunchRequest("website", name, url)

    return None


def youtube_search_request(video_title: str) -> LaunchRequest:
    """Build a search URL on the fixed YouTube host from a visible video title."""
    if not isinstance(video_title, str):
        raise ValueError("O título do vídeo não é válido.")
    title = " ".join(video_title.split()).strip()
    if not 3 <= len(title) <= 180:
        raise ValueError("Não consegui identificar um título de vídeo confiável.")
    query = quote_plus(title)
    return LaunchRequest(
        "website",
        "Busca de vídeo no YouTube",
        f"https://www.youtube.com/results?search_query={query}",
    )
