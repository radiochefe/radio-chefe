from __future__ import annotations

import base64
import binascii
import difflib
import html
import io
import logging
import re
import statistics
import unicodedata
import zipfile
from typing import Any

from radiochefe.campeonato import PONTOS_F1, ler_pontos

log = logging.getLogger(__name__)
MAX_ARQUIVO = 25_000_000
MAX_TEXTO = 200_000
MAX_PAGINAS = 80


def _sem_acento(t: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", t) if not unicodedata.combining(c)).lower()


_TEMPO = re.compile(r"(?<!\d)(\d{1,2})\s?[:.•·;,]{1,3}\s?(\d{2})\s?[.,:•·]{1,2}\s?(\d{3})(?!\d)")
_CAB = {"nome": r"^(piloto|driver|nome|name|jogador|player|competidor)s?\b", "classe": r"\b(classe|class|categoria|category)\b",
        "melhor": r"\b(melhor|best|fastest|mais rapida)\b"}
_FORA = re.compile(r"\b(abandon\w*|dnf|retired|retirou\w*|nao (?:terminou|completou)|did not finish)\b")
_DSQ = re.compile(r"\b(desclass\w*|dsq|dq|disqualif\w*)\b")
_SOBRA = re.compile(r"^(\+?\d+ (voltas?|laps?)|lider|leader|abandon\w*|dnf|dsq|desclass\w*|retired|disqualif\w*)$")


def _tempo(t: str) -> float | None:
    m = _TEMPO.search(t)
    return int(m.group(1)) * 60 + int(m.group(2)) + int(m.group(3)) / 1000 if m and int(m.group(2)) < 60 else None


def filas(linhas: list) -> list[list]:
    linhas = [ln for ln in linhas if ln.text.strip()]
    if not linhas:
        return []
    alto = statistics.median(ln.h for ln in linhas)
    out: list[list] = []
    for ln in sorted(linhas, key=lambda z: z.x):
        c = ln.y + ln.h / 2
        perto = [(abs(c - (f[-1].y + f[-1].h / 2)), i) for i, f in enumerate(out)
                 if ln.x >= f[-1].x + f[-1].w - alto]
        d, i = min(perto, default=(1e9, 0))
        if d <= 0.85 * alto:
            out[i].append(ln)
        else:
            out.append([ln])
    return sorted(out, key=lambda f: f[0].y + f[0].h / 2)


def _longe(ln, x: float) -> float:
    return max(ln.x - x, x - (ln.x + ln.w), 0.0)


def _letras(t: str) -> int:
    return sum(c.isalpha() for c in t)


def _sem_numero(ln) -> tuple[str, float]:
    partes = list(ln.words) or [(ln.text, ln.x, ln.w)]
    while len(partes) > 1 and not _letras(partes[0][0]):
        partes = partes[1:]
    return " ".join(p[0] for p in partes), partes[0][1]


def tabela(linhas: list) -> list[dict]:
    todas = filas(linhas)
    cab: dict[str, Any] = {}
    topo = -1.0
    for f in todas:
        achou = {k: ln for ln in f for k, r in _CAB.items() if re.search(r, _sem_acento(ln.text).strip())}
        if "nome" in achou:
            cab, topo = achou, max(ln.y + ln.h for ln in f)
            break
    if cab:
        alto = cab["nome"].h
        for ln in linhas:
            if abs(ln.y - cab["nome"].y) < 3 * alto:
                for k, r in _CAB.items():
                    if k not in cab and re.search(r, _sem_acento(ln.text)):
                        cab[k] = ln
    corpo = [f for f in todas if f[0].y + f[0].h / 2 > topo]

    def candidatos(f: list) -> list:
        return [ln for ln in f if _letras(ln.text) >= 2 and _tempo(ln.text) is None
                and not _SOBRA.match(_sem_acento(ln.text).strip())]

    achados: list[tuple[list, Any]] = []
    if cab:
        x = cab["nome"].x
        larg = max(6 * cab["nome"].h, cab["nome"].w * 1.6)
        for f in corpo:
            c = min(candidatos(f), key=lambda ln: _longe(ln, x), default=None)
            if c is not None and _longe(c, x) <= larg:
                achados.append((f, c))
    else:
        for n in range(4):
            col = [(f, candidatos(f)[n]) for f in corpo if len(candidatos(f)) > n]
            if len(col) >= 2 and len({_sem_acento(_sem_numero(c)[0]) for _, c in col}) >= 0.9 * len(col):
                achados = col
                break
        if achados:
            meio = statistics.median(_sem_numero(c)[1] for _, c in achados)
            achados = [(f, c) for f, c in achados if abs(_sem_numero(c)[1] - meio) <= 6 * c.h and any(
                re.fullmatch(r"\W*\d{1,2}\W*", ln.text) for ln in f if ln.x < c.x) or re.match(r"\W*\d{1,2}\W", c.text)]
    if len(achados) < 2:
        return []

    inicios = [_sem_numero(c)[1] for _, c in achados]
    out: list[dict] = []
    for i, (f, c) in enumerate(achados):
        vizinhos = inicios[max(0, i - 3):i] + inicios[i + 1:i + 4]
        esquerda = statistics.median(vizinhos) - 0.8 * c.h
        partes = list(c.words) or [(c.text, c.x, c.w)]
        while len(partes) > 1 and (not _letras(partes[0][0]) or (partes[0][1] < esquerda and len(partes[0][0]) <= 3)):
            partes = partes[1:]
        nome = re.sub(r"^[^\w\[(]+|[^\w\])]+$", "", " ".join(p[0] for p in partes)).strip()
        nome = re.sub(r"^\d{1,2}[.):º°-]\s*(?=\S*[^\W\d])", "", nome)[:60]
        if _letras(nome) < 2:
            continue
        texto = _sem_acento(" ".join(ln.text for ln in f if ln is not c))
        melhor = classe = None
        if "melhor" in cab:
            t = min((ln for ln in f if _tempo(ln.text) is not None), key=lambda ln: abs(ln.x - cab["melhor"].x), default=None)
            if t is not None and abs(t.x - cab["melhor"].x) <= 4 * t.h:
                melhor = _tempo(t.text)
        if "classe" in cab:
            k = min((ln for ln in f if ln is not c and _letras(ln.text) >= 1),
                    key=lambda ln: _longe(ln, cab["classe"].x), default=None)
            if k is not None and _longe(k, cab["classe"].x) <= 4 * k.h:
                classe = k.text.strip()
        antes = [int(m.group(0)) for ln in f if ln.x < c.x and (m := re.fullmatch(r"\d{1,2}", ln.text.strip()))]
        out.append({"pos": antes[0] if antes else None, "nome": nome, "classe": classe, "melhor": melhor,
                    "fora": bool(_FORA.search(texto)), "dsq": bool(_DSQ.search(texto))})
    saltos = [r["pos"] - i for i, r in enumerate(out) if r["pos"]]
    ini = statistics.multimode(saltos)[0] if saltos and len(saltos) >= len(out) / 2 else 1
    for i, r in enumerate(out):
        r["pos"] = max(1, ini) + i
    return out[:60]


def _forma(nome: str) -> str:
    return re.sub(r"[^a-z0-9]", "", _sem_acento(nome)).translate(str.maketrans("olis", "0115"))


def casar(nomes: list[str], conhecidos: list[str]) -> list[str]:
    formas = {n: _forma(n) for n in dict.fromkeys(conhecidos) if n and _forma(n)}
    pares = []
    for i, nome in enumerate(nomes):
        f = _forma(nome)
        notas = sorted(((difflib.SequenceMatcher(None, f, g).ratio(), n) for n, g in formas.items()
                        if f == g or (abs(len(f) - len(g)) <= 1 and not f.startswith(g) and not g.startswith(f))),
                       reverse=True)
        if notas and f and notas[0][0] >= 0.8 and (len(notas) < 2 or notas[0][0] == 1 or notas[0][0] - notas[1][0] >= 0.08):
            pares.append((notas[0][0], -i, notas[0][1]))
    out, usados = list(nomes), {n for n in nomes if n in formas}
    for _, i, n in sorted(pares, reverse=True):
        if n not in usados and nomes[-i] not in formas:
            out[-i] = n
            usados.add(n)
    return out


def _abrir(dados: str):
    from PIL import Image

    img = Image.open(io.BytesIO(_bytes(dados)), formats=("PNG", "JPEG", "WEBP", "BMP"))
    if img.width * img.height > 40_000_000:
        raise ValueError("imagem grande demais")
    return img.convert("RGB")


def _bytes(dados: str) -> bytes:
    if len(dados) > MAX_ARQUIVO * 4 // 3 + 100:
        raise ValueError("arquivo grande demais")
    return base64.b64decode(dados.partition(",")[2] if dados.startswith("data:") else dados, validate=True)


def _ampliar(img, vezes: float) -> float:
    return max(0.3, min(vezes, 7000 / max(img.size)))


def ler_resultado(dados: str) -> dict:
    from radiochefe.vision.screen_ocr import ocr

    try:
        img = _abrir(dados)
        lidas = [tabela(ocr(img, upscale=_ampliar(img, v))) for v in (1.5, 2.5)]
    except (ValueError, OSError, binascii.Error) as e:
        log.info("print que não deu para abrir: %s", e)
        return {"ok": False, "pilotos": []}
    a, b = sorted(lidas, key=lambda t: (len(t), sum(r["melhor"] is not None for r in t)), reverse=True)
    outra = {r["pos"]: r for r in b}
    for r in a:
        o = outra.get(r["pos"])
        if o and r["melhor"] is None:
            r["melhor"] = o["melhor"]
        if o:
            r["fora"], r["dsq"] = r["fora"] or o["fora"], r["dsq"] or o["dsq"]
    return {"ok": bool(a), "pilotos": a}


_NUM = {"um": 1, "uma": 1, "one": 1, "a": 1, "dois": 2, "duas": 2, "two": 2, "tres": 3, "three": 3, "quatro": 4, "four": 4,
        "cinco": 5, "five": 5, "seis": 6, "six": 6}
_N = r"(\d{1,2}|" + "|".join(k for k in _NUM if len(k) > 1) + r")"


def _n(t: str) -> int:
    return int(t) if t.isdigit() else _NUM[t]


def _frases(t: str) -> list[str]:
    return [x.strip() for x in re.split(r"\n|;|(?<!\d)\.(?=\s|$)|(?<=\d)\.(?=\s+[a-z])", t) if x.strip()]


_BONUS = {"pole": r"pole(?:[ -]position)?", "melhor_volta": r"(?:volta mais rapida|melhor volta|vmr|"
                                                                r"fastest (?:race )?lap|best (?:race )?lap)"}
_NAO = re.compile(r"\b(nao|sem|nenhum\w*|no|not|zero|without|never)\b")


def _bonus(frases: list[str]) -> dict[str, float]:
    out: dict[str, float] = {}
    tok = re.compile(rf"(?P<pole>\b{_BONUS['pole']}\b)|(?P<melhor_volta>\b{_BONUS['melhor_volta']}\b)|"
                     r"(?<![\d.,])\+?\s?(?<!\btop )(?<!\btop-)(?P<n>\d{1,2}(?:[.,]\d)?|um|one)"
                     r"(?![\d]|\s*(?:%|:|º|°|h\b|o\b|min|seg|sec|voltas|laps|etapas|races|rounds|corridas|tentativas|carros|dias|primeir|melhores|descart|pior|drop|worst))")
    for f in frases:
        ms = list(tok.finditer(f))
        chaves = [m for m in ms if m.lastgroup != "n"]
        if not chaves or not (re.search(r"\b(ponto|pontos|pts?|points?|bonus|pontua\w*)\b", f) or len(f) <= 45):
            continue
        nums = [m for m in ms if m.lastgroup == "n"]
        nums = [m for m in nums if m.group("n")[0].isdigit() or re.match(r"\s*(?:ponto|point)", f[m.end():])]
        if not nums:
            f = re.sub(r"\bno (?=top|fim|final|grid)", "", f)
            if _NAO.search(f) and re.search(r"\b(ponto|pontos|points?|pontua\w*|bonus|score)\b", f):
                for m in chaves:
                    out.setdefault(str(m.lastgroup), 0.0)
            elif not _NAO.search(f) and re.search(
                    r"\b(?:ponto (?:extra|adicional|de bonus|bonus)|(?:extra|bonus|additional) point)\b", f):
                for m in chaves:
                    out.setdefault(str(m.lastgroup), 1.0)
            continue
        for m in chaves:
            antes = [x for x in nums if x.end() <= m.start()]
            depois = [x for x in nums if x.start() >= m.end()]
            v = (antes[-1] if antes else None) if nums[0].start() < chaves[0].start() else (depois[0] if depois else None)
            if v is not None:
                g = v.group("n")
                out.setdefault(str(m.lastgroup), 1.0 if not g[0].isdigit() else float(g.replace(",", ".")))
    return out


def _descartes(frases: list[str]) -> int | None:
    fs = [f for f in frases if re.search(r"descart|\bpior(es)?\b|\bdrop(s|ped)?\b|\b(?:worst|lowest)\b|\bdiscard", f)]
    for f in fs:
        for r in (r"(?<![\w.])" + _N + r"\s+(?:[^\W\d]+\s+){0,2}?(?:pior(?:es)?|descartes?|worst|drop|dropped|descartad[oa]s?)\b",
                  r"descartes?(?:\s+de\s+\w+)?\s*[:=|\-]\s*" + _N,
                  r"\b(?:lowest|worst|piores|menores)\s+" + _N + r"\s+"
                  r"(?:scores?|rounds?|results?|races?|resultados|etapas|corridas)\b",
                  r"(?:drop|discard|descart\w*)\D{0,30}?\b" + _N + r"\b(?!\s*%)"):
            if m := re.search(r, f):
                return min(_n(m.group(1)), 20)
        if re.search(r"\bo pior|\ba pior|the worst|seu pior|sua pior|(?:their|his|her) worst|"
                     r"(?:drop|discard)\w* (?:the|their) (?:worst|lowest) (?:round|result|race|score)\b|"
                     r"pior resultado|pior etapa|um descarte", f) \
                and not _NAO.search(f):
            return 1
    if any(re.search(r"\b(?:sem|nao ha|nao havera|no|nenhum|without)\s+(?:\w+\s+)?(?:descart|drop|discard)"
                     r"|nao (?:\w+ )?descart", f)
           for f in fs):
        return 0
    return None


def _abandono(frases: list[str]) -> bool | None:
    quem = r"abandon|\bdnf\b|nao (?:complet|termin|cruz)|retire|(?:did|do|does|who) not finish"
    for f in frases:
        m = re.search(r"pontu|ponto|\bscore|\bpoints?\b", f)
        if m and re.search(quem, f):
            resto = re.sub(r"nao (?:complet|termin|cruz)\w*|(?:did|do|does) not finish", "", f[:m.end()])
            return not (_NAO.search(resto) or re.search(r"\b0 ponto|\bperde|(?:ponto|points?)\w*\s*[:=]?\s*(?:0|zero|nenhum)\b"
                                                            r"|(?:score|pontua|recebe|marca)\w*\s+(?:no|nenhum|zero)\b", f))
    return None


def _pedaco(f: str, i: int) -> str:
    return f[f.rfind(",", 0, i) + 1:(f.find(",", i) + 1 or len(f) + 1) - 1]


def _etapas(frases: list[str], texto: str) -> int | None:
    seguidas, n = {int(x) for x in re.findall(r"\b(?:etapa|round)\s*(\d{1,2})\b", texto)} | {
        int(x) for x in re.findall(r"\b(\d{1,2})\s?[ªa]\s+etapa\b", texto)}, 0
    while n + 1 in seguidas:
        n += 1
    ditas = [(int(m.group(1)), bool(re.search(r"campeonato|temporada|calendario|total|compost|season|championship|consist", f)))
             for f in frases for m in re.finditer(r"\b(\d{1,2})\s+(?:etapas|rounds|provas)\b", f)
             if not re.search(r"pior|descart|worst|drop|apos|after|minimo|least", _pedaco(f, m.start()))]
    ditas += [(int(m.group(1)), True) for f in frases
              if (m := re.search(r"^(?:numero de |total de )?(?:etapas|rounds)\s*[:=|]\s*(\d{1,2})\b", f))]
    certas = {v for v, c in ditas if c} or {v for v, _ in ditas}
    if len(certas) == 1:
        return certas.pop()
    return n if n >= 3 else None


_QUADRO = re.compile(r"\d+(?:\.\d+)?(?: - \d+(?:\.\d+)?){2,}(?=\n)")


_QUAL = re.compile(r"\b(?:(?:corrida|bateria|race|heat|prova) +(?P<n>1|2|um|dois|one|two|i{1,2})|"
                   r"(?P<ord>[12](?=a |[ªº°]|st|nd)|primeir|segund|first|second)(?:a|[ªº°]|st|nd)? +"
                   r"(?:corrida|bateria|race|heat|prova)|"
                   r"(?P<curta>(?:corrida |prova )?(?:sprint|curta)(?: race)?)|"
                   r"(?P<longa>(?:corrida |prova )(?:principal|longa)|(?:feature|main)(?: race)?))\b")
_PRIMEIRA = {"1", "um", "one", "i", "primeir", "first"}


def _pontos_de_cada(texto: str) -> list[list[float]]:
    limpo = _sem_acento(texto)
    ms = list(_QUAL.finditer(limpo))
    qual = [0 if m["curta"] or (m["n"] or m["ord"] or "") in _PRIMEIRA else 1 for m in ms]
    achou: dict[int, list[float]] = {}
    for i, m in enumerate(ms):
        fim = min(ms[i + 1].start() if i + 1 < len(ms) else len(limpo), m.end() + 700)
        pontos = ler_pontos(limpo[m.end():fim])
        if len(pontos) >= 3 and pontos[0] > pontos[-1]:
            achou.setdefault(qual[i], pontos)
    if len(achou) < 2:
        linhas = [[float(x) for x in re.findall(r"\d{1,3}", x)] for x in limpo.splitlines()]
        for i, a in enumerate(linhas):
            if len(a) != 3 or a[0] != 1:
                continue
            ls = [a]
            while i + len(ls) < len(linhas) and linhas[i + len(ls)][:1] == [len(ls) + 1]:
                ls.append(linhas[i + len(ls)])
            cols = [[x[k] for x in ls if len(x) > k] for k in (1, 2)]
            antes = "\n".join(limpo.splitlines()[max(0, i - 3):i])
            cab = [0 if m["curta"] or (m["n"] or m["ord"] or "") in _PRIMEIRA else 1 for m in _QUAL.finditer(antes)][-2:]
            if len(ls) >= 3 and sorted(cab) == [0, 1] and all(c == sorted(c, reverse=True) and c[0] > c[-1] for c in cols):
                achou = dict(zip(cab, cols, strict=True))
                break
    return [achou[0], achou[1]] if len(achou) == 2 and achou[0] != achou[1] else []


def regras(texto: str) -> dict:
    from radiochefe.regulamento import extras, sem_repetir

    texto = (texto or "")[:MAX_TEXTO]
    limpo = sem_repetir(_sem_acento(texto))
    fr = _frases(limpo)
    out: dict[str, Any] = {}
    quadro = _QUADRO.match(texto)
    if pontos := [float(x) for x in quadro.group(0).split(" - ")] if quadro else ler_pontos(texto):
        out["pontos"] = pontos
    elif re.search(r"\bpont(?:os|uacao|uam)\b|\bpoints?\b|\bscor", limpo) and re.search(r"\b(?:formula 1|f1)\b", limpo):
        out["pontos"] = [float(x) for x in PONTOS_F1]
    if cada := _pontos_de_cada(texto):
        out["pontos"], out["pontos_2"] = cada
    out.update(_bonus(fr))
    for k, v in (("descartes", _descartes(fr)), ("abandono_pontua", _abandono(fr)), ("etapas_previstas", _etapas(fr, limpo))):
        if v is not None:
            out[k] = v
    out.update(extras(texto, fr, out.get("etapas_previstas", 0)))
    if cada:
        out.setdefault("corridas_por_etapa", 2)
    for f in fr:
        m = re.search(r"(\d{2})\s?%", f)
        if m and re.search(r"pontu|pontos|\bscore|\bpoints", f) and re.search(
                r"complet|percorr|distanc|finish|race|prova|corrida", f):
            out["percentual"] = int(m.group(1))
            break
    return out


def _do_pdf(b: bytes) -> str:
    from pypdf import PdfReader

    paginas = PdfReader(io.BytesIO(b)).pages
    texto = ""
    for p in list(paginas)[:MAX_PAGINAS]:
        texto += (p.extract_text() or "") + "\n"
        if len(texto) > MAX_TEXTO:
            break
    if len(texto.strip()) >= 40:
        return texto
    for p in list(paginas)[:10]:
        for im in p.images:
            if im.image is not None and im.image.width * im.image.height <= 40_000_000:
                texto += _da_imagem(im.image.convert("RGB")) + "\n"
    return texto


def _da_imagem(img) -> str:
    from radiochefe.vision.screen_ocr import ocr

    linhas = ocr(img, upscale=_ampliar(img, 1.5))
    if not linhas:
        return ""
    fs = filas(linhas)
    texto = "\n".join(" ".join(ln.text for ln in f) for f in fs)
    if len(linhas) < 3:
        return texto
    folha, quantas, passo = _remontar(img, linhas)
    lidas: list[list[str]] = [[] for _ in range(quantas)]
    for vezes in (0.45, 0.6, 0.8, 1.0):
        juntas: dict[int, list] = {}
        for ln in ocr(folha, upscale=vezes):
            juntas.setdefault(round((ln.y + ln.h / 2 - 50) / passo), []).append(ln)
        for k, ls in juntas.items():
            if 0 <= k < len(lidas):
                junto = " ".join(ln.text for ln in sorted(ls, key=lambda z: z.x))
                lidas[k].append(" ".join(re.sub(r"\S{0,2}[aá][l1I][o0]r", " ", junto, flags=re.I).split()))
    pontos = _posicoes(lidas)
    return (" - ".join(f"{v:g}" for v in pontos) + "\n" if pontos else "") + texto


_ORD = re.compile(r"^\W*p?\s?([\dilo|]{1,2}(?:\s[ol0](?=t?h))?[\dol0]?)\s?(?:st|nd|rd|th|lugar|coloc\w*|[º°ª.):-])?\s(.*)$", re.I)
_VAL = re.compile(r"(?<![\w,.])(\d{1,3}(?:[.,]\d)?|[il|1]{2}|[1il|][0o])\s*(?:pontos?|pts?|points?|p)?\W*$", re.I)
_ALGARISMO = str.maketrans("il|o", "1110")


def _posicoes(lidas: list[list[str]]) -> list[float]:
    posicao: list[set[int]] = []
    valor: list[float | None] = []
    for textos in lidas:
        ps: set[int] = set()
        vs: list[float] = []
        for x in textos:
            m = _ORD.match(x + " ")
            n = _VAL.search(m.group(2) if m else x)
            if m:
                d = re.sub(r"\s", "", m.group(1)).lower().translate(_ALGARISMO)
                ps |= {int(d)} | ({int(d[:-1])} if d.endswith("0") and len(d) > 1 else set())
            if n and m:
                vs.append(float(n.group(1).lower().translate(_ALGARISMO).replace(",", ".")))
        posicao.append(ps)
        valor.append(statistics.multimode(vs)[0] if vs else None)
    votos: dict[int, int] = {}
    for i, ps in enumerate(posicao):
        for x in ps:
            if 0 <= i - x + 1 < len(lidas):
                votos[i - x + 1] = votos.get(i - x + 1, 0) + 1
    ini = max(votos, key=lambda k: (votos[k], -k), default=None)
    if ini is None or votos[ini] < 3:
        return []
    out: list[float] = []
    for v in valor[ini:]:
        if v is None or (out and v > out[-1]):
            break
        out.append(v)
    achou = sum(i - ini + 1 in posicao[i] for i in range(ini, ini + len(out)))
    return out if len(out) >= 3 and out[0] > out[-1] and achou >= 0.6 * len(out) else []


def _remontar(img, linhas: list) -> tuple[Any, int, int]:
    import numpy as np
    from PIL import Image, ImageDraw, ImageFont

    a = np.asarray(img.convert("L")).astype(np.int16)
    tinta = np.abs(a - np.median(a, axis=0, keepdims=True).clip(np.median(a) - 25, np.median(a) + 25)) > 70
    tinta[:, tinta.mean(axis=0) > 0.6] = False
    tinta[tinta.mean(axis=1) > 0.4] = False
    d = np.diff(np.concatenate(([False], tinta.any(axis=1), [False])).astype(np.int8))
    faixas = [(int(s), int(e)) for s, e in zip(np.nonzero(d == 1)[0], np.nonzero(d == -1)[0], strict=True) if e - s >= 6]
    alto = statistics.median([e - s for s, e in faixas]) if len(faixas) >= 3 else statistics.median(ln.h for ln in linhas)
    if len(faixas) >= 3 and max(e - s for s, e in faixas) <= 2.5 * alto:
        faixas = [(max(0, s - 3), min(a.shape[0], e + 3)) for s, e in faixas if e - s >= 0.5 * alto]
    else:
        faixas = [(max(0, int(f[0].y - 3)), min(a.shape[0], int(f[0].y + f[0].h + 3))) for f in filas(linhas)]
    corpo = 40
    fonte = ImageFont.load_default(corpo)
    filas_novas: list[list] = []
    for y0, y1 in faixas[:80]:
        faixa = a[y0:y1]
        d = np.abs(faixa - np.median(faixa, axis=0, keepdims=True).clip(np.median(faixa) - 25, np.median(faixa) + 25))
        tinta = d > 70
        tinta[:, tinta.mean(axis=0) > 0.93] = False
        tinta[tinta.mean(axis=1) > 0.6] = False
        cols = np.nonzero(tinta.any(axis=0))[0]
        if not len(cols):
            filas_novas.append([])
            continue
        cortes = np.nonzero(np.diff(cols) > 0.9 * alto)[0]
        pedacos = [np.where(tinta[:, s:e + 1], 255 - np.minimum(d[:, s:e + 1] * 1.6, 255), 255).astype(np.uint8)
                   for s, e in zip([cols[0], *cols[cortes + 1]], [*cols[cortes], cols[-1]], strict=True)]
        filas_novas.append(pedacos)
    k = corpo / alto
    vao = corpo // 2
    larg = min(7000, max((sum(int(p.shape[1] * k) + vao + 3 * corpo for p in f) for f in filas_novas), default=10) + 6 * corpo)
    folha = Image.new("RGB", (larg, max(60, len(filas_novas) * 2 * corpo + 60)), "white")
    for i, f in enumerate(filas_novas):
        meio = 50 + i * 2 * corpo
        x = 20
        for p in f:
            ImageDraw.Draw(folha).text((x, meio), "Valor", font=fonte, fill="black", anchor="lm")
            x += 3 * corpo
            peca = Image.fromarray(p).resize((max(1, int(p.shape[1] * k)), max(1, int(p.shape[0] * k))), Image.LANCZOS)
            folha.paste(peca.convert("RGB"), (x, meio - peca.height // 2))
            x += peca.width + vao
    return folha.crop((0, 0, larg, min(folha.height, 7000))), len(filas_novas), 2 * corpo


def _do_word(b: bytes) -> str:
    with zipfile.ZipFile(io.BytesIO(b)) as z, z.open("word/document.xml") as f:
        x = f.read(20_000_000).decode("utf-8", "replace")
    linhas = re.sub(r"</w:p>(?=\s*</w:tc>)", "", x)
    linhas = re.sub(r"</w:tc>|<w:tab/>", " ", re.sub(r"</w:tr>|</w:p>|<w:br/>", "\n", linhas))
    return html.unescape(re.sub(r"<[^>]+>", "", linhas))


def texto_do_arquivo(nome: str, dados: str) -> str:
    try:
        b = _bytes(dados)
        if b.startswith(b"%PDF") or nome.lower().endswith(".pdf"):
            return _do_pdf(b)
        if nome.lower().endswith(".docx"):
            return _do_word(b)
        if b[:4] in (b"\x89PNG", b"RIFF") or b[:2] in (b"\xff\xd8", b"BM"):
            return _da_imagem(_abrir(dados))
        if b"\x00" in b[:2000] and b[:2] not in (b"\xff\xfe", b"\xfe\xff"):
            return ""
        for c in (["utf-16"] if b[:2] in (b"\xff\xfe", b"\xfe\xff") else []) + ["utf-8-sig", "cp1252"]:
            try:
                return b.decode(c)
            except UnicodeDecodeError:
                continue
    except Exception as e:  # noqa: BLE001 - arquivo de fora, estragado ou com senha: só não lê
        log.info("regulamento que não deu para abrir: %s: %s", type(e).__name__, e)
    return ""
