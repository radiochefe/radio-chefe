from __future__ import annotations

import binascii
import io
import logging
import re
from typing import Any

from radiochefe.leitura import _CAB, _DSQ, _FORA, _NAO_LARGOU, MAX_PAGINAS, _bytes, _letras, _sem_acento, _tempo
from radiochefe.pista_pelo_nome import e_pista
from radiochefe.regulamento import _MES, _QUANDO, _datas

log = logging.getLogger(__name__)
_COLUNAS = {"pos": r"^(pos|posicao|posicion|position|p|#|col|colocacao|lugar|place|rank)\.?$", "nome": _CAB["nome"],
            "equipe": r"\b(equipe|equipo|team|time|escuderia|construtor|constructor)s?\b",
            "melhor": r"\b(melhor|mejor|best|fastest)\b",
            "status": r"^(status|situacao|estado|resultado|result)\b", "pts": r"^(pts|pontos|puntos|points|total)\b",
            "classe": r"^(classe|class|categoria|category)\b"}
_QUALI = re.compile(r"\b(qual[yi]\w*|classificacao|classificatori\w*|grid|pole)\b")
_CORRIDA = re.compile(r"\b(corrida|race|prova|bateria|feature|sprint)\b")
_LUGAR = re.compile(r"p?\s?\d{1,3}\s?(?:\W|o|a|st|nd|rd|th)?\s?|[^a-z0-9]{0,3}|dnf|dsq|dq|dns|nc|ab|ret|abandon\w*|desclass\w*")
_GERAL = re.compile(r"\b(standings|ranking|(?:classificacao|pontuacao|tabela)\b.*\b(?:campeonato|geral|pilotos|equipes|times))\b")
_DE_QUEM = re.compile(r"^\W*(volta mais rapida|melhor volta|fastest lap|vmr|pole(?: position)?)"
                      r"\s*(?:da (?:corrida|prova))?\s*[:–—-]\s*(?=\S)")
_VOLTA = re.compile(r"\b(volta mais rapida|melhor volta|fastest[ _]?laps?)\b")
_PUNIDO = re.compile(r"^(.{1,60}?):\s*base\b.{0,20}?\b(?:puni[cç][aã]o|penalty)\s*(-\d+(?:[.,]\d+)?)", re.I)
_DESCARTADO = re.compile(r"^(.{1,60}?):\s*base\b.{0,60}?\b(?:descarte|discard\w*|dropped)\b", re.I)
_OUTRA = re.compile(r"\b(shakedown|warm\s?up|practice|treino)\b")
_ETAPA = re.compile(r"\b(\d{1,2})\s?(?:ª|a|º|°)?\s*(?:etapa|round|rodada)\b|"
                    r"\b(?:etapa|round|rodada|rd)\s*(?:n[º°.]?\s*)?#?\s*(\d{1,2})\b", re.I)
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


def _larg(texto: str, alto: float) -> float:
    return len(texto) * alto * 0.5


def _colunas(ps: list) -> dict[str, tuple[float, float]]:
    celulas: list[list] = []
    for x, _, alto, texto in ps:
        outra = celulas and re.search(_COLUNAS["pos"], _sem_acento(celulas[-1][2])) \
            and any(re.search(r, _sem_acento(texto)) for r in _COLUNAS.values())
        if celulas and not outra and x - celulas[-1][1] < 0.45 * alto:
            celulas[-1][1:] = [x + _larg(texto, alto), f"{celulas[-1][2]} {texto}"]
        else:
            celulas.append([x, x + _larg(texto, alto), texto])
    if any(re.fullmatch(r"\W*\d+\W*", c[2]) or _tempo(c[2]) for c in celulas):
        return {}
    achou: dict[str, tuple[float, float]] = {}
    for i, (x, fim, texto) in enumerate(celulas):
        k = next((k for k, r in _COLUNAS.items() if k not in achou and re.search(r, _sem_acento(texto))), f"_{i}")
        achou[k] = (x, fim)
    uteis = [k for k in achou if not k.startswith("_")]
    return achou if "nome" in achou and len(uteis) >= 2 and max(len(c[2]) for c in celulas) <= 30 else {}


def _de_qual(x: float, texto: str, alto: float, colunas: dict[str, tuple[float, float]]) -> str:
    if k := next((k for k, (a, _) in colunas.items() if abs(x - a) <= 2), ""):
        return k
    fim = x + _larg(texto, alto)
    meio = next((k for k, (a, b) in colunas.items() if abs((x + fim) / 2 - (a + b) / 2) <= 0.8 * alto), "")
    cobre = {k: min(fim, b) - max(x, a) for k, (a, b) in colunas.items()}
    melhor = max(cobre, key=lambda k: cobre[k])
    if meio or cobre[melhor] > 0:
        return meio or melhor
    ordem = sorted(colunas, key=lambda k: colunas[k][0])
    return next((k for k in reversed(ordem) if x >= colunas[k][0] - 2.2 * alto), ordem[0])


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
    return next((d for m in _QUANDO.finditer(limpo) if (d := _datas([m], "")[0])), "")


