from __future__ import annotations

import argparse
import ctypes
import logging
import sys
import time
from pathlib import Path

from radiochefe import __version__, idioma
from radiochefe.adapters import get_converter
from radiochefe.config.rules import load_rules
from radiochefe.config.settings import load_settings
from radiochefe.core.log import LiveLog, setup_logging
from radiochefe.engine import Engine
from radiochefe.idioma import L
from radiochefe.speech_out.speaker import Speaker
from radiochefe.telemetry.model import SessionPhase
from radiochefe.telemetry.replay import ReplaySource, iter_frames, read_header

log = logging.getLogger("radiochefe")


def baixar_prioridade() -> None:
    BELOW_NORMAL_PRIORITY_CLASS = 0x4000
    try:
        ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), BELOW_NORMAL_PRIORITY_CLASS)
    except (AttributeError, OSError):
        pass


def mmss(t: float) -> str:
    m, s = divmod(max(t, 0), 60)
    return f"{int(m):02d}:{int(s):02d}"


def mostrar(t: float, msg) -> None:
    print(f"[{mmss(t)}] RÁDIO ({msg.priority.name.lower()}): {msg.text}", flush=True)


def ligar_calls(settings, engine: Engine, speaker: Speaker):
    try:
        from radiochefe.ambient.voice_activity import VoiceActivity
        from radiochefe.ambient.voice_apps import DEFAULT_APPS

        activity = VoiceActivity(settings.apps_de_voz or DEFAULT_APPS)
        activity.wait_friends = settings.esperar_call
        activity.radio_speaking = lambda: speaker.busy(time.perf_counter())
        activity.start()
        engine.voice_activity = activity
        print("Calls: ele espera ninguém estar falando (você ou amigos no Discord, navegador...) e se cala se alguém falar.")
        return activity
    except Exception as e:  # noqa: BLE001 - sem isso o rádio segue, só não percebe as calls
        print(f"Detecção de calls desligada (erro: {e}).")
        return None


def ligar_ponte(settings):
    if not settings.ponte_call:
        return None
    try:
        from radiochefe.ambient.mic_bridge import MicBridge

        bridge = MicBridge.create(settings.microfone)
    except Exception as e:  # noqa: BLE001
        print(f"Ponte da call desligada (erro: {e}).")
        return None
    if bridge is None:
        if settings.botao_mute_call:
            print("Botão de mute da call: instale o VB-CABLE (gratuito) para ele funcionar. "
                  "Passo a passo no site do Rádio Chefe.")
        return None
    try:
        aberta = bridge.start()
    except Exception as e:  # noqa: BLE001 - a ponte nunca derruba o rádio
        aberta, bridge.error = False, str(e)
    if not aberta:
        print(f"Ponte da call não abriu: {bridge.error}")
        return None
    print("Ponte da call ligada: na call (liga/Discord) o microfone deve ser \"CABLE Output\".")
    return bridge


PROBLEMAS_MICROFONE = {
    "sem_microfone": lambda: L(
        "Nenhum microfone abriu: o rádio segue falando, mas não ouve comandos. Confira se o microfone aparece no "
        "Windows (Configurações > Sistema > Som > Entrada). Assim que ele aparecer, o rádio volta a ouvir sozinho.",
        "No microphone could be opened: the radio keeps talking but can't hear commands. Check the microphone shows "
        "up in Windows (Settings > System > Sound > Input). As soon as it does, the radio starts listening by itself."),
    "caiu": lambda: L(
        "O microfone parou de mandar som (cabo solto ou fone sem bateria?). O rádio continua falando e volta a ouvir "
        "sozinho quando ele voltar.",
        "The microphone stopped sending sound (loose cable or empty battery?). The radio keeps talking and will listen "
        "again by itself when it's back."),
    "voltou": lambda: L("Microfone de volta: pode falar com o rádio.", "Microphone back: you can talk to the radio."),
    "silencio": lambda: L(
        "O microfone abriu, mas não chega som nenhum. No Windows: Configurações > Privacidade e segurança > "
        "Microfone > ligue \"Permitir que aplicativos da área de trabalho acessem o microfone\".",
        "The microphone opened but no sound comes in. In Windows: Settings > Privacy & security > Microphone > "
        "turn on \"Let desktop apps access your microphone\"."),
}


