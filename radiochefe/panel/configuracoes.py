from __future__ import annotations

import json
import re
import threading
import time
from pathlib import Path

import yaml
from pydantic import ValidationError

from radiochefe import idioma
from radiochefe.config.settings import ARQUIVO, MODELO, Settings, so_validas

VOZES = Path("data/models/piper")
GRAVANDO = threading.Lock()

NIVEIS = [(1, "Silêncio (só o urgente)"), (2, "Essencial"), (3, "Normal"), (4, "Detalhado")]
MODOS = [("completo", "Completo (fala e grava)"), ("analise", "Somente análise (grava sem falar)"), ("desligado", "Desligado")]

CAMPOS: list[tuple[str, str, str, str, str, dict]] = [
    ("Você e a voz", "nome", "Seu nome", "Como o engenheiro chama você durante a corrida.", "texto", {}),
    ("Você e a voz", "voz", "Voz do engenheiro", "Use “Ouvir” para comparar as vozes disponíveis.", "voz", {}),
    ("Você e a voz", "velocidade_voz", "Velocidade da fala", "1,00 é a velocidade normal.", "slider",
     {"min": 0.7, "max": 1.5, "passo": 0.05}),
    ("Você e a voz", "volume", "Volume do rádio", "Ajusta apenas o Rádio Chefe, sem alterar o jogo ou a chamada.", "slider",
     {"min": 0.0, "max": 1.0, "passo": 0.05}),
    ("Você e a voz", "alto_falante", "Alto-falante", "Por onde sai a voz do rádio: fone, caixa de som ou monitor.",
     "alto_falante", {}),
    ("Você e a voz", "efeito_radio", "Efeito de rádio", "Bipe no início e no fim e voz com timbre de rádio.", "booleano", {}),
    ("Você e a voz", "nivel_fala", "Quantidade de avisos", "Também pode ser alterada por voz durante a corrida.", "escolha",
     {"opcoes": NIVEIS}),
    ("Escuta e chamadas", "escuta", "Comandos de voz", "Permite que o rádio ouça o seu microfone.", "booleano", {}),
    ("Escuta e chamadas", "microfone", "Microfone", "O microfone do seu headset.", "microfone", {}),
    ("Escuta e chamadas", "botao_volante", "Botão para chamar o rádio", "Substitui dizer “Rádio Chefe”. Clique em “Detectar” e "
     "pressione o botão.", "botao", {}),
    ("Escuta e chamadas", "botao_mute_call", "Botão para falar só com o rádio",
     "Silencia o seu microfone apenas na chamada enquanto você fala com o rádio.", "botao", {}),
    ("Escuta e chamadas", "calls", "Aguardar silêncio para falar", "O rádio não fala enquanto alguém estiver falando.",
     "booleano", {}),
    ("Escuta e chamadas", "esperar_call", "Considerar a voz dos participantes da chamada",
     "Quando desativado, o rádio aguarda apenas a sua voz.", "booleano", {}),
    ("Escuta e chamadas", "falar_por_cima", "Falar por cima em avisos urgentes",
     "Emergências e avisos importantes falam mesmo com alguém falando.", "booleano", {}),
    ("Escuta e chamadas", "ponte_call", "Microfone virtual para chamadas (VB-CABLE)",
     "Encaminha o seu microfone para a chamada através do Rádio Chefe.", "booleano", {}),
    ("Corrida e sistema", "modo", "Modo de funcionamento", "", "escolha", {"opcoes": MODOS}),
    ("Corrida e sistema", "ler_tela", "Ler as regras da sala", "Identifica parada obrigatória, pneus, limite do pit e de "
     "pista na tela de configuração da sala.", "booleano", {}),
    ("Corrida e sistema", "gravar", "Gravar as sessões", "Guarda a corrida inteira, para analisar depois o que o rádio falou.",
     "booleano", {}),
    ("Corrida e sistema", "abrir_jogo", "Abrir o AMS2 ao ligar o rádio", "Inicia o jogo pela Steam.", "booleano", {}),
    ("Corrida e sistema", "fechar_com_o_jogo", "Desligar o rádio ao fechar o jogo", "Quando desativado, o rádio aguarda o "
     "jogo ser aberto novamente.", "booleano", {}),
    ("Corrida e sistema", "bandeja", "Ícone na área de notificação", "Acesso rápido ao rádio ao lado do relógio do Windows.",
     "booleano", {}),
    ("Corrida e sistema", "atualizar_automatico", "Atualizar automaticamente", "Instala a versão mais recente com o rádio "
     "desligado.", "booleano", {}),
    ("Corrida e sistema", "canal_beta", "Receber versões de teste", "Versões novas antes de todo mundo, para testar.",
     "booleano", {}),
    ("Corrida e sistema", "telemetria_hz", "Frequência de leitura do jogo", "Leituras por segundo. O recomendado é 15.", "slider",
     {"min": 10, "max": 20, "passo": 1}),
]

