from __future__ import annotations

import binascii
import io
import logging
import re
from typing import Any

from radiochefe.leitura import _DSQ, _FORA, MAX_PAGINAS, _bytes, _letras, _sem_acento, _tempo

log = logging.getLogger(__name__)
_COLUNAS = {"pos": r"^(pos|posicao|position|p|#|col|colocacao)\.?$", "nome": r"^(piloto|driver|nome|name|competidor)s?\b",
            "equipe": r"\b(equipe|team|time|escuderia|construtor|constructor)s?\b", "melhor": r"\b(melhor|best|fastest)\b",
            "status": r"^(status|situacao|estado)\b", "pts": r"^(pts|pontos|points|total)\b",
            "classe": r"^(classe|class|categoria|category)\b"}
_NAO_LARGOU = re.compile(r"\b(dns|nao largou|did not start|ausente|absent)\b")
_QUALI = re.compile(r"\b(qual[yi]\w*|classificacao|classificatori\w*|grid|pole)\b")
_CORRIDA = re.compile(r"\b(corrida|race|prova|bateria|feature|sprint)\b")
_OUTRA = re.compile(r"\b(shakedown|warm\s?up|practice|treino)\b")
_MESES = ("janeiro", "fevereiro", "marco", "abril", "maio", "junho", "julho", "agosto", "setembro",
          "outubro", "novembro", "dezembro")
_MONTHS = ("january", "february", "march", "april", "may", "june", "july", "august", "september",
           "october", "november", "december")


def _pedacos(pagina) -> list[tuple[float, float, float, str]]:
    out: list[tuple[float, float, float, str]] = []

    def visita(texto, cm, tm, _fonte, tamanho) -> None:
        if texto.strip():
            x, y = tm[4], tm[5]
            out.append((cm[0] * x + cm[2] * y + cm[4], cm[1] * x + cm[3] * y + cm[5],
                        abs(tamanho * (tm[3] or tm[0]) * cm[3]), texto.strip()))

    pagina.extract_text(visitor_text=visita)
    return out


def _linhas(pedacos: list) -> list[tuple[float, list]]:
    out: list[tuple[float, list]] = []
    for p in sorted(pedacos, key=lambda p: -p[1]):
        if out and abs(out[-1][0] - p[1]) <= 3:
            out[-1][1].append(p)
        else:
            out.append((p[1], [p]))
    return [(y, sorted(ps)) for y, ps in out]


def _colunas(ps: list) -> dict[str, float]:
    achou: dict[str, float] = {}
    for x, _, _, texto in ps:
        for k, r in _COLUNAS.items():
            if k not in achou and re.search(r, _sem_acento(texto)):
                achou[k] = x
                break
    return achou if "nome" in achou and len(achou) >= 3 else {}


def _data(t: str) -> str:
    limpo = _sem_acento(t)
    for nomes in (_MESES, _MONTHS):
        meses = "|".join(nomes)
        if m := re.search(rf"(\d{{1,2}})(?:º|o|st|nd|rd|th)?\s+(?:de\s+|of\s+)?({meses})\s+(?:de\s+)?(20\d\d)", limpo):
            return f"{m[3]}-{nomes.index(m[2]) + 1:02d}-{int(m[1]):02d}"
        if m := re.search(rf"\b({meses})\s+(\d{{1,2}})(?:st|nd|rd|th)?,?\s+(20\d\d)", limpo):
            return f"{m[3]}-{nomes.index(m[1]) + 1:02d}-{int(m[2]):02d}"
    if m := re.search(r"\b(\d{1,2})/(\d{1,2})/(20\d\d)\b", limpo):
        return f"{m[3]}-{int(m[2]):02d}-{int(m[1]):02d}" if 1 <= int(m[2]) <= 12 and 1 <= int(m[1]) <= 31 else ""
    return ""


def _piloto(campos: dict[str, str]) -> dict[str, Any] | None:
    nome = re.sub(r"^#?\s*\d{1,3}\s+(?=\S)", "", " ".join(campos.get("nome", "").split()))[:60]
    situacao = _sem_acento(" ".join(campos.get(k, "") for k in ("status", "melhor", "pos")))
    if not re.sub(r"\W", "", nome) or _NAO_LARGOU.search(situacao):
        return None
    pos = re.search(r"\d{1,2}", campos.get("pos", ""))
    equipe = " ".join(campos.get("equipe", "").split())
    partes = re.split(r"\s[-–—|/]\s", equipe)
    pts = re.search(r"-?\d+(?:[.,]\d+)?\s*$", campos.get("pts", ""))
    return {"pos": int(pos[0]) if pos else None, "nome": nome, "classe": campos.get("classe", "").strip() or None,
            "equipe": (partes[-1] if len(partes) > 1 else equipe).strip()[:40], "melhor": _tempo(campos.get("melhor", "")),
            "fora": bool(_FORA.search(situacao)), "dsq": bool(_DSQ.search(situacao)), "volta": False, "pole": False,
            "pontos": float(pts[0].replace(",", ".")) if pts and "desc" not in situacao else None}