def _nome(campos: dict[str, str]) -> str:
    numero = r"^#\s*\d{1,3}\s+(?=\S)" if campos.get("_apelido") else r"^#?\s*\d{1,3}\s+(?=\S)"
    return re.sub(numero, "", " ".join(campos.get("nome", "").split()))[:60]


def _numeros(linhas: list[dict]) -> None:
    com = [x for x in linhas if re.match(r"\d{1,3}\s+\S", " ".join(x.get("nome", "").split()))]
    if len(linhas) >= 3 and 3 * len(com) <= len(linhas):
        for x in com:
            x["_apelido"] = "1"


def _piloto(campos: dict[str, str]) -> dict[str, Any] | None:
    nome = _nome(campos)
    situacao = _sem_acento(" ".join(v for k, v in campos.items() if k not in ("nome", "equipe", "classe")))
    if not re.sub(r"\W", "", nome) or _NAO_LARGOU.search(situacao):
        return None
    pos = re.search(r"\d{1,2}", campos.get("pos", ""))
    equipe = " ".join(campos.get("equipe", "").split())
    partes = re.split(r"\s[-–—|/]\s", equipe)
    pts = re.search(r"-?\d+(?:[.,]\d+)?\s*$", campos.get("pts", ""))
    return {"pos": int(pos[0]) if pos else None, "nome": nome, "classe": campos.get("classe", "").strip() or None,
            "carro": partes[0].strip()[:60] if len(partes) > 1 else "",
            "equipe": (partes[-1] if len(partes) > 1 else equipe).strip()[:40], "melhor": _tempo(campos.get("melhor", "")),
            "fora": bool(_FORA.search(situacao)), "dsq": bool(_DSQ.search(situacao)), "volta": False, "pole": False,
            "pontos": float(pts[0].replace(",", ".")) if pts and "desc" not in situacao else None}


def _SECAO(titulo: list[str]) -> dict:  # noqa: N802
    return {"titulo": " ".join(titulo), "titulos": list(titulo), "linhas": [], "punidos": {}, "descartou": set()}


def _secoes(paginas: list) -> tuple[list[str], list[dict]]:
    topo: list[str] = []
    secoes: list[dict] = []
    titulo: list[str] = []
    colunas: dict[str, tuple[float, float]] = {}
    for pagina in paginas:
        campos: dict[str, str] | None = None
        ultimo = 0.0
        inicio: dict[str, float] = {}
        for y, ps in _linhas(_pedacos(pagina)):
            texto = " ".join(p[3] for p in ps)
            if novas := _colunas(ps):
                colunas, campos = novas, None
                secoes.append(_SECAO(titulo))
                titulo = []
                continue
            if not secoes:
                topo.append(texto)
            limpo = _sem_acento(texto)
            alto = max(p[2] for p in ps)
            if secoes and (m := _PUNIDO.search(texto)):
                secoes[-1]["punidos"][_sem_acento(m[1]).strip()] = float(m[2].replace(",", "."))
            if secoes and (m := _DESCARTADO.search(texto)):
                secoes[-1]["descartou"].add(_sem_acento(m[1]).strip())
            if secoes and (m := _DE_QUEM.search(limpo)):
                secoes[-1]["pole" if m[1].startswith("pole") else "volta"] = limpo[m.end():].strip()
                campos = None
                continue
            continua = campos is not None and ultimo - y < 1.8 * alto and any(abs(ps[0][0] - v) <= 2 for v in inicio.values())
            if len(ps) == 1 and len(texto) < 60 and not continua \
                    and any(r.search(limpo) for r in (_CORRIDA, _QUALI, _OUTRA, _VOLTA, _GERAL, _ETAPA)):
                titulo, campos = [*titulo, texto], None
                continue
            if not colunas:
                continue
            linha: dict[str, str] = {}
            onde: dict[str, float] = {}
            for x, _, h, t in ps:
                k = _de_qual(x, t, h, colunas)
                linha[k] = f"{linha.get(k, '')} {t}".strip()
                onde.setdefault(k, x)
            if linha.get("nome") and len(linha) >= 2 and _LUGAR.fullmatch(_sem_acento(linha.get("pos", "-"))):
                campos, inicio = linha, onde
                secoes[-1]["linhas"].append(campos)
            elif campos is not None and ultimo - y < 1.8 * alto \
                    and any(abs(p[0] - v) <= 2 for p in ps for v in inicio.values()):
                for x, _, h, t in ps:
                    k = _de_qual(x, t, h, colunas)
                    if abs(x - inicio.get(k, -99)) <= 2 or (k not in ("nome", "equipe") and len(t) < 14):
                        campos[k] = f"{campos.get(k, '')} {t}".strip()
            else:
                campos = None
            ultimo = y
    return topo, secoes


