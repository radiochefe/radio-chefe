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


def pontos(x: float, curto: bool = False) -> str:
    inteiro, resto = divmod(round(abs(x) * 10), 10)
    if curto:
        return N.extenso(int(inteiro)) + (L(" vírgula ", " point ") + N.extenso(int(resto)) if resto else "")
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
        com_classe = K._com_classe([*(camp.get("etapas") or []), {**self.etapa, "resultado": linhas}])[:-1]
        self.antes = K.tabela({**camp, "etapas": com_classe}, self.classe)["linhas"]
        self.regras = K.limpar_regras(camp.get("regras"))
        self._agora: list[dict] | None = None
        self.paradas = False
        quais = K.rodadas({**camp, "etapas": [*(camp.get("etapas") or []), self.etapa]})
        self.rodada = quais[-1]
        faltam = K.que_faltam(self.regras, quais)
        previstas = self.regras["etapas_previstas"] >= self.rodada[0]
        self.ultima = bool(previstas) and not faltam
        self.ultima_etapa = bool(previstas) and all(n == self.rodada[0] for n, _ in faltam)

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

    def titulo_garantido(self) -> bool:
        linhas = self.com()
        if self.ultima or not self.regras["etapas_previstas"] >= self.rodada[0] or len(linhas) < 2 or not linhas[0]["voce"]:
            return False
        etapa = {**self.etapa, "resultado": [{**r, "pos": i} for i, r in enumerate(self.linhas, 1)]}
        c = previsao._Contas({**self.camp, "etapas": [*(self.camp.get("etapas") or []), etapa]}, self.classe)
        return not any(c.da_para(x["nome"], K.VOCE) for x in linhas[1:])

    def costuma(self, nome: str) -> int | None:
        c = previsao._Contas(self.camp, self.classe)
        return min(c.ritmo(nome)[1], len(self.linhas)) if any(c.piloto.get(nome) or []) else None


def empate_total(a: dict, b: dict) -> bool:
    def posicoes(x: dict) -> list[int]:
        return sorted(e["pos"] for e in x["etapas"] if e and not e["dsq"] and not e["fora"])

    if "criterios" in a and "criterios" in b:
        return a["pontos"] == b["pontos"] and a["criterios"] == b["criterios"]
    return a["pontos"] == b["pontos"] and posicoes(a) == posicoes(b)


def _eu(linhas: list[dict]) -> dict | None:
    return next((x for x in linhas if x["voce"]), None)


def _quem(x: dict) -> str:
    nome = fld.spoken_name(x["nome"])
    return f", {nome}" if nome else ""


def _distancia(eu: dict, linhas: list[dict], curto: bool = False) -> str:
    if eu["pos"] == 1:
        if len(linhas) < 2:
            return ""
        d = eu["pontos"] - linhas[1]["pontos"]
        quem = "" if curto else _quem(linhas[1])[2:]
        sobre = L(f" sobre {quem}", f" of {quem}") if quem else ""
        return (L(f", {'' if curto else 'com '}{pontos(d, curto)} de vantagem", f", {pontos(d, curto)} clear") + sobre if d
                else L(", empatado em pontos com o segundo", ", level on points with second"))
    outro = linhas[eu["pos"] - 2]
    d = outro["pontos"] - eu["pontos"]
    if not d:
        return L(f", empatado em pontos com o {lugar(outro['pos'])}{_quem(outro)}",
                 f", level on points with {lugar(outro['pos'])}{_quem(outro)}")
    return L(f", a {pontos(d, curto)} do {lugar(outro['pos'])}{_quem(outro)}",
             f", {pontos(d, curto)} behind {lugar(outro['pos'])}{_quem(outro)}")


def _perto(c: Conta, linhas: list[dict]) -> dict | None:
    perto = next((x for x in linhas[1:] if c.onde(x["nome"]) is not None), None)
    return perto if perto is not None and perto is not linhas[1] else None