DICAS: dict[str, str] = {
    "voz": "A voz altera apenas o timbre. O conteúdo dos avisos é o mesmo.",
    "velocidade_voz": "Valores maiores deixam os avisos mais curtos; valores menores facilitam a compreensão em "
                      "ambientes com ruído.",
    "volume": "Afeta somente o Rádio Chefe. O volume do jogo e da chamada não é alterado.",
    "efeito_radio": "Quando desativado, a voz é reproduzida sem bipes e sem o efeito de rádio.",
    "nivel_fala": "Silêncio: apenas o urgente (bandeiras, batidas, perigo, combustível no fim e box). Essencial: inclui "
                  "estratégia, pneus, clima e rivais. Normal: inclui tempos de volta, ritmo dos rivais, undercut, "
                  "consistência e previsão da posição. Detalhado: os mesmos, com mais frequência, e todos os outros "
                  "avisos. As respostas aos seus comandos são sempre reproduzidas.",
    "escuta": "Quando desativado, o microfone não é utilizado: os comandos de voz e o botão de chamada deixam de "
              "funcionar. Os avisos continuam normalmente.",
    "alto_falante": "Não muda o som do jogo nem da chamada. De preferência use o fone, também para o jogo: com o som na "
                    "caixa, o microfone pode captar o jogo ou o próprio rádio e atrapalhar os comandos.",
    "microfone": "Selecione o microfone do headset. Não selecione o “CABLE Output”, que é usado apenas pela chamada.",
    "botao_volante": "Compatível com volantes, controles e button boxes. Teclas do teclado não são aceitas, pois o "
                     "Windows não reconhece o teclado como controle de jogo. Sem controle, chame o rádio dizendo "
                     "“Rádio Chefe”.",
    "botao_mute_call": "Compatível com volantes, controles e button boxes (teclado não é aceito). Requer o microfone "
                       "virtual para chamadas ativado e o “CABLE Output” como microfone na chamada.",
    "calls": "O rádio aguarda um momento de silêncio para transmitir. Avisos urgentes são transmitidos imediatamente. "
             "Funciona com Discord, WhatsApp, Teams, Zoom, TeamSpeak e qualquer navegador (Chrome, Edge, Firefox, "
             "Opera, Brave, Vivaldi), e com qualquer outro programa que esteja com o microfone aberto. O áudio é "
             "apenas analisado, nunca gravado.",
    "esperar_call": "Ativado: o rádio aguarda você e os demais participantes ficarem em silêncio. Desativado: aguarda "
                    "apenas você, opção indicada para chamadas com muitas pessoas ou com transmissão ao vivo.",
    "falar_por_cima": "Ativado: emergências (carro rodando à frente, acidente, contagem do box) falam na hora, e avisos "
                      "importantes (dano, box, bandeiras, punição) falam depois de esperar 6 segundos. Todo o resto (ritmo, "
                      "rivais, estratégia) sempre espera o silêncio. Desativado: "
                      "todos aguardam o silêncio; a resposta ao que você perguntou continua não esperando muito.",
    "ponte_call": "O VB-CABLE é um microfone virtual gratuito. Sua voz passa pelo Rádio Chefe antes de chegar à "
                  "chamada, o que permite silenciá-la apenas para os outros participantes. Veja “Como configurar”.",
    "modo": "Completo: transmite os avisos e grava a sessão. Somente análise: grava sem falar, para consultar os "
            "relatórios depois. Desligado: o rádio não atua.",
    "ler_tela": "A leitura ocorre apenas nos menus, nunca durante a pilotagem, e a imagem não é armazenada. Mantenha a "
                "tela de regras aberta por alguns segundos antes de entrar na pista.",
    "gravar": "Grava os dados de telemetria do jogo, sem áudio. O Histórico e as Estatísticas funcionam mesmo desativado. "
              "Ocupa cerca de 25 MB por corrida de 25 minutos.",
    "abrir_jogo": "Ao ligar o rádio, o AMS2 é iniciado pela Steam. Abrir o jogo diretamente não liga o rádio.",
    "fechar_com_o_jogo": "Ativado: o rádio é desligado quando o AMS2 é fechado. Desativado: o rádio permanece "
                         "aguardando o jogo.",
    "atualizar_automatico": "O programa pergunta ao GitHub, uma vez por dia, se há versão mais recente, e baixa fora das "
                            "sessões. Nenhum dado seu é enviado. Instala só com o rádio desligado, e o sininho mostra "
                            "o que mudou. Desativado: o sininho apenas avisa que há versão mais recente.",
    "canal_beta": "As versões de teste podem ter problemas. Use se quiser ajudar a testar antes do lançamento.",
    "bandeja": "Com a janela fechada, o rádio continua disponível ao lado do relógio para alterar a quantidade de "
               "avisos, abrir a janela ou encerrar.",
    "telemetria_hz": "Quantas vezes por segundo o jogo é lido. Valores acima de 15 aumentam o uso do processador sem "
                     "ganho perceptível.",
}


