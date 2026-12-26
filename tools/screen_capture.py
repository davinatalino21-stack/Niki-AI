"""Explicit screen-analysis command parsing."""

import re

DEFAULT_SCREEN_QUESTION = (
    "Descreva o que está visível na captura. Identifique janelas, aplicativos, "
    "mensagens de erro ou elementos relevantes. Se houver uma tarefa em andamento, "
    "explique o próximo passo seguro. Não afirme que clicou, digitou ou alterou nada."
)

_TRIGGER = re.compile(
    r"^\s*(?:por favor\s+)?(?:analise|analisa|veja|olhe|descreva)"
    r"\s+(?:a\s+)?(?:minha\s+)?tela"
    r"(?:\s*[:,-]\s*(.*))?\s*[.!?]*\s*$",
    re.IGNORECASE,
)

_SIMPLE_TRIGGERS = {
    "o que tem na minha tela",
    "o que aparece na minha tela",
    "o que esta aberto na minha tela",
    "o que aparece aqui na tela",
    "veja o que esta na minha tela",
}


def extract_screen_question(message: str) -> str | None:
    """Return a prompt only for an explicit screen-analysis request."""
    if not isinstance(message, str):
        return None

    match = _TRIGGER.match(message)
    if match:
        question = (match.group(1) or "").strip()
        return question or DEFAULT_SCREEN_QUESTION

    normalized = re.sub(r"\s+", " ", message.casefold()).strip(" .!?")
    if normalized in _SIMPLE_TRIGGERS:
        return DEFAULT_SCREEN_QUESTION
    return None
