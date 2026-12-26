# Niki AI

Assistente virtual pessoal para Windows, com identidade visual inspirada na estética japonesa contemporânea, chat por texto e automação controlada do computador.

## Estado atual

**Versão:** 0.4.1 — barra de título nativa escura e ícone próprio da Niki.

O Niki possui:
- Interface desktop em PySide6, com painel lateral, cabeçalho, área de conversa e campo de mensagem.
- Barra de título nativa do Windows harmonizada com a paleta escura e ícone próprio para janela e barra de tarefas.
- Histórico persistente em \`data/conversation.json\`.
- Integração com provedores compatíveis com a API da OpenAI.
- Abertura local de aplicativos e sites por uma lista fixa de destinos permitidos.
- Registro local das tentativas de abertura em \`data/actions.jsonl\`.

O histórico completo fica no computador. Para gerar uma resposta, o Niki envia ao provedor de IA as últimas 40 mensagens da conversa, além das instruções do assistente.

### Ações disponíveis

Exemplos: "abrir a calculadora", "abra o YouTube" ou "abrir https://exemplo.com".

Aplicativos permitidos: Calculadora, Bloco de Notas, Paint, Explorador de Arquivos, Gerenciador de Tarefas e navegador padrão.

Sites por nome: Google, YouTube, GitHub, Gmail, ChatGPT, Roblox e Wikipedia. Também aceita endereços HTTP/HTTPS digitados diretamente.

As ações são executadas localmente por uma lista fixa de programas e validação de endereços web. O texto gerado pelo modelo nunca é executado como comando do Windows.

## Requisitos

- Windows 10 ou 11
- Python 3.11+
- Uma chave de API de um provedor compatível com a API da OpenAI

## Executar

\`\`\`powershell
python main.py
\`\`\`

## Dados locais

Por padrão, o histórico fica em \`data/conversation.json\` e o registro de ações em \`data/actions.jsonl\`. A pasta \`data/\` é ignorada pelo Git.

## Segurança

- Não executar comandos arbitrários do terminal.
- Não acessar arquivos fora das pastas autorizadas.
- Pedir confirmação antes de apagar, sobrescrever, instalar, enviar ou publicar algo.
- Manter registro local das ações realizadas.
- A abertura de aplicativos é limitada a uma lista fixa; sites aceitam apenas URLs HTTP/HTTPS.

## Desenvolvimento

Testes da ferramenta de abertura:

\`\`\`powershell
python -m unittest discover -s tests -v
\`\`\`
