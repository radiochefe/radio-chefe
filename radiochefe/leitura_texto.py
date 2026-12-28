from __future__ import annotations

import re
import statistics
from typing import Any

from radiochefe.leitura import _TITULO, _letras, _sem_acento, _tempo
from radiochefe.leitura_pdf import _COLUNAS, _DE_QUEM, _SECAO, montar

_MEDALHAS = {"🥇": "1", "🥈": "2", "🥉": "3"}
_LINHA = re.compile(r"^\W*?(?:p|pos\.?|#)?\s?(?P<n>\d{1,2})(?:\s?[ºª°]|(?:o|a|st|nd|rd|th)(?![\w.]))?\s*(?:lugar\b)?\s*"
                    r"[.):\-–—|;,\t]?\s*(?P<resto>\S.*)$", re.I)
_SIGLA = re.compile(r"^\W*(dnf|dsq|dq|dns|nc|abandonou|abandono|desclassificad[oa])\b\s*[.):\-–—|;,\t]\s*(?P<resto>\S.*)$", re.I)
_PTS = re.compile(r"^\+?\s?(-?\d{1,3}(?:[.,]\d+)?)\s?(?:pts?|pontos?|points?|p)?\.?$", re.I)
_NO_FIM = re.compile(r"\s*[(\[]\s*(\+?\d{1,3}(?:[.,]\d+)?\s?(?:pts?|pontos?|points?)|dnf|dsq|dq|dns|abandon\w*|"
                     r"desclass\w*)\s*[)\]]\s*$"
                     r"|\s+(\+?\d{1,3}(?:[.,]\d+)?\s?(?:pts?|pontos?|points?)|dnf|dsq|dns)\s*$", re.I)

_SOLTO = re.compile(r"(?:\s*[=:]\s*|\s+|\s*[(\[]\s*)(\d{1,3}(?:[.,]\d)?)\s*[)\]]?"
                    r"(\s+[(\[]?(?:dnf|dsq|dq|abandon\w*|desclass\w*)[)\]]?)?$", re.I)


def _sao_pontos(linhas: list[str]) -> bool:
    fins = [float(m[1].replace(",", ".")) if (m := _SOLTO.search(x)) else -1.0 for x in linhas]
    sobe = [b - a for a, b in zip(fins, fins[1:], strict=False) if b > a]
    return len(fins) >= 3 and min(fins) >= 0 and fins[0] > fins[-1] and len(sobe) <= 1 and max(sobe, default=0) <= 3


def _limpa(linha: str) -> str:
    for m, n in _MEDALHAS.items():
        if m in linha:
            linha = f"{n}. " + re.sub(rf"^\W*{n}\b\s?[ºª°.)]*\s*", "", linha.replace(m, ""))
    linha = re.sub(r"^\[\d[\d:/, .]*(?:[ap]m)?\]\s*[^:]{1,40}:\s|^\d[\d/]+,? \d\d:\d\d - [^:]{1,40}:\s", "", linha, flags=re.I)
    linha = re.sub(r"\*\*|__|`|~~|^\s*>+|^#+\s", "", linha.replace("\u200b", "").replace("\ufe0f", ""))
    return re.sub(r"(?<!\w)\*(\S.*?\S|\S)\*(?!\w)", r"\1", linha).strip()


def _separador(linhas: list[str]) -> str | None:
    for sep in ("\t", ";", r"\s\|(?:\s|$)", ",", r"\s[-–—]\s", r"\s{2,}"):
        if sum(bool(re.search(sep, x)) for x in linhas) >= max(2, 0.7 * len(linhas)):
            return sep
    return None


def _partir(resto: str, sep: str | None, quantas: int = 0) -> dict[str, str]:
    campos: dict[str, str] = {}
    fim = []
    pedacos = [x.strip(" \"'") for x in (re.split(sep, resto) if sep else [resto])]
    if sep and sep not in (r"\s{2,}", "\t") and 1 < quantas < len(pedacos):
        n = len(pedacos) - quantas + 1
        pedacos[:n] = [(" | " if "|" in sep else " - ").join(pedacos[:n])]
    while len([p for p in pedacos if p]) == 1 and (m := _NO_FIM.search(pedacos[0])):
        fim.append(m[1] or m[2])
        pedacos[0] = pedacos[0][:m.start()]
    if len(pedacos) > 1 and (m := _NO_FIM.search(pedacos[-1])) and m.start():
        fim.append(m[1] or m[2])
        pedacos[-1] = pedacos[-1][:m.start()]
    campos["nome"] = re.sub(r"\s*[-–—|:]+$", "", pedacos[0])
    for x in [p for p in pedacos[1:] if p] + fim:
        limpo = _sem_acento(x)
        if _tempo(x) is not None and not x.startswith("+"):
            campos.setdefault("melhor" if len(x) < 9 else "_tempo", x)
        elif re.search(r"\b(dnf|dsq|dq|dns|aband\w*|desclass\w*|nao largou|ausente)\b", limpo):
            campos["status"] = x
        elif m := _PTS.match(x):
            campos["pts"] = m[1]
        elif _letras(x) >= 2 and not re.search(r"\d+ ?(?:voltas?|laps?)", limpo):
            campos.setdefault("equipe", x)
    return campos


