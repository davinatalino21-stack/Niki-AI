# Niki AI

Assistente virtual pessoal para Windows, com identidade visual inspirada na estética japonesa contemporânea, chat por texto e automação controlada do computador.

## Estado atual

**Versão:** 0.5.0 — interpretação de intenções e sugestões de ações com confirmação.

O Niki possui:
- Interface desktop em PySide6 com tema noturno e identidade visual própria.
- Histórico persistente em \`data/conversation.json\`.
- Integração com provedores compatíveis com a API da OpenAI.
- Interpretação estruturada de mensagens para sugerir a abertura de aplicativos e sites permitidos.
- Confirmação explícita antes de executar ações sugeridas pela IA.
- Abertura direta de destinos permitidos quando o usuário dá um comando explícito.
- Registro local de tentativas de abertura em \`data/actions.jsonl\`.

### Exemplos de linguagem natural

- "Preciso fazer uma conta" → pode sugerir abrir a Calculadora.
- "Quero assistir alguma coisa" → pode sugerir abrir o YouTube.
- "Preciso anotar uma ideia" → pode sugerir abrir o Bloco de Notas.

Para sugestões implícitas, o Niki sempre pergunta antes de abrir. Se a intenção estiver ambígua, a resposta deve pedir esclarecimento em vez de executar uma ação.

### Destinos permitidos

Aplicativos: Calculadora, Bloco de Notas, Paint, Explorador de Arquivos, Gerenciador de Tarefas e navegador padrão.

Sites por nome: Google, YouTube, GitHub, Gmail, ChatGPT, Roblox e Wikipedia. Comando explícito também pode fornecer um endereço HTTP/HTTPS.

O modelo retorna uma resposta estruturada. A aplicação valida o destino contra uma lista fixa local; o modelo não pode fornecer comandos, caminhos de executáveis ou URLs arbitrárias para a ferramenta. Nenhum texto gerado pela IA é executado no terminal.

## Configuração e execução

Configure \`OPENAI_API_KEY\`, \`OPENAI_BASE_URL\` e \`MODEL_NAME\` no arquivo local \`.env\`, então execute:

\`\`\`powershell
python main.py
\`\`\`

## Dados locais

O histórico fica em \`data/conversation.json\` e o registro de ações em \`data/actions.jsonl\`. A pasta \`data/\` é ignorada pelo Git.

## Testes

\`\`\`powershell
python -m unittest discover -s tests -v
\`\`\`

## Segurança

- Não executa comandos arbitrários do terminal.
- Não acessa arquivos fora das pastas autorizadas.
- Não instala, apaga, envia ou publica conteúdo.
- Sugestões implícitas exigem confirmação; negar significa que nada é aberto.
- Somente destinos fixos da lista local podem ser abertos pela IA.
