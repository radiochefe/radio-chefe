from __future__ import annotations

import re

from radiochefe import campeonato as K
from radiochefe import previsao
from radiochefe.idioma import L
from radiochefe.reconhecer import apelidos
from radiochefe.speech_out import numeros as N
from radiochefe.state import field as fld


def nome_falado(nome: str) -> str:
    curto = re.split(r"\s+[-–—|:]\s+|\s*[|:(]\s*", nome.strip())[0].strip() or nome.strip()
    return " ".join(p.capitalize() if p.isupper() and re.search("[AEIOUÁÉÍÓÚÂÊÔÃÕ]", p) and not re.search(r"\d", p) else p
                    for p in curto.split())


def pontos(x: float) -> str:
    inteiro, resto = divmod(round(abs(x) * 10), 10)
    if resto:
        return N.extenso(int(inteiro)) + L(" vírgula ", " point ") + N.extenso(int(resto)) + L(" pontos", " points")
    return N.quantidade(int(inteiro), L("ponto", "point"), L("pontos", "points"))


def lugar(n: int) -> str:
    return N.ordinal(n) if n <= 10 else pe(n)


def pe(n: int) -> str:
    return L("pê ", "P ") + N.extenso(n)


def _nos_nomes_do_camp(camp: dict, tabela: list[dict]) -> list[dict]:
    no_camp = {r["nome"] for e in camp.get("etapas") or [] for r in e["resultado"]} | set(camp.get("iguais") or {})
    linhas = K.resultado_da_corrida(tabela)
    quem = apelidos([r["nome"] for r in linhas if r["nome"] != K.VOCE], sorted(no_camp - {K.VOCE}))
    return [{**r, "nome": quem.get(r["nome"], r["nome"])} for r in linhas]


def juntar(camp: dict, corrida: dict) -> dict:
    etapa = {"sessao": corrida["id"], "nome": corrida["pista"], "data": corrida["inicio"], "peso": 1, "ajustes": {},
             "resultado": _nos_nomes_do_camp(camp, corrida["tabela"])}
    return {**camp, "etapas": [*(camp.get("etapas") or []), etapa]}


class Conta:

    def __init__(self, camp: dict, tabela: list[dict], inicio: str, pista: str = "", antes_do_verde: bool = False) -> None:
        self.camp, self.iguais = camp, camp.get("iguais") or {}
        linhas = _nos_nomes_do_camp(camp, tabela)
        minha = next((r["classe"] for r in linhas if r["nome"] == K.VOCE), "")
        estreia = all(e.get("manual") for e in camp.get("etapas") or []) and len({r["classe"] for r in linhas if r["classe"]}) > 1
        self.classe = minha if minha and (camp.get("por_classe") or estreia) else None
        if self.classe is not None:
            linhas = [r for r in linhas if r["classe"] == self.classe]
        if antes_do_verde:
            linhas = [{**r, "fora": False, "dsq": False, "melhor": None, "largada": i} for i, r in enumerate(linhas, 1)]
        self.linhas = linhas
        self.etapa = {"sessao": "agora", "nome": pista, "data": inicio, "peso": 1, "ajustes": {}}
        self.antes = K.tabela(camp, self.classe)["linhas"]
        self.regras = K.limpar_regras(camp.get("regras"))
        self._agora: list[dict] | None = None
        quais = K.rodadas({**camp, "etapas": [*(camp.get("etapas") or []), self.etapa]})
        self.rodada = quais[-1]
        self.ultima = bool(self.regras["etapas_previstas"]) and not K.que_faltam(self.regras, quais)

    def _dele(self, r: dict) -> str:
        return self.iguais.get(r["nome"], r["nome"])

    def onde(self, nome: str) -> int | None:
        return next((i for i, r in enumerate(self.linhas, 1) if self._dele(r) == nome), None)

    def com(self, lugares: dict[str, int] | None = None) -> list[dict]:
        if not lugares:
            if self._agora is None:
                self._agora = self._tabela(self.linhas)
            return self._agora
        fila = [r for r in self.linhas if self._dele(r) not in lugares]
        for nome, p in sorted(lugares.items(), key=lambda x: x[1]):
            quem = next((r for r in self.linhas if self._dele(r) == nome), None)
            if quem is not None:
                fila.insert(p - 1, {**quem, "fora": False, "dsq": False})
        return self._tabela(fila)

    def _tabela(self, fila: list[dict]) -> list[dict]:
        etapa = {**self.etapa, "resultado": [{**r, "pos": i} for i, r in enumerate(fila, 1)]}
        return K.tabela({**self.camp, "etapas": [*(self.camp.get("etapas") or []), etapa]}, self.classe)["linhas"]

    def precisa(self, rival: str, ele: int | None = None) -> int | None:
        def na_frente(p: int) -> bool:
            t = {x["nome"]: x for x in self.com({K.VOCE: p, **({rival: ele} if ele else {})})}
            return rival not in t or (t[K.VOCE]["pos"] < t[rival]["pos"] and not empate_total(t[K.VOCE], t[rival]))

        lo, hi, achou = 1, len(self.linhas), None
        while lo <= hi:
            p = (lo + hi) // 2
            if ele and p == ele:
                p = p - 1 if p > lo else p + 1
                if p > hi:
                    break
            if na_frente(p):
                achou, lo = p, p + 1
            else:
                hi = p - 1
        return achou

    def costuma(self, nome: str) -> int | None:
        c = previsao._Contas(self.camp, self.classe)
        return min(c.ritmo(nome)[1], len(self.linhas)) if any(c.piloto.get(nome) or []) else None