GRUPOS_EN = {"Você e a voz": "You and the voice", "Escuta e chamadas": "Listening and voice calls",
             "Corrida e sistema": "Racing and system"}
NIVEIS_EN = [(1, "Silence (urgent only)"), (2, "Essential"), (3, "Normal"), (4, "Detailed")]
MODOS_EN = [("completo", "Full (talks and records)"), ("analise", "Analysis only (records without talking)"),
            ("desligado", "Off")]
CAMPOS_EN: dict[str, tuple[str, str]] = {
    "nome": ("Your name", "What the engineer calls you during the race."),
    "voz": ("Engineer's voice", "Use “Listen” to compare the available voices."),
    "velocidade_voz": ("Speech speed", "1.00 is normal speed."),
    "volume": ("Radio volume", "Adjusts only Radio Chef, without changing the game or the call."),
    "efeito_radio": ("Radio effect", "Beep at the start and end and a radio-like voice."),
    "nivel_fala": ("Amount of messages", "Can also be changed by voice during the race."),
    "escuta": ("Voice commands", "Lets the radio listen to your microphone."),
    "alto_falante": ("Speaker", "Where the radio's voice comes out: headset, speakers or monitor."),
    "microfone": ("Microphone", "Your headset microphone."),
    "botao_volante": ("Button to call the radio", "Replaces saying “Radio Chef”. Click “Detect” and press the button."),
    "botao_mute_call": ("Button to talk only to the radio",
                        "Mutes your microphone in the call only while you talk to the radio."),
    "calls": ("Wait for silence to talk", "The radio doesn't talk while someone else is talking."),
    "esperar_call": ("Take call participants' voices into account", "When off, the radio waits only for your voice."),
    "falar_por_cima": ("Talk over others for urgent calls",
                       "Emergencies and important messages play even when someone is talking."),
    "ponte_call": ("Virtual microphone for calls (VB-CABLE)", "Routes your microphone to the call through Radio Chef."),
    "modo": ("Operating mode", ""),
    "ler_tela": ("Read the lobby rules", "Detects mandatory pit stops, tyres, pit and track limits on the lobby "
                 "settings screen."),
    "gravar": ("Record sessions", "Keeps the whole race, to review later what the radio said."),
    "abrir_jogo": ("Open AMS2 when turning the radio on", "Starts the game through Steam."),
    "fechar_com_o_jogo": ("Turn the radio off when the game closes", "When off, the radio waits for the game to be "
                          "opened again."),
    "bandeja": ("Notification area icon", "Quick access to the radio next to the Windows clock."),
    "atualizar_automatico": ("Update automatically", "Installs the latest version while the radio is off."),
    "canal_beta": ("Get test versions", "New versions before everyone else, for testing."),
    "telemetria_hz": ("Game reading rate", "Readings per second. 15 is recommended."),
}
DICAS_EN: dict[str, str] = {
    "voz": "The voice only changes the tone. The content of the messages is the same.",
    "velocidade_voz": "Higher values make messages shorter; lower values make them easier to understand in noisy "
                      "places.",
    "volume": "Affects only Radio Chef. The game and call volume are not changed.",
    "efeito_radio": "When off, the voice plays without beeps and without the radio effect.",
    "nivel_fala": "Silence: urgent only (flags, crashes, danger, fuel running out and pit). Essential: adds strategy, "
                  "tyres, weather and rivals. Normal: adds lap times, rivals' pace, undercut, consistency and the position "
                  "forecast. Detailed: the same, more often, plus every other message. Answers to "
                  "your commands always play.",
    "escuta": "When off, the microphone is not used: voice commands and the call button stop working. Messages carry "
              "on as usual.",
    "alto_falante": "Doesn't change the game or call sound. Prefer the headset, for the game too: with sound on speakers, "
                    "the microphone may pick up the game or the radio itself and disturb the commands.",
    "microfone": "Select your headset microphone. Don't select “CABLE Output”, which is used only by the call.",
    "botao_volante": "Works with wheels, controllers and button boxes. Keyboard keys are not accepted, because Windows "
                     "doesn't see the keyboard as a game controller. Without a controller, call the radio by saying "
                     "“Radio Chef”.",
    "botao_mute_call": "Works with wheels, controllers and button boxes (keyboard not accepted). Needs the virtual "
                       "microphone for calls switched on and “CABLE Output” as the microphone in the call.",
    "calls": "The radio waits for a moment of silence to talk. Urgent messages play right away. Works with Discord, "
             "WhatsApp, Teams, Zoom, TeamSpeak and any browser (Chrome, Edge, Firefox, Opera, Brave, Vivaldi), and with "
             "any other program that has the microphone open. The "
             "audio is only analysed, never recorded.",
    "esperar_call": "On: the radio waits for you and the other participants to be silent. Off: waits only for you, "
                    "best for calls with many people or with a live stream.",
    "falar_por_cima": "On: emergencies (car spinning ahead, accident, pit box countdown) play right away, and "
                      "important messages (damage, box, flags, penalties) play after waiting 6 seconds. Everything else "
                      "(pace, rivals, strategy) always waits for silence. Off: they all "
                      "wait for silence; the answer to what you asked still doesn't wait long.",
    "ponte_call": "VB-CABLE is a free virtual microphone. Your voice goes through Radio Chef before reaching the call, "
                  "which lets it be muted for the other participants only. See “How to set it up”.",
    "modo": "Full: plays the messages and records the session. Analysis only: records without talking, to check the "
            "reports later. Off: the radio does nothing.",
    "ler_tela": "Reading happens only in the menus, never while driving, and the image is not stored. Keep the rules "
                "screen open for a few seconds before going on track.",
    "gravar": "Records the game's telemetry data, no audio. History and Statistics work even when off. "
              "Takes about 25 MB per 25-minute race.",
    "abrir_jogo": "When you turn the radio on, AMS2 starts through Steam. Opening the game directly doesn't turn the "
                  "radio on.",
    "fechar_com_o_jogo": "On: the radio turns off when AMS2 closes. Off: the radio keeps waiting for the game.",
    "atualizar_automatico": "Once a day the program asks GitHub whether there is a more recent version, and downloads it "
                            "outside sessions. None of your data is sent. It installs only with the radio off, and "
                            "the bell shows what changed. Off: the bell only tells you a more recent version is out.",
    "canal_beta": "Test versions may have problems. Turn on if you want to help test before release.",
    "bandeja": "With the window closed, the radio stays available next to the clock to change the amount of messages, "
               "open the window or quit.",
    "telemetria_hz": "How many times per second the game is read. Values above 15 use more processor without any "
                     "noticeable gain.",
}
ERROS_EN = {"desconhecida": "Unknown setting: {chave}", "nao_aceito": "Value not accepted: {msg}",
            "sem_controle": "No wheel or controller found (keyboard doesn't work here). Is it plugged into USB?",
            "sem_botao": "No button pressed."}


