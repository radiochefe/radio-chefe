from __future__ import annotations

from dataclasses import dataclass

from radiochefe.idioma import L
from radiochefe.speech_out import numeros as N
from radiochefe.state.race_context import RaceContext
from radiochefe.telemetry.model import SessionKind

SINCRONIZADO = -1
SECA_PLANO_S = 900.0
DE_NOVO_S, DE_NOVO_VOLTAS = 600.0, 6
SECA_S = 300.0
CHOVE = {"chuva_fina", "chuva", "temporal", "tempestade", "neblina_chuva", "neblina_pesada_chuva"}
MOLHA = CHOVE - {"chuva_fina", "neblina_chuva"}
SECOS = {"claro", "levemente_nublado", "parcialmente_nublado", "totalmente_nublado", "encoberto", "enevoado"}
NOMES = {
    "claro": ("tempo seco", "dry"),
    "chuva_fina": ("chuva fina", "light rain"),
    "chuva": ("chuva", "rain"),
    "temporal": ("tempestade", "storm"),
    "tempestade": ("tempestade", "thunderstorm"),
    "neblina": ("neblina", "fog"),
    "neblina_chuva": ("neblina com chuva", "fog with rain"),
    "neblina_pesada": ("neblina pesada", "heavy fog"),
    "neblina_pesada_chuva": ("neblina pesada com chuva", "heavy fog with rain"),
    "aleatorio": ("um clima aleatório", "random weather"),
}


@dataclass
class Passo:
    clima: str
    em_s: float | None = None
    volta: int | None = None


FORCA = {"chuva_fina": 1, "chuva": 2, "temporal": 3, "tempestade": 3}
JA_JA_S = 210.0


def nome(clima: str) -> str:
    return L(*NOMES[clima])


def _valem(climas: tuple[str, ...] | None, ritmo: int | None) -> tuple[str, ...]:
    climas = tuple("claro" if c in SECOS else c for c in climas or ())
    return climas[:1] if ritmo == 0 else climas


def _junta(partes: list[str]) -> str:
    return partes[0] if len(partes) == 1 else ", ".join(partes[:-1]) + L(" e ", " and ") + partes[-1]


def plano(ctx: RaceContext) -> list[Passo]:
    from radiochefe.vision.session_rules import parse_duration

    r, s = ctx.session_rules, ctx.frame.session if ctx.frame else None
    climas = _valem(r.race_weather, r.weather_rate)
    if not climas or (len(set(climas)) > 1 and r.time_progression == 0):
        return []
    minutos, voltas, _ = parse_duration(r.duration)
    if s is not None and s.kind is SessionKind.RACE:
        minutos, voltas = s.time_total / 60 if s.time_total else minutos, s.laps_total or voltas
    dur = minutos * 60 if minutos else None
    passos: list[Passo] = []
    for k, clima in enumerate(climas):
        em_s = volta = None
        if k == 0:
            em_s = 0.0
        elif r.weather_rate == SINCRONIZADO and dur:
            em_s = k * dur / len(climas)
        elif r.weather_rate == SINCRONIZADO and voltas:
            volta = max(1, round(k * voltas / len(climas)))
        elif r.weather_rate and r.weather_rate > 0:
            em_s = k * 3600.0 / r.weather_rate
            if dur and em_s >= dur:
                break
        if not passos or passos[-1].clima != clima:
            passos.append(Passo(clima, em_s, volta))
    return passos


def andou_s(ctx: RaceContext) -> float | None:
    f = ctx.frame
    if f is None or f.session.kind is not SessionKind.RACE:
        return None
    s = f.session
    if s.time_total and s.time_remaining is not None:
        return max(s.time_total - s.time_remaining, 0.0)
    return f.t - ctx.race_start_t if ctx.race_start_t is not None else None


def faltam(ctx: RaceContext) -> list[Passo]:
    agora, p = andou_s(ctx), ctx.player
    out = []
    for passo in plano(ctx)[1:]:
        if passo.em_s is not None and agora is not None:
            if passo.em_s > agora:
                out.append(Passo(passo.clima, passo.em_s - agora))
        elif passo.volta is not None and p is not None:
            if passo.volta > (p.laps_completed or 0):
                out.append(passo)
        else:
            return []
    return out


