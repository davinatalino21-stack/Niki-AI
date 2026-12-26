# Niki AI

Assistente virtual pessoal para Windows, com identidade visual japonesa contemporânea, chat, memória local, abertura controlada de aplicativos e análise visual da tela sob solicitação.

## Estado atual

**Versão:** 0.7.0 — análise visual da tela principal mediante pedido e confirmação.

O Niki possui:
- Interface desktop PySide6 com tema sakura noturno.
- Histórico de conversa e memórias independentes guardados localmente.
- Recuperação contextual de memórias relevantes.
- Abertura de aplicativos e sites permitidos; sugestões indiretas exigem confirmação.
- Botão **Analisar tela** e comandos explícitos como `analise minha tela`.
- Perguntas específicas: `analise minha tela: o que significa esse erro?`

## Análise de tela

A análise:
1. Só começa após um pedido explícito e confirmação no aplicativo.
2. Oculta a janela da Niki por um instante e captura a tela principal.
3. Redimensiona e comprime a imagem em memória.
4. Envia a captura à Groq com o modelo multimodal configurado em `VISION_MODEL_NAME`.
5. Mostra a análise no chat. A Niki não executa cliques ou digitação com base nessa análise.

O Niki não grava a captura em arquivo local. A imagem é enviada ao provedor de IA para processamento; não use a função enquanto houver informações que você não queira compartilhar visíveis na tela. A captura é limitada à tela principal, não monitora o PC em segundo plano e não é feita automaticamente.

Modelo de visão padrão para a Groq: `qwen/qwen3.8-27b`. O modelo de conversa configurado em `MODEL_NAME` continua independente. Para trocar o modelo de visão, defina `VISION_MODEL_NAME` no arquivo local `.env`.

## Gerenciar memórias

- `mostrar memórias` ou `o que você lembra de mim?`
- `lembre que prefiro explicações passo a passo`
- `corrija memória #ID para novo texto`
- `esqueça memória #ID`
- `esqueça memória sobre [assunto]`
- `apague todas as memórias` (sempre pede confirmação)

As memórias são separadas do histórico. Apagar todas as memórias não apaga a conversa.

## Configuração e execução

Configure `OPENAI_API_KEY`, `OPENAI_BASE_URL`, `MODEL_NAME` e, opcionalmente, `VISION_MODEL_NAME` no arquivo local `.env`.

```powershell
python main.py
```

## Testes

```powershell
python -m unittest discover -s tests -v
```

## Segurança

- Não executa comandos arbitrários do terminal.
- Não acessa arquivos fora das pastas autorizadas.
- Não instala, apaga, envia ou publica conteúdo.
- Abertura de aplicativos e sites limitada a uma lista fixa.
- Sugestões implícitas exigem confirmação.
- Captura da tela exige pedido explícito e confirmação; nenhuma captura contínua.
