# Niki AI

Assistente virtual pessoal para Windows, com identidade visual japonesa contemporânea, chat por texto e voz, memória local, automação controlada e análise visual da tela sob solicitação.

## Estado atual

**Versão:** 0.11.0 — filtro de fala humana para chamadas de voz.

O Niki possui:
- Interface desktop PySide6 com tema sakura noturno.
- Histórico de conversa e memórias independentes guardados localmente.
- Recuperação contextual de memórias relevantes.
- Abertura de aplicativos e sites permitidos; sugestões indiretas exigem confirmação.
- Análise da tela principal somente após pedido explícito; a confirmação pode ser dispensada com autorização salva.
- Entrada por voz rápida com gravação de 10 segundos no botão **Falar · 10s**.
- Chamadas de voz contínuas com detecção automática de fala, filtro local WebRTC VAD e resposta falada.
- Comandos contextuais: ao dizer “abre aquele vídeo ali”, a Niki pode analisar a tela sob demanda, identificar um título visível e abrir uma busca no YouTube.
- Interrupção da resposta falada quando o usuário começa a falar.
- Respostas faladas usando a voz do Windows, com controle para ligar/desligar.

## Comandos contextuais e permissões

Quando você disser, por exemplo, **“abre aquele vídeo ali”**, a Niki entende
que precisa consultar a tela atual. Ela captura a tela somente após esse pedido,
envia a imagem ao modelo de visão da Groq e tenta identificar um único título
de vídeo com confiança suficiente. Em seguida, abre uma busca desse título no
YouTube; você escolhe o resultado correto. A Niki não clica em elementos da
página nem executa links encontrados na captura.

O botão **Permissões** permite salvar duas autorizações independentes:

- **Análise de tela:** elimina a confirmação repetida, mas a captura continua
  dependendo de um pedido explícito seu por voz ou texto.
- **Busca de vídeo:** abre automaticamente a busca no YouTube quando um título
  visível é identificado. Sem essa autorização, a Niki pede confirmação.

As permissões ficam em `data/permissions.json` e podem ser desativadas no mesmo
painel. A Niki não captura a tela em segundo plano. Iniciar uma chamada ainda
exige confirmação; permissões não autorizam comandos arbitrários, cliques,
downloads, exclusão de arquivos ou alterações no computador.

## Voz

### Chamada contínua

1. Clique em **Iniciar chamada** e confirme o uso do microfone.
2. Aguarde aproximadamente um segundo para a calibração inicial do ruído ambiente.
3. Fale normalmente. A Niki identifica a pausa, transcreve sua fala e envia o texto ao modelo configurado.
4. A resposta é reproduzida pela voz local do Windows. Você pode começar a falar durante a resposta para interrompê-la.
5. Clique em **Encerrar chamada** para desligar o microfone.

A detecção combina limites de volume adaptados ao ruído ambiente com o WebRTC VAD local, no modo 2 de filtragem. O filtro verifica se cada quadro parece conter fala antes de iniciar ou continuar um trecho; isso reduz disparos provocados por música e outros sons, sem enviar áudio adicional para classificação. Dois quadros consecutivos também ajudam a ignorar sons isolados, e a Niki aguarda cerca de 0,66 segundo de silêncio para encerrar o trecho. Música com voz ou sons muito parecidos com fala ainda podem passar pelo filtro; nenhum detector garante separação perfeita. O processamento é leve e não é um sistema profissional de cancelamento de ruído. O uso de fones continua recomendado, especialmente para evitar que o microfone capte a voz reproduzida pela própria Niki.

O microfone permanece ativo somente enquanto a chamada está aberta e após a confirmação explícita. O áudio é segmentado e mantido em memória, sem gravação em arquivo local. Cada trecho reconhecido é enviado à Groq para transcrição em português usando `whisper-large-v3-turbo`; o texto transcrito segue para o modelo definido em `.env`. A resposta falada é sintetizada localmente pelo Windows. Para encerrar a captura, clique em **Encerrar chamada**.

### Entrada rápida por voz

1. Clique em **Falar · 10s**.
2. Fale durante a gravação.
3. A transcrição aparece no campo de texto para revisão.
4. Pressione **Enviar** para mandar a mensagem.

Esse modo grava no máximo 10 segundos, não salva o áudio localmente e envia o trecho à Groq para transcrição.

### Respostas faladas

A Niki usa o mecanismo SAPI5 do Windows via pyttsx3. A síntese acontece localmente; não envia o texto da resposta a um serviço de voz externo. Quando o Windows tiver uma voz em português instalada, a aplicação tenta selecioná-la. Caso contrário, usa a voz padrão do sistema.

O botão **Voz ligada/desligada** controla a reprodução. A saída de voz não é necessária para continuar usando o chat por texto.

## Análise de tela

A análise:
1. Só começa após um pedido explícito; a confirmação pode ser dispensada se a permissão correspondente estiver ativada.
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
- Captura da tela exige pedido explícito; a confirmação pode ser dispensada por autorização persistente e revogável.
- A chamada de voz exige confirmação, mantém o microfone ativo apenas enquanto a chamada está aberta e pode ser encerrada pelo usuário.
- A detecção de fala acontece localmente com WebRTC VAD; o áudio da chamada é processado em memória e somente os trechos detectados são enviados à Groq para transcrição, sem gravação local.
- A análise de tela também envia a captura ao provedor configurado para processamento.