def parte_com_chuva(ctx: RaceContext) -> float:
    from radiochefe.vision.session_rules import parse_duration

    passos, r, s = plano(ctx), ctx.session_rules, ctx.frame.session if ctx.frame else None
    if not any(x.clima in MOLHA for x in passos) or any(x.clima == "aleatorio" for x in passos):
        return 0.0
    minutos, voltas, _ = parse_duration(r.duration)
    na_corrida = s is not None and s.kind is SessionKind.RACE
    if na_corrida and s is not None:
        minutos, voltas = s.time_total / 60 if s.time_total else minutos, s.laps_total or voltas
    if all(x.em_s is not None for x in passos) and minutos:
        inicios = [x.em_s or 0.0 for x in passos]
        fim, agora = minutos * 60.0, (andou_s(ctx) or 0.0)
        if r.weather_rate and r.weather_rate > 0:
            inicios.append(inicios[-1] + 3600.0 / r.weather_rate)
    elif voltas and all(x.volta is not None for x in passos[1:]):
        inicios = [float(x.volta or 0) for x in passos]
        fim, agora = float(voltas), float((ctx.player.laps_completed or 0) if na_corrida and ctx.player else 0)
    else:
        return 0.0
    if fim <= agora:
        return 0.0
    ate = [*inicios[1:], fim]
    if ctx.choveu and passos[0].em_s is not None:
        for k, x in enumerate(passos[:-1]):
            if x.clima in MOLHA and passos[k + 1].clima not in MOLHA:
                ate[k] = min(ate[k] + SECA_S, fim)
                inicios[k + 1] = max(inicios[k + 1], ate[k])
    molha = sum(max(min(b, fim) - max(a, agora), 0.0) for x, a, b in zip(passos, inicios, ate, strict=False) if x.clima in MOLHA)
    return min(molha / (fim - agora), 1.0)


def vem_chuva(ctx: RaceContext) -> bool | None:
    passos = plano(ctx)
    r = ctx.session_rules
    if not passos or any(x.clima == "aleatorio" for x in passos):
        return None
    if not any(x.clima in CHOVE for x in passos):
        return False if not any(c in CHOVE for c in r.race_weather or ()) else None
    if r.weather_rate != SINCRONIZADO or (len(passos) > 1 and passos[1].em_s is None and passos[1].volta is None):
        return None if not any(x.clima in CHOVE for x in faltam(ctx)) else True
    return any(x.clima in CHOVE for x in faltam(ctx))


def so_chuva_fina(ctx: RaceContext) -> bool:
    climas = {x.clima for x in plano(ctx)}
    return bool(climas & CHOVE) and not climas & MOLHA and "aleatorio" not in climas


def clima_mudando(ctx: RaceContext) -> bool:
    f = ctx.frame
    return f is not None and ((f.weather.rain or 0.0) > 0.02 or vem_chuva(ctx) is True or de_pneu_de_chuva(ctx))


def de_pneu_de_chuva(ctx: RaceContext) -> bool:
    from radiochefe.engineer.monitors.weather import pneu_de_chuva

    return ctx.player is not None and pneu_de_chuva(ctx.player.tyre_compound) is True


def chove_de_novo(ctx: RaceContext) -> bool:
    p = ctx.player
    for x in faltam(ctx):
        if x.clima in MOLHA:
            if x.em_s is not None:
                return x.em_s <= DE_NOVO_S
            return x.volta is not None and p is not None and x.volta - (p.laps_completed or 0) <= DE_NOVO_VOLTAS
    return False


def larga_molhada(ctx: RaceContext) -> bool:
    return ctx.session_rules.livetrack == "molhado"


def trocas_de_pneu(ctx: RaceContext) -> list[tuple[str, Passo]]:
    passos = plano(ctx)
    if not passos or any(x.clima == "aleatorio" for x in passos):
        return []
    molhado, out = passos[0].clima in CHOVE, []
    if not molhado and larga_molhada(ctx):
        molhado, passos = True, [passos[0], Passo(passos[0].clima, 0.0), *passos[1:]]
    for k, x in enumerate(passos[1:], 1):
        if x.clima in MOLHA and not molhado:
            molhado = True
            out.append(("chuva", x))
        elif x.clima not in CHOVE and molhado:
            volta = next((y for y in passos[k:] if y.clima in MOLHA), None)
            if volta is not None and volta.em_s is not None and x.em_s is not None and volta.em_s - x.em_s < SECA_PLANO_S:
                continue
            molhado = False
            out.append(("slick", x))
    return out