FREANDO = 0.03
PILOTO_FALOU_S = 4.0


def ligar_escuta(settings,engine: Engine, speaker: Speaker, live: LiveLog, activity=None, bridge=None):
    try:
        from radiochefe.speech_in.commands import CommandSet
        from radiochefe.speech_in.controles import Botao, nome_do_botao
        from radiochefe.speech_in.listener import VoiceListener

        commands = CommandSet()
        for problema in commands.problems:
            print(f"Aviso nos comandos de voz: {problema}")

        def ouviu(texto, intent):
            alvo = f" -> {intent.name}" + (f" ({intent.number})" if intent and intent.number else "") if intent else ""
            print(f"[você] {texto}{alvo}", flush=True)
            live.write("ouviu", texto, comando=intent.name if intent else None)

        def escutando():
            print("[ouvindo...]", flush=True)
            speaker.beep_listen()

        wheel = Botao(settings.botao_volante) if settings.botao_volante else None
        mute_button = Botao(settings.botao_mute_call) if settings.botao_mute_call and bridge else None

        def mudou_mute(mutado):
            print("[call mutada: só o Rádio Chefe te ouve]" if mutado else "[call desmutada]", flush=True)
            live.write("call", L("mutada", "muted") if mutado else L("desmutada", "unmuted"))
            if not mutado:
                speaker.beep_unmuted()

        listener = VoiceListener(commands, engine.submit_intent, lambda: engine.recently_spoke(time.perf_counter()),
                                 escutando, ouviu, device=settings.microfone, wheel=wheel,
                                 on_audio=activity.feed_mic if activity is not None else None,
                                 mute_button=mute_button, call_mute=bridge if mute_button else None,
                                 on_mute_change=mudou_mute)
        listener.on_reload = lambda: live.write("sistema", L("Comandos de voz atualizados: já valem os novos",
                                                             "Voice commands updated: the new ones work now"))
        engine.on_pilotos = listener.set_pilotos

        def problema_no_microfone(tipo: str) -> None:
            msg = PROBLEMAS_MICROFONE[tipo]()
            print(f"[microfone] {msg}", flush=True)
            live.write("sistema", msg)
            if tipo == "voltou" and bridge:
                bridge.religar(settings.microfone)

        listener.on_problema = problema_no_microfone
        listener.reabrir_som = speaker.reabrir
        listener.on_botao = engine.botao_apertado
        listener.tocando = lambda: speaker.playing is not None and speaker.busy(time.perf_counter())
        listener.soando = lambda: engine.soando(time.perf_counter())
        if activity is not None:
            listener.piloto_falou = lambda: activity.piloto_falou(PILOTO_FALOU_S)
        limpar_microfone(listener)
        listener.start()
        botao = f" ou aperte {nome_do_botao(settings.botao_volante)}" if wheel else ""
        print(f"Escuta ligada: diga \"Rádio Chefe\"{botao} e o assunto (ex.: \"Rádio Chefe, combustível\").")
        if mute_button:
            print(f"{nome_do_botao(settings.botao_mute_call)}: fala só com o Rádio Chefe (a call não te ouve até"
                  " ele responder).")
        return listener
    except FileNotFoundError as e:
        print(f"Escuta desligada: {e}")
    except Exception as e:  # noqa: BLE001 - sem escuta o rádio continua funcionando
        print(f"Escuta desligada (erro: {e}). O Rádio Chefe continua falando normalmente.")
    return None


def limpar_microfone(listener) -> None:
    from radiochefe.core.process_watcher import GAMES
    from radiochefe.speech_in.limpar import Limpador, SomDoJogo

    limpador = Limpador()
    listener.limpar = limpador.limpar
    listener.som_do_jogo = SomDoJogo(GAMES["ams2"]["processos"], limpador.jogo)
    listener.som_do_jogo.start()