def _yaml_valor(v) -> str:
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, int | float):
        return str(round(v, 3)) if isinstance(v, float) else str(v)
    s = str(v)
    if re.fullmatch(r"[\w.\- ]+", s, re.UNICODE) and s.strip() == s:
        try:
            if yaml.safe_load(f"x: {s}") == {"x": s}:
                return s
        except yaml.YAMLError:
            pass
    return json.dumps(s, ensure_ascii=False)


def trocar_linha(texto: str, chave: str, valor) -> str:
    novo = _yaml_valor(valor)
    padrao = re.compile(rf"^({re.escape(chave)}:)([ \t]*)([^#\n]*?)([ \t]*)(#.*)?$", re.M)
    m = padrao.search(texto)
    if m is None:
        return texto.rstrip("\n") + f"\n{chave}: {novo}\n"
    antes = len(m.group(1)) + len(m.group(2) or "") + len(m.group(3) or "") + len(m.group(4) or "")
    linha = f"{chave}: {novo}"
    if m.group(5):
        linha = linha.ljust(max(antes, len(linha) + 1)) + m.group(5)
    return texto[:m.start()] + linha + texto[m.end():]


ORDEM_VOZES = ("pt_BR-cadu-medium", "pt_BR-faber-medium", "pt_BR-miro-medium", "pt_BR-helena-medium",
               "en_GB-northern_english_male-medium", "en_US-hfc_male-medium", "en_US-joe-medium", "en_US-ryan-medium",
               "en_GB-cori-medium", "en_US-kristin-medium")


