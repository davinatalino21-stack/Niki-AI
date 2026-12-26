import json
from dataclasses import dataclass

from openai import BadRequestError, OpenAI

from config import API_KEY, BASE_URL, MODEL_NAME, SYSTEM_PROMPT


@dataclass(frozen=True)
class AssistantReply:
    message: str
    action: str = "none"
    target: str = "none"
    confidence: float = 0.0
    reason: str = ""


ACTION_TARGETS = [
    "none",
    "calculator",
    "notepad",
    "paint",
    "file_explorer",
    "task_manager",
    "browser",
    "google",
    "youtube",
    "github",
    "gmail",
    "chatgpt",
    "roblox",
    "wikipedia",
]

REPLY_SCHEMA = {
    "type": "json_schema",
    "json_schema": {
        "name": "niki_assistant_reply",
        "strict": True,
        "schema": {
            "type": "object",
            "properties": {
                "message": {"type": "string"},
                "action": {"type": "string", "enum": ["none", "open"]},
                "target": {"type": "string", "enum": ACTION_TARGETS},
                "confidence": {"type": "number"},
                "reason": {"type": "string"},
            },
            "required": [
                "message",
                "action",
                "target",
                "confidence",
                "reason",
            ],
            "additionalProperties": False,
        },
    },
}

ACTION_INSTRUCTIONS = """\
Além de responder normalmente, identifique se a mensagem revela uma intenção
clara de abrir um aplicativo ou site permitido. Você deve retornar somente o
objeto JSON exigido pelo formato de resposta.

Campos:
- message: resposta normal e natural em português brasileiro. Nunca diga que
  abriu algo; a interface ainda pedirá confirmação antes de executar sugestões.
- action: "open" apenas quando houver uma intenção prática clara; caso contrário
  use "none".
- target: use somente um dos identificadores permitidos no schema.
- confidence: confiança entre 0 e 1.
- reason: motivo curto para sugerir a abertura.

Mapeamentos possíveis:
- calculator: a pessoa quer fazer uma conta ou calcular algo na calculadora.
- notepad: quer anotar algo ou escrever um texto simples.
- paint: quer desenhar ou editar uma imagem no Paint.
- file_explorer: quer navegar pelas pastas ou localizar arquivos.
- task_manager: quer consultar processos ou desempenho do Windows.
- browser: quer abrir o navegador sem indicar um site.
- google: pede claramente para pesquisar na web usando Google.
- youtube: quer assistir a vídeos ou abrir o YouTube para isso.
- github: quer abrir GitHub ou trabalhar com repositórios nele.
- gmail: quer consultar ou escrever e-mails no Gmail.
- chatgpt: pede explicitamente para abrir o site do ChatGPT.
- roblox: pede para abrir o Roblox.
- wikipedia: pede para consultar a Wikipedia.

Regras importantes:
- Uma pergunta conceitual como "como faço uma conta?" deve ser respondida
  explicando, sem abrir a calculadora, a menos que a pessoa peça ajuda para
  usar o aplicativo.
- "Preciso fazer uma conta" ou "quero calcular isso" pode sugerir calculator.
- "Quero assistir alguma coisa" pode sugerir youtube, mas a interface sempre
  pedirá confirmação.
- Se a intenção estiver ambígua, for hipotética, estiver negada, for sobre algo
  que já aconteceu ou não se encaixar claramente, use action="none" e pergunte
  o que a pessoa deseja.
- Nunca invente sites, URLs, aplicativos, comandos ou destinos.
- Nunca sugira executar terminal, scripts, arquivos, configurações do sistema,
  instalar, apagar, enviar, publicar ou alterar dados.
- A sugestão não autoriza a execução. O programa só pode abrir os destinos
  fixos permitidos e sempre pede confirmação para sugestões implícitas.
"""


class LLMClient:
    def __init__(self) -> None:
        if not API_KEY:
            raise RuntimeError(
                "OPENAI_API_KEY não configurada. Edite o arquivo .env."
            )

        options = {"api_key": API_KEY}
        if BASE_URL:
            options["base_url"] = BASE_URL

        self.client = OpenAI(**options)

    def reply(self, history: list[dict[str, str]]) -> AssistantReply:
        messages = [
            {
                "role": "system",
                "content": SYSTEM_PROMPT + "\n\n" + ACTION_INSTRUCTIONS,
            },
            *history,
        ]

        request = {
            "model": MODEL_NAME,
            "messages": messages,
            "response_format": REPLY_SCHEMA,
        }

        try:
            response = self.client.chat.completions.create(**request)
        except BadRequestError:
            # Some OpenAI-compatible providers implement JSON mode but not
            # Groq's strict JSON Schema mode. Retry with basic JSON validation.
            request["response_format"] = {"type": "json_object"}
            response = self.client.chat.completions.create(**request)

        content = response.choices[0].message.content
        if not content:
            raise RuntimeError("A Niki recebeu uma resposta vazia do modelo.")

        try:
            payload = json.loads(content)
        except json.JSONDecodeError as exc:
            raise RuntimeError(
                "O modelo retornou uma resposta estruturada inválida. Tente novamente."
            ) from exc

        if not isinstance(payload, dict):
            raise RuntimeError("A resposta do modelo veio em um formato inesperado.")

        message = payload.get("message")
        action = payload.get("action", "none")
        target = payload.get("target", "none")
        confidence = payload.get("confidence", 0.0)
        reason = payload.get("reason", "")

        if not isinstance(message, str) or not message.strip():
            raise RuntimeError("A resposta da Niki não contém uma mensagem válida.")

        # Treat all unexpected or malformed action data as no action.
        if (
            action != "open"
            or target not in ACTION_TARGETS
            or target == "none"
            or not isinstance(confidence, (int, float))
            or isinstance(confidence, bool)
        ):
            return AssistantReply(message=message.strip())

        confidence = max(0.0, min(1.0, float(confidence)))
        return AssistantReply(
            message=message.strip(),
            action="open",
            target=target,
            confidence=confidence,
            reason=reason.strip() if isinstance(reason, str) else "",
        )