def ligar_leitura_do_limite(engine: Engine, live: LiveLog) -> None:
    from radiochefe.vision.tl_reader import TrackLimitReader

    def leu(limite: int, texto: str) -> None:
        if engine.ctx.track_limit_max != limite:
            engine.ctx.track_limit_max = limite
            msg = L(f"Limite de pista lido na tela: {limite} avisos", f"Track limits read on screen: {limite} warnings") + (
                f" (“{texto}”)" if texto else "")
            print(f"[regras] {msg}", flush=True)
            live.write("regras", msg)

    def punido(segundos: float) -> None:
        if not engine.pit_assist.valor_na_tela(engine.ctx, segundos):
            engine.flags.pena_lida = segundos
        msg = L(f"Punição lida na tela: {segundos:.0f} segundos", f"Penalty read on screen: {segundos:.0f} seconds")
        print(f"[regras] {msg}", flush=True)
        live.write("regras", msg)

    leitor = TrackLimitReader(("AMS2AVX.exe", "AMS2.exe"), leu, on_penalty=punido)
    engine.on_track_limit = leitor.start
    engine.flags.wait_limit_s = 1.8
    ligar_leitura_da_punicao_na_pista(engine, live, lambda: leitor.start(99))


def ligar_leitura_da_punicao_na_pista(engine: Engine, live: LiveLog, aviso_na_tela) -> None:
    from radiochefe.vision.penalty_tag import ENTRADA_S, EXCESSO_S, PenaltyTagReader

    leitor, box = PenaltyTagReader(("AMS2AVX.exe", "AMS2.exe")), engine.pit_assist

    def nome() -> str:
        return engine.ctx.my_name or (engine.ctx.player.name if engine.ctx.player else "")

    def anotar(quando: str, vista: bool | None, letras: str | None) -> None:
        o_que = {True: f"vermelho ao lado do nome ({letras or '?'})", False: "sem vermelho", None: "nome não achado"}[vista]
        live.write("regras", f"tabela de posições, {quando}: {o_que}")

    def na_entrada(vista, letras) -> None:
        box.olhou_na_entrada(engine.ctx, vista)
        anotar("ao entrar no box", vista, letras)

    def depois(vista, letras) -> None:
        box.tabela_vista = (vista, letras)
        anotar("depois do excesso no box", vista, letras)

    def excesso() -> None:
        aviso_na_tela()
        leitor.start(nome(), EXCESSO_S, depois)

    box.on_excesso = excesso
    box.on_entrada = lambda: leitor.start(nome(), ENTRADA_S, na_entrada)


def ligar_leitura_do_limite_do_pit(engine: Engine, live: LiveLog) -> None:
    from radiochefe.vision.pit_limit_reader import PitLimitReader

    def leu(limite: int) -> None:
        if engine.ctx.session_rules.pit_speed_kmh != limite:
            engine.ctx.session_rules.pit_speed_kmh = limite
            engine.pit_assist.limite_aprendido[engine.ctx.frame.session.track_id] = limite
            msg = L(f"Limite do pit lido na tela: {limite} km/h", f"Pit speed limit read on screen: {limite} km/h")
            print(f"[regras] {msg}", flush=True)
            live.write("regras", msg)

    leitor = PitLimitReader(("AMS2AVX.exe", "AMS2.exe"), leu)
    engine.on_pit_entered = leitor.start


def ligar_leitura_das_punicoes(engine: Engine, live: LiveLog, watcher) -> None:
    from radiochefe.telemetry.model import SessionKind
    from radiochefe.vision.results_reader import ler_punicoes

    def tela(img, linhas) -> None:
        ctx = engine.ctx
        f, p = ctx.frame, ctx.player
        if f is None or p is None or f.session.kind is not SessionKind.RACE or not f.menu_open:
            return
        eu = ctx.my_name or p.name
        for nome, s in ler_punicoes(img, linhas, {c.name for c in f.cars if c.name}).items():
            if (ctx.time_penalty_s if nome == eu else ctx.penalties.get(nome)) == s:
                continue
            if nome == eu:
                ctx.time_penalty_s = s
            else:
                ctx.penalties[nome] = s
            msg = L(f"Punição na tabela do jogo: {nome}, {s:g} s", f"Penalty in the game's table: {nome}, {s:g} s")
            print(f"[regras] {msg}", flush=True)
            live.write("regras", msg)

    watcher.on_tela = tela