def _alvo(c: Conta, linhas: list[dict], eu: dict) -> str:
    if len(linhas) < 2:
        return ""
    rival = _perto(c, linhas) or linhas[1] if eu["pos"] == 1 else linhas[eu["pos"] - 2]
    if c.onde(rival["nome"]) is None:
        p = c.precisa(rival["nome"])
        if eu["pos"] == 1 or p is None:
            return ""
        if p == len(c.linhas):
            return L(" Não vi ele na sala: é só terminar para passar.",
                     " I don't see him in the room: just finish and you pass him.")
        return L(f" Não vi ele na sala: com {pe(p)} você passa.", f" I don't see him in the room: {pe(p)} gets you past.")
    if eu["pos"] == 1:
        p, quem = c.precisa(rival["nome"], 1), _ref(rival)
        if c.ultima:
            return (L(f" Mesmo que {quem} vença, {pe(p)} dá o título.",
                      f" Even if {quem} wins, {pe(p)} gives you the title.") if p
                    else L(f" Se {quem} vencer, o título é dele.", f" If {quem} wins, the title is his."))
        return (L(f" Mesmo que {quem} vença, {pe(p)} segura a ponta.",
                  f" Even if {quem} wins, {pe(p)} keeps the lead.") if p
                else L(f" Se {quem} vencer, ele toma a ponta.", f" If {quem} wins, he takes the lead."))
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
    qual = (L(f"Última etapa: {nome}", f"Final round: {nome}") if c.ultima_etapa
            else L(f"{nome}, etapa {N.extenso(n)}", f"{nome}, round {N.extenso(n)}"))
    if k > 1 or (c.ultima_etapa and not c.ultima):
        qual += L(f", corrida {N.extenso(k)}", f", race {N.extenso(k)}")
    if not c.antes:
        return qual + L(". É a primeira: os pontos começam hoje.", ". It's the first one: the points start today.")
    eu = _eu(c.antes)
    if eu is None:
        return qual + L(". É a sua primeira corrida neste campeonato.", ". It's your first race in this championship.")
    perto = _perto(c, c.antes) if eu["pos"] == 1 else None
    tabela = [eu, perto] if perto else c.antes
    aqui = L(", o mais perto na sala", ", the closest in the room") if perto else ""
    return (qual + L(f". Você está em {lugar(eu['pos'])}{_distancia(eu, tabela)}{aqui}.",
                     f". You're {lugar(eu['pos'])}{_distancia(eu, tabela)}{aqui}.")
            + (L(" Vale o título.", " The title is on the line.")
               if c.ultima and eu["pos"] == 2 and _briga(c, c.antes[0]["nome"]) else "")
            + _alvo(c, c.antes, eu) + _ameaca(c, eu))


def _ameaca(c: Conta, eu: dict) -> str:
    if eu["pos"] == 1 or len(c.antes) <= eu["pos"]:
        return ""
    x = c.antes[eu["pos"]]
    d = eu["pontos"] - x["pontos"]
    if c.onde(x["nome"]) is None or d > (c.regras["pontos"] or [0])[0]:
        return ""
    return (L(f" Atrás, {_ref(x)}, a {pontos(d)}.", f" Behind, {_ref(x)}, by {pontos(d)}.") if d
            else L(f" {_maiusc(_ref(x))} tem os mesmos pontos.", f" {_maiusc(_ref(x))} is level on points."))


def _briga(c: Conta, lider: str) -> bool:
    return c.precisa(lider) is not None or c.precisa(lider, len(c.linhas)) is not None


def _ref(x: dict) -> str:
    return _quem(x)[2:] or L("o ", "") + lugar(x["pos"])


def _lista(quais: list[dict]) -> str:
    com = [_ref(x) for x in quais if _quem(x)]
    if len(quais) == 1:
        return _ref(quais[0])
    if not com:
        return L(f"{N.extenso(len(quais))} pilotos", f"{N.extenso(len(quais))} drivers")
    quem = com[:3] if len(quais) <= 3 else com[:2]
    if sobra := len(quais) - len(quem):
        quem.append(L(f"mais {N.extenso(sobra)}", f"{N.extenso(sobra)} more"))
    return quem[0] if len(quem) == 1 else ", ".join(quem[:-1]) + L(" e ", " and ") + quem[-1]


def _por(a: dict, b: dict) -> str:
    d = abs(a["pontos"] - b["pontos"])
    return L(f", por {pontos(d)},", f" by {pontos(d)}") if d else L(", no desempate,", " on the tiebreak")