class Configuracoes:
    def __init__(self, path: Path = ARQUIVO, vozes: Path = VOZES) -> None:
        self.path = path
        self.vozes_dir = vozes

    def _texto(self) -> str:
        return self.path.read_text(encoding="utf-8", errors="replace") if self.path.exists() else MODELO

    def _dados(self) -> dict:
        try:
            return so_validas(yaml.safe_load(self._texto()) or {})
        except yaml.YAMLError:
            return {}

    def atuais(self) -> Settings:
        try:
            return Settings(**self._dados())
        except (ValidationError, TypeError):
            return Settings()

    def listar(self) -> dict:
        atual, padrao = self.atuais(), Settings()
        en = atual.idioma == "en"
        campos = []
        for grupo, chave, rotulo, ajuda, tipo, extra in CAMPOS:
            dica = DICAS.get(chave, "")
            if en:
                grupo, (rotulo, ajuda), dica = GRUPOS_EN[grupo], CAMPOS_EN[chave], DICAS_EN.get(chave, "")
                if "opcoes" in extra:
                    extra = {**extra, "opcoes": NIVEIS_EN if chave == "nivel_fala" else MODOS_EN}
            valor, val_padrao = getattr(atual, chave), getattr(padrao, chave)
            if chave == "voz" and en:
                valor, val_padrao = atual.voz_en, padrao.voz_en
            campos.append({"grupo": grupo, "chave": chave, "rotulo": rotulo, "ajuda": ajuda, "tipo": tipo,
                           "valor": valor, "padrao": val_padrao,
                           "dica": dica, **extra})
        prefixo = "en_" if en else "pt_BR-"
        vozes = [v for v in self.vozes() if v.startswith(prefixo)]
        return {"campos": campos, "vozes": vozes, "grupos": list(dict.fromkeys(c["grupo"] for c in campos))}

    def _erro(self, codigo: str, pt: str, **vars) -> str:
        return (ERROS_EN[codigo] if self.atuais().idioma == "en" else pt).format(**vars)

    def salvar(self, chave: str, valor) -> dict:
        with GRAVANDO:
            return self._salvar(chave, valor)

    def _salvar(self, chave: str, valor) -> dict:
        if chave == "voz" and self.atuais().idioma == "en":
            chave = "voz_en"
        if chave not in {c[1] for c in CAMPOS} | {"boas_vindas_feita", "memoria_ok", "tema", "idioma", "voz_en"}:
            return {"ok": False, "erro": self._erro("desconhecida", "Configuração desconhecida: {chave}", chave=chave)}
        dados = self._dados()
        dados[chave] = valor
        try:
            Settings(**dados)
        except ValidationError as e:
            msg = e.errors()[0].get("msg", "valor inválido") if e.errors() else "valor inválido"
            return {"ok": False, "erro": self._erro("nao_aceito", "Valor não aceito: {msg}", msg=msg)}
        texto = trocar_linha(self._texto(), chave, valor)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(texto, encoding="utf-8")
        tmp.replace(self.path)
        if chave == "idioma":
            idioma.definir(valor)
        return {"ok": True, "valor": getattr(self.atuais(), chave)}

    def vozes(self) -> list[str]:
        achadas = sorted(p.name[:-5] for p in self.vozes_dir.glob("*.onnx")) if self.vozes_dir.exists() else []
        return sorted(achadas, key=lambda v: ORDEM_VOZES.index(v) if v in ORDEM_VOZES else len(ORDEM_VOZES))

    @staticmethod
    def microfones() -> list[dict]:
        try:
            import sounddevice as sd

            padrao = sd.default.device[0] if sd.default.device else None
            vistos, out = set(), []
            for i, d in enumerate(sd.query_devices()):
                nome = d["name"].lower()
                falso = "mapeador" in nome or "mapper" in nome or "cable" in nome
                if d["max_input_channels"] <= 0 or d["name"] in vistos or falso:
                    continue
                if sd.query_hostapis(d["hostapi"])["name"] != "MME":
                    continue
                vistos.add(d["name"])
                out.append({"id": d["name"], "nome": d["name"], "padrao": i == padrao})
            return out
        except Exception:  # noqa: BLE001 - sem áudio: só o padrão
            return []

    @staticmethod
    def alto_falantes() -> list[dict]:
        try:
            import sounddevice as sd

            from radiochefe.speech_out.saida import listar

            return listar(sd)
        except Exception:  # noqa: BLE001 - sem áudio: só o padrão
            return []

    def detectar_botao(self, espera_s: float = 8.0) -> dict:
        from radiochefe.speech_in.wheel_button import connected_joysticks, read_buttons

        ids = connected_joysticks()
        if not ids:
            return {"botao": None, "erro": self._erro(
                "sem_controle", "Nenhum volante ou controle encontrado (teclado não serve aqui). Está ligado no USB?")}
        antes = {i: read_buttons(i) or 0 for i in ids}
        fim = time.monotonic() + espera_s
        while time.monotonic() < fim:
            for i in ids:
                mask = read_buttons(i) or 0
                novos = mask & ~antes[i]
                for b in range(32):
                    if novos & (1 << b):
                        return {"botao": b + 1}
                antes[i] = mask
            time.sleep(0.02)
        return {"botao": None, "erro": self._erro("sem_botao", "Nenhum botão apertado.")}

    @staticmethod
    def ouvir_voz(voz: str, velocidade: float = 1.0, volume: float = 0.8, efeito: bool = True,
                  texto: str | None = None, saida: str | None = None) -> dict:
        texto = texto or idioma.L("Rádio Chefe na escuta. Box nesta volta: troca os quatro pneus.",
                                  "Radio check. Box this lap: four new tyres.")
        try:
            return LOCUTOR.falar(voz, float(velocidade), float(volume), bool(efeito), texto, saida)
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "erro": str(e)}

    @staticmethod
    def aquecer_vozes(vozes: list[str], velocidade: float = 1.0) -> None:
        for v in vozes:
            try:
                LOCUTOR.preparar(v, float(velocidade))
            except Exception:  # noqa: BLE001 - só adianta o trabalho; o clique mostra o erro
                pass