def ligar_leitura_da_hud(engine: Engine, live: LiveLog):
    from radiochefe.vision.tyre_hud import TyreHudWatcher

    ultimo = [""]

    def na_pista() -> bool:
        f = engine.ctx.frame
        return not engine.in_menu and f is not None and f.in_car

    def cores(matizes) -> None:
        engine.tyres.cor_nova = matizes
        f, estado = engine.ctx.frame, engine.tyres.temp_state(engine.ctx)
        if f is not None and estado != ultimo[0]:
            ultimo[0] = estado
            live.write("hud", f"{estado or '?'}: " + ", ".join(
                f"{m:.0f}/{t.temp_c or 0:.0f}°" for m, t in zip(matizes, f.car.tyres, strict=False)))

    def achou(hud, custo: float) -> None:
        msg = L(f"HUD dos pneus achada na tela ({hud.modelo}), busca de {custo * 1000:.0f} ms",
                f"Tyre HUD found on screen ({hud.modelo}), search took {custo * 1000:.0f} ms")
        print(f"[hud] {msg}", flush=True)
        live.write("hud", msg)

    def com_dano() -> bool:
        f = engine.ctx.frame
        return f is not None and (f.car.damage.aero or 0.0) > 0.0

    asas_antes: list[tuple[int, ...]] = [()]

    def asas(matizes, numeros) -> None:
        f = engine.ctx.frame
        if f is None:
            return
        engine.ctx.asas_hud = (f.t, matizes)
        engine.ctx.asas_numeros = (f.t, numeros) if numeros is not None else None
        aero = f.car.damage.aero or 0.0
        agora = (round(aero * 100), *(round(m / 10) for m in matizes))
        if aero > 0 and agora != asas_antes[0]:
            asas_antes[0] = agora
            lido = f", lido {numeros[0].argmax()}/{numeros[1].argmax()}" if numeros is not None else ""
            live.write("hud", f"asas {matizes[0]:.0f}/{matizes[1]:.0f}, carroceria {aero * 100:.0f}%{lido}")

    vigia = TyreHudWatcher(("AMS2AVX.exe", "AMS2.exe"), na_pista, cores, achou, asas, com_dano)
    vigia.start()
    return vigia


def ligar_leitura_de_regras(engine: Engine, live: LiveLog):
    try:
        from radiochefe.vision.rules_watcher import RulesWatcher
    except ImportError as e:
        print(f"Leitura das regras da tela desligada (falta biblioteca: {e}).")
        return None

    def regras_lidas(rules):
        antes = engine.ctx.session_rules
        engine.apply_rules(rules)
        novos = {k: v for k, v in vars(rules).items() if k != "raw" and v is not None and getattr(antes, k) != v}
        if novos:
            texto = ", ".join(f"{k}={v}" for k, v in novos.items())
            print(f"[regras lidas da tela] {texto}", flush=True)
            live.write("regras", texto)

    def nova_configuracao(campos):
        texto = L(f"outra configuração na tela ({', '.join(campos)} mudou): regras anteriores descartadas",
                  f"different settings on screen ({', '.join(campos)} changed): previous rules discarded")
        print(f"[regras] {texto}", flush=True)
        live.write("regras", texto)

    watcher = RulesWatcher(("AMS2AVX.exe", "AMS2.exe"), lambda: engine.in_menu, regras_lidas, nova_configuracao)
    ligar_leitura_do_limite(engine, live)
    ligar_leitura_do_limite_do_pit(engine, live)
    ligar_leitura_das_punicoes(engine, live, watcher)
    ligar_leitura_da_hud(engine, live)
    engine.rules_watcher = watcher
    watcher.start()
    print("Leitura das regras ligada: deixe a tela de configuração da corrida aberta uns segundos antes de pilotar.")
    return watcher


