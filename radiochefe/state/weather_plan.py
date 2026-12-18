from __future__ import annotations

from dataclasses import dataclass

from radiochefe.idioma import L
from radiochefe.speech_out import numeros as N
from radiochefe.state.race_context import RaceContext
from radiochefe.telemetry.model import SessionKind

SINCRONIZADO = -1
CHOVE = {"chuva_fina", "chuva", "temporal", "tempestade", "neblina_chuva", "neblina_pesada_chuva"}
NOMES = {
    "claro": ("tempo claro", "clear sky"),
    "levemente_nublado": ("poucas nuvens", "light cloud"),
    "parcialmente_nublado": ("parcialmente nublado", "medium cloud"),
    "totalmente_nublado": ("nublado", "heavy cloud"),
    "encoberto": ("encoberto", "overcast"),
    "chuva_fina": ("chuva fina", "light rain"),
    "chuva": ("chuva", "rain"),
    "temporal": ("temporal", "storm"),
    "tempestade": ("tempestade com raios", "thunderstorm"),
    "neblina": ("neblina", "fog"),
    "neblina_chuva": ("neblina com chuva", "fog with rain"),
    "neblina_pesada": ("neblina pesada", "heavy fog"),
    "neblina_pesada_chuva": ("neblina pesada com chuva", "heavy fog with rain"),
    "enevoado": ("névoa seca", "haze"),
    "aleatorio": ("um clima aleatório", "random weather"),
}


@dataclass
class Passo:
    clima: str
    em_s: float | None = None
    volta: int | None = None


def nome(clima: str) -> str:
    return L(*NOMES[clima])


def _valem(climas: tuple[str, ...] | None, ritmo: int | None) -> tuple[str, ...]:
    return (climas or ())[:1] if ritmo == 0 else climas or ()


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


def texto_da_corrida(ctx: RaceContext) -> str:
    passos = plano(ctx)
    if not passos:
        return ""
    if len(passos) == 1:
        x = nome(passos[0].clima)
        return L(f"O clima não muda na corrida: {x}.", f"The weather doesn't change in the race: {x}.")
    if passos[0].clima in CHOVE:
        frase = L("A corrida começa com chuva.", "The race starts in the rain.")
    elif any(x.clima in CHOVE for x in passos):
        frase = L("Vai chover na corrida.", "It will rain during the race.")
    elif any(x.clima == "aleatorio" for x in passos):
        frase = L("Pode chover na corrida: tem clima aleatório.", "It may rain in the race: there's a random slot.")
    else:
        frase = L("O clima muda na corrida, mas não deve chover.", "The weather changes in the race, but no rain expected.")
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
    return frase + L(" Começa com ", " It starts with ") + lista[0] + L(", depois ", ", then ") + _junta(lista[1:]) + "."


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
        return L(f"Pelo clima: larga de pneu de chuva e, quando secar{_quando(seca)}, volta para o slick.",
                 f"Weather-wise: start on wets and go back to slicks when it dries{_quando(seca)}.") + obrig
    i = chove.index(True)
    if any(not c for c in chove[i:]):
        seca = next(x for x, c in zip(passos[i:], chove[i:], strict=True) if not c)
        return L(f"Pelo clima: larga de slick; se a chuva molhar a pista{_quando(passos[i])}, para e põe pneu de chuva,"
                 f" e quando secar{_quando(seca)}, volta para o slick.", f"Weather-wise: start on slicks; if the rain wets"
                 f" the track{_quando(passos[i])}, stop for wets, and go back to slicks when it dries{_quando(seca)}.") \
            + obrig + talvez
    return L(f"Pelo clima: larga de slick; se a chuva molhar a pista{_quando(passos[i])}, para e põe pneu de chuva.",
             f"Weather-wise: start on slicks; if the rain wets the track{_quando(passos[i])}, stop for wets.") + obrig + talvez


def texto_do_que_vem(ctx: RaceContext) -> str:
    vem, passos = faltam(ctx), plano(ctx)
    if not vem:
        sabe = (passos and (len(passos) == 1 or ctx.session_rules.weather_rate == SINCRONIZADO)
                and all(x.em_s is not None or x.volta is not None for x in passos))
        if not sabe or passos[-1].clima == "aleatorio":
            return ""
        x = nome(passos[-1].clima)
        return L(f"Previsão: {x} até o fim.", f"Forecast: {x} to the end.")
    lista = []
    for i, x in enumerate(vem):
        if x.em_s is not None:
            m = max(1, round(x.em_s / 60))
            unidade = L(" minuto" if m == 1 else " minutos", " minute" if m == 1 else " minutes") if i == 0 else ""
            uns = "em cerca de" if m == 1 else "em uns"
            lista.append(nome(x.clima) + L(f" {uns} {N.extenso(m)}{unidade}", f" in about {N.extenso(m)}{unidade}"))
        else:
            lista.append(nome(x.clima) + L(f" lá pela volta {N.extenso(x.volta or 0)}",
                                           f" around lap {N.extenso(x.volta or 0)}"))
    return L("Previsão: ", "Forecast: ") + _junta(lista) + "."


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
        ordem = L(", depois ", ", then ").join(nome(c) for i, c in enumerate(climas) if not i or climas[i - 1] != c)
        out.append(onde + (L(" vai ter chuva: ", " there will be rain: ") if certo
                           else L(" pode chover: ", " it may rain: ")) + ordem + ".")
    return " ".join(out)