def _pista(linha: str) -> str:
    nome = re.split(r"\s[-–—|·•]\s|,|\s\d{1,2}/\d{1,2}/", linha)[0].strip()
    nome = re.sub(r"^[^\w(]+|[^\w).]+$", "", nome)
    if e_pista(nome):
        return nome[:60]
    ruim = rf"\b(?:{'|'.join(_MESES + _MONTHS)})\b|\b(?:etapa|round|rodada)\b|^gp\b|\bgp (?:d[eoa]|of)\b"
    return nome[:60] if _letras(nome) >= 3 and not re.search(ruim, _sem_acento(nome)) \
        and not re.search(rf"^(?:{_MES})\b\.? \d|\d (?:{_MES})\b", _sem_acento(nome)) else ""


def _quem(texto: str, pilotos: list[dict]) -> str:
    nomes = [p["nome"] for p in pilotos if re.match(rf"{re.escape(_sem_acento(p['nome']).strip())}(?!\w)", texto)]
    return max(nomes, key=len, default="")


def _escaneado(dados: str) -> list[dict]:
    from pypdf import PdfReader

    from radiochefe.leitura import ler_imagem

    out: list[dict] = []
    for p in list(PdfReader(io.BytesIO(_bytes(dados))).pages)[:4]:
        if (p.extract_text() or "").strip():
            return []
        for im in list(p.images)[:2]:
            if im.image is None or im.image.width * im.image.height > 40_000_000:
                continue
            for r in ler_imagem(im.image.convert("RGB")):
                if r["nome"] not in {x["nome"] for x in out}:
                    out.append({**r, "pos": len(out) + 1, "equipe": "", "volta": False, "pole": False, "pontos": None,
                                "ajuste": 0.0})
    return out[:60]


def ler(dados: str) -> dict[str, Any]:
    from pypdf import PdfReader
    from pypdf.errors import PyPdfError

    vazio: dict[str, Any] = {"ok": False, "etapa": None, "nome": "", "data": "", "corridas": [], "nao_largou": [],
                             "quais": [], "mais": []}
    try:
        topo, secoes = _secoes(list(PdfReader(io.BytesIO(_bytes(dados))).pages)[:MAX_PAGINAS])
    except (ValueError, OSError, KeyError, TypeError, IndexError, AttributeError, PyPdfError, binascii.Error) as e:
        log.info("PDF que não deu para abrir: %s", e)
        return vazio
    if not secoes and (fotos := _escaneado(dados)):
        return {**vazio, "ok": True, "corridas": [fotos], "nao_largou": [[]], "quais": [None]}
    return montar(topo, secoes)


def _numero(t: str) -> int | None:
    m = _ETAPA.search(t)
    return int(m[1] or m[2]) if m else None


def montar(topo: list[str], secoes: list[dict]) -> dict[str, Any]:
    blocos: list[tuple[list[str], list[dict]]] = [(topo, [])]
    atual = _numero(" ".join(topo))
    for s in secoes:
        n = _numero(s["titulo"])
        if n and atual and n != atual and blocos[-1][1]:
            blocos.append((s["titulos"], []))
        atual = n or atual
        blocos[-1][1].append(s)
    lidos = [r for t, ss in blocos if (r := _uma_etapa(t, ss))["ok"]]
    if not lidos:
        return {"ok": False, "etapa": None, "nome": "", "data": "", "corridas": [], "nao_largou": [], "quais": [], "mais": []}
    return {**lidos[0], "mais": lidos[1:]}


def _da_sessao(titulos: list[str]) -> list[str]:
    def tipo(t: str) -> str:
        t = _sem_acento(t)
        return "corrida" if _CORRIDA.search(t) else "" if _GERAL.search(t) else "treino" if _OUTRA.search(t) \
            else "quali" if _QUALI.search(t) else ""

    tipos = [tipo(t) for t in titulos]
    ultimo = next((k for k in reversed(tipos) if k), "")
    if ultimo == "quali" and "corrida" in tipos:
        return titulos
    corte = max((i for i, k in enumerate(tipos) if k in ("treino", "quali") and k != ultimo), default=-1)
    return titulos[corte + 1:]