def rodar_replay_rapido(path: Path, engine: Engine) -> int:
    header = read_header(open(path, "rb"))
    convert = get_converter(header["jogo"])
    t_ini = time.perf_counter()
    n = 0
    for t, raw in iter_frames(path):
        f = convert(raw, t)
        if f is None:
            continue
        n += 1
        msg = engine.tick(f)
        if msg:
            mostrar(t, msg)
    print(f"\n{n} quadros processados em {time.perf_counter() - t_ini:.1f} s; {len(engine.speaker.spoken)} falas.")
    return 0


def freada_de_perto(source, convert, engine: Engine, quando: float) -> None:
    time.sleep(max(0.0, quando - time.perf_counter()))
    try:
        raw = source.read_raw()
        f = convert(raw, time.perf_counter()) if raw is not None else None
        if f is not None:
            engine.report.freada_de_perto(f)
    except Exception:  # noqa: BLE001 - é um extra: nunca atrapalha o rádio
        engine.registrar_erro("leitura extra da freada (o rádio segue)")


def rodar_fonte(source, convert, engine: Engine, hz: int, relogio_da_fonte: bool, gravador=None,
                vigia=None, parar=None, status=None) -> int:
    periodo = 1.0 / hz
    try:
        while True:
            t0 = time.perf_counter()
            if parar is not None and parar():
                print("Desligado pelo painel. Até a próxima!", flush=True)
                log.info("Rádio desligado: %s", getattr(parar, "motivo", "") or "pedido do painel")
                return 0
            if vigia is not None and vigia.closed():
                return 2
            raw = source.read_raw()
            t = source.position_s if relogio_da_fonte else t0
            f = convert(raw, t) if raw is not None else None
            if gravador is not None and raw is not None:
                try:
                    gravador.feed(raw, f, t0)
                except Exception:  # noqa: BLE001 - gravação nunca derruba o rádio
                    log.exception("Erro na gravação")
            engine.in_menu = f is None or f.session.phase is SessionPhase.MENU or f.menu_open
            try:
                msg = engine.tick(f) if f is not None else engine.idle(t)
            except Exception:  # noqa: BLE001 - ao vivo, um erro num quadro não desliga o rádio (Guaporé, 2026-12-01)
                if relogio_da_fonte:
                    raise
                engine.registrar_erro("quadro da telemetria (o rádio segue)")
                msg = None
            if msg:
                mostrar(t, msg)
            if status is not None:
                status(engine)
            if getattr(source, "finished", False):
                print("Fim da gravação.")
                time.sleep(3)
                return 0
            if not relogio_da_fonte and f is not None and (f.car.brake or 0.0) > FREANDO:
                freada_de_perto(source, convert, engine, t0 + periodo / 2)
            time.sleep(max(0.0, periodo - (time.perf_counter() - t0)))
    except KeyboardInterrupt:
        print("\nAté a próxima!")
        return 0


def falar_sem_jogo(engine: Engine) -> None:
    agora = time.perf_counter()
    try:
        msg = engine.idle(agora)
    except Exception:  # noqa: BLE001 - nunca derruba o rádio esperando o jogo
        engine.registrar_erro("esperando o jogo")
        return
    if msg:
        mostrar(agora, msg)


def anunciar(engine: Engine, frase: str):
    from radiochefe.speech_out.message import Message, Priority

    texto = engine.phrases.montar(frase)
    if not texto:
        return None
    return Message(key=f"sistema.{frase}", text=texto, priority=Priority.ALTA, level=1, created=time.perf_counter(),
                   ttl=20, post_race_ok=True)


def despedir(engine: Engine, speaker: Speaker, espera_s: float = 6.0) -> None:
    msg = anunciar(engine, "radio_desligando")
    if msg is None or not engine.talking_enabled:
        return
    try:
        speaker.stop()
        speaker.speak(msg, time.perf_counter())
        engine.live.write("falou", msg.text, chave=msg.key)
        fim = time.perf_counter() + espera_s
        while speaker.busy(time.perf_counter()) and time.perf_counter() < fim:
            time.sleep(0.05)
    except Exception:  # noqa: BLE001 - a despedida nunca impede o rádio de fechar
        log.exception("Não consegui falar a despedida")