class _LocutorDoPainel:

    SOLTAR_EM = 180.0

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._vozes: dict[tuple[str, float], object] = {}
        self._timer: threading.Timer | None = None
        self._atual = None
        self._pedido = 0

    def preparar(self, voz: str, velocidade: float):
        from radiochefe.speech_out.speaker import Speaker

        chave = (voz, velocidade)
        with self._lock:
            sp = self._vozes.get(chave)
            if sp is not None:
                self._adiar_soltura()
                return sp
        sp = Speaker(voz, velocidade)
        if sp.erro:
            return sp
        sp.tts.synth("Rádio pronto.")
        with self._lock:
            if chave in self._vozes:
                sp.close()
            else:
                self._vozes[chave] = sp
            self._adiar_soltura()
            return self._vozes[chave]

    def falar(self, voz: str, velocidade: float, volume: float, efeito: bool, texto: str,
              saida: str | None = None) -> dict:
        from radiochefe.speech_out.message import Message, Priority

        self.parar()
        pedido = self._pedido
        sp = self.preparar(voz, velocidade)
        if sp.erro:
            return {"ok": False, "erro": sp.erro}
        with self._lock:
            if pedido != self._pedido:
                return {"ok": True}
            self._atual, sp.marcar_palavras, sp.palavras = sp, True, []
            sp.set_volume(volume)
            sp.radio = efeito
            sp.usar_saida(saida)
            sp.speak(Message(key="teste.voz", text=texto, priority=Priority.ALTA, level=1, created=0.0, ttl=30),
                     time.perf_counter())
            return {"ok": True}

    def parar(self) -> None:
        with self._lock:
            self._pedido += 1
            self._atual = None
            for sp in self._vozes.values():
                sp.interromper()  # type: ignore[attr-defined]

    def pausar(self, pausar: bool) -> dict:
        with self._lock:
            if self._atual is not None:
                self._atual.player.pausado = bool(pausar)
                self._adiar_soltura()
        return self.estado()

    def estado(self) -> dict:
        with self._lock:
            sp = self._atual
            if sp is None or not sp.busy(0.0):
                return {"fase": "parado"}
            if not sp.player.is_playing:
                return {"fase": "preparando"}
            return {"fase": "pausado" if sp.player.pausado else "falando", "t": round(sp.player.posicao, 2),
                    "palavras": sp.palavras}

    def com_audio_fechado(self, fazer) -> bool:
        with self._lock:
            if any(sp.busy(0.0) for sp in self._vozes.values()):
                return False
            for sp in self._vozes.values():
                sp.player.stop()  # type: ignore[attr-defined]
            return fazer()

    def _adiar_soltura(self) -> None:
        if self._timer:
            self._timer.cancel()
        self._timer = threading.Timer(self.SOLTAR_EM, self.soltar)
        self._timer.daemon = True
        self._timer.start()

    def soltar(self) -> None:
        with self._lock:
            for sp in self._vozes.values():
                sp.close()  # type: ignore[attr-defined]
            self._vozes.clear()
            self._atual = None


LOCUTOR = _LocutorDoPainel()
