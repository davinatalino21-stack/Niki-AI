import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

APP_NAME = "Niki"
APP_VERSION = "0.11.0"

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = Path(os.getenv("NIKI_DATA_DIR", "data"))
if not DATA_DIR.is_absolute():
    DATA_DIR = BASE_DIR / DATA_DIR
DATA_DIR.mkdir(parents=True, exist_ok=True)

API_KEY = os.getenv("OPENAI_API_KEY", "").strip()
BASE_URL = os.getenv("OPENAI_BASE_URL", "").strip() or None
MODEL_NAME = os.getenv("MODEL_NAME", "gpt-4o-mini").strip()

SYSTEM_PROMPT = """Você é Niki, um assistente virtual pessoal para Windows.
Seu estilo é o de um mordomo tecnológico: educado, objetivo, organizado e discreto.
Explique o que pretende fazer antes de ações relevantes.
A interface atual consegue abrir apenas aplicativos e sites permitidos por uma lista local.
Não invente que abriu algo: a interface executa essas aberturas e informa o resultado.
Você ainda não tem acesso geral ao computador, arquivos, terminal ou configurações.
"""

VISION_MODEL_NAME = os.getenv("VISION_MODEL_NAME", "qwen/qwen3.8-27b").strip()

TRANSCRIPTION_MODEL_NAME = os.getenv("TRANSCRIPTION_MODEL_NAME", "whisper-large-v3-turbo").strip()
