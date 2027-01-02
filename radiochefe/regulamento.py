from __future__ import annotations

import re
import unicodedata
from typing import Any

_POR_EXTENSO = (r"zero|uma?|dois|duas|tres|quatro|cinco|seis|sete|oito|nove|dez|onze|doze|treze|quatorze|catorze|quinze|"
                "dezesseis|"
                r"dezessete|dezoito|dezenove|vinte|trinta|quarenta|cinquenta|sessenta|setenta|oitenta|noventa|cem|cento|"
                r"one|two|three|four|five|six|seven|eight|nine|ten|twelve|fifteen|twenty|thirty|fifty|hundred")
_MESES = {m: i for i, ms in enumerate(("jan janeiro january", "fev feb fevereiro february", "mar marco march", "abr apr abril "
                                       "april",
                                       "mai may maio", "jun junho june", "jul julho july", "ago aug agosto august",
                                       "set sep sept setembro september", "out oct outubro october", "nov novembro november",
                                       "dez dec dezembro december"), 1) for m in ms.split()}
_MES = "|".join(sorted(_MESES, key=len, reverse=True))
_SEMANA = (r"(?:segunda|terca|quarta|quinta|sexta|sabado|domingo|monday|tuesday|wednesday|thursday|friday|saturday|sunday|"
           r"seg|ter|qua|qui|sex|sab|dom|mon|tue|wed|thu|fri|sat|sun)\b(?:-feira)?\.?")
_QUANDO = re.compile(r"\b(?P<iso>20\d\d)-(?P<im>\d\d)-(?P<id>\d\d)\b"
                     r"|(?<![\d.,/])(?P<x>\d{1,2})/(?P<y>\d{1,2})(?:/(?P<ya>20\d\d|\d\d))?(?![\d/])"
                     r"|(?<![\d.,/])(?P<p>\d{1,2})(?P<sep>[.-])(?P<q>\d{1,2})(?P=sep)(?P<qa>20\d\d)\b"
                     rf"|\b(?P<d>\d{{1,2}})(?:º|o|st|nd|rd|th)?\s+(?:de\s+|of\s+)?(?P<m>{_MES})\b\.?"
                     r"(?:,?\s+(?:de\s+)?(?P<da>20\d\d)\b)?"
                     rf"|\b(?P<m2>{_MES})\b\.?\s+(?P<d2>\d{{1,2}})(?:st|nd|rd|th)?\b(?:,?\s+(?P<ma>20\d\d)\b)?")
_SO_MES = re.compile(r"\b(?P<sm>" + "|".join(sorted((m for m in _MESES if len(m) > 3), key=len, reverse=True))
                     + rf")\b(?:\s*(?:de|/|-)?\s*(?P<sa>20\d\d)\b)?|\b(?P<sm2>{_MES})\b\.?\s*(?:de|/|-)?\s*(?P<sa2>20\d\d)\b")
_ATE_O_DIA = re.compile(rf"\b\d{{1,2}}(?:º|o)?(?:\s+(?:de\s+)?(?:{_MES})\b\.?)?\s*(?:a|e|ate|to|and|-|–|/)\s*"
                        rf"(?=\d{{1,2}}(?:º|o)?\s+(?:de\s+)?(?:{_MES})\b)")
_NUMERO = re.compile(r"\W*(?:(?P<palavra>etapa|round|rodada|week|semana|corrida|race|r)\s*)?"
                     r"#?(?P<n>\d{1,2})(?:\s?(?:ª|º|°|a|o|st|nd|rd|th)\b)?"
                     r"\s*(?P<depois>etapa|round|rodada)?(?=\s|[|:.)–—-](?!\d)|$)")
_DUPLA = re.compile(r"rodada dupla|double.?header|2 corridas|2 races")
_DOBRA = re.compile(r"\b(dobr\w*|double\w*|2x|x2)\b")
_FINAL = r"grande final|grand final|season finale|ultima etapa|etapa final|last round|final round"