def texto_da_corrida(ctx: RaceContext) -> str:
    passos = plano(ctx)
    if not passos:
        return ""
    if any(x.clima == "aleatorio" for x in passos):
        return L("Clima aleatório na corrida: pode chover.", "Random weather in the race: it may rain.")
    if len(passos) == 1:
        x = nome(passos[0].clima)
        return L(f"O clima não muda na corrida: {x}.", f"The weather doesn't change in the race: {x}.")
    lista = []
    for i, x in enumerate(passos):
        quando = ""
        if i and x.em_s is not None:
            m = max(1, round(x.em_s / 60))
            unidade = L(" minutos", " minutes") if i == 1 else ""
            quando = L(f" lá pelos {N.extenso(m)}{unidade}", f" at about {N.extenso(m)}{unidade}")
        elif i and x.volta is not None:
            quando = L(f" lá pela volta {N.extenso(x.volta)}", f" around lap {N.extenso(x.volta)}")
        lista.append(nome(x.clima) + quando)
    texto = (L("Na corrida, começa com ", "In the race: ") + lista[0] + L(", depois provavelmente ", ", then probably ")
             + _junta(lista[1:]) + ".")
    if passos[0].clima not in CHOVE and any(x.clima in CHOVE for x in passos) and ctx.session_rules.mandatory_pit:
        texto += L(" Se der, deixa a parada obrigatória para quando chover e já põe o pneu de chuva.",
                   " If you can, save the mandatory stop for the rain and put the wets on then.")
    return texto


def trocas(ctx: RaceContext) -> tuple[Passo | None, Passo | None]:
    passos = plano(ctx)
    if not passos or passos[0].clima in CHOVE or any(x.clima == "aleatorio" for x in passos):
        return None, None
    chuva = next((x for x in passos if x.clima in MOLHA), None)
    if chuva is None or (chuva.em_s is None and chuva.volta is None):
        return None, None
    return chuva, next((x for x in passos[passos.index(chuva):] if x.clima not in CHOVE), None)


def quando(x: Passo) -> str:
    return _quando(x)


def _quando(x: Passo) -> str:
    if x.em_s is not None:
        m = N.extenso(max(1, round(x.em_s / 60)))
        return L(f" lá pelos {m} minutos", f" at about {m} minutes")
    if x.volta is not None:
        return L(f" lá pela volta {N.extenso(x.volta)}", f" around lap {N.extenso(x.volta)}")
    return ""


def estrategia_do_clima(ctx: RaceContext, obrigatoria: bool) -> str:
    passos = plano(ctx)
    if len(passos) < 2 or any(x.clima == "aleatorio" for x in passos):
        return ""
    chove = [x.clima in CHOVE for x in passos]
    if not any(chove) or all(chove):
        return ""
    obrig = L(" Essa troca pode ser a parada obrigatória.", " That change can be the mandatory stop.") if obrigatoria else ""
    fina = all(x.clima == "chuva_fina" for x in passos if x.clima in CHOVE)
    talvez = L(" Chuva fina pode nem molhar a pista: aí dá para seguir de slick.",
               " Light rain may not even wet the track: then you can stay on slicks.") if fina else ""
    if chove[0]:
        seca = next(x for x, c in zip(passos, chove, strict=True) if not c)
        return L("Pelo clima: larga de pneu de chuva e, quando a pista secar, volta para o slick. A chuva deve parar"
                 f"{_quando(seca)}, mas a pista demora para secar.", "Weather-wise: start on wets and go back to slicks when the"
                 f" track dries. The rain should stop{_quando(seca)}, but the track takes a while to dry.") + obrig
    i = chove.index(True)
    if any(not c for c in chove[i:]):
        seca = next(x for x, c in zip(passos[i:], chove[i:], strict=True) if not c)
        return L(f"Pelo clima: larga de slick; se a chuva molhar a pista{_quando(passos[i])}, para e põe pneu de chuva,"
                 " e quando a pista secar, volta para o slick. A chuva deve parar"
                 f"{_quando(seca)}, mas a pista demora para secar.", f"Weather-wise: start on slicks; if the rain wets"
                 f" the track{_quando(passos[i])}, stop for wets, and go back to slicks when it dries. The rain should stop"
                 f"{_quando(seca)}, but the track takes a while to dry.") \
            + obrig + talvez
    return L(f"Pelo clima: larga de slick; se a chuva molhar a pista{_quando(passos[i])}, para e põe pneu de chuva.",
             f"Weather-wise: start on slicks; if the rain wets the track{_quando(passos[i])}, stop for wets.") + obrig + talvez


def chove_ate_o_fim(ctx: RaceContext) -> bool:
    vem, passos = faltam(ctx), plano(ctx)
    if not passos or not (len(passos) == 1 or ctx.session_rules.weather_rate == SINCRONIZADO):
        return False
    if any(x.em_s is None and x.volta is None for x in passos) or ctx.frame is None or (ctx.frame.weather.rain or 0.0) < 0.2:
        return False
    return passos[-1].clima in CHOVE and all(x.clima in CHOVE for x in vem)


