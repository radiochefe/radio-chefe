<div align="center">

<img src="imagens/logo.svg" width="96" alt="Rádio Chefe">

# Rádio Chefe

**Seu engenheiro de corrida no rádio, para o Automobilista 2.**
Ele acompanha a sua corrida e fala só o que importa, na hora certa. Em português ou inglês, grátis e 100% offline.

<a href="https://apps.microsoft.com/detail/9MXGZ9KZL4V8"><img src="imagens/botao_loja.png" width="292" alt="Baixar na Microsoft Store"></a>
&nbsp;
<a href="https://github.com/radiochefe/radio-chefe/releases/latest/download/RadioChefe-Setup.exe"><img src="imagens/botao_baixar.png" width="263" alt="Baixar para Windows"></a>
&nbsp;
<a href="https://radiochefe.github.io"><img src="imagens/botao_site.png" width="214" alt="Conhecer o site"></a>

![Microsoft Store](https://img.shields.io/badge/Microsoft%20Store-assinado%20pela%20Microsoft-0078d4)
![Grátis](https://img.shields.io/badge/grátis-sem%20cadastro-2ea043)
![Offline](https://img.shields.io/badge/funciona-sem%20internet-2ea043)
![Idiomas](https://img.shields.io/badge/idiomas-português%20%7C%20english-1f6feb)
![Licença](https://img.shields.io/badge/licença-MIT-8b949e)

[Português](#português) · [English](#english)

<img src="imagens/corrida.png" width="900" alt="Resultado de uma corrida no painel do Rádio Chefe">

</div>

---

## Português

### O que ele faz por você

| | |
|---|---|
| ⛽ **Combustível** | Quanto sobrou, quanto gasta por volta, se chega no fim e quantos litros pôr no box. |
| 🛞 **Pneus e freios** | Temperatura, desgaste, quanto tempo o pneu ainda aguenta e se o freio chega frio na freada. |
| 🏁 **Rivais** | Quem está chegando, quem parou, quem abandonou. No multiclasse, avisa dos carros mais rápidos vindo. |
| 🔧 **Box e estratégia** | Quando parar, onde você volta, contagem até a entrada do box e o limite de velocidade. |
| 🚩 **Bandeiras e punições** | Amarela com o local, azul, drive-through e aviso de limite de pista. |
| ⏱️ **Ritmo e curvas** | Melhor volta, setores e o nome de cada curva numa volta guiada. |

### Pergunte quando quiser

Diga **"Rádio Chefe"** ou aperte um botão do volante e pergunte. Ele entende sem internet.

> "Combustível" · "Quantas voltas faltam?" · "Carro da frente" · "Como estão os pneus?" · "Estratégia" · "Volta guiada" · "Para" (e ele se cala)

Jogando com os amigos numa call? Ele espera a conversa acabar para falar.

### O painel

Cada corrida fica guardada no seu PC, com classificação, gráficos, setores e o traçado da sua melhor volta.

<table>
<tr>
<td><img src="imagens/perfil.png" alt="Perfil do piloto"></td>
<td><img src="imagens/pista_mapa.png" alt="Melhor volta pela velocidade"></td>
</tr>
<tr>
<td align="center"><b>Seu perfil</b>: vitórias, pódios, poles e as últimas corridas</td>
<td align="center"><b>Cada pista</b>: sua melhor volta, colorida pela velocidade</td>
</tr>
<tr>
<td><img src="imagens/corrida_graficos.png" alt="Classificação e gráfico de posição"></td>
<td><img src="imagens/comparar.png" alt="Comparar voltas"></td>
</tr>
<tr>
<td align="center"><b>Volta a volta</b>: posição e tempos de qualquer piloto</td>
<td align="center"><b>Comparar voltas</b>: onde você ganha e onde perde</td>
</tr>
</table>

### Segurança e privacidade

- **Suas corridas não saem do seu PC**: sem conta, sem cadastro, sem propaganda.
- **Contagem**: uma vez por dia o programa avisa que está em uso, com um número sorteado, a versão e se veio da Store ou do site. Nada sobre você. Dá para desligar.
- **Microfone**: os comandos de voz são entendidos no seu PC, sem internet. O áudio **nunca é gravado** nem enviado.
- **Tela do jogo**: só o texto das regras e dos avisos é lido, pelo OCR do próprio Windows. A **imagem nunca é salva**.
- **Jogo**: só lê a telemetria. Não mexe no jogo, não simula tecla, não clica por você.
- **Internet**, só para isso, para buscar a atualização (assinada digitalmente e conferida antes de instalar) e para mandar um feedback ou o mapa de uma pista nova, **só quando você clica em Enviar**.
- **Não pede administrador** e **não abre porta de rede**.
- Cada versão passa por testes automáticos de segurança, e o código está todo aqui para quem quiser conferir.

Tudo o que ele acessa, o que vai em cada envio e como conferir o download: [Segurança e privacidade](SECURITY.md).

### Como começar

1. **[Instale pela Microsoft Store](https://apps.microsoft.com/detail/9MXGZ9KZL4V8)** (assinado pela Microsoft, instala sem aviso) ou **[baixe direto](https://github.com/radiochefe/radio-chefe/releases/latest/download/RadioChefe-Setup.exe)** (recebe cada versão na hora), clique no arquivo baixado e instale. Não precisa ser administrador.
2. No Automobilista 2, vá em **Opções → Sistema** e ligue a **Memória compartilhada** no modo **Project CARS 2**.
3. Abra o **Rádio Chefe** pelo atalho na área de trabalho e clique em **Ligar o rádio**.
4. Entre na pista. Pronto: ele já está com você.

> **O Windows mostrou "O Windows protegeu o computador"?** Só acontece no download direto: é o aviso normal para programas novos. Se aparecer "O Controle Inteligente de Aplicativos bloqueou", instale pela Microsoft Store. Clique em **Mais informações → Executar assim mesmo**. O código está todo aqui, e cada versão traz o SHA-256 dos arquivos.

### Requisitos

- Windows 11 ou 10, **64 bits**
- Automobilista 2
- Headset com microfone (recomendado: assim o microfone não ouve o jogo nem os amigos)

### Feito com

Python · [Piper](https://github.com/rhasspy/piper) (voz) · [Vosk](https://alphacephei.com/vosk/) (reconhecimento de voz) · [Silero VAD](https://github.com/snakers4/silero-vad) · ONNX Runtime · pywebview · Svelte · Apache ECharts · OCR do Windows

Inspirado no [Crew Chief](https://thecrewchief.org) (licença MIT). Créditos completos em [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

Feito no Brasil, por quem corre. 🇧🇷

---

## English

### Radio Chef: your race engineer on the radio, for Automobilista 2

It follows your race and says only what matters, right when it matters. In English or Portuguese, free and fully offline.

<a href="https://apps.microsoft.com/detail/9MXGZ9KZL4V8"><img src="imagens/botao_store.png" width="292" alt="Get it from Microsoft Store"></a>
&nbsp;
<a href="https://github.com/radiochefe/radio-chefe/releases/latest/download/RadioChefe-Setup.exe"><img src="imagens/botao_download.png" width="278" alt="Download for Windows"></a>

Windows 11 or 10, 64-bit · [Website](https://radiochefe.github.io)

| | |
|---|---|
| ⛽ **Fuel** | How much is left, how much you burn per lap, whether you make the finish and how many litres to add. |
| 🛞 **Tyres and brakes** | Temperature, wear, how long the tyres will last and whether the brakes reach the corner cold. |
| 🏁 **Rivals** | Who is closing in, who pitted, who retired. In multiclass, it warns you about faster cars coming through. |
| 🔧 **Pit and strategy** | When to stop, where you rejoin, the countdown to the pit entry and the speed limit. |
| 🚩 **Flags and penalties** | Yellow with the location, blue, drive-through and track limit warnings. |
| ⏱️ **Pace and corners** | Best lap, sectors and the name of every corner on a guided lap. |

Say **"Radio Chef"** or press a wheel button and ask: *"Fuel"*, *"How many laps left?"*, *"Car ahead"*, *"Tyres"*, *"Strategy"*, *"Guided lap"*, *"Stop"*. It understands you offline, and waits for your friends to finish talking on voice chat.

**Getting started:** install it **[from the Microsoft Store](https://apps.microsoft.com/detail/9MXGZ9KZL4V8)** (signed by Microsoft, no Windows warning) or with the direct download (no admin needed), enable **Shared Memory → Project CARS 2** in Automobilista 2 (**Options → System**), open Radio Chef and click **Turn on the radio**.

**Requirements:** Windows 11 or 10, 64-bit · Automobilista 2 · a headset with a microphone is recommended.

**Security and privacy:**

- **Your races never leave your PC**: no account, no sign-up, no ads.
- **Counting**: once a day the program says it is in use, with a random number, the version and whether it came from the Store or the website. Nothing about you. You can turn it off.
- **Microphone**: voice commands are understood on your PC, offline. Audio is **never recorded** or sent.
- **Game screen**: only the text of the rules and warnings is read, with Windows' own OCR. The **image is never saved**.
- **Game**: it only reads the telemetry. It doesn't change the game, press keys or click for you.
- **Internet**, only for that, for checking for updates (digitally signed and verified before installing), and for sending feedback or a new track map, **only when you click Send**.
- **No administrator rights** and **no network ports opened**.
- Every version goes through automated security tests, and all the code is here for anyone to check.

Everything it accesses, what each submission contains and how to verify the download: [Security and privacy](SECURITY.md#english).

**Built with** Python, Piper, Vosk, Silero VAD, ONNX Runtime, pywebview, Svelte, Apache ECharts and Windows OCR. Inspired by [Crew Chief](https://thecrewchief.org) (MIT). Made in Brazil, by sim racers.

---

<div align="center">
<sub>Licença MIT · MIT License</sub>
</div>
