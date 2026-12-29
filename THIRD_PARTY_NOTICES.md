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

Fundos das ligas e dos campeonatos (`radiochefe/panel/media/fotos`), cortados e encolhidos. Do Unsplash e do Pexels, com a
licença deles (uso livre, https://unsplash.com/license e https://www.pexels.com/license). Marcas que aparecem nos carros são dos seus donos; o Rádio Chefe não tem ligação com elas.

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
| `formula-5` | @mcchome | https://unsplash.com/photos/QhiA6DdlgiM |
| `formula-6` | @stoke1863 | https://unsplash.com/photos/1mf-Gyb1OLk |
| `formula-7` | @maxa | https://unsplash.com/photos/CLI_odKQ5vY |
| `formula-8` | @wyattsimpson98 | https://unsplash.com/photos/gUtBDHvG_Pk |
| `formula-9` | @ikemura | https://unsplash.com/photos/rpPEVWAbUrg |
| `formula-10` | @philipmyr | https://unsplash.com/photos/sBl8QD-CGGQ |
| `formula-11` | @mhutchhh | https://unsplash.com/photos/xa_66CroBzQ |
| `formula-12` | @jeffcooperdesign | https://unsplash.com/photos/9TKmjrxzGQM |
| `formula-13` | @seenbytk | https://unsplash.com/photos/9mPO2Rf3ryg |
| `formula-14` | @bibitesta | https://unsplash.com/photos/CsJQZOmXzvs |
| `formula-15` | @threethroneproductions | https://unsplash.com/photos/sfeUhgGXrCA |
| `formula-16` | @devansh_299 | https://unsplash.com/photos/DXOz9PRzlQE |
| `gt-5` | @appic_cc | https://unsplash.com/photos/Y__ZYcowSo0 |
| `gt-6` | @ccausse_images | https://unsplash.com/photos/KY5Nqgquz_w |
| `gt-7` | @db4visuals | https://unsplash.com/photos/_PgjrjZ0S74 |
| `gt-8` | @isaacmaffeis | https://unsplash.com/photos/cQd0x47hwMQ |
| `gt-9` | @maxboettinger | https://unsplash.com/photos/kxgHQCY7aBs |
| `gt-10` | @louisverplancken | https://unsplash.com/photos/_Kf_IorPgls |
| `gt-11` | @isaacmaffeis | https://unsplash.com/photos/9fTmEOEmgi8 |
| `gt-12` | @charreljalving | https://unsplash.com/photos/kn9U8mVZ0TY |
| `gt-13` | @kapotte_pen | https://unsplash.com/photos/KSn858b3AtM |
| `gt-14` | @ccausse_images | https://unsplash.com/photos/5UM5L188QjI |
| `gt-15` | @muyendab | https://unsplash.com/photos/fWrkCWd-uv4 |
| `gt-16` | @ilnevischio | https://unsplash.com/photos/eSpZ8mpYl0g |
| `gt-17` | @obichris | https://unsplash.com/photos/hyO1UDk5FAQ |
| `prototipo-4` | @xaphoto | https://unsplash.com/photos/5ugb4voa-yo |
| `prototipo-5` | @sbexley | https://unsplash.com/photos/O9fJ3ju4iYE |
| `prototipo-6` | @piernagorda_ | https://unsplash.com/photos/zdlNWb_mupk |
| `prototipo-7` | @benowa | https://unsplash.com/photos/JTwttxlB0Xo |
| `prototipo-8` | @tlamtran_11 | https://unsplash.com/photos/sh0wBmKuFoQ |
| `prototipo-9` | @tlamtran_11 | https://unsplash.com/photos/buISYO-Sp0M |
| `prototipo-10` | @benowa | https://unsplash.com/photos/BJMRWRcDvMs |
| `prototipo-11` | @raphaelrousseauphotography | https://unsplash.com/photos/Ia3no3gj5H8 |
| `prototipo-12` | @drewbian | https://unsplash.com/photos/jM_HIWjNqEk |
| `prototipo-13` | @raphaelrousseauphotography | https://unsplash.com/photos/ITpouHgxj_0 |
| `kart-2` | @alexanderjacoby127 | https://unsplash.com/photos/eoYiPHk3mtM |
| `kart-3` | @smileyhi | https://unsplash.com/photos/FAZRVHtMQZw |
| `kart-4` | @owensellwood | https://unsplash.com/photos/oa9y_5LqqdI |
| `kart-5` | @smileyhi | https://unsplash.com/photos/xGd27p91lAA |
| `kart-6` | @gego98 | https://unsplash.com/photos/kIzbW_5mULk |
| `kart-7` | @smileyhi | https://unsplash.com/photos/WG6OCGtHH80 |
| `kart-8` | @vits | https://unsplash.com/photos/SzQy9yMQv1g |
| `kart-9` | @vits | https://unsplash.com/photos/GCxu2nEIP8M |
| `box-2` | @nikonphotoman2023 | https://unsplash.com/photos/UDFMMf-iTdA |
| `box-3` | @wvrede | https://unsplash.com/photos/u8Vr8qC4BR0 |
| `box-4` | @bharat05 | https://unsplash.com/photos/pXmHx5A9yg8 |
| `box-5` | @jiwon_kang | https://unsplash.com/photos/XdoUzMPC7TA |
| `box-6` | @kieranhalford | https://unsplash.com/photos/myL4eKA3Uuw |
| `box-7` | @bharat05 | https://unsplash.com/photos/v05yM6hIXbo |
| `box-8` | @bharat05 | https://unsplash.com/photos/SWjF1VMTi-4 |
| `box-9` | @c3k | https://unsplash.com/photos/tSHt5Waz7Pc |
| `box-10` | @snapshot_journey | https://unsplash.com/photos/QkXRDT32CxQ |
| `box-11` | @ufo147896321 | https://unsplash.com/photos/f4Ct41XVGag |
| `box-12` | @snapshot_journey | https://unsplash.com/photos/FpOyqCPRouM |
| `pista-4` | @ilnevischio | https://unsplash.com/photos/Z-4Uz6R1IdI |
| `pista-5` | @haomeng_yang | https://unsplash.com/photos/gEEHEm6yxIY |
| `pista-6` | @pascoual | https://unsplash.com/photos/ECju13NcBzg |
| `pista-7` | @ilnevischio | https://unsplash.com/photos/5nEhKSKhnR0 |
| `pista-8` | @milandegraeve | https://unsplash.com/photos/RMr_rhvmARg |
| `pista-9` | @jsrm99 | https://unsplash.com/photos/f03q4FW08I4 |
| `pista-10` | @neonboiiz | https://unsplash.com/photos/gnYNs2Eh78c |
| `pista-11` | @paularky | https://unsplash.com/photos/_guFpwvvb4c |
| `turismo-3` | @caseycalhoun | https://unsplash.com/photos/UKeyA2_RVPo |
| `turismo-4` | @caseycalhoun | https://unsplash.com/photos/SoFml9ModJw |
| `turismo-5` | @caseycalhoun | https://unsplash.com/photos/F8paWgyVRr4 |
| `turismo-6` | @caseycalhoun | https://unsplash.com/photos/i7bYNffzqQY |
| `turismo-7` | @caseycalhoun | https://unsplash.com/photos/T6jOgVjohWc |
| `turismo-8` | @caseycalhoun | https://unsplash.com/photos/b7MwMqBcuHc |
| `bandeira-3` | @bullterriere | https://unsplash.com/photos/PlqAUtpY9Vk |
| `bandeira-4` | @caseycalhoun | https://unsplash.com/photos/sZEcz3JQ2ec |
| `caminhao-1` | Jari Van de Vel (Pexels) | https://www.pexels.com/photo/17070585/ |
| `caminhao-2` | @julia_fiander | https://unsplash.com/photos/C8bGgqZrEdY |
| `caminhao-3` | Jari Van de Vel (Pexels) | https://www.pexels.com/photo/17543336/ |
| `caminhao-4` | @julia_fiander | https://unsplash.com/photos/7Xu6bpWVrVU |
| `caminhao-5` | Jari Van de Vel (Pexels) | https://www.pexels.com/photo/17543313/ |
| `caminhao-6` | @julia_fiander | https://unsplash.com/photos/G5aNY5RIrCM |
| `caminhao-7` | @julia_fiander | https://unsplash.com/photos/ZbUwQHYQmGU |
| `caminhao-8` | @julia_fiander | https://unsplash.com/photos/kPZ5b84BclM |
| `caminhao-9` | Jari Van de Vel (Pexels) | https://www.pexels.com/photo/37660284/ |
| `caminhao-10` | Jari Van de Vel (Pexels) | https://www.pexels.com/photo/18344969/ |
| `caminhao-11` | @paulkrueger | https://unsplash.com/photos/-qaTs58CrB8 |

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
