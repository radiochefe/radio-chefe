# Segurança e privacidade · Security and privacy

[Português](#português) · [English](#english)

---

## Português

O Rádio Chefe roda no seu PC, sem conta e sem nuvem. Esta página explica o que ele acessa, o que sai pela internet,
o que ele nunca faz e como isso é conferido. O código está todo neste repositório, então dá para conferir tudo aqui.

### O que ele acessa no seu PC

| O quê | Para quê | O que acontece com isso |
|---|---|---|
| **Telemetria do Automobilista 2** (memória compartilhada) | Saber combustível, pneus, posição, bandeiras... | Só leitura. O programa não muda nada no jogo. |
| **Microfone** | Entender os comandos de voz ("Rádio Chefe, combustível") | O reconhecimento é feito no seu PC (Vosk), sem internet. O áudio **nunca é gravado** em arquivo nem enviado. |
| **Áudio dos apps de call** (Discord e parecidos) | Saber se alguém está falando, para o rádio esperar a conversa acabar | Só mede se tem voz. Nada é gravado nem enviado. |
| **Tela do jogo** | Ler textos que o jogo não manda pela telemetria: regras da sala, aviso de limite de pista, cor dos pneus na HUD | A leitura é feita pelo OCR do próprio Windows, offline. Fica só o texto ou a cor. **A imagem nunca é salva.** |
| **Arquivos** | Guardar suas corridas, gráficos e configurações | Só nas pastas do próprio programa, no seu PC. Você apaga quando quiser (Configurações → Armazenamento). |

### O que sai pela internet

Só quatro coisas, e nenhuma leva seus dados de corrida:

1. **Atualização.** O programa consulta o GitHub para saber se tem versão nova e baixa o instalador de lá. Não manda
   nada sobre você. O instalador só roda se tiver a **assinatura digital** do Rádio Chefe (Ed25519) e se o SHA-256 e o
   tamanho baterem; um arquivo alterado é apagado. Dá para desligar a instalação automática nas Configurações (aí ele
   só avisa que tem versão nova).
2. **Feedback**, só quando você clica em **Enviar**. Vai o que você escreveu, o contato (se você quiser pôr), a versão
   e o idioma. O diagnóstico técnico só vai se você marcar a caixinha, e você vê antes o que vai. Ele sai **limpo**: sem a
   pasta do seu usuário do Windows e sem e-mail. **Imagens** só vão se você colar ou anexar (até 3, reduzidas antes),
   e você vê a miniatura de cada uma antes de enviar. O envio passa por um serviço intermediário que abre um chamado para o
   desenvolvedor; o programa não guarda senha nem chave de nada.
3. **Mapa de uma pista nova**, só quando você clica em **Enviar esta pista**. Vai o desenho da pista, as curvas e os
   nomes que você escrever. Não vai nome, contato, tempo de volta, carro nem corrida.

4. **Contagem de computadores**, no máximo uma vez por dia, com o programa instalado. Vão três coisas: um número sorteado no
   seu computador, a versão e se veio da Microsoft Store ou do site. Ficam guardados o primeiro e o último dia de uso de cada
   número. Não vai nome, e-mail, corrida nem configuração, e o IP não é guardado. Para desligar: Configurações, Sistema,
   "Contar este computador". O código está em `radiochefe/uso.py`.

Não tem propaganda nem conta.

### O que ele nunca faz

- Não pede **administrador** para instalar nem para rodar.
- Não abre **porta de rede**, nem no próprio PC.
- Não **simula teclas** nem clica por você.
- Não **grava áudio** nem **salva imagem da tela**.
- Não lê arquivos fora das pastas dele.

### Como isso é conferido

Cada versão passa por testes automáticos de segurança antes de sair, junto com a bateria normal de testes:

- **Bandit**: procura padrões inseguros no código Python.
- **pip-audit** e **npm audit**: procuram falhas conhecidas nas bibliotecas usadas.
- **Gitleaks**: procura senhas, tokens e chaves no histórico.
- Testes próprios que falham se o programa passar a abrir porta, gravar áudio, salvar imagem da tela, simular tecla,
  pedir administrador ou acessar a internet fora das quatro exceções acima.

A última auditoria completa de segurança e privacidade foi em novembro de 2026. Os problemas encontrados foram
corrigidos antes de o programa ser publicado.

### Conferir o download

A versão da [Microsoft Store](https://apps.microsoft.com/detail/9MXGZ9KZL4V8) é assinada pela Microsoft depois da análise dela; o Windows confere a
assinatura sozinho. O download direto não tem certificado pago: confira pelo SHA-256 abaixo. O programa é o mesmo nos dois.

Cada versão em [Releases](https://github.com/radiochefe/radio-chefe/releases) traz o arquivo `SHA256SUMS.txt`. No
PowerShell, compare com o arquivo que você baixou:

```powershell
Get-FileHash .\RadioChefe-Setup.exe -Algorithm SHA256
```

O Windows pode mostrar "O Windows protegeu o computador" porque o programa é novo e não tem certificado pago. Isso
não quer dizer que ele tem vírus: é o aviso normal para programas novos. Se aparecer "O Controle Inteligente de
Aplicativos bloqueou", instale pela Microsoft Store.

### Achou um problema de segurança?

Mande pelo botão **Feedback** do programa, escolhendo o tipo "Erro / bug". Se for algo sério, não publique os detalhes
antes de a correção sair.

---

## English

Radio Chef runs on your PC, with no account and no cloud. This page explains what it accesses, what goes over the
internet, what it never does and how that is checked. All the code is in this repository, so you can check it all here.

### What it accesses on your PC

| What | Why | What happens to it |
|---|---|---|
| **Automobilista 2 telemetry** (shared memory) | Fuel, tyres, position, flags... | Read only. The program changes nothing in the game. |
| **Microphone** | Understanding voice commands ("Radio Chef, fuel") | Recognition runs on your PC (Vosk), offline. Audio is **never recorded** to a file or sent anywhere. |
| **Audio from call apps** (Discord and similar) | Knowing when someone is talking, so the radio waits | It only measures whether there is a voice. Nothing is recorded or sent. |
| **Game screen** | Reading text the game doesn't send through telemetry: lobby rules, track limits warning, tyre colour on the HUD | Read with Windows' own offline OCR. Only the text or colour is kept. **The image is never saved.** |
| **Files** | Keeping your races, charts and settings | Only in the program's own folders, on your PC. Delete them whenever you like (Settings → Storage). |

### What goes over the internet

Only four things, and none of them carries your race data:

1. **Updates.** The program asks GitHub whether there is a new version and downloads the installer from there. It sends
   nothing about you. The installer only runs if it carries Radio Chef's **digital signature** (Ed25519) and its
   SHA-256 and size match; a tampered file is deleted. You can turn off automatic install in Settings (it then only tells
   you a new version is out).
2. **Feedback**, only when you click **Send**. It sends what you wrote, your contact (if you add one), version and
   language. The technical diagnostics only go if you tick the box, and you see beforehand what goes. They go **cleaned**:
   no Windows user folder and no e-mail. **Images** only go if you paste or attach them (up to 3, shrunk first), and
   you see a thumbnail of each one before sending. Sending goes through an intermediary service that opens a ticket for the
   developer; the program holds no password or key.
3. **A new track map**, only when you click **Send this track**. It sends the track outline, the corners and the names
   you type. No name, contact, lap time, car or race.

4. **Counting computers**, at most once a day, with the program installed. It sends three things: a random number drawn on
   your computer, the version and whether it came from the Microsoft Store or the website. The first and last day of use of
   each number are kept. No name, e-mail, race or setting is sent, and the IP is not stored. To turn it off: Settings,
   System, "Count this computer". The code is in `radiochefe/uso.py`.

No ads and no account.

### What it never does

- It never asks for **administrator** rights to install or run.
- It opens no **network port**, not even on your own PC.
- It never **simulates key presses** or clicks for you.
- It never **records audio** or **saves screen images**.
- It reads no files outside its own folders.

### How this is checked

Every version goes through automatic security tests before release, alongside the regular test suite:

- **Bandit**: looks for unsafe patterns in the Python code.
- **pip-audit** and **npm audit**: look for known flaws in the libraries used.
- **Gitleaks**: looks for passwords, tokens and keys in the history.
- Our own tests that fail if the program starts opening ports, recording audio, saving screen images, simulating keys,
  asking for administrator rights or going online outside the four exceptions above.

The last full security and privacy audit was in November 2026. The issues found were fixed before the program was
published.

### Checking your download

The [Microsoft Store](https://apps.microsoft.com/detail/9MXGZ9KZL4V8) version is signed by Microsoft after its review; Windows checks the signature by
itself. The direct download has no paid certificate: check it with the SHA-256 below. It is the same program either way.

Every version in [Releases](https://github.com/radiochefe/radio-chefe/releases) includes `SHA256SUMS.txt`. In
PowerShell, compare it with the file you downloaded:

```powershell
Get-FileHash .\RadioChefe-Setup.exe -Algorithm SHA256
```

Windows may show "Windows protected your PC" because the program is new and has no paid certificate. That doesn't mean
it has a virus: it's the usual warning for new programs. If it says "Smart App Control blocked", install from the
Microsoft Store.

### Found a security problem?

Send it through the program's **Feedback** button, choosing the "Bug" type. If it's serious, please don't publish
the details before the fix is out.
