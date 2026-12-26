# Niki AI

Assistente virtual pessoal para Windows, com interface desktop, chat por texto e voz (em etapas), memória e automação controlada do computador.

## Estado atual

**Versão:** 0.2 — chat com histórico persistente.

O Niki salva as mensagens localmente em `data/conversation.json` e restaura o histórico quando é aberto novamente. O arquivo usa JSON versionado e é gravado por meio de um arquivo temporário para reduzir o risco de corrupção durante a gravação.

O histórico completo fica no computador. Para gerar uma resposta, o Niki envia ao provedor de IA as últimas 40 mensagens da conversa, além das instruções do assistente. A memória semântica (extração de fatos, preferências e resumos) ainda não está implementada.

Esta versão ainda não executa comandos no computador. A automação será adicionada gradualmente, com permissões explícitas, registro de ações e confirmação para operações importantes.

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

## Onde a memória fica salva

Por padrão, o histórico fica em `data/conversation.json`. A pasta `data/` é ignorada pelo Git, portanto as conversas locais não devem ser enviadas ao repositório. Para apagar a memória, feche o Niki e apague esse arquivo manualmente.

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

1. Chat desktop com histórico persistente.
2. Memória semântica para recuperar informações importantes.
3. Ferramentas limitadas para abrir aplicativos e consultar informações do sistema.
4. Captura de tela sob solicitação.
5. Voz e interface sobreposta.
6. Planejamento de tarefas e rotinas proativas, com limites de segurança.