def _cabecalho(cels: list[str]) -> dict[int, str]:
    out: dict[int, str] = {}
    for i, c in enumerate(cels):
        limpo = _sem_acento(c).strip()
        k = next((k for k, r in _COLUNAS.items() if k not in out.values() and re.search(r, limpo)), "")
        if k:
            out[i] = k
    titulos = sum(bool(_TITULO.match(_sem_acento(c).strip())) for c in cels)
    return out if "nome" in out.values() and titulos >= 2 else {}


def ler_texto(texto: str) -> dict[str, Any]:
    linhas = [_limpa(x) if "\t" not in x else x.strip("\r\n") for x in texto[:200_000].splitlines()]
    topo: list[str] = []
    secoes: list[dict] = []
    titulo: list[str] = []
    colunas: dict[int, str] = {}
    sep: str | None = None
    ultima = quantas = 0
    pts_no_fim = False
    for i, linha in enumerate(linhas):
        if not linha.strip():
            continue
        if any(re.search(s, linha) for s in ("\t", ";", ",", r"\s\|\s|^\|")):
            certo = sep if colunas and sep and len(re.split(sep, linha)) >= len(colunas) else None
            s = certo or next(s for s in ("\t", ";", r"\s*\|\s*", ",") if re.search(s, linha))
            cels = re.split(s, linha.strip("|") if "|" in s else linha)
            if cab := _cabecalho(cels):
                colunas, sep, ultima, quantas = cab, s, 0, len(cels)
                secoes.append(_SECAO(titulo))
                titulo = []
                continue
            if colunas and s == sep and len(cels) >= max(2, 0.6 * quantas):
                if re.fullmatch(r"[\s|:-]*", linha):
                    continue
                if (a_mais := len(cels) - quantas) > 0 and s != "\t":
                    j = next(j for j, k in colunas.items() if k == "nome")
                    cels[j:j + a_mais + 1] = [("," if s == "," else " | ").join(cels[j:j + a_mais + 1])]
                campos = {k: cels[j].strip(" \"'") for j, k in colunas.items() if j < len(cels)}
                campos.update({f"_{j}": c for j, c in enumerate(cels) if j not in colunas})
                if _letras(campos.get("nome", "")) >= 1:
                    secoes[-1]["linhas"].append(campos)
                continue
        m, sigla = _LINHA.match(linha), _SIGLA.match(linha)
        numero = int(m["n"]) if m else 0
        proxima = next((_LINHA.match(x) for x in linhas[i + 1:] if x.strip()), None)
        comeca = bool(m) and not _E_TITULO.match(_sem_acento(m["resto"])) and bool(proxima and int(proxima["n"]) == numero + 1)
        segue = bool(m) and bool(secoes) and not titulo and 0 < numero - ultima <= 3 and not colunas
        if m and _letras(m["resto"]) >= 1 and (segue or comeca):
            if not segue:
                bloco = []
                for x in linhas[i:]:
                    if (mm := _LINHA.match(x)) and int(mm["n"]) == numero + len(bloco):
                        bloco.append(mm["resto"])
                    elif x.strip():
                        break
                sep, colunas = _separador(bloco), {}
                quantas = statistics.multimode(len(re.split(sep, x)) for x in bloco)[0] if sep else 1
                pts_no_fim = not sep and _sao_pontos(bloco)
                secoes.append(_SECAO(titulo))
                titulo = []
            resto = _SOLTO.sub(r" \1 pts\2", m["resto"]) if pts_no_fim else m["resto"]
            secoes[-1]["linhas"].append({"pos": m["n"], **_partir(resto, sep, quantas)})
            ultima = numero
        elif sigla and secoes and not titulo:
            secoes[-1]["linhas"].append({"pos": sigla[1], **_partir(sigla["resto"], sep, quantas)})
        elif secoes and (d := _DE_QUEM.search(_sem_acento(linha))):
            secoes[-1]["pole" if d[1].startswith("pole") else "volta"] = _sem_acento(linha)[d.end():].strip()
        else:
            (titulo if secoes else topo).append(linha)
            if not secoes:
                titulo.append(linha)
    return montar(topo, secoes)


_E_TITULO = re.compile(r"(?:de |ª |a )?(etapa|round|rodada|corrida|race|bateria|voltas|laps)\b")