def _situacao(c: Conta, eu: dict, linhas: list[dict]) -> str:
    ficou, com = lugar(eu["pos"]), L(f", com {pontos(eu['pontos'])}", f", on {pontos(eu['pontos'])}")
    era = {x["nome"]: x for x in c.antes}
    antes = era.get(K.VOCE)
    if antes is None:
        return L(f"você fica em {ficou}{com}", f"you're {ficou}{com}")
    if eu["pos"] < antes["pos"]:
        passei = [era[x["nome"]] for x in linhas[eu["pos"]:] if x["nome"] in era and era[x["nome"]]["pos"] < antes["pos"]]
        por = _por(eu, linhas[eu["pos"]]) if len(passei) == 1 and passei[0]["nome"] == linhas[eu["pos"]]["nome"] else ""
        return L(f"você passa {_lista(passei)}{por} e sobe para {ficou}{com}",
                 f"you pass {_lista(passei)}{por} and move up to {ficou}{com}")
    if eu["pos"] > antes["pos"]:
        perdi = [era.get(x["nome"], x) for x in reversed(linhas[:eu["pos"] - 1])
                 if era.get(x["nome"], antes)["pos"] >= antes["pos"]]
        por = _por(eu, linhas[eu["pos"] - 2]) if len(perdi) == 1 and perdi[0]["nome"] == linhas[eu["pos"] - 2]["nome"] else ""
        passa = L("passa" if len(perdi) == 1 else "passam", "passes" if len(perdi) == 1 else "pass")
        return L(f"{_lista(perdi)} {passa} você{por} e você cai para {ficou}{com}",
                 f"{_lista(perdi)} {passa} you{por} and you drop to {ficou}{com}")
    return L(f"você continua em {ficou}{com}", f"you stay {ficou}{com}")


def _hoje(c: Conta) -> str:
    eu = _eu(c.antes)
    if eu is None or len(c.antes) < 2:
        return ""
    if eu["pos"] == 1 and (d := eu["pontos"] - (vem := _perto(c, c.antes) or c.antes[1])["pontos"]):
        return L(f"Você lidera o campeonato, {pontos(d)} na frente de {_ref(vem)}. ",
                 f"You lead the championship, {pontos(d)} ahead of {_ref(vem)}. ").replace(" de o ", " do ")
    i = eu["pos"] - 1
    frente, tras = c.antes[i - 1] if i else None, c.antes[i + 1] if i + 1 < len(c.antes) else None
    d = [f"{_ref(x)} {onde}" + (f", {L('a', 'by')} {pontos(abs(x['pontos'] - eu['pontos']), curto)}"
                                 if x["pontos"] != eu["pontos"]
                                 else L(", empatado", ", level"))
         for x, onde, curto in ((frente, L("na frente", "ahead"), False), (tras, L("atrás", "behind"), frente is not None)) if x]
    return L(f"No campeonato, você está em {lugar(eu['pos'])}, com {', e '.join(d)}. ",
             f"In the championship you're {lugar(eu['pos'])}, with {', and '.join(d)}. ")


def durante(c: Conta) -> str:
    linhas = c.com()
    eu = _eu(linhas)
    if eu is None:
        return ""
    chego = pe(c.onde(K.VOCE) or eu["pos"])
    se = (L(f"Contando as paradas que faltam, a previsão é você chegar em {chego}. Assim, ",
            f"Counting the stops still to come, you should finish {chego}. Like that, ") if c.paradas
          else L("Se todo mundo terminar como está agora, ", "If everyone finishes as they are now, "))
    if eu["pos"] == 1 and (c.ultima or c.titulo_garantido()):
        fala = _hoje(c) + se + L("você é campeão", "you're the champion") + _distancia(eu, linhas) + "."
        return fala + _segura(c, eu, linhas, L("o título é seu", "the title is yours"))
    fala = _hoje(c) + se + _situacao(c, eu, linhas)
    antes = _eu(c.antes)
    parado = antes is None or antes["pos"] == eu["pos"]
    if eu["pos"] == 1:
        return fala + (_distancia(eu, linhas, True) if parado else "") + "." + _segura(
            c, eu, linhas, L("a ponta é sua", "the lead is yours"))
    frente = linhas[eu["pos"] - 2]
    if parado:
        if len(linhas) > eu["pos"] and (d := eu["pontos"] - linhas[eu["pos"]]["pontos"]):
            fala += L(f", {pontos(d, True)} na frente de {_ref(linhas[eu['pos']])}",
                      f", {pontos(d, True)} ahead of {_ref(linhas[eu['pos']])}").replace(" de o ", " do ") + L(" e", " and")
            fala += _distancia(eu, linhas, True).removeprefix(",")
        else:
            fala += _distancia(eu, linhas, True)
    dito = bool(_quem(frente)) and (parado or f"{_ref(frente)} {L('passa você', 'passes you')}" in fala)
    return fala + "." + _meta(c, frente, dito)


def _segura(c: Conta, eu: dict, linhas: list[dict], o_que: str) -> str:
    if len(linhas) < 2:
        return ""
    p, meu = c.precisa(linhas[1]["nome"]), c.onde(K.VOCE)
    if not p or not meu or p <= meu or c.onde(linhas[1]["nome"]) is None:
        return ""
    if p == len(c.linhas):
        return L(f" É só terminar: {o_que}.", f" Just finish: {o_que}.")
    return L(f" Até {pe(p)}, {o_que}.", f" Down to {pe(p)}, {o_que}.")