def _uma_etapa(topo: list[str], secoes: list[dict]) -> dict[str, Any]:
    quais: list[int | None] = []
    corridas: list[list[dict]] = []
    ausentes: list[list[str]] = []
    pole = ""
    largou: dict[str, int] = {}
    fora_da_corrida: dict[str, dict[str, float]] = {"treino": {}, "quali": {}}
    for s in secoes:
        _numeros(s["linhas"])
    com_gente = [s for s in secoes if any(_piloto(x) for x in s["linhas"])]
    for s in com_gente:
        t = _sem_acento(" ".join(_da_sessao(s["titulos"])))
        if len(com_gente) == 1 and not _OUTRA.search(t):
            t = "corrida" if not _GERAL.search(t) or {"melhor", "status"} & set().union(*s["linhas"]) else t
        pilotos = [p for x in s["linhas"] if (p := _piloto(x))]
        if s.get("pole"):
            pole = _quem(s["pole"], pilotos) or pole
        if _GERAL.search(t) and not _CORRIDA.search(t):
            continue
        qual = "treino" if _OUTRA.search(t) else "quali" if _QUALI.search(t) else ""
        if qual and not _CORRIDA.search(t):
            for p in pilotos:
                if p["pontos"] and p["pontos"] > 0:
                    fora_da_corrida[qual][p["nome"]] = fora_da_corrida[qual].get(p["nome"], 0.0) + p["pontos"]
        if (_OUTRA.search(t) and not _CORRIDA.search(t)):
            continue
        if _QUALI.search(t) and not _CORRIDA.search(t):
            pole = pilotos[0]["nome"] if pilotos[0]["pos"] in (1, None) else pole
            largou = {p["nome"]: p["pos"] or i for i, p in enumerate(pilotos, 1)}
            continue
        antes = corridas[-1] if corridas else []
        sozinho = len(pilotos) == 1 and len(antes) >= 3 and pilotos[0]["nome"] in {p["nome"] for p in antes}
        if sozinho or (_VOLTA.search(t) and not _CORRIDA.search(t)):
            if any(p["nome"] == pilotos[0]["nome"] for p in antes):
                for p in antes:
                    p["volta"] = p["nome"] == pilotos[0]["nome"]
                    if p["volta"] and (pilotos[0]["pontos"] or 0) > 0:
                        p["mais_rapida"] = pilotos[0]["pontos"]
            continue
        for p in pilotos:
            chave = _sem_acento(p["nome"]).strip()
            p["ajuste"] = s["punidos"].get(chave, 0.0)
            if chave in s["descartou"]:
                p["pontos"] = None
        com_tempo = [p for p in pilotos if p["melhor"] and not p["dsq"]]
        if len(com_tempo) == 1 or len(com_tempo) >= sum(not p["fora"] and not p["dsq"] for p in pilotos):
            min(com_tempo, key=lambda p: p["melhor"], default={})["volta"] = True
        if dono := _quem(s.get("volta", ""), pilotos):
            for p in pilotos:
                p["volta"] = p["nome"] == dono
        corridas.append(pilotos[:60])
        prova = r"(?:corrida|race|bateria|prova|heat)"
        q = re.search(rf"\b{prova}\s*#?(\d)\b|\b(\d)\s?[ªa]?\s*{prova}\b", t)
        quais.append(int(q[1] or q[2]) if q else None)
        ausentes.append([n for x in s["linhas"] if _piloto(x) is None and (n := _nome(x))][:60])
    for p in corridas[0] if corridas else []:
        p["pole"] = p["nome"] == pole
        if p["nome"] in largou:
            p["quali_pos"] = largou[p["nome"]]
    for qual, pontos in fora_da_corrida.items():
        for nome, v in pontos.items():
            if dele := next((p for c in corridas for p in c if p["nome"] == nome), None):
                dele[qual] = v
    titulos = topo + [x for s in secoes[:1] for x in s["titulos"] if x not in topo]
    onde = next((x for x in titulos if _data(x)), "")
    depois = r"\b(?:etapa|round|rodada)\b\s*#?\d{0,2}\s*[:–—-]\s*(.+)"
    pista = _pista(onde) or next((n for x in titulos if (p := re.search(depois, x, re.I)) and (n := _pista(p[1]))), "") \
        or next((n for x in titulos if e_pista(n := _pista(x))), "")
    return {"ok": bool(corridas), "etapa": _numero(" ".join(titulos)), "data": _data(onde),
            "nome": pista, "corridas": corridas, "nao_largou": ausentes, "quais": quais}
