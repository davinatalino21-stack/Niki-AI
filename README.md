# Niki AI

Assistente virtual pessoal para Windows, com interface desktop, chat por texto e voz (em etapas), memória e automação controlada do computador.

## Estado atual

**Versão:** 0.3 — chat com histórico persistente e abertura controlada de aplicativos e sites.

O Niki salva as mensagens localmente em \`data/conversation.json\` e restaura o histórico quando é aberto novamente. O arquivo usa JSON versionado e é gravado por meio de um arquivo temporário para reduzir o risco de corrupção durante a gravação.

O histórico completo fica no computador. Para gerar uma resposta, o Niki envia ao provedor de IA as últimas 40 mensagens da conversa, além das instruções do assistente. A memória semântica (extração de fatos, preferências e resumos) ainda não está implementada.

### Ações disponíveis

O Niki reconhece pedidos explícitos como "abrir a calculadora", "abra o YouTube" ou "abrir https://exemplo.com".

Aplicativos permitidos: Calculadora, Bloco de Notas, Paint, Explorador de Arquivos, Gerenciador de Tarefas e navegador padrão.

Sites por nome: Google, YouTube, GitHub, Gmail, ChatGPT, Roblox e Wikipedia. Também aceita endereços HTTP/HTTPS digitados diretamente.

As ações são executadas localmente por uma lista fixa de programas e validação de endereços web. Não existe execução de comandos arbitrários, uso de PowerShell ou execução de texto gerado pelo modelo. As ações são registradas em \`data/actions.jsonl\`, sem salvar o conteúdo das conversas nesse registro.

## Requisitos

- Windows 10 ou 11
- Python 3.11+
- Uma chave de API de um provedor compatível com a API da OpenAI

## Instalação

\`\`\`powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
\`\`\`

Edite o arquivo \`.env\` e configure \`OPENAI_API_KEY\` e \`MODEL_NAME\`. Para provedores compatíveis, também configure \`OPENAI_BASE_URL\`.

## Executar

\`\`\`powershell
python main.py
\`\`\`

## Onde os dados ficam salvos

Por padrão, o histórico fica em \`data/conversation.json\` e o registro de ações em \`data/actions.jsonl\`. A pasta \`data/\` é ignorada pelo Git, portanto os dados locais não devem ser enviados ao repositório. Para apagar a memória, feche o Niki e apague o arquivo \`conversation.json\` manualmente.

## Estrutura

- \`brain/\`: conexão com o modelo de linguagem e instruções
- \`memory/\`: armazenamento local da conversa
- \`tools/\`: ferramentas autorizadas
- \`interface/\`: interface desktop
- \`security/\`: permissões e regras de segurança
- \`tests/\`: testes automatizados

## Segurança

- Não executar comandos arbitrários do terminal.
- Não acessar arquivos fora das pastas autorizadas.
- Pedir confirmação antes de apagar, sobrescrever, instalar, enviar ou publicar algo.
- Manter registro local das ações realizadas.
- Disponibilizar uma forma clara de interromper automações.
- Abertura de aplicativos limitada a uma lista fixa; sites limitados a URLs HTTP/HTTPS.

## Próximas etapas

1. Chat desktop com histórico persistente.
2. Ferramentas limitadas para abrir aplicativos e sites.
3. Memória semântica para recuperar informações importantes.
4. Captura de tela sob solicitação.
5. Voz e interface sobreposta.
6. Planejamento de tarefas e rotinas proativas, com limites de segurança.
