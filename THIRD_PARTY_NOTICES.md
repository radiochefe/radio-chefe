# Créditos e avisos de terceiros

## Crew Chief V4 — MIT License, © 2019-2024 Britton IT Ltd

O Rádio Chefe adapta (reescrevendo em Python, sem copiar código) a lógica e os dados do
**Crew Chief V4**, de Jim Britton e colaboradores:

- Código: https://gitlab.com/mr_belowski/CrewChiefV4
- Site: https://thecrewchief.org

Partes adaptadas: layout da memória compartilhada do AMS2, cálculos de combustível,
previsão de desgaste de pneus, benchmark de pit e previsão de posição na saída,
mapeamento de curvas (`trackLandmarksData.json`), detecção de trechos difíceis,
priorização de mensagens, formato de comandos de voz e macros de teclas.
O texto completo da licença está no arquivo `LICENSE`.

## Componentes que vão junto no instalador

O instalador e o zip portátil levam estes componentes, cada um com a sua licença. Os textos completos das
licenças das bibliotecas vão junto, na pasta `_internal\<biblioteca>.dist-info` da instalação.

### Voz e reconhecimento de voz

| Componente | Uso | Licença | Onde está o código |
|---|---|---|---|
| Piper (`piper-tts` 1.8) | Síntese de voz offline | **GPL-3.0 ou posterior** | https://github.com/OHF-voice/piper1-gpl |
| Vozes do rádio | As dez vozes | a de cada voz, na tabela "Vozes do rádio" abaixo | na mesma tabela |
| Vosk (`vosk` 0.3.45) | Reconhecimento de voz offline | Apache-2.0 | https://github.com/alphacep/vosk-api |
| Modelos Vosk `vosk-model-small-pt-0.3` e `vosk-model-small-en-us-0.15` | Entender os comandos de voz | Apache-2.0 | https://alphacephei.com/vosk/models |
| Silero VAD (`silero_vad.onnx`) | Saber quando alguém está falando | MIT | https://github.com/snakers4/silero-vad |
| ONNX Runtime | Roda os modelos de voz | MIT | https://github.com/microsoft/onnxruntime |

#### Vozes do rádio

Os arquivos das vozes vão sem nenhuma alteração. O ritmo e a limpeza do chiado são feitos na hora de falar.

| Voz | Idioma | Licença | Origem |
|---|---|---|---|
| Cadu, Faber | pt-BR | a do `MODEL_CARD` de cada uma | https://huggingface.co/rhasspy/piper-voices |
| Miro | pt-BR | **CC BY-NC-ND 4.0** | Phoonnx: https://huggingface.co/Phoonnx/pipertts_pt-BR_miro |
| Helena | pt-BR | MIT | https://huggingface.co/brunodbarros/piper-tts-pt_BR-helena-medium |
| HFC (`hfc_male`) | en-US | **CC BY-NC-SA 4.0** | https://huggingface.co/rhasspy/piper-voices (gravações Hi-Fi-CAPTAIN) |
| Ryan | en-US | **CC BY-NC-SA 4.0** | https://huggingface.co/rhasspy/piper-voices (gravações RyanSpeech) |
| Joe | en-US | a do `MODEL_CARD` dela | https://huggingface.co/rhasspy/piper-voices |
| Kristin | en-US | domínio público | https://huggingface.co/rhasspy/piper-voices |
| British (`northern_english_male`) | en-GB | CC BY-SA 4.0 | https://huggingface.co/rhasspy/piper-voices |
| Cori | en-GB | CC BY 4.0 | https://huggingface.co/rhasspy/piper-voices |

As licenças "NC" (Miro, HFC e Ryan) só permitem uso **não comercial**. O Rádio Chefe é grátis e pode levá-las; quem
for vender um programa feito a partir dele precisa tirar essas três vozes. A licença MIT do código não vale para elas.
Textos: https://creativecommons.org/licenses/by-nc-nd/4.0/ e https://creativecommons.org/licenses/by-nc-sa/4.0/

Sobre o Piper (GPL-3.0): o Rádio Chefe usa o Piper como biblioteca e vai distribuído junto com ele. O código do
Rádio Chefe é aberto (MIT, compatível com a GPL) em https://github.com/radiochefe/radio-chefe, e o do Piper está
no endereço acima. O texto da GPL-3.0 vai na instalação (`_internal\piper_tts-1.8.0.dist-info\licenses\COPYING`).