def _secoes(paginas: list) -> tuple[list[str], list[dict]]:
    topo: list[str] = []
    secoes: list[dict] = []
    titulo: list[str] = []
    colunas: dict[str, float] = {}
    for pagina in paginas:
        campos: dict[str, str] | None = None
        ultimo = 0.0
        inicio: dict[str, float] = {}
        for y, ps in _linhas(_pedacos(pagina)):
            texto = " ".join(p[3] for p in ps)
            if novas := _colunas(ps):
                colunas, campos = novas, None
                secoes.append({"titulo": " ".join(titulo), "linhas": []})
                titulo = []
                continue
            if not secoes:
                topo.append(texto)
            limpo = _sem_acento(texto)
            alto = max(p[2] for p in ps)
            if len(ps) == 1 and len(texto) < 60 and (_CORRIDA.search(limpo) or _QUALI.search(limpo) or _OUTRA.search(limpo)) \
                    and ps[0][0] < colunas.get("nome", 1e9) - 2 * alto:
                titulo, campos = [*titulo, texto], None
                continue
            if not colunas:
                continue
            ordem = sorted(colunas.items(), key=lambda c: c[1])
            linha: dict[str, str] = {}
            onde: dict[str, float] = {}
            for x, _, _, t in ps:
                k = next((k for k, cx in reversed(ordem) if x >= cx - 2.2 * alto), ordem[0][0])
                linha[k] = f"{linha.get(k, '')} {t}".strip()
                onde.setdefault(k, x)
            if linha.get("nome") and len(linha) >= 3 and (re.match(r"^(p?\s?\d{1,2}\W?|[-–—])$", linha.get("pos", "-"), re.I)):
                campos, inicio = linha, onde
                secoes[-1]["linhas"].append(campos)
            elif campos is not None and ultimo - y < 1.8 * alto \
                    and any(abs(x - inicio.get(k, -99)) <= 2 for k, x in onde.items()):
                for k, x in onde.items():
                    if abs(x - inicio.get(k, -99)) <= 2 or (k not in ("nome", "equipe") and len(linha[k]) < 14):
                        campos[k] = f"{campos.get(k, '')} {linha[k]}".strip()
            else:
                campos = None
            ultimo = y
    return topo, secoes


def _pista(linha: str) -> str:
    nome = re.split(r"\s[-–—|·•]\s|,|\s\d{1,2}/\d{1,2}/", linha)[0].strip()
    ruim = rf"\b(?:{'|'.join(_MESES + _MONTHS)})\b|\b(?:etapa|round|gp)\b"
    return nome[:60] if _letras(nome) >= 3 and not re.search(ruim, _sem_acento(nome)) else ""


def ler(dados: str) -> dict[str, Any]:
    from pypdf import PdfReader
    from pypdf.errors import PyPdfError

    vazio: dict[str, Any] = {"ok": False, "etapa": None, "nome": "", "data": "", "corridas": []}
    try:
        topo, secoes = _secoes(list(PdfReader(io.BytesIO(_bytes(dados))).pages)[:MAX_PAGINAS])
    except (ValueError, OSError, KeyError, TypeError, IndexError, AttributeError, PyPdfError, binascii.Error) as e:
        log.info("PDF que não deu para abrir: %s", e)
        return vazio
    corridas: list[list[dict]] = []
    pole = ""
    for s in secoes:
        t = _sem_acento(s["titulo"])
        pilotos = [p for x in s["linhas"] if (p := _piloto(x))]
        if not pilotos or (_OUTRA.search(t) and not _CORRIDA.search(t)):
            continue
        if _QUALI.search(t) and not _CORRIDA.search(t):
            pole = pilotos[0]["nome"] if pilotos[0]["pos"] in (1, None) else pole
            continue
        com_tempo = [p for p in pilotos if p["melhor"] and not p["dsq"]]
        if len(com_tempo) == 1 or len(com_tempo) >= sum(not p["fora"] and not p["dsq"] for p in pilotos):
            min(com_tempo, key=lambda p: p["melhor"], default={})["volta"] = True
        corridas.append(pilotos[:60])
    for p in corridas[0] if corridas else []:
        p["pole"] = p["nome"] == pole
    titulo = " ".join(topo)
    m = re.search(r"\b(\d{1,2})\s?(?:ª|a|º|°)?\s*(?:etapa|round)\b|\b(?:etapa|round)\s*(\d{1,2})\b", titulo, re.I)
    onde = next((x for x in topo if _data(x)), "")
    pista = _pista(onde) or next((n for x in topo if (p := re.search(r"\b(?:etapa|round)\b\s*\d{0,2}\s*[:–—-]\s*(.+)", x, re.I))
                                  and (n := _pista(p[1]))), "")
    return {"ok": bool(corridas), "etapa": int(m[1] or m[2]) if m else None, "data": _data(onde),
            "nome": pista, "corridas": corridas}
