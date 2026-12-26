# Niki AI

Assistente virtual pessoal para Windows, com identidade visual japonesa contemporânea, chat, automação controlada e memória local inteligente.

## Estado atual

**Versão:** 0.6.0 — memórias semânticas locais, recuperação contextual e comandos de gerenciamento.

O Niki possui:
- Interface desktop PySide6 com tema sakura noturno.
- Histórico de conversa em `data/conversation.json`.
- Memórias semânticas independentes em `data/niki_memory.sqlite3` (SQLite).
- Recuperação local das até cinco memórias com maior correspondência de palavras com a mensagem atual (a busca ainda não usa embeddings).
- Extração de fatos duradouros, preferências e projetos explicitamente mencionados pelo usuário.
- Comandos para consultar, salvar, corrigir e apagar memórias.
- Abertura de aplicativos e sites permitidos, com confirmação para sugestões implícitas.

## Gerenciar memórias

- `mostrar memórias` ou `o que você lembra de mim?`
- `lembre que prefiro explicações passo a passo`
- `corrija memória #ID para novo texto`
- `esqueça memória #ID`
- `esqueça memória sobre [assunto]`
- `apague todas as memórias` (sempre pede confirmação)

As memórias são separadas do histórico. Apagar todas as memórias não apaga a conversa.

## Privacidade

As memórias são armazenadas em SQLite local, dentro da pasta `data/`, ignorada pelo Git. A aplicação tenta evitar a retenção de credenciais, senhas, chaves de API, tokens, dados de contato, localização precisa, idade, dados escolares e categorias sensíveis como saúde, religião, política, raça, etnia e orientação sexual.

Memórias relevantes podem ser incluídas no contexto enviado ao provedor de IA para produzir respostas contextualizadas. O histórico recente também continua sendo enviado conforme a configuração atual.

O modelo propõe memórias somente a partir da última mensagem do usuário. A aplicação valida categoria, tamanho, conteúdo sensível e correspondência textual antes de salvar. Essa filtragem é uma proteção conservadora, não uma garantia de classificação perfeita. Você pode revisar e apagar tudo com os comandos acima.

## Configuração e execução

Configure `OPENAI_API_KEY`, `OPENAI_BASE_URL` e `MODEL_NAME` no arquivo local `.env`, então execute:

```powershell
python main.py
```

## Testes

```powershell
python -m unittest discover -s tests -v
```

## Segurança das ferramentas

- Não executa comandos arbitrários do terminal.
- Não acessa arquivos fora das pastas autorizadas.
- Não instala, apaga, envia ou publica conteúdo.
- Sugestões implícitas exigem confirmação.
- Somente destinos fixos da lista local podem ser abertos pela IA.