### Fotos de corrida

Fundos das ligas e dos campeonatos (`radiochefe/panel/media/fotos`), cortados e encolhidos. Todas do Unsplash, com a licença
dele (uso livre, https://unsplash.com/license). Marcas que aparecem nos carros são dos seus donos; o Rádio Chefe não tem ligação com elas.

| Foto | Autor | Origem |
|---|---|---|
| `formula-1` | @clementdelacre | https://unsplash.com/photos/M5s9Ffs1KqU |
| `formula-2` | @chethan_kanakamurthy | https://unsplash.com/photos/DAhUu3oe64I |
| `formula-3` | @maxpion21 | https://unsplash.com/photos/qhrOcbW_qSU |
| `formula-4` | @ed_wingate | https://unsplash.com/photos/r0pQWPQqe6c |
| `prototipo-1` | @raphaelrousseauphotography | https://unsplash.com/photos/Ytv6XSxyG7k |
| `prototipo-2` | @tlamtran_11 | https://unsplash.com/photos/XCK53qGxh0Y |
| `prototipo-3` | @sbexley | https://unsplash.com/photos/lwpxXkQ5EfA |
| `gt-1` | @tioneb | https://unsplash.com/photos/6l6XOeYS6BY |
| `gt-2` | @appic_cc | https://unsplash.com/photos/I_nDdpCM2bw |
| `gt-3` | @dani4ka | https://unsplash.com/photos/NnQoF8OdaIc |
| `gt-4` | @maxboettinger | https://unsplash.com/photos/0k_dCKxyIHc |
| `turismo-1` | @caseycalhoun | https://unsplash.com/photos/8we7cSRgupg |
| `turismo-2` | @caseycalhoun | https://unsplash.com/photos/pOgARDhQn-Y |
| `kart-1` | @vits | https://unsplash.com/photos/du6GXSc21cw |
| `box-1` | @paulkrueger | https://unsplash.com/photos/gg0ZAFpRHHU |
| `pista-1` | @jespergb | https://unsplash.com/photos/QQRDlUWrohM |
| `pista-2` | @jespergb | https://unsplash.com/photos/yn8-sVBtys8 |
| `pista-3` | @javaistan | https://unsplash.com/photos/QcEqOzZQnqs |
| `bandeira-1` | @chris_robert | https://unsplash.com/photos/65oNjZMX5NY |
| `bandeira-2` | @a_chosensoul | https://unsplash.com/photos/HXU0iJHIuos |
| `pneus-1` | @imthaz | https://unsplash.com/photos/vVLrfAzmWYw |

### Janela, áudio e sistema

| Componente | Uso | Licença |
|---|---|---|
| Python 3.12 | Linguagem do programa | PSF-2.0 |
| pywebview + bottle + proxy_tools | A janela do painel | BSD-3-Clause / MIT / MIT |
| Microsoft Edge WebView2 (instalador) | Mostra a janela (só instala se faltar) | licença da Microsoft para redistribuição |
| pythonnet, clr_loader, comtypes | Ponte com o Windows | MIT |
| pystray | Ícone na bandeja | LGPL-3.0 |
| Pillow | Ícone e imagens | MIT-CMU |
| pypdf | Texto do regulamento em PDF | BSD-3-Clause |
| sounddevice + PortAudio | Áudio (fala, microfone, ponte da call) | MIT |
| NumPy | Contas de áudio e telemetria | BSD-3-Clause |
| mss | Captura da tela para o OCR (nunca salva imagem) | MIT |
| winrt (Windows.Media.Ocr e afins) | OCR do Windows | MIT |
| PyYAML, pydantic, typing_extensions | Configurações e regras | MIT / MIT / PSF-2.0 |
| websockets, tqdm | Peças internas das bibliotecas acima | BSD-3-Clause / MPL-2.0 e MIT |
| Apache ECharts (com zrender), Svelte | Gráficos e telas do painel | Apache-2.0 (zrender: BSD-3-Clause) / MIT |

pystray (LGPL-3.0) vai sem nenhuma alteração. Para usar outra versão dele, rode o Rádio Chefe pelo código-fonte
(repositório acima) com a versão que quiser instalada.