def texto_do_que_vem(ctx: RaceContext) -> str:
    vem, passos = faltam(ctx), plano(ctx)
    if not vem:
        sabe = (passos and (len(passos) == 1 or ctx.session_rules.weather_rate == SINCRONIZADO)
                and all(x.em_s is not None or x.volta is not None for x in passos))
        if not sabe or passos[-1].clima == "aleatorio":
            return ""
        x = nome(passos[-1].clima)
        return L(f"Previsão: {x} até o fim.", f"Forecast: {x} to the end.")
    partes, comecou, vai_embora = [], None, False
    for i, x in enumerate(vem):
        j = len(passos) - len(vem) + i - 1
        antes = passos[j].clima if 0 <= j < len(passos) else None
        molhado, agora = antes in CHOVE, x.clima in CHOVE
        if x.clima == "aleatorio":
            partes.append(L("o clima pode mudar", "the weather may change") + _daqui(x))
        elif molhado and not agora:
            vai_embora = True
            fica = round((x.em_s - comecou) / 60) if x.em_s is not None and comecou is not None else None
            if fica is not None and len(vem) == 2:
                uns = L("um minuto", "a minute") if fica <= 1 else L(f"{N.extenso(fica)} minutos", f"{N.extenso(fica)} minutes")
                partes.append(L(f"mas ela não fica muito tempo, uns {uns}", f"but it won't stay long, about {uns}") if fica <= 10
                              else L(f"e ela fica uns {uns}", f"and it stays for about {uns}"))
            else:
                partes.append(L("a chuva vai embora" if not i else "vai embora", "the rain clears" if not i else "clears")
                              + _daqui(x))
        elif agora and not molhado and i:
            partes.append(L("a chuva volta", "the rain is back") + _daqui(x))
        elif agora and not molhado and x.em_s is not None and x.em_s <= JA_JA_S:
            partes.append(L(f"já já vem {nome(x.clima)} por aí", f"{nome(x.clima)} is coming any minute now"))
        elif agora and molhado:
            fraca = FORCA.get(x.clima, 2) < FORCA.get(antes, 2)
            partes.append(L("a chuva " if not i else "", "the rain " if not i else "") + (L("diminui", "eases off") if fraca
                          else L("aperta", "gets heavier")) + _daqui(x))
        elif agora:
            partes.append(L(f"vem {nome(x.clima)}", f"{nome(x.clima)} is coming") + _daqui(x))
        else:
            partes.append(nome(x.clima) + _daqui(x))
        if agora and not molhado:
            comecou = x.em_s
    texto = partes[0]
    for k, parte in enumerate(partes[1:], 2):
        ultima = k == len(partes) and not parte.startswith(("mas ", "but ", "e ", "and "))
        texto += (L(" e ", " and ") if ultima else ", ") + parte
    seca = L(" Mesmo quando ela for embora, a pista demora para secar.",
             " Even once it's gone, the track takes a while to dry.") if vai_embora else ""
    return texto[0].upper() + texto[1:] + "." + seca


def _daqui(x: Passo) -> str:
    if x.em_s is None:
        return L(f" lá pela volta {N.extenso(x.volta or 0)}", f" around lap {N.extenso(x.volta or 0)}")
    m = max(1, round(x.em_s / 60))
    return L(" em cerca de um minuto" if m == 1 else f" em uns {N.extenso(m)} minutos",
             " in about a minute" if m == 1 else f" in about {N.extenso(m)} minutes")


def texto_da_sessao(ctx: RaceContext) -> str:
    f, r = ctx.frame, ctx.session_rules
    if f is None or f.session.kind not in (SessionKind.PRACTICE, SessionKind.QUALIFY):
        return ""
    sessoes = [(L("No treino", "In practice"), _valem(r.practice_weather, r.practice_rate))]
    quali = (L("Na classificação", "In qualifying"), _valem(r.quali_weather, r.quali_rate))
    sessoes = [quali] if f.session.kind is SessionKind.QUALIFY else [*sessoes, quali]
    out = []
    for onde, climas in sessoes:
        if not any(c in CHOVE or c == "aleatorio" for c in climas):
            continue
        certo = all(c in CHOVE for c in climas)
        out.append(onde + (L(" vai ter chuva.", " there will be rain.") if certo else L(" pode chover.", " it may rain.")))
    return " ".join(out)
