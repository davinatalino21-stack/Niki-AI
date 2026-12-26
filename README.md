# Niki AI

Assistente virtual pessoal para Windows, com interface desktop, chat por texto e voz (em etapas), memória e automação controlada do computador.

## Estado atual

**Versão:** 0.1 — fundação do projeto.

Esta primeira versão prepara a estrutura e uma interface de chat. Ainda não executa comandos no computador. A automação será adicionada gradualmente, com permissões explícitas, registro de ações e confirmação para operações importantes.

## Requisitos

- Windows 10 ou 11
- Python 3.11+
- Uma chave de API de um provedor compatível com a API da OpenAI

## Instalação

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

Edite o arquivo `.env` e configure `OPENAI_API_KEY` e `MODEL_NAME`. Para provedores compatíveis, também configure `OPENAI_BASE_URL`.

## Executar

```powershell
python main.py
```

## Estrutura

- `core/`: coordenação e regras do assistente
- `brain/`: conexão com o modelo de linguagem e instruções
- `memory/`: armazenamento local da conversa
- `tools/`: ferramentas que poderão ser autorizadas
- `interface/`: interface desktop
- `security/`: permissões e registro de ações
- `tests/`: testes automatizados

## Segurança planejada

- Não executar comandos arbitrários do terminal.
- Não acessar arquivos fora das pastas autorizadas.
- Pedir confirmação antes de apagar, sobrescrever, instalar, enviar ou publicar algo.
- Manter registro local das ações realizadas.
- Disponibilizar uma forma clara de interromper automações.

## Próximas etapas

1. Chat desktop funcional.
2. Memória de conversas.
3. Ferramentas limitadas para abrir aplicativos e consultar informações do sistema.
4. Captura de tela sob solicitação.
5. Voz e interface sobreposta.
6. Planejamento de tarefas e rotinas proativas, com limites de segurança.
