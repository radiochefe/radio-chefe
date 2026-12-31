from __future__ import annotations

import re
import statistics
from typing import Any

import numpy as np

CORPO = 40
MINIMO = 5
_VALOR = re.compile(r"\S{0,2}[aá][l1I][o0]r\b", re.I)
_NUM = re.compile(r"(\d{1,3}(?:[.,]\d)?|[il|1]{1,2}|[1il|]?[o0])\s*(?:pontos?|ontos?|pts?|points?|p)?\W*", re.I)
_ALGARISMO = str.maketrans("il|o", "1110")
_ETAPA = re.compile(r"\W*(\d{1,2}\s?\S?)\s*[eéê]ta\w{2}", re.I)
Celulas = list[list[str]]


def _num(t: str) -> float | None:
    m = _NUM.fullmatch(t.strip())
    return float(m[1].lower().translate(_ALGARISMO).replace(",", ".")) if m else None


def _posicoes(t: str) -> set[int]:
    m = re.match(r"\W*p?\s?([\dilo|]{1,4})\s?(\S{0,2})\W*$", t.strip(), re.I)
    if not m:
        return set()
    d = m[1].lower().translate(_ALGARISMO)
    return {int(d)} | ({int(d[:-1])} if len(d) > 1 else set())


def _faixas(filas: list[list], altura: int, palavras: str = "pontos?|ontos?|points?") -> list[tuple[float, float]]:
    alto = statistics.median(ln.h for f in filas for ln in f)
    meios = sorted(statistics.mean(ln.y + ln.h / 2 for ln in f) for f in filas)
    numeros = sorted(statistics.mean(ln.y + ln.h / 2 for ln in f) for f in filas
                     if re.fullmatch(r"[\d\W]*", re.sub(rf"(?i){palavras}|[a-zªº]{{1,2}}\b", "", " ".join(ln.text for ln in f))))
    vaos = [b - a for a, b in zip(numeros, numeros[1:], strict=False) if b - a > 0.8 * alto]
    if len(vaos) < 3:
        return [(m, alto) for m in meios]
    menor = min(vaos)
    passo = statistics.median(v / round(v / menor) for v in vaos if v < 4.5 * menor)
    novas = list(meios)
    for a, b in zip(numeros, numeros[1:], strict=False):
        n = round((b - a) / passo)
        if 2 <= n <= 6 and abs((b - a) / n - passo) < 0.2 * passo:
            novas += [a + (b - a) * k / n for k in range(1, n)]
    novas += [numeros[0] - passo, numeros[0] - 2 * passo, numeros[-1] + passo, numeros[-1] + 2 * passo]
    out: list[float] = []
    for m in sorted(novas):
        if 0 < m < altura and (not out or m - out[-1] > 0.6 * passo):
            out.append(m)
    return [(m, alto) for m in out]


def _seguidos(marca: np.ndarray, minimo: float) -> list[tuple[int, int]]:
    b = np.flatnonzero(np.diff(np.concatenate(([0], marca.astype(np.int8), [0]))))
    return [(int(s), int(e)) for s, e in zip(b[::2], b[1::2], strict=True) if e - s > minimo]


def _sem_traco(faixa: np.ndarray, alto: float) -> np.ndarray:
    fundo = np.median(faixa, axis=0)
    tem = [bool(_seguidos(np.abs(ln - fundo) > 25, 1.5 * alto)) for ln in faixa]
    meio = len(tem) // 2
    out = faixa.copy()
    for ys, passo in ((range(meio - 1, -1, -1), 1), (range(meio + 1, len(tem)), -1)):
        for y in ys:
            if tem[y]:
                out[y] = out[y + passo]
    return out


