# Niki AI

Assistente virtual pessoal para Windows, com identidade visual japonesa contemporânea, chat por texto e voz, memória local, automação controlada e análise visual da tela sob solicitação.

## Estado atual

**Versão:** 0.8.0 — entrada por voz e respostas faladas.

O Niki possui:
- Interface desktop PySide6 com tema sakura noturno.
- Histórico de conversa e memórias independentes guardados localmente.
- Recuperação contextual de memórias relevantes.
- Abertura de aplicativos e sites permitidos; sugestões indiretas exigem confirmação.
- Análise da tela principal somente após pedido e confirmação.
- Entrada por voz com gravação de até 10 segundos após clicar em **Falar**.
- Respostas faladas usando a voz do Windows, com controle para ligar/desligar.

## Voz

### Entrada por voz

1. Clique em **Falar · 10s**.
2. Fale após o botão indicar que está gravando.
3. A gravação é convertida para WAV em memória e enviada à Groq para transcrição em português.
4. A transcrição aparece no campo de texto para você revisar.
5. Pressione **Enviar** quando quiser mandar a mensagem à Niki.

O microfone não fica ouvindo em segundo plano. A gravação dura no máximo 10 segundos, não é salva em arquivo local e é enviada à API da Groq para processamento. O recurso usa `whisper-large-v3-turbo`; para trocar, defina `TRANSCRIPTION_MODEL_NAME` no arquivo local `.env`.

### Respostas faladas

A Niki usa o mecanismo SAPI5 do Windows via pyttsx3. A síntese acontece localmente; não envia o texto da resposta a um serviço de voz externo. Quando o Windows tiver uma voz em português instalada, a aplicação tenta selecioná-la. Caso contrário, usa a voz padrão do sistema.

O botão **Voz ligada/desligada** controla a reprodução. A saída de voz não é necessária para continuar usando o chat por texto.

## Análise de tela

A análise:
1. Só começa após um pedido explícito e confirmação no aplicativo.
2. Oculta a janela da Niki por um instante e captura a tela principal.
3. Redimensiona e comprime a imagem em memória.
4. Envia a captura à Groq com o modelo multimodal configurado em `VISION_MODEL_NAME`.
5. Mostra a análise no chat. A Niki não executa cliques ou digitação com base nessa análise.

A captura não é gravada em arquivo local. A imagem é enviada ao provedor de IA; feche ou oculte qualquer informação que não queira compartilhar antes de autorizar.

## Gerenciar memórias

- `mostrar memórias` ou `o que você lembra de mim?`
- `lembre que prefiro explicações passo a passo`
- `corrija memória #ID para novo texto`
- `esqueça memória #ID`
- `esqueça memória sobre [assunto]`
- `apague todas as memórias` (sempre pede confirmação)

As memórias são separadas do histórico. Apagar todas as memórias não apaga a conversa.

## Configuração e execução

Configure `OPENAI_API_KEY`, `OPENAI_BASE_URL`, `MODEL_NAME`, `VISION_MODEL_NAME` e `TRANSCRIPTION_MODEL_NAME` no arquivo local `.env`.

```powershell
python -m pip install -r requirements.txt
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
- Captura da tela exige pedido explícito e confirmação.
- Microfone só grava após clique do usuário e nunca fica ouvindo continuamente.
- A transcrição de áudio e a análise de tela enviam os respectivos dados à Groq para processamento.