def rodar_ao_vivo(settings, engine: Engine, live, tray=None) -> int:
    from radiochefe.adapters.ams2.enums import SHARED_MEMORY_VERSION
    from radiochefe.adapters.ams2.reader import AMS2SharedMemoryReader
    from radiochefe.adapters.ams2.shared_memory import SEQUENCE_OFFSET, SHARED_MEMORY_SIZE
    from radiochefe.core.control import StopRequest
    from radiochefe.core.process_watcher import GameWatcher, game_running, launch_game
    from radiochefe.core.status import StatusWriter
    from radiochefe.telemetry.session_recorder import SessionRecorder

    parar = StopRequest()
    status = StatusWriter()

    def estado(texto: str, tipo: str = "estado") -> None:
        print(texto, flush=True)
        live.write(tipo, texto)
        if tray is not None and tipo == "estado":
            tray.status(texto)

    if settings.abrir_jogo and not game_running("ams2"):
        estado(L("Abrindo o AMS2 pelo Steam...", "Opening AMS2 through Steam...") if launch_game("ams2")
               else L("Não consegui abrir o AMS2 pelo Steam.", "Couldn't open AMS2 through Steam."),
               "sistema")
    regras_ligadas = False
    try:
        while True:
            reader = AMS2SharedMemoryReader()
            estado(L("Esperando o AMS2", "Waiting for AMS2"))
            engine.jogo_aberto = False
            while not reader.open():
                for _ in range(6):
                    if parar():
                        estado(L("Desligado pelo painel", "Turned off from the panel"), "sistema")
                        log.info("Rádio desligado: %s", parar.motivo)
                        return 0
                    falar_sem_jogo(engine)
                    time.sleep(0.5)
            engine.jogo_aberto = True
            estado(L("AMS2 encontrado: rádio ligado", "AMS2 found: radio on"))
            if settings.ler_tela and not regras_ligadas:
                ligar_leitura_de_regras(engine, live)
                regras_ligadas = True
            gravador = None
            if settings.gravar:
                gravador = SessionRecorder("ams2", SHARED_MEMORY_SIZE, SEQUENCE_OFFSET,
                                           extra={"versao_struct": SHARED_MEMORY_VERSION}, hz=settings.telemetria_hz,
                                           on_event=lambda txt: estado(txt[0].upper() + txt[1:], "gravador"))
            try:
                code = rodar_fonte(reader, get_converter("ams2"), engine, settings.telemetria_hz,
                                   relogio_da_fonte=False, gravador=gravador, vigia=GameWatcher("ams2"),
                                   parar=parar, status=status)
            finally:
                if gravador is not None:
                    gravador.close()
                engine.report.save(engine.speaker.spoken)
                reader.close()
                status.clear()
            if code != 2:
                return code
            estado(L("AMS2 fechado", "AMS2 closed") + (L(". Até a próxima!", ". See you next time!") if settings.fechar_com_o_jogo
                                                       else ""), "sistema")
            if settings.fechar_com_o_jogo:
                return 0
    except KeyboardInterrupt:
        print("\nAté a próxima!")
        return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m radiochefe", description="Rádio Chefe — engenheiro de corrida por voz")
    ap.add_argument("--replay", type=Path, help="reproduz uma gravação .rcrec em vez do jogo ao vivo")
    ap.add_argument("--velocidade", type=float, default=1.0, help="velocidade do replay (0 = o mais rápido, só com --mudo)")
    ap.add_argument("--inicio", type=float, default=0.0, help="segundos desde o começo da gravação")
    ap.add_argument("--mudo", action="store_true", help="não fala: só mostra o que falaria")
    ap.add_argument("--sem-microfone", action="store_true", help="não escuta comandos de voz")
    ap.add_argument("--verbose", action="store_true")
    args = ap.parse_args(argv)

    setup_logging(args.verbose)
    settings = load_settings()
    idioma.definir(settings.idioma)
    if settings.modo == "desligado":
        print("Modo 'desligado' em user/settings.yaml. Nada a fazer.")
        return 0
    baixar_prioridade()
    print(f"Rádio Chefe {__version__} | modo: {settings.modo} | nível de fala: {settings.nivel_fala}"
          f" | voz: {settings.voz_atual}{' (mudo)' if args.mudo else ''}")

    jogo = read_header(open(args.replay, "rb"))["jogo"] if args.replay else "ams2"
    rules = load_rules(jogo)
    speaker = Speaker(settings.voz_atual, settings.velocidade_voz, settings.volume, settings.efeito_radio,
                      mute=args.mudo or settings.modo != "completo", saida=settings.alto_falante)
    speaker.warmup()
    live = LiveLog(enabled=args.replay is None)
    if speaker.erro:
        print(f"Sem voz, o rádio segue calado: {speaker.erro}", flush=True)
        live.write("sistema", L("Sem voz ou sem saída de áudio: o rádio segue calado, gravando a corrida",
                                "No voice or no audio output: the radio stays quiet, recording the race"))
    engine = Engine(settings, rules, speaker, live_log=live,
                    report_path=Path("data/radiochefe.db") if args.replay is None else None)
    if args.replay is None:
        engine.ctx.load_learned(Path("data/aprendido") / jogo / "paradas.json")

    def pista_mapeada(track):
        engine.guided.forget_track(track.track_id)
        texto = L(f"Mapeei {len(track.corners)} curvas em {track.circuito} (rascunho; confira os nomes)",
                  f"Mapped {len(track.corners)} corners at {track.circuito} (draft; check the names)")
        print(f"[pista] {texto}", flush=True)
        live.write("pista", texto)
        engine.guardar_treino_aberto()

    engine.mapper.on_mapped = pista_mapeada
    activity = None
    if settings.calls and not args.mudo and not args.sem_microfone:
        activity = ligar_calls(settings, engine, speaker)
    bridge = ligar_ponte(settings) if not args.mudo and not args.sem_microfone else None
    listener = None
    tray = None
    if settings.escuta and not args.mudo and not args.sem_microfone:
        listener = ligar_escuta(settings, engine, speaker, live, activity, bridge)
    try:
        if args.replay:
            if args.mudo and args.velocidade == 0:
                return rodar_replay_rapido(args.replay, engine)
            src = ReplaySource(args.replay, speed=args.velocidade or 1.0)
            if not src.open():
                print(f"Gravação não encontrada: {args.replay}")
                return 1
            if args.inicio:
                src.seek(args.inicio)
            print(f"Reproduzindo {args.replay.name} a {src.speed}x. Ctrl+C para parar.")
            return rodar_fonte(src, get_converter(src.game), engine, settings.telemetria_hz, relogio_da_fonte=True)

        if settings.bandeja:
            from radiochefe.core.tray import Tray

            tray = Tray(engine)
            if not tray.start():
                tray = None
        from radiochefe.core import control

        control.write_pid()
        live.write("radio", "ligado", voz=settings.voz_atual, nivel=settings.nivel_fala)
        ola = anunciar(engine, "radio_ligado")
        if ola is not None:
            engine.scheduler.submit(ola)
        try:
            return rodar_ao_vivo(settings, engine, live, tray)
        except KeyboardInterrupt:
            log.info("Rádio desligado: Sair (ícone da bandeja) ou Ctrl+C")
            raise
        except Exception:
            log.exception("O rádio fechou por um erro")
            live.write("sistema", L("O rádio fechou por um erro (detalhes em data/logs/radiochefe.log)",
                                    "The radio closed because of an error (details in data/logs/radiochefe.log)"))
            raise
        finally:
            despedir(engine, speaker)
            live.write("radio", "desligado")
            control.clear_pid()
    finally:
        if tray is not None:
            tray.stop()
        if listener is not None:
            listener.stop()
            if (som := getattr(listener, "som_do_jogo", None)) is not None:
                som.stop()
        if activity is not None:
            activity.stop()
        if bridge is not None:
            bridge.stop()
        engine.close()
        speaker.close()
        live.close()


if __name__ == "__main__":
    sys.exit(main())