def _meta(c: Conta, rival: dict, dito: bool = False) -> str:
    nome, ele, meu, p = _ref(rival), c.onde(rival["nome"]), c.onde(K.VOCE), c.precisa(rival["nome"])
    sujeito = L("Ele", "He") if dito else _maiusc(nome)
    if ele is None:
        return "" if not p else L(f" {_maiusc(nome)} não está na sala: com {pe(p)} você passa.",
                                  f" {_maiusc(nome)} isn't in the room: {pe(p)} gets you past.")
    if p is None:
        return L(f" {sujeito} está em {pe(ele)} aqui: assim, nem vencendo você passa.",
                 f" {sujeito} is {pe(ele)} here: like this, even a win doesn't get you past.")
    antes = _eu(c.antes)
    if antes and antes["pos"] == 1 and rival["pos"] == 1:
        return (L(" Vencendo, você continua líder.", " A win keeps you in the lead.") if p == 1
                else L(f" Chegando em {pe(p)}, você continua líder.", f" {_maiusc(pe(p))} keeps you in the lead."))
    if p == ele and meu and meu > ele:
        return L(f" {sujeito} está em {pe(ele)} aqui: passando na pista, você passa no campeonato também.",
                 f" {sujeito} is {pe(ele)} here: pass him on track and you pass him in the championship too.")
    return (L(f" Vencendo, você passa {nome} também.", f" A win gets you past {nome} too.") if p == 1
            else L(f" Com {pe(p)}, você passa {nome} também.", f" {_maiusc(pe(p))} gets you past {nome} too.")
            ) if (antes := _eu(c.antes)) and (_eu(c.com()) or antes)["pos"] < antes["pos"] else (
        L(f" Vencendo, você passa {nome}.", f" A win gets you past {nome}.") if p == 1
        else L(f" Com {pe(p)}, você passa {nome}.", f" {_maiusc(pe(p))} gets you past {nome}."))


def depois_da_bandeirada(c: Conta) -> str:
    linhas = c.com()
    eu = _eu(linhas)
    if eu is None:
        return ""
    if eu["pos"] == 1 and c.ultima:
        return L("E, pelas minhas contas, você é o campeão! ", "And by my numbers, you're the champion! ") + (
            f"{_maiusc(pontos(eu['pontos']))}{_distancia(eu, linhas, True)}.")
    if c.titulo_garantido():
        return L("Pelas minhas contas, você já é o campeão, ninguém te alcança mais! ",
                 "By my numbers, you're already the champion, nobody can catch you! ") + (
            f"{_maiusc(pontos(eu['pontos']))}{_distancia(eu, linhas, True)}.")
    antes = _eu(c.antes)
    mudou = eu["pos"] - antes["pos"] if antes else 0
    if c.ultima:
        fala = L(f"Fim de campeonato: pelas minhas contas, você termina em {lugar(eu['pos'])}, com {pontos(eu['pontos'])}",
                 f"That's the season: by my numbers, you finish {lugar(eu['pos'])}, on {pontos(eu['pontos'])}")
    else:
        com_isso = (L("Com isso, no campeonato ", "With that, in the championship ") if mudou < 0
                    else L("No campeonato, ", "In the championship, "))
        fala = com_isso + _situacao(c, eu, linhas)
    por = L(", por ", " by ") in fala or L("no desempate", "on the tiebreak") in fala
    frente = _vizinho(linhas[eu["pos"] - 2], eu, True) if eu["pos"] > 1 and not (por and mudou > 0) else ""
    atras = _vizinho(linhas[eu["pos"]], eu, False) if len(linhas) > eu["pos"] and not (por and mudou < 0) else ""
    return fala + "." + frente + atras


def _vizinho(x: dict, eu: dict, frente: bool) -> str:
    nome = _quem(x)[2:]
    quem = nome or (L("o ", "") + lugar(x["pos"]))
    d = abs(x["pontos"] - eu["pontos"])
    if not d and frente and not empate_total(x, eu):
        return L(f" {_maiusc(quem)} tem os mesmos pontos e leva no desempate.",
                 f" {_maiusc(quem)} is level on points and wins the tiebreak.")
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
    return L(f"{nome}: você está em {lugar(eu['pos'])}, com {pontos(eu['pontos'])}{_distancia(eu, linhas, True)}.",
             f"{nome}: you're {lugar(eu['pos'])}, on {pontos(eu['pontos'])}{_distancia(eu, linhas, True)}.") + resto