def empate_total(a: dict, b: dict) -> bool:
    def posicoes(x: dict) -> list[int]:
        return sorted(e["pos"] for e in x["etapas"] if e and not e["dsq"] and not e["fora"])

    return a["pontos"] == b["pontos"] and posicoes(a) == posicoes(b)


def _eu(linhas: list[dict]) -> dict | None:
    return next((x for x in linhas if x["voce"]), None)


def _quem(x: dict) -> str:
    nome = fld.spoken_name(x["nome"])
    return f", {nome}" if nome and not fld.da_ia(x["nome"]) else ""


def _distancia(eu: dict, linhas: list[dict]) -> str:
    if eu["pos"] == 1:
        if len(linhas) < 2:
            return ""
        d = eu["pontos"] - linhas[1]["pontos"]
        return (L(f", com {pontos(d)} de vantagem", f", {pontos(d)} clear") if d
                else L(", empatado em pontos com o segundo", ", level on points with second"))
    outro = linhas[eu["pos"] - 2]
    d = outro["pontos"] - eu["pontos"]
    if not d:
        return L(f", empatado em pontos com o {lugar(outro['pos'])}{_quem(outro)}",
                 f", level on points with {lugar(outro['pos'])}{_quem(outro)}")
    return L(f", a {pontos(d)} do {lugar(outro['pos'])}{_quem(outro)}",
             f", {pontos(d)} behind {lugar(outro['pos'])}{_quem(outro)}")


def _alvo(c: Conta, linhas: list[dict], eu: dict) -> str:
    if len(linhas) < 2:
        return ""
    rival = linhas[1] if eu["pos"] == 1 else linhas[eu["pos"] - 2]
    if c.onde(rival["nome"]) is None:
        p = c.precisa(rival["nome"])
        if eu["pos"] == 1 or p is None:
            return ""
        if p == len(c.linhas):
            return L(" Não vi ele na sala: é só terminar para passar.",
                     " I don't see him in the room: just finish and you pass him.")
        return L(f" Não vi ele na sala: com {pe(p)} você passa.", f" I don't see him in the room: {pe(p)} gets you past.")
    if eu["pos"] == 1:
        p = c.precisa(rival["nome"], 1)
        return (L(f" Mesmo que o segundo vença, {pe(p)} segura a ponta.",
                  f" Even if second place wins, {pe(p)} keeps the lead.") if p
                else L(" Se o segundo vencer, ele toma a ponta.", " If second place wins, he takes the lead."))
    ele = c.costuma(rival["nome"])
    if ele and (p := c.precisa(rival["nome"], ele)):
        if p >= len(c.linhas) - 1:
            return L(f" Se ele chegar em {pe(ele)}, é só terminar para passar.",
                     f" If he finishes {pe(ele)}, just finish and you pass him.")
        return L(f" Se ele chegar em {pe(ele)}, você passa com {pe(p)}.", f" If he finishes {pe(ele)}, {pe(p)} gets you past.")
    cai = next((q for q in range(2, len(c.linhas) + 1) if c.precisa(rival["nome"], q)), None)
    if cai is None:
        return L(" Hoje ainda não dá para passar, mas dá para encostar.", " You can't pass him today, but you can close in.")
    if cai == len(c.linhas):
        return L(" Para passar hoje, só vencendo e com ele em último.", " To pass him today you'd need to win with him last.")
    return L(f" Para passar hoje, você precisa vencer e ele chegar de {pe(cai)} para trás.",
             f" To pass him today you need to win with him {pe(cai)} or lower.")


def antes_da_largada(c: Conta) -> str:
    n, k, _ = c.rodada
    nome = nome_falado(c.camp["nome"])
    qual = (L(f"Última etapa: {nome}", f"Final round: {nome}") if c.ultima
            else L(f"{nome}, etapa {N.extenso(n)}", f"{nome}, round {N.extenso(n)}"))
    if k > 1:
        qual += L(f", corrida {N.extenso(k)}", f", race {N.extenso(k)}")
    if not c.antes:
        return qual + L(". É a primeira: os pontos começam hoje.", ". It's the first one: the points start today.")
    eu = _eu(c.antes)
    if eu is None:
        return qual + L(". É a sua primeira corrida neste campeonato.", ". It's your first race in this championship.")
    return (qual + L(f". Você está em {lugar(eu['pos'])}{_distancia(eu, c.antes)}.",
                     f". You're {lugar(eu['pos'])}{_distancia(eu, c.antes)}.")
            + _alvo(c, c.antes, eu))