def _pecas(cinza: np.ndarray, meio: float, alto: float, meia: float, corte: float = 0.9) -> list[tuple[int, np.ndarray]]:
    y0, y1 = max(0, int(meio - meia)), min(cinza.shape[0], int(meio + meia) + 1)
    faixa = cinza[y0:y1]
    if faixa.shape[0] < 6:
        return []
    faixa = _sem_traco(faixa, alto)
    cima, baixo = np.median(faixa[:2], axis=0), np.median(faixa[-2:], axis=0)
    d = np.minimum(np.abs(faixa - cima), np.abs(faixa - baixo))
    forte = max(45.0, 0.45 * float(np.percentile(d, 99.5)))
    tinta = d > forte
    tinta[:, tinta.mean(axis=0) > 0.9] = False
    for y in np.nonzero(tinta.sum(axis=1) > 2.5 * alto)[0]:
        for s, e in _seguidos(tinta[y], 2.5 * alto):
            tinta[y, s:e] = False
            d[max(0, y - 1):y + 2, s:e] = 0
    cols = np.nonzero(tinta.any(axis=0))[0]
    if not len(cols):
        return []
    cortes = np.nonzero(np.diff(cols) > corte * alto)[0]
    claro = 255 - np.minimum(d * (255 / max(forte * 1.6, 1)), 255)
    out = []
    for s, e in zip([cols[0], *cols[cortes + 1]], [*cols[cortes], cols[-1]], strict=True):
        parte = tinta[:, s:e + 1]
        tem = np.concatenate(([False], parte.any(axis=1), [False])).astype(np.int8)
        ini, fim = np.nonzero(np.diff(tem) == 1)[0], np.nonzero(np.diff(tem) == -1)[0]
        k = int(np.argmax(fim - ini))
        if fim[k] - ini[k] < 0.35 * alto:
            continue
        folga = slice(max(0, ini[k] - 1), fim[k] + 1)
        out.append((int(s), np.where(parte | (d[:, s:e + 1] > forte / 2), claro[:, s:e + 1], 255).astype(np.uint8)[folga]))
    return out


