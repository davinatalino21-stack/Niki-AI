from openai import OpenAI

from config import API_KEY, BASE_URL, MODEL_NAME, SYSTEM_PROMPT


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

    def reply(self, history: list[dict[str, str]]) -> str:
        messages = [{"role": "system", "content": SYSTEM_PROMPT}, *history]
        response = self.client.chat.completions.create(
            model=MODEL_NAME,
            messages=messages,
        )
        content = response.choices[0].message.content
        return content or "Não consegui gerar uma resposta."