_ATE_20 = {w: str(n) for n, ws in enumerate(("dois duas two", "tres three", "quatro four", "cinco five", "seis six",
                                             "sete seven",
                                             "oito eight", "nove nine", "dez ten",
                                             "onze eleven", "doze twelve"), 2) for w in ws.split()}


def _limpo(t: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", t) if not unicodedata.combining(c)).lower()


def sem_repetir(t: str) -> str:
    t = re.sub(rf"\b({'|'.join(_ATE_20)})(?=\s+(?:\w+\s)?(?:etapas|corridas|provas|baterias|rounds|races)\b)",
               lambda m: _ATE_20[m[1]], t)
    t = re.sub(rf"\b(\d{{1,3}}) \((?:{_POR_EXTENSO})(?:\s+e\s+(?:{_POR_EXTENSO}))*\)", r"\1", t)
    t = re.sub(rf"\((\d{{1,2}})\) (?:{_POR_EXTENSO})\b", r"\1", t)
    return re.sub(rf"\b(?:{_POR_EXTENSO})(?:\s+e\s+(?:{_POR_EXTENSO}))*\s*\((\d{{1,3}})\)", r"\1", t)


def _em_ordem(datas: list[tuple[int, int]]) -> bool:
    return all(1 <= m <= 12 and 1 <= d <= 31 for m, d in datas) \
        and sum(a > b for a, b in zip(datas, datas[1:], strict=False)) <= 1


def _datas(ms: list[re.Match], ano: str) -> list[str]:
    pares = [(int(m["y"]), int(m["x"])) for m in ms if m.re is _QUANDO and m["x"]]
    troca = bool(pares) and not _em_ordem(pares) and _em_ordem([(d, m) for m, d in pares])
    out: list[str] = []
    for m in ms:
        dia = 0
        if m.re is _SO_MES:
            a, mes = m["sa"] or m["sa2"] or "", _MESES[m["sm"] or m["sm2"]]
        elif m["iso"]:
            a, mes, dia = m["iso"], int(m["im"]), int(m["id"])
        elif m["x"]:
            a, mes, dia = m["ya"] or "", int(m["y"]), int(m["x"])
            mes, dia = (dia, mes) if troca else (mes, dia)
        elif m["p"]:
            a, mes, dia = m["qa"], int(m["q"]), int(m["p"])
        else:
            a, mes, dia = m["da"] or m["ma"] or "", _MESES[m["m"] or m["m2"]], int(m["d"] or m["d2"])
        if len(a) == 2:
            a = f"20{a}"
        if not a and ano:
            antes = out[-1] if out and out[-1] else ""
            a = str(int(antes[:4]) + (mes < int(antes[5:7]))) if antes else ano
            if "/" in a:
                a = a[:4] if mes > 6 else a[5:]
        if m.re is _SO_MES:
            out.append(f"{a}-{mes:02d}" if a else "")
        else:
            out.append(f"{a}-{mes:02d}-{dia:02d}" if a and 1 <= mes <= 12 and 1 <= dia <= 31 else "")
    return out


def _nome_da_etapa(t: str) -> str:
    t = re.sub(r"(?:\b(?:as|às|at)\s+)?\b\d{1,2}\s?(?:h\d{0,2}|:\d\d|[ap]m)\b(?:\s?[ap]m\b)?", "|", t)
    t = re.sub(r"(?i)^[\s|•·–—-]*(?:\d{1,2}\s?[ªº°a]\s*(?:etapa|rodada)|(?:etapa|round|rodada)\s+\d{1,2})\s*[|:–—-]\s*", "", t)
    t = re.sub(r"(?i)^[\s|•·–—-]*etapa (?=gp\b)", "", t)
    t = re.sub(r"(?i)\b(?:a definir|a confirmar|tb[acd])\b", "", t)
    t = re.sub(r"\(\s*\|?\s*\)", "|", t)
    t = re.sub(r"^[\s|:.,)•·–—-]+|[\s|:.,(•·–—-]+$", "", re.sub(r"\s*\|[\s|]*", " | ", t))
    t = re.sub(r"^[^\w(\[\"'“#]+", "", t)
    return " ".join(t.split())[:60]


def _so_pista(nome: str) -> bool:
    from radiochefe.pista_pelo_nome import duvida, e_pista

    if re.fullmatch(r"(?:gp|grande premio|grand prix) (?:d[aeo]s? |of )?[a-z -]{3,30}|"
                    r"[a-z -]{3,30} (?:gp|grand prix)", _limpo(nome)):
        return True
    so = re.split(r"\s*[|•·(]|\s[-–—]\s", nome)[0]
    return len(nome.split()) <= 6 and (e_pista(so) or bool(duvida(so)))


def _em_blocos(texto: str) -> list[tuple[str, re.Match | None]]:
    linhas = texto.splitlines()
    datas: list[tuple[int, re.Match]] = []
    for n, linha in enumerate(linhas):
        limpa = _limpo(linha)
        if len(linha) <= 80 and (q := _QUANDO.search(limpa)):
            resto = re.sub(rf"\b{_SEMANA}|\b(?:as|at|min|mins|minutos|minutes|hs?|horas?|hours?|brt|gmt|am|pm)\b"
                           r"|\d+\s?(?:min|h)\w*", " ",
                           limpa[:q.start()] + " " + limpa[q.end():])
            existe = not q["x"] or max(int(q["x"]), int(q["y"])) <= 31 and min(int(q["x"]), int(q["y"])) <= 12
            if existe and not re.search(r"[a-z]{2}", resto):
                datas.append((n, q))
    if len(datas) < 2:
        return []

    def pista(a: int, b: int) -> str:
        achadas = [x.strip() for x in linhas[max(a, 0):b] if x.strip() and len(x) <= 60 and _so_pista(x.strip())]
        return achadas[-1][:60] if achadas else ""

    onde = [n for n, _ in datas]
    antes = [pista(a + 1, b) for a, b in zip([-1, *onde], onde, strict=False)]
    depois = [pista(a + 1, b) for a, b in zip(onde, [*onde[1:], len(linhas)], strict=True)]
    nomes = antes if all(antes) else depois
    if not all(nomes):
        return []
    vistos = dict.fromkeys(zip(nomes, (q[0] for _, q in datas), strict=True))
    primeiro = {(n, q[0]): q for n, (_, q) in reversed(list(zip(nomes, datas, strict=True)))}
    return [(n, primeiro[n, x]) for n, x in vistos]


def _data_na_linha_de_cima(texto: str) -> str:
    linhas = [x for x in texto.splitlines() if x.strip()]
    so = r"\s*\d{1,2}/\d{1,2}/(?:20)?\d\d\s*"
    depois = [x[m.end():] if (m := re.match(so + r"(?=[^\W\d]{3})", x)) else "" for x in linhas]
    certas = [bool(x) for x in depois]
    if sum(certas) < 3 or not any(_so_pista(re.split(r"\s\d{1,2}[:h]\d\d", x)[0].strip()) for x in depois if x):
        return texto
    out: list[str] = []
    for i, x in enumerate(linhas):
        if out and re.fullmatch(so, linhas[i - 1]) and re.match(r"\s*[^\W\d]{3}", x) and any(certas[i + 1:i + 2]):
            out[-1] = f"{out[-1].strip()} {x.strip()}"
        else:
            out.append(x)
    return "\n".join(out)


def _temporada_dupla(texto: str) -> str:
    for m in re.finditer(r"(?<![\d/.-])(20\d\d)\s?[/–-]\s?(20)?(\d\d)(?![\d/.-])", texto):
        if int(m[3]) == (int(m[1]) + 1) % 100:
            return f"{m[1]}/20{m[3]}"
    return ""


def _ano_do_texto(texto: str) -> str:
    ano = r"\b(20\d\d)\b(?!\s*[/.-]\s*\d)"
    linhas = [re.sub(r"\b\d{1,2}[/.-]\d{1,2}[/.-]20\d\d\b|\b20\d\d-\d\d-\d\d\b", " ", _limpo(x)) for x in texto.splitlines()]
    da_temporada = [m[1] for x in linhas if re.search(
        r"campeonat|temporada|calend|season|championship|\bcopa\b|\bcup\b|\btaca\b|\bserie", x)
        and not re.search(r"fundad|criad|desde|since|founded|campeao de|atualizad", x) for m in [re.search(ano, x)] if m]
    if da_temporada:
        return da_temporada[0]
    outros = [m[1] for x in linhas if not re.search(r"fundad|criad|desde|since|founded|atualizad|updated", x)
              for m in [re.search(ano, x)] if m]
    if outros:
        return outros[0]
    m = re.search(r"\b(20\d\d)\b", texto)
    return m[1] if m else ""


def calendario(texto: str) -> list[dict]:
    from radiochefe.pista_pelo_nome import mesmo_lugar

    texto = _data_na_linha_de_cima(texto)
    ano = _temporada_dupla(texto) or _ano_do_texto(texto)
    escritas = {n: _limpo(x).strip() for n, x in enumerate(texto.splitlines())}
    pistas_em: list[int] = []
    listas: dict[str, list[tuple[str, re.Match | None]]] = {
        "numerada": [], "datada": [], "data_depois": [], "nomeada": [], "pistas": []}
    for n_linha, linha in enumerate(texto.splitlines()):
        limpa = "".join((_limpo(c) or " ")[0] if c not in "ªº°" else c for c in linha)
        rotulo = _NUMERO.match(limpa)
        if m := _ATE_O_DIA.search(limpa, rotulo.end("n") if rotulo and rotulo["palavra"] else 0):
            limpa, linha = (x[:m.start()] + " " * (m.end() - m.start()) + x[m.end():] for x in (limpa, linha))
        juntas = [p for p in re.split(r"\s*(?:[,;>→]|\be\b|\band\b)\s*", linha.split(":")[-1].strip(" .")) if p]
        uma_so = len(juntas) == 2 and mesmo_lugar(*juntas)
        if len(juntas) >= 2 and all(_so_pista(p) for p in juntas) and not uma_so:
            listas["pistas"] += [(_nome_da_etapa(p), None) for p in juntas]
            continue
        num = _NUMERO.match(limpa)
        if num and not num["palavra"] and not num["depois"] and (d := _QUANDO.search(limpa)) and d.start() <= num.start("n"):
            num = None
        i = num.end() if num else 0
        q = _QUANDO.search(limpa, i)
        if not q and (m := _SO_MES.search(limpa, i)) and (num or not limpa[:m.start()].strip(" |*•–—-")) \
                and _so_pista(_nome_da_etapa(linha[i:m.start()] + " | " + linha[m.end():])):
            q = m
        com_palavra = bool(num and (num["palavra"] or num["depois"]))
        if q and not num and not re.fullmatch(rf"[^\w]*(?:{_SEMANA}[\s,|–—-]*)?", limpa[:q.start()]):
            antes = re.fullmatch(rf"\W*([^\W\d].*?)\s*(?:[|,:(–—-]\s*)+(?:{_SEMANA}[\s,|–—-]*)?", limpa[:q.start()])
            if not antes or re.search(r"\w", re.sub(rf"\b{_SEMANA}|\d{{1,2}}[:h]\d*", "", limpa[q.end():])) \
                    or not _so_pista(linha[antes.start(1):antes.end(1)]):
                continue
            listas["data_depois"].append((_nome_da_etapa(linha[antes.start(1):antes.end(1)]), q))
            continue
        if q:
            entre = re.sub(rf"\b{_SEMANA}[\s,|–—-]*$", "", limpa[i:q.start()])
            if re.search(r"[^\W\d]", entre) and not com_palavra and not re.search(r"[|,:(–—-]\s*$", entre):
                continue
            nome = _nome_da_etapa(linha[i:i + len(entre)] + " | " + linha[q.end():])
        else:
            nome = _nome_da_etapa(linha[i:])
        if not re.search(r"[^\W\d]{2}", nome) or len(linha) > 140:
            continue
        so_pista = _so_pista(nome)
        if so_pista and (not num or int(num["n"]) == len(listas["pistas"]) + 1):
            meio = [n for n in range(pistas_em[-1] + 1, n_linha)] if pistas_em and not num and not q else []
            sobra = escritas[meio[0]] if len(meio) == 1 else ""
            if re.fullmatch(r"[a-z][a-z' .-]{2,39}", sobra) and len(sobra.split()) <= 4:
                listas["pistas"].append((_nome_da_etapa(texto.splitlines()[meio[0]]), None))
            listas["pistas"].append((nome, q))
            if not num and not q:
                pistas_em.append(n_linha)
        if not q:
            if com_palavra and num and int(num["n"]) == len(listas["nomeada"]) + 1 and len(nome.split()) <= 6 \
                    and not re.search(r"pont|point|\bpts?\b|corrida|race|\bvale\b|bonus", _limpo(nome)):
                listas["nomeada"].append((nome, None))
        elif num:
            if int(num["n"]) == len(listas["numerada"]) + 1:
                listas["numerada"].append((nome, q))
        else:
            listas["datada"].append((nome, q))
    vistas = next((x for x in listas.values() if len(x) >= 3 or len(x) == 2 and all(_so_pista(n) for n, _ in x)), [])
    sem_data = not any(q for _, q in vistas)
    if (em_blocos := _em_blocos(texto)) and (not vistas or not all(_so_pista(n) for n, _ in vistas)
                                             or sem_data and len(em_blocos) >= len(vistas)):
        vistas = em_blocos
    if any(q for _, q in vistas) and not all(q for _, q in vistas):
        vistas = [(n, None) for n, _ in vistas]
    if not all(re.search(r"[^\W\d]", n) for n, _ in vistas):
        return []
    ms = [q for _, q in vistas if q]
    datas = _datas(ms, ano) if ms else [""] * len(vistas)
    return [{"nome": nome, "data": d} for (nome, _), d in zip(vistas, datas, strict=True)]


def _corridas(frases: list[str], agenda: list[dict]) -> int | None:
    geral = None
    for f in frases:
        for m in re.finditer(r"\betapa (\d{1,2})\b[^,;]{0,25}?(?:corrida unica|1 corrida\b|(\d) corridas)"
                             r"|\bround (\d{1,2})\b[^,;]{0,25}?(?:single race|1 race\b|(\d) races)", f):
            if 0 < int(m[1] or m[3]) <= len(agenda):
                agenda[int(m[1] or m[3]) - 1]["corridas"] = int(m[2] or m[4] or 1)
        if geral is None and (m := re.search(r"(?:demais|others|other rounds|cada etapa|todas as etapas|"
                                                r"each round|every round|etapas (?:de|com|terao)|rounds (?:of|with))"
                                             r"[^.;\d]{0,25}(\d) (?:corridas?|provas?|baterias?|races?)\b", f)
                              or re.search(r"\b(\d) (?:corridas|provas|baterias|races) "
                                            r"(?:por|em cada|per|each) (?:etapa|round)", f)):
            geral = int(m[1])
    return geral if geral and 1 <= geral <= 5 else None


def _especiais(frases: list[str], agenda: list[dict]) -> None:
    rotulos: list[tuple[str, dict]] = []
    for i, e in enumerate(agenda):
        if _DUPLA.search(_limpo(e["nome"])):
            e["corridas"] = 2
        partes = [p.strip(" )") for p in re.split(r"[•·(|]|\s[-–—]\s", e["nome"]) if p.strip(" )")]
        rotulos += [(re.escape(_limpo(p)), e) for p in partes[1:] if len(p) >= 4]
        rotulos.append((rf"(?:etapa|round) {i + 1}(?!\d)", e))
        if len(partes) > 1:
            e["nome"] = partes[0]
    if agenda:
        rotulos.append((_FINAL, agenda[-1]))
    for f in frases:
        dobra = _DOBRA.search(f) if re.search(r"\b(pont\w*|bonus(?:es)?|chegada|points?|vale\w*|worth)\b", f) else None
        fixa = re.search(r"indis[ck]ar|indescart|nao (?:\w+ )?(?:ser )?descart|sem descarte"
                          r"|(?:can ?not|not) be (?:dropped|discarded)|non-?droppable", f)
        if not dobra and not fixa:
            continue
        for r, e in rotulos:
            if not re.search(rf"\b(?:{r})", f):
                continue
            if fixa:
                e["descarta"] = False
            if dobra:
                if not re.search(r"\b(somente|apenas|so|only) (?:os |the )?bonus", f):
                    e["pontos"] = 2
                if not re.search(r"\b(somente|apenas|so|only) (?:os |as |a |the )?(?:pontos|pontuacao|chegada|points|race)", f):
                    e["bonus"] = 2


LONGO = 30_000


def _de_verdade(agenda: list[dict], longo: bool) -> list[dict]:
    if longo and (not any(e["data"] for e in agenda) or 2 * sum(_so_pista(e["nome"]) for e in agenda) < len(agenda)):
        return []
    return agenda


def do_que_se_descarta(frases: list[str], out: dict[str, Any]) -> None:
    if not out.get("descartes") and not out.get("descartes_classe"):
        return
    varias = out.get("corridas_por_etapa", 1)
    nao = r"\b(?:nao|not|never|cannot)\b"
    for f in frases:
        if not re.search(r"descart|discard|\bdrop", f) or re.search(r"\bequipes?\b|\bteams?\b", f):
            continue
        regra = re.split(r"\bexce(?:cao|to)\b|\bexcept|\bde forma que\b|\bsendo que\b", f)[0]
        if "descarte_corrida" not in out and not re.search(nao + r"[^.]{0,30}descart", regra) \
                and re.search(r"\bpior|\bn ?- ?\d|\bworst|\b\d+ (?:resultados|provas|corridas|baterias|results|races)", regra) \
                and re.search(r"\b(?:provas?|corridas?|baterias?|races?)\b", f) \
                and not re.search(r"pior(?:es)? (?:\d )?etapas?|\b\d+ (?:piores )?etapas?|worst (?:\d )?(?:rounds?|events?)", f):
            out["descarte_corrida"] = True
        if not (agenda := out.get("calendario") or [
                {"nome": "", "data": "", "corridas": 0, "pontos": 1, "bonus": 1, "descarta": True}
                for _ in range(out.get("etapas_previstas", 0))]):
            continue
        quantas = 0
        if re.search(nao, f) or re.search(r"\bexce(?:cao|to)\b|\bexcept", f):
            if m := re.search(r"\b(\d) (?:ultimas|last|final) (?:provas|corridas|baterias|races)\b|"
                              r"\b(?:ultimas|last|final) (\d) (?:provas|corridas|baterias|races)\b", f):
                quantas = -(-int(m[1] or m[2]) // varias)
            elif re.search(r"\b(?:ultim[oa]|last|final) (?:evento|event|etapa|round)\b", f):
                quantas = 1
        if re.search(r"\b(?:final|termino|fim|apos|end|after)\b[^,.]{0,12}\b(?:penultim[oa]|penultimate) "
                     r"(?:etapa|evento|round|event)\b", f):
            quantas = max(quantas, 1)
        if 0 < quantas < len(agenda):
            for e in agenda[-quantas:]:
                e["descarta"] = False
            out["calendario"] = agenda


def extras(texto: str, frases: list[str], previstas: int = 0) -> dict[str, Any]:
    out: dict[str, Any] = {}
    longo = len(texto) > LONGO
    comum = {"corridas": 0, "pontos": 1, "bonus": 1, "descarta": True}
    agenda = [{**e, **comum} for e in _de_verdade(calendario(texto), longo)] or [
        {"nome": "", "data": "", **comum} for _ in range(previstas)]
    if n := _corridas(frases, agenda):
        out["corridas_por_etapa"] = n
    _especiais(frases, agenda)
    if any(e["nome"] for e in agenda) or any(any(e[k] != v for k, v in comum.items()) for e in agenda):
        out["calendario"] = agenda
        out["etapas_previstas"] = len(agenda)
    for f in frases:
        if "dsq_descarta" not in out and re.search(r"\bdsq\b|desclassific|disqualif", f) \
                and re.search(r"elegive|eligible|descart|discard|\bdrop", f) and "grid" not in f:
            out["dsq_descarta"] = not re.search(r"\b(nao|not|never|cannot|sem)\b|indiscar|indescart|inelegive|ineligible", f)
        if "falta_descarta" not in out and re.search(r"\bausencias?\b|\bfaltas?\b|\babsen", f) \
                and re.search(r"descart|discard|\bdrop", f):
            out["falta_descarta"] = not re.search(r"\b(nao|not|never|cannot|sem)\b|indescart|inelegive|ineligible", f)
        if "descarte_bonus" not in out and re.search(r"\bbonus|\bbonifica", f) and re.search(r"descartad|discarded|dropped", f):
            if re.search(r"\b(removid|perdid|retirad|removed|lost)", f):
                out["descarte_bonus"] = True
            elif re.search(r"\b(mantid|preservad|permanece|kept|keep|remain)"
                           r"|\bnao (?:\w+ )?(?:ser )?descart|not (?:be )?(?:drop|discard)", f):
                out["descarte_bonus"] = False
        if "descarte_corrida" not in out and re.search(r"descart|\bdrop|discard", f) and not re.search(r"\b(nao|sem)\b", f):
            if re.search(r"\b(?:pior(?:es)? (?:corridas?|provas?|baterias?)|worst races?)\b", f):
                out["descarte_corrida"] = True
        if "presenca" not in out and (m := re.search(r"(\d{2,3})\s?%", f)) \
                and re.search(r"presenca|participa|frequencia|attend|take part|disputar|compete in", f) \
                and re.search(r"minim|ao menos|pelo menos|menos de|exig|at least|(?:fewer|less) than|required", f) \
                and not re.search(r"\bvoltas\b|\blaps\b|experien|fastest|mais rapid", f):
            out["presenca"] = min(100, int(m[1]))
        elif "presenca" not in out and re.search(r"\b(metade|half)\b.{0,20}\b(etapas|rounds|races)\b", f) \
                and re.search(r"minim|ao menos|pelo menos|menos d[ea]|at least|(?:fewer|less) than", f):
            out["presenca"] = 50
        if "equipe_carros" not in out and re.search(r"\b(equipes?|teams?|construtor\w*|constructors?)\b", f) \
                and re.search(r"\bsoma\w*|\bcont[ae]\w*|\bpontu\w*|\bcount|\bscore|\badds?\b|\bsum|\btotal", f):
            if m := re.search(r"\b(\d) (?:melhores|best|primeiros|top|better)|\b(?:melhores|best|top) (\d)\b", f):
                out["equipe_carros"] = int(m[1] or m[2])
            elif re.search(r"\btodos os (?:pontos|pilotos|carros)|\ball (?:\w+ ){0,3}?(?:points|drivers|cars)", f):
                out["equipe_carros"] = 0
    return out