def _mudou(c: Conta, eu: dict) -> str:
    antes = _eu(c.antes)
    if antes is None or antes["pos"] == eu["pos"]:
        return L("continua em ", "you stay ") if antes else L("fica em ", "you're ")
    return L("sobe para ", "you move up to ") if eu["pos"] < antes["pos"] else L("cai para ", "you drop to ")


def durante(c: Conta) -> str:
    linhas = c.com()
    eu = _eu(linhas)
    if eu is None:
        return ""
    fala = L("Terminando assim, você ", "Finishing like this, ") + _mudou(c, eu) + lugar(eu["pos"]) + _distancia(eu, linhas) + "."
    if len(linhas) < 2:
        return fala
    rival = linhas[1] if eu["pos"] == 1 else linhas[eu["pos"] - 2]
    ele, meu = c.onde(rival["nome"]), c.onde(K.VOCE)
    p = c.precisa(rival["nome"])
    if eu["pos"] == 1:
        if p and meu and p > meu and ele:
            fala += L(f" Até {pe(p)} você segura a ponta.", f" Down to {pe(p)} you keep the lead.")
        return fala
    if ele is None:
        return fala if not p else fala + L(f" Não vi ele na sala: com {pe(p)} você passa.",
                                           f" I don't see him in the room: {pe(p)} gets you past.")
    onde = L(f" Ele está em {pe(ele)} aqui", f" He's {pe(ele)} here")
    if p is None:
        return fala + onde + L(": assim, nem vencendo dá para passar.", ": even a win wouldn't get you past.")
    return fala + onde + (L(": vencendo, você passa.", ": a win gets you past.") if p == 1
                          else L(f": com {pe(p)} você passa.", f": {pe(p)} gets you past."))


def depois_da_bandeirada(c: Conta) -> str:
    linhas = c.com()
    eu = _eu(linhas)
    if eu is None:
        return ""
    if c.ultima:
        if eu["pos"] == 1:
            return L("E, pelas minhas contas, você é o campeão! ", "And by my numbers, you're the champion! ") + (
                f"{_maiusc(pontos(eu['pontos']))}{_distancia(eu, linhas)}.")
        fala = L(f"Fim de campeonato: pelas minhas contas, você termina em {lugar(eu['pos'])}, com {pontos(eu['pontos'])}",
                 f"That's the season: by my numbers, you finish {lugar(eu['pos'])}, on {pontos(eu['pontos'])}")
    else:
        fala = L("No campeonato, você ", "In the championship, ") + _mudou(c, eu) + lugar(eu["pos"]) + L(
            f", com {pontos(eu['pontos'])}", f", on {pontos(eu['pontos'])}")
    if eu["pos"] == 1:
        return fala + "." + (_vizinho(linhas[1], eu, False) if len(linhas) > 1 else "")
    return fala + "." + _vizinho(linhas[eu["pos"] - 2], eu, True) + (
        _vizinho(linhas[eu["pos"]], eu, False) if len(linhas) > eu["pos"] else "")


def _vizinho(x: dict, eu: dict, frente: bool) -> str:
    nome = _quem(x)[2:]
    quem = nome or (L("o ", "") + lugar(x["pos"]))
    d = abs(x["pontos"] - eu["pontos"])
    if not d:
        return L(f" {_maiusc(quem)} tem os mesmos pontos.", f" {_maiusc(quem)} is level on points.")
    if frente:
        return L(f" Na frente, {quem}, a {pontos(d)}.", f" Ahead, {quem}, by {pontos(d)}.")
    return L(f" Atrás, {quem}, a {pontos(d)}.", f" Behind, {quem}, by {pontos(d)}.")


def _maiusc(t: str) -> str:
    return t[:1].upper() + t[1:]


def fora_da_corrida(camp: dict) -> str:
    classe = K.classes(camp)[0] if camp.get("por_classe") and K.classes(camp) else None
    linhas = K.tabela(camp, classe)["linhas"]
    eu, nome = _eu(linhas), nome_falado(camp["nome"])
    if eu is None:
        return L(f"Na {nome}, você ainda não tem corrida.", f"In {nome}, you haven't raced yet.")
    regras = K.limpar_regras(camp.get("regras"))
    faltam = len({n for n, _ in K.que_faltam(regras, K.rodadas(camp))}) if regras["etapas_previstas"] else None
    resto = ("" if faltam is None else L(" Campeonato encerrado.", " The season is over.") if not faltam
             else L(" Falta uma etapa.", " One round to go.") if faltam == 1
             else L(f" Faltam {N.extenso(faltam, feminino=True)} etapas.", f" {_maiusc(N.extenso(faltam))} rounds to go."))
    return L(f"{nome}: você está em {lugar(eu['pos'])}, com {pontos(eu['pontos'])}{_distancia(eu, linhas)}.",
             f"{nome}: you're {lugar(eu['pos'])}, on {pontos(eu['pontos'])}{_distancia(eu, linhas)}.") + resto
