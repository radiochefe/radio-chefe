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
from radiochefe.quadro_de_pontos import COMPRIDO, escrita_com_pontos, pontuacao, sem_quebra
from radiochefe.quadro_no_print import tabelas_do_print

log = logging.getLogger(__name__)
MAX_ARQUIVO = 25_000_000
MAX_TEXTO = 600_000
MAX_PAGINAS = 80


def _sem_acento(t: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", t) if not unicodedata.combining(c)).lower()


_TEMPO = re.compile(r"(?<!\d)(\d{1,2})\s?[:.•·;,]{1,3}\s?(\d{2})\s?[.,:•·]{1,2}\s?(\d{3})(?!\d)")
_CAB = {"nome": r"^(piloto|driver|nome|name|jogador|player|competidor|racer|corredor|gamertag|nick\w*)s?\b(?! (?:da |de |do )?"
                r"(?:equipe|time|team|carro|car)\b)", "classe": r"\b(classe|class|categoria|category)\b",
        "melhor": r"\b(melhor|mejor|best|fastest|mais rapida)\b"}
_TITULO = re.compile(r"(pos|pos\.|posicao|p|#|no|n[º°o.]?|col\w*|lugar|piloto|driver|nome|name|jogador|player|competidor|"
                     r"equip\w*|team|time|carro|car|veiculo|vehicle|voltas|laps|vueltas|melhor|mejor|best|fastest|tempo|time|gap|dif\w*|status|situacao|"
                     r"estado|pts|pontos|points|puntos|class\w*|categ\w*|pais|country)\b")
_FORA = re.compile(r"\b(aband\w*|dnf|ab|ret|nc|retired|retirou\w*|nao (?:terminou|completou)|did not finish)\b")
_DSQ = re.compile(r"\b(desclass\w*|descalif\w*|dsq|dq|disqualif\w*)\b")
_NAO_LARGOU = re.compile(r"\b(dns|nao (?:largou|participou|correu)|did not (?:start|race)|no largo|ausente|absent|w/?o)\b")
_SOBRA = re.compile(r"^(\+?\d+ (voltas?|laps?|vueltas?)|lider|leader|winner|vencedor|abandon\w*|dnf|dns|dsq|desclass\w*|"
                    r"descalif\w*|retired|disqualif\w*)$")


def _tempo(t: str) -> float | None:
    m = _TEMPO.search(t)
    return int(m.group(1)) * 60 + int(m.group(2)) + int(m.group(3)) / 1000 if m and int(m.group(2)) < 60 else None


def _tempo_solto(t: str) -> float | None:
    m = re.fullmatch(r"\W*(\d{1,2})\s?[:.;]?\s?([0-5]\d)\s?[.,:]\s?(\d{3})\W*", t.strip())
    return _tempo(t) or (int(m[1]) * 60 + int(m[2]) + int(m[3]) / 1000 if m else None)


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


_POS = re.compile(r"\W*p?\s?(\d{1,3})\s?(?:[º°ª.oa]|st|nd|rd|th)?\W*", re.I)
_SEM_POS = re.compile(r"\W*(?:dnf|dsq|dq|dns|nc|ab|ret|dnq)\W*", re.I)


def _antes(f: list, c) -> list[set[int]]:
    out: list[set[int]] = []
    for ln in f:
        if ln.x >= c.x or ln is c:
            continue
        if m := _POS.fullmatch(ln.text.strip()):
            n = int(m[1])
            out.append({n} | ({n // 10} if n >= 10 and n % 10 == 0 else set()))
        elif _SEM_POS.fullmatch(ln.text.strip()):
            out.append(set())
    return out


def _colunas_de(fs: list[list]) -> list[list[float]]:
    grupos: list[list[float]] = []
    for x, h in sorted((ln.x, ln.h) for f in fs for ln in f):
        if grupos and x - grupos[-1][-1] <= 0.6 * h:
            grupos[-1].append(x)
        else:
            grupos.append([x])
    return [g for g in grupos if len(g) >= 0.5 * len(fs)]


def tabela(linhas: list) -> list[dict]:
    todas = filas(linhas)
    cab: dict[str, Any] = {}
    topo = -1.0
    melhor_nota = 0
    for f in todas:
        achou = {k: ln for ln in f for k, r in _CAB.items() if re.search(r, _sem_acento(ln.text).strip())}
        nota = sum(bool(_TITULO.match(_sem_acento(ln.text).strip())) for ln in f)
        if "nome" in achou and nota > melhor_nota and not any(_tempo(ln.text) for ln in f):
            cab, topo, melhor_nota = achou, max(ln.y + ln.h for ln in f), nota
    if cab:
        alto = cab["nome"].h
        for ln in linhas:
            if abs(ln.y - cab["nome"].y) < 3 * alto:
                for k, r in _CAB.items():
                    if k not in cab and re.search(r, _sem_acento(ln.text)):
                        cab[k] = ln
    corpo = [f for f in todas if f[0].y + f[0].h / 2 > topo
             and sum(bool(_TITULO.fullmatch(_sem_acento(ln.text).strip(" .:"))) for ln in f if _letras(ln.text) > 1) < 2]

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
        cheia = statistics.median(len(f) for f, _ in achados) if achados else 0
        achados = [(f, c) for f, c in achados if len(f) >= 0.5 * cheia]
    else:
        for n in range(4):
            col = [(f, candidatos(f)[n]) for f in corpo if len(candidatos(f)) > n]
            if len(col) >= 2 and len({_sem_acento(_sem_numero(c)[0]) for _, c in col}) >= 0.9 * len(col):
                achados = col
                break
        if achados:
            meio = statistics.median(_sem_numero(c)[1] for _, c in achados)
            alinhados = [(f, c) for f, c in achados if abs(_sem_numero(c)[1] - meio) <= 6 * c.h]
            com_pos = [bool(_antes(f, c)) or bool(re.match(r"\W*\d{1,2}\W", c.text)) for f, c in alinhados]
            cols = [statistics.median(v) for v in _colunas_de([f for (f, _), p in zip(alinhados, com_pos, strict=True) if p])]
            achados = [(f, c) for (f, c), p in zip(alinhados, com_pos, strict=True)
                       if p or sum(any(abs(ln.x - x) <= c.h for ln in f if ln is not c) for x in cols) >= 2]
    if len(achados) < 2:
        return []

    inicios = [_sem_numero(c)[1] for _, c in achados]
    out: list[dict] = []
    cols = [statistics.median(v) for v in _colunas_de([f for f, _ in achados])]
    nome_x = statistics.median(inicios)
    depois = min((x for x in cols if x > nome_x + 3 * achados[0][1].h), default=None)
    com_nome = {id(f) for f, _ in achados}
    for f in corpo:
        certas = [ln for ln in f if any(abs(ln.x - x) <= 0.8 * ln.h for x in cols)]
        if id(f) not in com_nome and len(certas) >= max(2, 0.5 * len(cols)) and depois \
                and not any(nome_x - 2 * ln.h <= ln.x < depois - ln.h and _letras(ln.text) >= 2 for ln in f):
            ln = certas[-1]
            texto = _sem_acento(" ".join(x.text for x in f))
            out.append({"pos": None, "nome": "", "classe": None, "melhor": None, "y": ln.y + ln.h / 2, "h": ln.h,
                        "caixa": (nome_x, depois), "fora": bool(_FORA.search(texto)), "dsq": bool(_DSQ.search(texto)),
                        "dns": bool(_NAO_LARGOU.search(texto)), "_n": _antes([x for x in f if x.x < nome_x], ln)})
    for i, (f, c) in enumerate(achados):
        vizinhos = inicios[max(0, i - 3):i] + inicios[i + 1:i + 4]
        esquerda = statistics.median(vizinhos) - 0.8 * c.h
        partes = list(c.words) or [(c.text, c.x, c.w)]
        do_nome = partes[0][0].isdigit() and len(vizinhos) >= 2 and abs(partes[0][1] - esquerda - 0.8 * c.h) <= 0.5 * c.h
        while len(partes) > 1 and not do_nome and (not _letras(partes[0][0])
                                                   or (partes[0][1] < esquerda and len(partes[0][0]) <= 3)):
            partes = partes[1:]
        nome = re.sub(r"^[^\w\[(]+|[^\w\])]+$", "", " ".join(p[0] for p in partes)).strip()
        nome = nome.replace(")(", "X")
        nome = re.sub(r"^\d{1,2}[.):º°-]\s*(?=\S*[^\W\d])", "", nome)[:60]
        if _letras(nome) < 2:
            continue
        texto = _sem_acento(" ".join(ln.text for ln in f if ln is not c))
        melhor = classe = None
        if "melhor" in cab:
            t = min((ln for ln in f if _tempo_solto(ln.text) is not None), key=lambda ln: abs(ln.x - cab["melhor"].x),
                    default=None)
            if t is not None and abs(t.x - cab["melhor"].x) <= 4 * t.h:
                melhor = _tempo_solto(t.text)
        if "classe" in cab:
            k = min((ln for ln in f if ln is not c and _letras(ln.text) >= 1),
                    key=lambda ln: _longe(ln, cab["classe"].x), default=None)
            if k is not None and _longe(k, cab["classe"].x) <= 4 * k.h:
                classe = k.text.strip()
        out.append({"pos": None, "nome": nome, "classe": classe, "melhor": melhor, "y": c.y + c.h / 2,
                    "h": c.h, "tempo_x": cab["melhor"].x if "melhor" in cab else None,
                    "fora": bool(_FORA.search(texto)), "dsq": bool(_DSQ.search(texto)), "dns": bool(_NAO_LARGOU.search(texto)),
                    "_n": _antes(f, c) or [{int(m[1])} for m in [re.match(r"\W*(\d{1,2})\W", c.text)] if m]})
    return _numerar(sorted(out, key=lambda r: r["y"]))


def _acertar_letras(nome: str) -> str:
    nome = re.sub(r"(?<=\S) I (?=\S)", " | ", nome)
    return re.sub(r"(?<=[a-zà-ÿ])I(?=[a-zà-ÿ])|(?<=[a-zà-ÿ]{2})I$", "l", nome) if not re.search(r"\bMcI", nome) else nome


def _numerar(out: list[dict]) -> list[dict]:
    votos: dict[int, int] = {}
    for i, r in enumerate(out):
        for x in {x - i for ns in r["_n"] for x in ns}:
            votos[x] = votos.get(x, 0) + 1
    ini = max(votos, key=lambda k: (votos[k], -abs(k - 1)), default=1)
    lida = votos.get(ini, 0) >= max(2, 0.4 * sum(any(r["_n"]) for r in out))
    for i, r in enumerate(out):
        r["pos"], r["lida"] = (max(1, ini) if lida else 1) + i, lida
    return out[:60]


def _forma(nome: str) -> str:
    f = re.sub(r"[^a-z0-9]", "", _sem_acento(nome))
    return f.replace("ij", "u").replace("w", "iu").replace("rn", "m").translate(str.maketrans("olis", "0115"))


_SIGLA_TIME = re.compile(r"^\s*[\[(](?:[^\])\s]{1,8}[\])]\s*|\S{1,8}\s+)")


def _miolo(nome: str) -> str:
    f = _forma(_SIGLA_TIME.sub("", nome))
    return m[1] if (m := re.fullmatch(r"xx?(.{2,}?)x?x", f)) else f


def _outro_numero(a: str, b: str) -> bool:
    x, y = _sem_acento(a), _sem_acento(b)
    trocas = [(p, q) for p, q in zip(x, y, strict=False) if p != q]
    return len(x) == len(y) and bool(trocas) and all(p.isdigit() and q.isdigit() for p, q in trocas)


def casar(nomes: list[str], conhecidos: list[str]) -> list[str]:
    formas = {n: _forma(n) for n in dict.fromkeys(conhecidos) if n and _forma(n)}
    pares = []
    for i, nome in enumerate(nomes):
        f = _forma(nome)
        notas = sorted(((min(difflib.SequenceMatcher(None, f, g).ratio(),
                             difflib.SequenceMatcher(None, _miolo(nome), _miolo(n)).ratio()), n) for n, g in formas.items()
                        if f == g or (abs(len(f) - len(g)) <= 1 and not f.startswith(g) and not g.startswith(f))),
                       reverse=True)
        notas = [x for x in notas if not _outro_numero(nome, x[1])]
        m = re.fullmatch(r"[a-z]{1,3}\s+([A-ZÀ-Þ\d .]{3,})", nome)
        sem = [n for n in formas if m and "[" in n and _miolo(n) == _forma(m[1])] or [
            n for n in formas if _forma(_SIGLA_TIME.sub("", n)) == _forma(_SIGLA_TIME.sub("", nome))
               and (("[" in n) != ("[" in nome) or ("[" in nome and not re.match(r"\s*\[\w+\]", nome)))]
        if len(sem) == 1 and not (notas and notas[0][0] == 1):
            notas = [(0.99, sem[0])]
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


def _passo(a: list[dict]) -> float:
    return statistics.median(y["y"] - x["y"] for x, y in zip(a, a[1:], strict=False)) if len(a) > 1 else 0.0


def _completar(a: list[dict], b: list[dict]) -> None:
    formas = {_forma(r["nome"]): r for r in a if r["nome"]}
    par = {i: formas[_forma(o["nome"])] for i, o in enumerate(b) if o["nome"] and _forma(o["nome"]) in formas}
    desvio = statistics.median(r["y"] - b[i]["y"] for i, r in par.items()) if par else 0.0
    usados = {id(r) for r in par.values()}
    passo = _passo(a)
    for i, o in enumerate(b):
        y = o["y"] + desvio
        r = par.get(i) or min((r for r in a if id(r) not in usados and abs(r["y"] - y) <= 0.5 * passo),
                              key=lambda r: abs(r["y"] - y), default=None)
        if r is None:
            if not any(abs(r["y"] - y) <= 0.3 * passo for r in a):
                a.append({**o, "y": y})
            continue
        usados.add(id(r))
        r.setdefault("_t", [r["melhor"]]).append(o["melhor"])
        r["melhor"] = r["melhor"] or o["melhor"]
        r["classe"] = r["classe"] or o["classe"]
        r["fora"], r["dsq"], r["dns"] = r["fora"] or o["fora"], r["dsq"] or o["dsq"], r["dns"] or o["dns"]
        r["_n"] = r["_n"] + [n for n in o["_n"] if n not in r["_n"]]
        r["nome"] = min(filter(None, (r["nome"], o["nome"])), key=_estranho, default="")
    a.sort(key=lambda r: r["y"])


def _so_o_nome(img, r: dict) -> str:
    from radiochefe.vision.screen_ocr import ocr

    x0, x1 = r["caixa"]
    h = r["h"]
    celula = img.crop((max(0, int(x0 - 0.5 * h)), max(0, int(r["y"] - 0.9 * h)), min(img.width, int(x1 - 0.2 * h)),
                       min(img.height, int(r["y"] + 0.9 * h))))
    lidos: list[str] = []
    for v in (4.0, 3.0, 2.0, 5.0):
        t = " ".join(ln.text for ln in ocr(celula, upscale=_ampliar(celula, v))).strip()
        if _letras(t) >= 2:
            lidos.append(re.sub(r"^[^\w\[(]+|[^\w\])]+$", "", t)[:60])
    return min(lidos, key=_estranho, default="")


def _conferir_tempos(img, a: list[dict]) -> None:
    from radiochefe.vision.screen_ocr import ocr

    xs = [r["tempo_x"] for r in a if r.get("tempo_x") is not None]
    if not xs or sum(r["melhor"] is not None for r in a) <= 0.6 * len(a):
        return
    x, h = statistics.median(xs), statistics.median(r["h"] for r in a)
    votos = [[t for t in r.get("_t", [r["melhor"]]) if t] for r in a]

    def ler(y0: float, y1: float, v: float, quais: list[int]) -> None:
        dx, dy = max(0, int(x - 0.8 * h)), max(0, int(y0 - 0.9 * h))
        pedaco = img.crop((dx, dy, min(img.width, int(x + 7 * h)), min(img.height, int(y1 + 0.9 * h))))
        for ln in ocr(pedaco, upscale=_ampliar(pedaco, v)):
            t = _tempo_solto(ln.text)
            i = min(quais, key=lambda k: abs(a[k]["y"] - ln.y - ln.h / 2 - dy))
            if t is not None and abs(a[i]["y"] - ln.y - ln.h / 2 - dy) < 0.8 * h:
                votos[i].append(t)

    todos = list(range(len(a)))
    for v in (2.0, 3.0, 4.0):
        ler(a[0]["y"], a[-1]["y"], v, todos)

    def certo(v: list[float]) -> float | None:
        quem = statistics.multimode(v)
        return quem[0] if len(quem) == 1 and (v.count(quem[0]) > 1 or len(v) == 1) else None

    for i in todos:
        if certo(votos[i]) is None and not a[i]["dns"]:
            for v in (3.0, 4.0, 5.0):
                ler(a[i]["y"], a[i]["y"], v, [i])
    lidos = [certo(v) for v in votos]
    meio = statistics.median([t for t in lidos if t] or [0.0])
    for r, t in zip(a, lidos, strict=True):
        r["melhor"] = t if t and t >= 0.9 * meio else None


def _estranho(nome: str) -> tuple[int, int]:
    pares = sum(nome.count(x) - nome.count(y) != 0 for x, y in ("()", "[]"))
    return pares + sum(c in "•·~|" for c in nome), -len(nome)


def ler_resultado(dados: str) -> dict:
    try:
        a = ler_imagem(_abrir(dados))
    except (ValueError, OSError, binascii.Error) as e:
        log.info("print que não deu para abrir: %s", e)
        return {"ok": False, "pilotos": []}
    return {"ok": bool(a), "pilotos": a}


def ler_imagem(img) -> list[dict]:
    from radiochefe.vision.screen_ocr import ocr

    lidas = [tabela(ocr(img, upscale=_ampliar(img, v))) for v in (1.5, 2.5)]
    a, b = sorted(lidas, key=lambda t: (len(t), sum(r["melhor"] is not None for r in t)), reverse=True)
    _completar(a, b)
    if len(a) >= 4:
        passo = _passo(a)
        buracos = [(x["y"], y["y"]) for x, y in zip(a, a[1:], strict=False) if 1.6 * passo < y["y"] - x["y"] < 6 * passo]
        for de, ate in buracos[:4]:
            y0 = max(0, int(de - 1.6 * passo))
            pedaco = img.crop((0, y0, img.width, min(img.height, int(ate + 1.6 * passo))))
            for v in (2.0, 3.0):
                novas = [{**r, "y": r["y"] + y0} for r in tabela(ocr(pedaco, upscale=_ampliar(pedaco, v)))]
                _completar(a, [r for r in novas if de + 0.5 * passo < r["y"] < ate - 0.5 * passo])
    for r in a:
        if not r["nome"] and not r["dns"] and r.get("caixa"):
            r["nome"] = _so_o_nome(img, r)
    _conferir_tempos(img, a)
    a = _numerar([r for r in sorted(a, key=lambda r: r["y"]) if not r["dns"]])
    for r in a:
        if not r["nome"]:
            r["nome"], r["duvida"] = f"? {r['pos']}", True
        r["nome"] = _acertar_letras(r["nome"])
        for k in ("_n", "y", "h", "caixa", "dns", "tempo_x", "_t"):
            r.pop(k, None)
    return a


_NUM = {"um": 1, "uma": 1, "one": 1, "a": 1, "dois": 2, "duas": 2, "two": 2, "tres": 3, "three": 3, "quatro": 4, "four": 4,
        "cinco": 5, "five": 5, "seis": 6, "six": 6}
_POR_EXTENSO = "|".join(k for k in _NUM if k not in ("a", "um", "one", "uma"))
_N = r"(\d{1,2}|" + "|".join(k for k in _NUM if len(k) > 1) + r")"


def _n(t: str) -> int:
    return int(t) if t.isdigit() else _NUM[t]


def _frases(t: str) -> list[str]:
    return [x.strip() for x in re.split(r"\n|;|(?<!\d)\.(?=\s|$)|(?<=\d)\.(?=\s+[a-z])", t) if x.strip()]


_BONUS = {"pole": r"(?:pole(?:[ -]position)?|(?:melhor tempo|mais rapido) (?:n[oa]|d[oa]) (?:treino )?classificat?\w*)",
          "melhor_volta": r"(?:volta mais rapida|melhor volta|vmr|"
                                                                r"fastest (?:race )?lap|best (?:race )?lap)",
          "treino": r"(?:(?:mais rapido|melhor tempo|melhor volta|volta mais rapida|vencedor|lider|primeiro|1º|"
                    r"fastest(?: driver| lap)?|best (?:time|lap)) (?:d[oe]|n[oa]|in|of)(?: the)? )?"
                    r"(?:treinos? livres?|free practice|practice session)"}
_NAO = re.compile(r"\b(nao|sem|nenhum\w*|no|not|zero|without|never)\b")


def _bonus(frases: list[str]) -> dict[str, float]:
    out: dict[str, float] = {}
    tok = re.compile(rf"(?P<treino>\b{_BONUS['treino']}\b)|(?P<pole>\b{_BONUS['pole']}\b)|"
                     rf"(?P<melhor_volta>\b{_BONUS['melhor_volta']}\b)|"
                     r"(?<!artigo)(?<!artigo )(?<!article)(?<!article )"
                     r"(?<![\d.,])(?<!\d[:h])\+?\s?(?<!\btop )(?<!\btop-)(?P<n>\d{1,2}(?:[.,]\d)?|um|one|" + _POR_EXTENSO + r")"
                     r"(?![\d]|\s*(?:%|:|º|°|a (?:prova|corrida|etapa|bateria)|h(?:\b|\d)|o\b|min|seg|sec|"
                     r"voltas|laps|etapas|races|rounds|corridas|tentativas|carros|dias|primeir|melhores|descart|pior|drop|worst))")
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
            if v is None and antes and not _NAO.search(f):
                v = antes[-1]
            if v is not None:
                g = v.group("n")
                out.setdefault(str(m.lastgroup), float(_NUM.get(g, 1)) if not g[0].isdigit() else float(g.replace(",", ".")))
    return out


def _descartes(frases: list[str]) -> int | None:
    for f in frases:
        if re.search(r"descart|discard|\bdrop", f) and (m := re.search(r"\(\s?n\s?-\s?(\d)\s?\)", f)):
            return int(m[1])
        if re.search(r"\bnenhum\w* (?:\w+ ){1,4}(?:ser )?descart", f):
            return 0
    fs = [f for f in frases if re.search(r"descart|\bpior(es)?\b|\bdrop(s|ped)?\b|\b(?:worst|lowest)\b|\bdiscard", f)]
    for f in fs:
        for r in (r"(?<![\w.])" + _N + r"\s+(?:[^\W\d]+\s+){0,2}?(?:pior(?:es)?|descartes?|worst|drop|dropped|descartad[oa]s?)\b",
                  r"descartes?(?:\s+de\s+\w+)?\s*[:=|\-]\s*" + _N,
                  r"\b(?:lowest|worst|piores|menores)\s+" + _N + r"\s+"
                  r"(?:scores?|rounds?|results?|races?|resultados|etapas|corridas)\b",
                  r"(?:drop|discard|descart\w*)\D{0,30}?\b" + _N + r"\b(?!\s*%)"):
            if (m := re.search(r, f)) and _n(m.group(1)) <= 10:
                return _n(m.group(1))
        if re.search(r"\bo pior|\ba pior|the worst|seu pior|sua pior|(?:their|his|her) worst|"
                     r"\bworst (?:round|result|race|score|finish)\b[^.]*\b(?:drop|discard)|"
                     r"(?:drop|discard)\w* (?:the|their) (?:worst|lowest) (?:round|result|race|score)\b|"
                     r"pior resultado|pior etapa|um descarte", f) \
                and not _NAO.search(f):
            return 1
    if any(re.search(r"\b(?:sem|nao ha|nao havera|no|nenhum|without)\s+(?:\w+\s+)?(?:descart|drop|discard)"
                     r"|nao (?:\w+ )?descart", f)
           for f in fs):
        return 0
    return None


_NOME_CLASSE = (r"(?:lmp[123]|lmdh|lmh|gtp|gtd(?: pro)?|gt[1-5](?: ?gen ?\d)?|gte|hypercars?|tcr|p[1-4]|"
                r"(?<=classe )(?:pro|am|light|super)|(?<=categoria )(?:pro|am|light|super))\b")


def _descartes_por_classe(frases: list[str]) -> tuple[int, dict[str, int]]:
    from radiochefe.campeonato import classe_certa

    por: dict[str, int] = {}
    soltos: list[int] = []
    for f in frases:
        if not re.search(r"descart|\bdrop|discard|\bpior|\bworst", f) \
                or re.search(r"\bequipes?\b|\bteams?\b|construt|constructor|manufact", f):
            continue
        ditas = [re.sub(r"s$", "", m[0]) if m[0].startswith("hyper") else m[0] for m in re.finditer(rf"\b{_NOME_CLASSE}", f)]
        if len(pares := re.findall(rf"\b(\d) (?:descartes? |drops? |dropped rounds? )?(?:na|no|da|em|para|in|for)(?: a| o)?"
                                   rf"(?: classe| categoria| class)? ({_NOME_CLASSE})", f)) >= 2:
            por.update({classe_certa(c.upper()): int(n) for n, c in pares})
            continue
        onde = [m.start() for m in re.finditer(rf"\b{_NOME_CLASSE}", f)]
        partes = [(c, _descartes([f[a:b]])) for c, a, b in zip(ditas, onde, [*onde[1:], len(f)], strict=False)]
        com = [(c, n) for c, n in partes if n is not None]
        if len(com) >= 2:
            por.update({classe_certa(c.upper()): n for c, n in com})
        elif (n := _descartes([f])) is not None:
            if ditas:
                por.update({classe_certa(c.upper()): n for c in ditas})
            else:
                soltos.append(n)
    if len({*por.values(), *soltos}) < 2 or len(set(soltos)) > 1 or not por:
        return 0, {}
    geral = soltos[0] if soltos else min(por.values())
    return geral, {c: n for c, n in por.items() if n != geral}


def _melhor_a_tabela(tabela_p: dict, lido: dict, cada: bool) -> bool:
    if len(tabela_p["pontos"]) < len([x for x in lido.get("pontos") or [] if x]):
        return False
    if not cada:
        return True
    outras = [tabela_p.get("pontos_2"), *(x["pontos"] for x in tabela_p.get("tabelas", []))]
    return any(x and len(x) >= len(lido.get("pontos_2") or []) for x in outras)


def _tabela_de_cada_etapa(out: dict) -> None:
    vale = dict(out.pop("etapas_da_tabela", {}))
    tabelas = out.get("tabelas") or []
    agenda = out.get("calendario") or []
    vezes = {e["pontos"] for e in agenda if e["pontos"] != 1}
    if not vale and tabelas and all(x["pontos"] in [[p * v for p in out["pontos"]] for v in vezes] for x in tabelas):
        tabelas = []
        out.pop("tabelas")
    if vale and (not agenda or len(agenda) >= max(vale)):
        vazia = {"nome": "", "data": "", "corridas": 0, "pontos": 1, "bonus": 1, "descarta": True}
        agenda = agenda or [dict(vazia) for _ in range(max(max(vale), out.get("etapas_previstas", 0)))]
        out["calendario"], out["etapas_previstas"] = agenda, len(agenda)
    elif agenda:
        from radiochefe.pista_pelo_nome import mesmo_lugar

        vale = {}
        for i, x in enumerate(tabelas, 1):
            nome = re.sub(r"\b\d+ ?(?:h|hs|horas?|hours?|min|km)\b|\brace\b|\bde\b|\bof\b|\bprova\b", " ", _sem_acento(x["nome"]))
            nome = " ".join(nome.split())
            if re.search(r"\bultima etapa|etapa final|grande final|last round|final round|season finale", nome):
                vale[len(agenda)] = i
            elif len(nome) >= 3:
                quais = [n for n, e in enumerate(agenda, 1) if e["nome"] and mesmo_lugar(nome, e["nome"])]
                vale.update({n: i for n in quais})
    else:
        vale = {}
    for n, i in vale.items():
        agenda[n - 1] = {**agenda[n - 1], "tabela": i, "pontos": 1}


def _abandono(frases: list[str]) -> bool | None:
    quem = r"abandon(?!n)|\bdnf\b|nao (?:complet|termin|cruz)|(?<!seront )\bretire[ds]\b" \
           r"|\b(?:who|that|cars?|drivers?|you) retire\b" \
           r"|retirement|(?:did|do|does|who) not finish"
    for f in frases:
        m = re.search(r"pontu|ponto|\bscore|\bpoints?\b", f)
        if m and re.search(quem, f) and not re.search(r"\bqualifying\b|sessao de classificacao|treino classificatorio", f):
            resto = re.sub(r"nao (?:complet|termin|cruz)\w*|(?:did|do|does) not finish", "", f[:m.end()])
            return not (_NAO.search(resto) or re.search(r"\b0 ponto|\bperde|(?:ponto|points?)\w*\s*[:=]?\s*(?:0|zero|nenhum)\b"
                                                            r"|(?:score|pontua|recebe|marca)\w*\s+(?:no|nenhum|zero)\b"
                                                            r"|\b(?:sera|seja|e|vale|fica|fara|will be|is|gets?|leva)"
                                                            r"\s+(?:de |com |igual a )?(?:0|zero)\b(?![.,]\d)", f))
    return None


def _pedaco(f: str, i: int) -> str:
    return f[f.rfind(",", 0, i) + 1:(f.find(",", i) + 1 or len(f) + 1) - 1]


def _etapas(frases: list[str], texto: str) -> int | None:
    seguidas, n = {int(x) for x in re.findall(r"\b(?:etapa|round)\s*(\d{1,2})\b", texto)} | {
        int(x) for x in re.findall(r"\b(\d{1,2})\s?[ªa]\s+etapa\b", texto)}, 0
    while n + 1 in seguidas:
        n += 1
    do_campeonato = re.compile(r"campeonato|temporada|calendario|total|compost|season|championship|consist")
    outra_coisa = re.compile(r"\bminim|\bmaxim|at least|up to|menos de|\bproximas|mesmo final de semana|convidar|participad")
    ditas = [(int(m.group(1) or m.group(2)), bool(do_campeonato.search(f)))
             for f in frases if not outra_coisa.search(f)
             for m in re.finditer(r"\b(\d{1,2})\s+(?:etapas|rounds|provas)\b|(?<=compost[oa] por )(\d{1,2})\s+eventos\b", f)
             if not (m[0].endswith("provas") and re.search(r"\d+ etapas|etapas? (?:com|de) ", f))
             and not re.search(r"pior|descart|worst|drop|apos|after|minimo|least", _pedaco(f, m.start()))]
    ditas += [(int(m.group(1)), True) for f in frases
              if (m := re.search(r"^(?:numero de |total de )?(?:etapas|rounds)\s*[:=|]\s*(\d{1,2})\b", f))]
    certas = {v for v, c in ditas if c} or {v for v, _ in ditas}
    if len(texto) > COMPRIDO:
        certas = {v for v, c in ditas if c}
    if len(certas) == 1:
        return certas.pop()
    return n if n >= 3 and len(texto) <= 60_000 else None


_QUADRO = re.compile(r"\d+(?:\.\d+)?(?: - \d+(?:\.\d+)?){2,}(?=\n)")


_QUAL = re.compile(r"\b(?:(?:corrida|bateria|race|heat|prova) +(?P<n>1|2|um|dois|one|two|i{1,2})|"
                   r"(?P<ord>[12](?=a |[ªº°]|st|nd)|primeir|segund|first|second)(?:a|[ªº°]|st|nd)? +"
                   r"(?:corrida|bateria|race|heat|prova)|"
                   r"(?P<curta>(?:corrida |prova )?(?:sprint|curta)(?: race)?)|"
                   r"(?P<longa>(?:corrida |prova )(?:principal|longa)|(?:feature|main)(?: race)?))\b")
_PRIMEIRA = {"1", "um", "one", "i", "primeir", "first"}


def _pontos_da_sprint(texto: str) -> list[float]:
    limpo = _sem_acento(texto)
    for m in re.finditer(r"\b(?:sprint|curta)\b", limpo):
        if p := ler_pontos(limpo[m.end():m.end() + 120].split("\n")[0]):
            return p
    return []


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


_SPRINT = r"(?:corridas? |provas? )?(?:sprints?|curtas?)(?: races?)?"
_POSTO = r"\s?(?:[ºª°.):-]|o\b)?\s*(?:lugar|colocado|place)?[\s:=-]*\d{1,3}(?:[.,]\d(?!\d))?"
_LISTA = re.compile(rf"(?<!\d)1{_POSTO}(?:[^\d\n]{{0,12}}[\n\s]*(?!1o)\d{{1,2}}(?:[ºª°]|o\b){_POSTO})+"
                    r"|(?<![\d.,/])\d{1,3}(?:[.,]\d(?!\d))?"
                    r"(?:\s*(?:pontos?|pts|points?)?\s*[-,;/|> ]\s*(?:e |and )?\d{1,3}(?!\s?[ºª°%]|\d)){2,}")
_NORMAL = r"normal|principal|longa|main|feature"
_ORDINAIS = [(re.compile(rf"\b(?:{p})\b(?=(?: lugar| colocado| place)?[\s:=-]*\d)"), f"{n}o") for n, p in enumerate(
    ("primeiro|first", "segundo|second", "terceiro|third", "quarto|fourth", "quinto|fifth", "sexto|sixth", "setimo|seventh",
     "oitavo|eighth", "nono|ninth", "decimo|tenth"), 1)]


def _com_ordinal(t: str) -> str:
    pares = list(re.finditer(r"(?:^|(?<=[\s,;(|]))(\d{1,2})[^\S\n]*[:=\-.|>)]*[^\S\n]*(\d{1,3})(?=$|[\s,;|).]|p)", t))
    trocas: list[re.Match] = []
    fila: list[re.Match] = []
    for m in [*pares, None]:
        if m and fila and int(m[1]) == len(fila) + 1 and int(m[2]) <= int(fila[-1][2]):
            fila.append(m)
            continue
        trocas += fila if len(fila) >= 2 and int(fila[0][2]) > int(fila[-1][2]) else []
        fila = [m] if m and int(m[1]) == 1 else []
    for m in reversed(trocas):
        t = f"{t[:m.start()]}{m[1]}o: {m[2]}{t[m.end():]}"
    return t


def _sprint(texto: str) -> dict:
    limpo = _sem_acento(texto)
    for r, n in _ORDINAIS:
        limpo = r.sub(n, limpo)
    limpo = _com_ordinal(limpo)
    if not re.search(rf"\b{_SPRINT}\b", limpo):
        return {}
    listas: list[tuple[int, int, list[float]]] = []
    for m in _LISTA.finditer(limpo):
        pontos = ler_pontos(m.group(0)) or [float(x) for x in re.findall(r"\d+", m.group(0))]
        if len(pontos) >= 2 and pontos[0] > pontos[-1] and all(a >= b for a, b in zip(pontos, pontos[1:], strict=False)):
            listas.append((m.start(), m.end(), pontos))
    dela, outra, fim = None, None, 0
    depois = re.compile(rf"\s*(?:pontos?|pts|points?)?[\s,]*(?:n[ao]s?|d[ao]s?|pr[ao]s?|para (?:as? )?|for|in|at|\()\s*"
                        rf"(?:the |each |cada )?(?P<sprint>{_SPRINT}\b)?[a-z0-9 ]*")
    for a, b, pontos in listas:
        m = depois.match(limpo, b)
        ditos = re.findall(rf"\b(?:(sprint|curta)|{_NORMAL})\b", limpo[fim:a])
        eh = bool(m["sprint"]) if m else bool(ditos and ditos[-1])
        fim = m.end() if m else b
        if eh and dela is None:
            dela = (a, pontos)
        elif not eh and outra is None:
            outra = (a, pontos)
    if dela and outra is None and len(listas) >= 2:
        outra, dela = (listas[0][0], listas[0][2]), (listas[1][0], listas[1][2])
    if outra and dela is None and re.search(rf"\b{_SPRINT}\b[^.\n]{{0,40}}\b(?:metade|half)\b|\b(?:metade|half)\b[^.\n]{{0,40}}"
                                            rf"\b{_SPRINT}\b", limpo):
        dela = (outra[0] + 1, [x / 2 for x in outra[1]])
    if not dela or not outra or dela[1] == outra[1]:
        return {}
    m = re.search(r"\b(?:(?:corrida|race|bateria) ?([12])|(primeir|segund|first|second)a? (?:corrida|race|bateria))\b"
                  r"[^.\n\d]{0,20}\b(?:sprint|curta)\b", limpo)
    vez = (1 if (m[1] or m[2]) in ("1", "primeir", "first") else 2) if m else 1 if dela[0] < outra[0] else 2
    um, dois = (dela[1], outra[1]) if vez == 1 else (outra[1], dela[1])
    return {"pontos": um, "pontos_2": dois, "sprint": vez}


def sem_marcas(t: str) -> str:
    t = re.sub(r"\*\*|__|~~|`", "", t)
    t = re.sub(r"(?m)^[ \t]*\|?[ \t:|-]*-{3,}[ \t:|-]*$", "", t)
    t = re.sub(r"(?m)^[ \t]*(?:#{1,6}|>+|[*•])[ \t]+", "", t)
    return re.sub(r"(?m)^[ \t]*\|[ \t]*|[ \t]*\|[ \t]*$", "", t)


_ARTIGO = re.compile(r"^\s*(?:art(?:igo)?\.?\s*)?[a-z]?\d{1,2}(?:\.\d{1,2})+(?:\.\s|\s*[-–—):]|\s+(?=[a-z]))\s*")
_DE_PONTO = re.compile(rf"\bpont(?:o|os|uacao)\b|\bpoints?\b|"
                       rf"^\W*(?:{_BONUS['pole']}|{_BONUS['melhor_volta']})[\s:=+-]*\d{{1,2}}$")
_INTERROMPIDA = re.compile(r"\blider\b|\bleader\b|\bmetade\b|\bhalf\b|"
                           r"(?:distancia|distance|tempo|duracao)[^.]{0,20}(?:previst|original|planejad|programad)"
                           r"|(?:scheduled|original|planned) (?:race |sprint )?(?:session )?(?:distance|duration)|"
                           r"interromp|suspens|suspend|presenca|participa|red.?flag|bandeira vermelha|\bstopped\b|"
                           r"\bcall the race|originally scheduled")


def regras(texto: str) -> dict:
    from radiochefe.regras_da_liga import extras_da_liga, quali, sem_bonus_triplo, sem_os_melhores
    from radiochefe.regulamento import do_que_se_descarta, extras, sem_repetir

    texto = sem_marcas((texto or "")[:MAX_TEXTO])
    comprido = len(texto) > COMPRIDO
    da_quali, texto = ([], texto) if comprido or _QUADRO.match(texto) else quali(texto, _sem_acento(texto))
    grudado = len(texto) > 300 and texto.count("\n") < 3
    aberto = re.sub(r"(?<=[a-zà-ÿ0-9.)%]) (?=(?:\d{1,2}\. )?[A-ZÀ-Ý][a-zà-ÿ])", "\n", texto) if grudado else texto
    limpo = sem_repetir(_sem_acento(sem_quebra(texto) if comprido else aberto))
    fr = [_ARTIGO.sub("", re.sub(r"[ \t]{2,}", " ", f)) for f in _frases(limpo)]
    if grudado:
        fr = [f for f in fr if len(f) <= 120]
    out: dict[str, Any] = {}
    quadro = _QUADRO.match(texto)
    if pontos := [float(x) for x in quadro.group(0).split(" - ")] if quadro else ler_pontos(texto):
        out["pontos"] = pontos
    elif re.search(r"\bpont(?:os|uacao|uam)\b|\bpoints?\b|\bscor", limpo) and not comprido \
            and re.search(r"\b(?:formula 1|f1)\b", limpo):
        out["pontos"] = [float(x) for x in PONTOS_F1]
    if cada := _pontos_de_cada(texto):
        out["pontos"], out["pontos_2"] = cada
        if re.search(rf"\b{_SPRINT}\b", _sem_acento(texto)):
            if dela := _pontos_da_sprint(texto):
                out["sprint"] = 1 if dela == cada[0] else 2
            else:
                out.update(_sprint(texto) or {"sprint": 2})
    elif cada := _sprint(texto):                                # type: ignore[assignment]
        out.update(cada)
    tabela_p = {} if quadro else pontuacao(texto)
    if tabela_p and (comprido or _melhor_a_tabela(tabela_p, out, bool(cada))):
        if not (cada and out.get("pontos") == tabela_p["pontos"]
                and tabela_p.get("pontos_2", out.get("pontos_2")) == out.get("pontos_2")) \
                or "tabelas" in tabela_p:
            cada = tabela_p.get("pontos_2") or []
            for k in ("pontos", "pontos_2", "sprint"):
                out.pop(k, None)
            out.update(tabela_p)
    if comprido and not tabela_p:
        if "pontos" in out and not quadro and not escrita_com_pontos(texto, out["pontos"]):
            cada = []
            for k in ("pontos", "pontos_2", "sprint"):
                out.pop(k, None)
    de_ponto = sem_bonus_triplo(fr)
    out.update(_bonus([f for f in de_ponto if _DE_PONTO.search(f)] if comprido else de_ponto))
    if da_quali:
        out["pole"], out["quali_mais"] = da_quali[0], da_quali[1:]
    if comprido and not out.get("treino"):
        out.pop("treino", None)
    for k, v in (("descartes", _descartes(sem_os_melhores(fr))),
                 ("abandono_pontua", _abandono(fr)), ("etapas_previstas", _etapas(fr, limpo))):
        if v is not None:
            out[k] = v
    geral, por_classe = _descartes_por_classe(fr)
    if por_classe:
        out["descartes"], out["descartes_classe"] = geral, por_classe
    out.update(extras(texto, fr, out.get("etapas_previstas", 0)))
    _tabela_de_cada_etapa(out)
    simples = _sem_acento(texto)
    for x in out.get("tabelas", []):
        i = simples.find(x["nome"]) if len(simples) == len(texto) else -1
        x["nome"] = texto[i:i + len(x["nome"])] if x["nome"] and i >= 0 else x["nome"][:1].upper() + x["nome"][1:]
        x["nome"] = x["nome"].strip(" •·*:;.,-–")
    uma = r"[^\n]{0,25}\b(?:corrida|race|bateria) ?"
    if "sprint" in out and re.search(rf"\bsprint\b{uma}1\b{uma}2\b", limpo):
        out.pop("sprint")
    if cada:
        out.setdefault("corridas_por_etapa", 2)
    elif re.search(r"\b(?:corrida|race|bateria) (?:1|um|one)\b[^.\n]{0,25}\b(?:corrida|race|bateria) (?:2|dois|two)\b", limpo):
        out.setdefault("corridas_por_etapa", 2)
    elif re.search(rf"\b(?:ter|tem|tera|teremos|havera|com|mais|e|has|have|with|plus|and)(?: uma?| a)? {_SPRINT}\b", limpo):
        out.setdefault("corridas_por_etapa", 2)
    do_que_se_descarta(fr, out)
    for f in fr:
        m = re.search(r"(\d{2})\s?%", f)
        if m and re.search(r"pontu|pontos|\bscore|\bpoints|serao classificad", f) and re.search(
                r"complet|percorr|distanc|finish|race|prova|corrida", f) and not _INTERROMPIDA.search(f):
            out["percentual"] = int(m.group(1))
            contrario = re.search(r"nao (?:complet|percorr|termin)\w*|(?:not|fail\w* to) (?:complete|finish)", f) \
                and _abandono([x for x in fr if x is not f]) is None
            if "abandono_pontua" not in out or contrario or re.search(r"abandon|\bdnf\b|retire", f):
                out["abandono_pontua"] = True
            break
    extras_da_liga(limpo, fr, out, comprido)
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


def _pontos_na_linha(img, f: list) -> str:
    from radiochefe.campeonato import ler_pontos
    from radiochefe.vision.screen_ocr import ocr

    if sum(len(re.findall(r"\d+", ln.text)) for ln in f) < 5 or any(re.search(r"\d[/:]\d", ln.text) for ln in f):
        return ""
    y0, y1, h = min(ln.y for ln in f), max(ln.y + ln.h for ln in f), max(ln.h for ln in f)
    tira = img.crop((0, max(0, int(y0 - 0.8 * h)), img.width, min(img.height, int(y1 + 0.8 * h))))
    lidas = [" ".join(ln.text for ln in sorted(ocr(tira, upscale=_ampliar(tira, v)), key=lambda z: z.x))
             for v in (1.5, 2.0, 2.5, 4.0)]
    pontos = [tuple(ler_pontos(x)) for x in lidas]
    melhor = max(pontos, key=lambda p: (pontos.count(p), len(p)))
    return lidas[pontos.index(melhor)] if len(melhor) >= 5 else ""


def _da_imagem(img) -> str:
    from radiochefe.vision.screen_ocr import ocr

    linhas = ocr(img, upscale=_ampliar(img, 1.5))
    if not linhas:
        return ""
    fs = filas(linhas)
    if quadros := tabelas_do_print(img, linhas, fs, ocr):
        resto = [(statistics.mean(ln.y + ln.h / 2 for ln in f), " ".join(ln.text for ln in f)) for f in fs]
        juntas = [(y, x) for y, x in resto if not any(a <= y <= b for a, b, _ in quadros)]
        juntas += [(a, "\n".join(t)) for a, _, t in quadros]
        return "\n".join(x for _, x in sorted(juntas, key=lambda z: z[0]))
    texto = "\n".join(_pontos_na_linha(img, f) or " ".join(ln.text for ln in f) for f in fs)
    if len(linhas) < 3:
        return texto
    folha, quantas, passo = _remontar(img, linhas)
    lidas: list[list[str]] = [[] for _ in range(quantas)]
    for vezes in (0.45, 0.6, 0.8, 1.0):
        da_folha: dict[int, list] = {}
        for ln in ocr(folha, upscale=vezes):
            da_folha.setdefault(round((ln.y + ln.h / 2 - 50) / passo), []).append(ln)
        for k, ls in da_folha.items():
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


def _do_word(b: bytes, tab: str = " ") -> str:
    with zipfile.ZipFile(io.BytesIO(b)) as z, z.open("word/document.xml") as f:
        x = f.read(20_000_000).decode("utf-8", "replace")
    linhas = re.sub(r"</w:p>(?=\s*</w:tc>)", "", x)
    linhas = re.sub(r"</w:tc>|<w:tab/>", tab, re.sub(r"</w:tr>|</w:p>|<w:br/>", "\n", linhas))
    return html.unescape(re.sub(r"<[^>]+>", "", linhas))


def _do_excel(b: bytes) -> str:
    def texto(x: str) -> str:
        return html.unescape("".join(re.findall(r"<t(?: [^>]*)?>([^<]*)</t>", x)))

    with zipfile.ZipFile(io.BytesIO(b)) as z:
        def abre(n: str) -> str:
            with z.open(n) as f:
                return f.read(20_000_000).decode("utf-8", "replace")

        nomes = z.namelist()
        soltos = [texto(x) for x in re.findall(r"<si>(.*?)</si>", abre("xl/sharedStrings.xml"), re.S)] \
            if "xl/sharedStrings.xml" in nomes else []
        folhas = []
        for n in sorted(x for x in nomes if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", x))[:20]:
            linhas = []
            for linha in re.findall(r"<row\b[^>]*>(.*?)</row>", abre(n), re.S)[:2000]:
                cels: dict[int, str] = {}
                for at, miolo in re.findall(r"<c\b([^>]*?)(?:/>|>(.*?)</c>)", linha, re.S):
                    col = re.search(r'r="([A-Z]{1,3})\d+"', at)
                    i = sum((ord(ch) - 64) * 26 ** k for k, ch in enumerate(reversed(col[1]))) - 1 if col else len(cels)
                    v = re.search(r"<v>([^<]*)</v>", miolo or "")
                    if 't="s"' in at and v and int(v[1]) < len(soltos):
                        cels[i] = soltos[int(v[1])]
                    else:
                        cels[i] = html.unescape(v[1]) if v else texto(miolo or "")
                if cels and max(cels) < 200:
                    linhas.append("\t".join(cels.get(i, "").strip() for i in range(max(cels) + 1)))
            folhas.append("\n".join(linhas))
    return "\n\n".join(f for f in folhas if f.strip())


def resultado_em_texto(nome: str, dados: str) -> str:
    if nome.lower().endswith(".docx"):
        try:
            return _do_word(_bytes(dados), "\t")
        except (ValueError, KeyError, OSError, zipfile.BadZipFile, binascii.Error) as e:
            log.info("Word que não deu para abrir: %s", e)
            return ""
    return texto_do_arquivo(nome, dados)


def texto_do_arquivo(nome: str, dados: str) -> str:
    try:
        b = _bytes(dados)
        if b.startswith(b"%PDF") or nome.lower().endswith(".pdf"):
            return _do_pdf(b)
        if nome.lower().endswith(".docx"):
            return _do_word(b)
        if nome.lower().endswith((".xlsx", ".xlsm")):
            return _do_excel(b)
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