def _ler(linhas: list[list[tuple[int, np.ndarray]]], alto: float, ocr) -> list[Celulas]:
    from PIL import Image, ImageDraw, ImageFont

    fonte, k, passo = ImageFont.load_default(CORPO), CORPO / alto, 2 * CORPO
    out: list[Celulas] = [[] for _ in linhas]
    for ini in range(0, len(linhas), 60):
        parte = linhas[ini:ini + 60]
        larg = max((sum(int(p.shape[1] * k) + 4 * CORPO for _, p in f) for f in parte), default=0) + 2 * CORPO
        folha = Image.new("RGB", (min(6500, larg), len(parte) * passo + 60), "white")
        for i, f in enumerate(parte):
            x, meio = 20, 50 + i * passo
            for _, p in f:
                ImageDraw.Draw(folha).text((x, meio), "Valor", font=fonte, fill="black", anchor="lm")
                x += 3 * CORPO
                tamanho = max(1, int(p.shape[1] * k)), max(1, int(p.shape[0] * k))
                peca = Image.fromarray(p).resize(tamanho, Image.Resampling.LANCZOS)
                folha.paste(peca.convert("RGB"), (x, meio - peca.height // 2))
                x += peca.width + CORPO // 2
        for vezes in (0.45, 0.6, 0.8, 1.0, 1.2):
            juntas: dict[int, list] = {}
            for ln in ocr(folha, upscale=vezes):
                juntas.setdefault(round((ln.y + ln.h / 2 - 50) / passo), []).append(ln)
            for i, ls in juntas.items():
                if 0 <= i < len(parte):
                    cels = _VALOR.split(" ".join(z.text for z in sorted(ls, key=lambda z: z.x)))[1:]
                    if len(cels) == len(parte[i]):
                        out[ini + i].append([c.strip() for c in cels])
    return out


def _sinais(celulas: list[str], onde: list[int]) -> list[tuple[float, set[int], int]]:
    out: list[tuple[float, set[int], int]] = []
    for c, x in zip(celulas, onde, strict=True):
        for i, t in enumerate(re.sub(r"(?i)[^\s\d]{0,2}(?:ont[oe]s?|entes|oints?)\b|(?<=\d)\s?pts?\b", " ", c).split()):
            t = re.sub(r"(?i)^(\d{1,2}|[il])(?:st|nd|rd|th|h)$", r"\1º", t)
            v = _num(t)
            ps = _posicoes(t)
            if v is None and not (ps and i == 0):
                continue
            out.append((v if v is not None else float(min(ps)), ps, x))
    return out


def _linha(leituras: Celulas, onde: list[int]) -> list[tuple[float, set[int], int]]:
    out: list[tuple[float, set[int], int]] = []
    for c, x in enumerate(onde):
        lidas = [s for s in (_sinais([r[c]], [x]) for r in leituras) if s]
        if not lidas:
            continue
        n = max(statistics.multimode(map(len, lidas)))
        certas = [s for s in lidas if len(s) == n]
        out += [(statistics.multimode(s[k][0] for s in certas)[0], set().union(*(s[k][1] for s in certas)), x) for k in range(n)]
    return out


def _em_pe(linhas: list[list[tuple[float, set[int], int]]], onde: list[int], alto: float) -> list[tuple[int, int, list[str]]]:
    def da_tabela(k: int, i: int, x0: int) -> list[tuple[float, set[int], int]]:
        f = linhas[k]
        if not f or abs(onde[k] - x0) > 1.5 * alto:
            return []
        if i in f[0][1]:
            return f if len(f) > 1 else []
        return [(0.0, set(), x0), *f] if f[0][2] - x0 > alto else f if len(f) > 1 else []

    out: list[tuple[int, int, list[str]]] = []
    ini = 0
    while ini < len(linhas):
        parte: list[list[tuple[float, set[int], int]]] = []
        while ini + len(parte) < len(linhas) and (f := da_tabela(ini + len(parte), len(parte) + 1, onde[ini])):
            parte.append(f)
        certo = [i + 1 in f[0][1] for i, f in enumerate(parte)]
        while certo and not certo[-1] and sum(certo) < len(certo) - 1:
            certo.pop()
            parte.pop()
        fim = ini + len(parte)
        cortada = fim < len(linhas) and any(len(parte) + 1 in s[1] for s in linhas[fim][:1]) \
            and abs(onde[fim] - onde[ini]) <= 1.5 * alto
        boa = len(parte) >= MINIMO and any(certo[:2]) and sum(certo) >= 0.5 * len(certo) and not cortada
        if boa and (texto := _montar(parte)):
            out.append((ini, fim, texto))
            ini = fim
        else:
            ini += 1
    return out


def _montar(parte: list[list[tuple[float, set[int], int]]]) -> list[str]:
    n = max(map(len, parte))
    cheias = [f for f in parte if len(f) == n]
    centros = [statistics.median(f[c][2] for f in cheias) for c in range(n)]
    grade: list[list[tuple[float, set[int], int] | None]] = []
    for f in parte:
        if len(f) == n:
            grade.append(list(f))
            continue
        linha: list[tuple[float, set[int], int] | None] = [f[0]] + [None] * (n - 1)
        for s in f[1:]:
            c = min(range(1, n), key=lambda k: abs(centros[k] - s[2]))
            if linha[c] is not None:
                return []
            linha[c] = s
        grade.append(linha)
    pos = {0: 0}
    for c in range(1, n):
        votos = statistics.multimode(x - i - 1 for i, f in enumerate(grade) if (s := f[c]) for x in s[1] if x > i + 1)
        tem = [i for i, f in enumerate(grade) if f[c]]
        if votos and votos[0] >= len(grade) - 1 \
                and sum(i + 1 + votos[0] in (grade[i][c] or (0, ()))[1] for i in tem) >= 0.7 * len(tem):
            pos[c] = votos[0]
    if n - 1 in pos:
        return []
    for c in range(1, n):
        if c in pos:
            continue
        vs = [f[c][0] if f[c] else None for f in grade]                  # type: ignore[index]
        while vs and vs[-1] is None:
            vs.pop()
        while vs and vs[0] is None and n > 2:
            return []
        if None in vs or any(a < b for a, b in zip(vs, vs[1:], strict=False)):          # type: ignore[operator]
            return []
    if pos == {0: 0}:
        return [" ".join([f"{i + 1}º", *(f"{s[0]:g}" for s in f[1:] if s)]) for i, f in enumerate(grade)]
    return [" ".join(f"{i + 1 + pos[c]}º" if c in pos else f"{s[0]:g}" for c, s in enumerate(f)
                     if s and (c not in pos or f[c + 1])) for i, f in enumerate(grade)]


def _deitada(linhas: list[list[tuple[float, set[int], int]]], textos: list[str], alto: float) -> list[tuple[int, int, list[str]]]:
    def desce(f: list, m: int) -> list[float]:
        vs = [s[0] for s in f[-m:]]
        return vs if len(vs) == m and vs[0] > vs[-1] and all(a >= b for a, b in zip(vs, vs[1:], strict=False)) else []

    for ini, f in enumerate(linhas):
        for pula in (0, 1):
            m = len(f) - pula
            if m < MINIMO or sum(c + 1 in f[c + pula][1] for c in range(m)) < 0.8 * m:
                continue
            out, fim = [" ".join(f"{c + 1}º" for c in range(m))], ini + 1
            for k in range(ini + 1, min(ini + 24, len(linhas))):
                if (vs := desce(linhas[k], m)) and abs(linhas[k][-m][2] - f[pula][2]) < 2 * alto:
                    etapa = _ETAPA.match(textos[k])
                    if etapa and len(out) not in _posicoes(etapa[1]):
                        out = []
                        break
                    nome = f"{len(out)}ª etapa " if etapa else ""
                    out.append(nome + " ".join(f"{v:g}" for v in vs))
                    fim = k + 1
                elif len(linhas[k]) > m / 2 or _ETAPA.match(textos[k]) and not vs:
                    out = []
                    break
            if len(out) > 1:
                return [(ini, fim, out)]
    achou = []
    for k, f in enumerate(linhas):
        if len(f) >= MINIMO and re.match(r"\W*(?:pts|pontos|points)\b", textos[k], re.I) and (vs := desce(f, len(f))):
            achou.append((k, k + 1, [" ".join(f"{c + 1}º" for c in range(len(f))), " ".join(f"{v:g}" for v in vs)]))
    return achou


def tabelas_do_print(img: Any, linhas: list, filas: list[list], ocr) -> list[tuple[float, float, list[str]]]:
    if sum(bool(re.search(r"\d", ln.text)) for ln in linhas) < 3:
        return []
    cinza = np.asarray(img.convert("L")).astype(np.int16)
    normais = _faixas(filas, cinza.shape[0])[:120]
    das_etapas = _faixas(filas, cinza.shape[0], r"eta\w*|round|pts|pontos?|ontos?|points?")[:120]
    for faixas, corte in ((normais, 0.9), (das_etapas, 0.9), (normais, 0.55), (normais, 0.35)):
        if faixas is das_etapas and faixas == normais:
            continue
        meios = [-1e9, *(m for m, _ in faixas), 1e9]
        meias = [min(0.72 * h, (m - meios[i]) / 2, (meios[i + 2] - m) / 2) for i, (m, h) in enumerate(faixas)]
        pecas = [_pecas(cinza, m, h, meia, corte) for (m, h), meia in zip(faixas, meias, strict=True)]
        pecas = [p if len(p) <= 40 else [] for p in pecas]
        folha = _ler(pecas, faixas[0][1], ocr)
        lidas = [_linha(r, [x for x, _ in p]) for r, p in zip(folha, pecas, strict=True)]
        textos = [max((" ".join(c) for c in r), key=len, default="") for r in folha]
        if achou := _em_pe(lidas, [p[0][0] if p else -1 for p in pecas], faixas[0][1]) or _deitada(lidas, textos, faixas[0][1]):
            out = []
            for a, b, t in achou:
                y, h = faixas[a][0] - (faixas[b - 1][0] - faixas[a][0]) / max(1, b - a - 1), faixas[a][1]
                cima = ""
                if b - a >= MINIMO and y > h and not any(abs(ln.y + ln.h / 2 - y) < 0.8 * h for ln in linhas):
                    cima = max((" ".join(c) for c in _ler([_pecas(cinza, y, h, 0.72 * h)], h, ocr)[0]), key=len, default="")
                    cima = re.sub(r"(?i)\bs[a-z]rint\b", "Sprint", re.sub(r"(?i)\b[a-z]rinci ?[a-z]al\b", "Principal", cima))
                    cima = cima if re.search(r"[^\W\d]{4}", cima) else ""
                fim = faixas[b - 1][0] + 0.6 * faixas[b - 1][1]
                out.append((faixas[a][0] - 0.6 * h, fim, [cima, *t] if cima else t))
            return out
    return []
