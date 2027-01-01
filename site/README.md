<p align="center">
  <img src="assets/compartilhar.jpg" alt="Rádio Chefe: seu engenheiro de corrida no rádio" width="820">
</p>

<p align="center">
  <a href="https://radiochefe.github.io"><b>radiochefe.github.io</b></a> ·
  <a href="https://apps.microsoft.com/detail/9MXGZ9KZL4V8">Microsoft Store</a> ·
  <a href="https://github.com/radiochefe/radio-chefe">Código do programa</a> ·
  <a href="https://github.com/radiochefe/radio-chefe/blob/main/SECURITY.md">Segurança</a>
</p>

[Português](#português) · [English](#english)

---

## Português

Este repositório é o **site** do Rádio Chefe, publicado pelo GitHub Pages em
**[radiochefe.github.io](https://radiochefe.github.io)**. O programa em si (o engenheiro de corrida por voz para o
Automobilista 2) está em **[radiochefe/radio-chefe](https://github.com/radiochefe/radio-chefe)**.

### O que o site mostra

<table>
<tr>
<td><img src="leia-me/abertura.png" alt="Abertura do site"></td>
<td><img src="leia-me/ao_vivo.png" alt="Falas de exemplo e o Ao vivo"></td>
</tr>
<tr>
<td align="center"><b>Abertura</b>: o que ele é e os dois jeitos de baixar</td>
<td align="center"><b>Ouvir</b>: aperte o play e ouça a voz de verdade do programa, com o rádio e o bipe</td>
</tr>
<tr>
<td><img src="leia-me/recursos.png" alt="O que ele faz"></td>
<td><img src="leia-me/estatisticas.png" alt="Estatísticas"></td>
</tr>
<tr>
<td align="center"><b>O que ele faz</b>: combustível, pneus, box, rivais, bandeiras e estratégia</td>
<td align="center"><b>Estatísticas</b>: o perfil e o histórico que o programa monta sozinho</td>
</tr>
<tr>
<td><img src="leia-me/instalar.png" alt="Como instalar"></td>
<td align="center"><img src="leia-me/celular.png" alt="O site no celular" width="230"></td>
</tr>
<tr>
<td align="center"><b>Instalar</b>: três passos, do download à primeira corrida</td>
<td align="center"><b>No celular</b>: o mesmo site, ajustado para a tela pequena</td>
</tr>
</table>

O site tem português e inglês (botão **PT / EN** no topo; na primeira visita ele segue a língua do navegador).

### Dois jeitos de instalar

O programa é **o mesmo** nos dois, com o mesmo código aberto. Escolha um só e fique nele.

| | **Microsoft Store** | **Direto do site** |
|---|---|---|
| Link | [apps.microsoft.com](https://apps.microsoft.com/detail/9MXGZ9KZL4V8) | [RadioChefe-Setup.exe](https://github.com/radiochefe/radio-chefe/releases/latest/download/RadioChefe-Setup.exe) |
| Aviso do Windows | Nenhum: o pacote é assinado pela Microsoft | Pode aparecer o aviso azul do SmartScreen (ou bloquear, com o Controle Inteligente de Aplicativos ligado), só porque o arquivo não tem uma assinatura paga |
| Versões novas | A cada poucos dias, já testadas numa corrida | Na hora, assim que saem |
| Atualização | Pela própria Store | Pelo programa: consulta o GitHub, baixa e confere a assinatura digital antes de instalar |
| Administrador | Não precisa | Não precisa |
| Desinstalar | Pelo Windows; os seus dados ficam na pasta "Radio Chefe" do seu usuário | O desinstalador pergunta se apaga as suas corridas |

Os dois pedem Windows 10 ou 11 de 64 bits. No jogo, é só ligar a **Memória compartilhada** em
**Opções → Sistema**, no modo **Project CARS 2**.

### Como o site é feito

- **HTML, CSS e JavaScript puros**: sem framework, sem biblioteca e sem etapa de build. Três arquivos
  (`index.html`, `estilo.css`, `site.js`) e a pasta `assets/`.
- **Animações feitas à mão**: a palavra que troca no título (com a moldura que acompanha o tamanho dela), o painel que
  se endireita enquanto você rola, as falas que chegam uma a uma, o "Ao vivo" que responde ao play, a barra do topo
  que some ao descer e volta ao subir, a rolagem suave da roda do mouse e uma barra de rolagem própria, que some
  quando você para.
- **Áudios de exemplo** gerados com a própria voz do programa ([Piper](https://github.com/rhasspy/piper)), com o
  efeito de rádio e o bipe, em português (`assets/*.mp3`) e em inglês (`assets/en/`).
- **O mapa de Interlagos** (`assets/interlagos.json`) é uma volta gravada pelo programa, desenhada em SVG.
- **Fonte do sistema** (Bahnschrift no Windows): nenhuma fonte baixada de fora.
- **Acessível**: dá para navegar só pelo teclado, há um link "Pular para o conteúdo", os botões têm nome para leitor de
  tela e, se o sistema pedir **menos movimento**, as animações param.
- **Encontrável**: `sitemap.xml`, `robots.txt`, link canônico, dados de programa (schema.org) e a imagem de
  prévia (`assets/compartilhar.jpg`, 1200×630) para quando o link é mandado no WhatsApp, Discord ou redes.
- **Hospedagem**: GitHub Pages, de graça e com HTTPS.

### Privacidade do site

- **Sem cookies, sem propaganda** e sem nenhum script de fora. O site só conta quantas pessoas abrem e quantas clicam para baixar,
  sem guardar quem são ([privacidade](https://radiochefe.github.io/privacidade.html)).
- A única coisa que o site guarda é a **língua que você escolheu**, no próprio navegador (`localStorage`), para
  lembrar na próxima visita. Nada vai para servidor nenhum.
- Os links de download levam direto para a Microsoft Store e para o GitHub.
- Política de privacidade do programa: [radiochefe.github.io/privacidade.html](https://radiochefe.github.io/privacidade.html).

### Segurança do programa

- **Suas corridas não saem do seu PC**: sem conta, sem cadastro, sem propaganda.
- **Contagem**: uma vez por dia o programa avisa que está em uso, com um número sorteado, a versão e se veio da Store ou do site. Nada sobre você. Dá para desligar.
- **Microfone**: os comandos de voz são entendidos no seu PC, sem internet. O áudio **nunca é gravado** nem enviado.
- **Tela do jogo**: só o texto das regras e dos avisos é lido, pelo OCR do próprio Windows. A **imagem nunca é salva**.
- **Jogo**: só lê a telemetria. Não mexe no jogo, não simula tecla e não clica por você.
- **Internet**, só para isso, para buscar a atualização (assinada digitalmente e conferida antes de instalar) e
  para mandar um feedback ou o mapa de uma pista nova, **só quando você clica em Enviar**.
- **Não pede administrador** e **não abre porta de rede**.
- Cada versão passa por testes automáticos de segurança, e o código está todo aberto para quem quiser conferir.

Tudo o que ele acessa, o que vai em cada envio e como conferir o download:
[Segurança e privacidade](https://github.com/radiochefe/radio-chefe/blob/main/SECURITY.md).

### Licença

O programa é de código aberto, com a [licença MIT](https://github.com/radiochefe/radio-chefe/blob/main/LICENSE).
Automobilista 2 é marca dos seus donos; o Rádio Chefe é um projeto independente, feito no Brasil, por quem corre
no simulador.

---

## English

This repository is the **website** of Radio Chef (Rádio Chefe), served by GitHub Pages at
**[radiochefe.github.io](https://radiochefe.github.io)**. The program itself (the voice race engineer for
Automobilista 2) lives at **[radiochefe/radio-chefe](https://github.com/radiochefe/radio-chefe)**.

### What the site shows

The screenshots above, in order: the opening with the two ways to download; **Listen**, where the play buttons use the
program's real voice with the radio effect; **What it does** (fuel, tyres, pit stops, rivals, flags, strategy);
**Stats**, the profile and history the program builds by itself; **Install** in three steps; and the site on a phone.
The site is in English and Portuguese (**PT / EN** at the top; on the first visit it follows your browser).

### Two ways to install

It is **the same program** either way, with the same open code. Pick one and stick with it.

| | **Microsoft Store** | **Directly from the site** |
|---|---|---|
| Link | [apps.microsoft.com](https://apps.microsoft.com/detail/9MXGZ9KZL4V8) | [RadioChefe-Setup.exe](https://github.com/radiochefe/radio-chefe/releases/latest/download/RadioChefe-Setup.exe) |
| Windows warning | None: the package is signed by Microsoft | The blue SmartScreen warning may show up (or a block, with Smart App Control on), only because the file has no paid signature |
| New versions | Every few days, already tested in a race | Right away, as soon as they're out |
| Updates | Through the Store | Through the program: it checks GitHub, downloads and verifies the digital signature before installing |
| Administrator | Not needed | Not needed |
| Uninstall | Through Windows; your data stays in your user's "Radio Chefe" folder | The uninstaller asks whether to delete your races |

Both need 64-bit Windows 10 or 11. In the game, turn on **Shared Memory** under **Options → System**, in
**Project CARS 2** mode.

### How the site is built

- **Plain HTML, CSS and JavaScript**: no framework, no library, no build step. Three files (`index.html`,
  `estilo.css`, `site.js`) and the `assets/` folder.
- **Hand-made animations**: the rotating word in the title (its frame follows the word's width), the panel that
  straightens as you scroll, lines arriving one by one, the "Live" panel answering the play button, a top bar that
  hides on the way down and comes back on the way up, smooth mouse-wheel scrolling and a custom scrollbar that fades
  out when you stop.
- **Sample audio** made with the program's own voice ([Piper](https://github.com/rhasspy/piper)), with the radio effect
  and beep, in Portuguese (`assets/*.mp3`) and English (`assets/en/`).
- **The Interlagos map** (`assets/interlagos.json`) is a lap recorded by the program, drawn as SVG.
- **System font** (Bahnschrift on Windows): no font is fetched from anywhere.
- **Accessible**: keyboard navigation, a "Skip to content" link, named buttons for screen readers, and animations
  stop when the system asks for **reduced motion**.
- **Findable**: `sitemap.xml`, `robots.txt`, canonical link, schema.org program data and a preview image
  (`assets/compartilhar.jpg`, 1200×630) for links shared on WhatsApp, Discord or social media.
- **Hosting**: GitHub Pages, free and with HTTPS.

### Site privacy

- **No cookies, no ads** and no third-party scripts. The site only counts how many people open it and how many click to download,
  without keeping who they are ([privacy](https://radiochefe.github.io/privacidade.html)).
- The only thing the site keeps is **the language you picked**, in your own browser (`localStorage`), for your next
  visit. Nothing is sent to any server.
- Download links go straight to the Microsoft Store and to GitHub.
- Program privacy policy: [radiochefe.github.io/privacidade.html](https://radiochefe.github.io/privacidade.html).

### Program security

- **Your races never leave your PC**: no account, no sign-up, no ads.
- **Counting**: once a day the program says it is in use, with a random number, the version and whether it came from the Store or the website. Nothing about you. You can turn it off.
- **Microphone**: voice commands are understood on your PC, offline. Audio is **never recorded** or sent.
- **Game screen**: only the text of rules and warnings is read, by Windows' own OCR. **No image is ever saved**.
- **Game**: it only reads telemetry. It doesn't touch the game, press keys or click for you.
- **Internet**, only for that, for checking for updates (digitally signed and verified before installing), and
  for sending feedback or a new track map, **only when you click Send**.
- **No administrator rights** and **no open network ports**.
- Every version goes through automated security tests, and all the code is open for anyone to check.

Everything it accesses, what each submission contains and how to verify the download:
[Security and privacy](https://github.com/radiochefe/radio-chefe/blob/main/SECURITY.md#english).

### License

The program is open source under the
[MIT license](https://github.com/radiochefe/radio-chefe/blob/main/LICENSE). Automobilista 2 is a trademark of its
owners; Radio Chef is an independent project, made in Brazil by sim racers.
