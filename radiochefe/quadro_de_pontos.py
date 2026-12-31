from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

COMPRIDO = 6000
MINIMO = 5
RODAPE = 9
PAGINA = 90
_ORD = r"(?:[ºª°]|o\b|a\b|st|nd|rd|th|er|e\b)"
_TOKEN = re.compile(rf"(\d{{1,3}}(?:[.,]\d)?)\s?({_ORD})?\+?")
_ENFEITE = re.compile(r"\.{3,}|\b(?:pontos?|points?|pts?|lugar|colocad[oa]|place)\b\.?|[|:=]|(?<=\d) ?[-–—] ?(?=\d)")
_CORRIDA = re.compile(r"sprint|principal|feature|curta|longa|\b(?:corrida|prova|bateria|race|heat)\s*(?:1|2|i{1,2})\b|"
                      r"invertid|invers|reverse")
_CURTA = re.compile(r"sprint|curta")
_LONGA = re.compile(r"principal|feature|longa|main race")
_DE_OUTROS = re.compile(r"equipe|\bteams?\b|construt|constructor|manufactur|convidad|classe|categoria|class\b|rookie")


@dataclass
class Quadro:
    colunas: list[list[float]]
    contexto: str
    inicio: int
    fim: int
    nomes: list[str] = field(default_factory=list)


def _limpa(t: str) -> str:
    t = "".join(x for c in t.lower() for x in ([c] if c in "ºª°" else unicodedata.normalize("NFKD", c))
                if not unicodedata.combining(x))
    return " ".join(t.split())


def _numeros(linha: str) -> list[tuple[float, bool]]:
    t = _ENFEITE.sub(" ", linha)
    if re.sub(r"[\s.*]", "", _TOKEN.sub("", t)):
        return []
    return [(float(m[1].replace(",", ".")), bool(m[2])) for m in _TOKEN.finditer(t)]


def _desce(xs: list[float]) -> bool:
    return len(xs) >= MINIMO and xs[0] > xs[-1] and all(a >= b for a, b in zip(xs, xs[1:], strict=False))


def _colunas(filas: list[list[tuple[float, bool]]], antes: str) -> list[list[float]]:
    n = len(filas)
    pulo = [f[2][0] - f[0][0] for f in filas if len(f) >= 4 and len(f) % 2 == 0]
    if len(pulo) >= n - 1 >= 2 and len(set(pulo)) == 1 and pulo[0] >= n - 1:
        por = {int(f[i][0]): f[i + 1][0] for f in filas for i in range(0, len(f) - 1, 2)}
        lista = [por[p] for p in range(1, len(por) + 1) if p in por]
        while lista and lista[-1] == 0:
            lista.pop()
        return [lista] if _desce(lista) else []
    larga = max(len(f) for f in filas) - 1
    if larga < 1 or larga > 6:
        return []
    if larga >= 2 and re.search(r"\d ?%", antes) and all(a[0] <= b[0] for f in filas for a, b in zip(f[1:], f[2:], strict=False)):
        cols = [[f[-1][0] for f in filas if len(f) > 1]]
    else:
        cols = [[f[k][0] for f in filas if len(f) > k] for k in range(1, larga + 1)]
    cols = [c for c in cols if _desce(c)] if _desce(cols[0]) else []
    for c in cols:
        while c[-1] == 0:
            c.pop()
    return cols


def quadros(texto: str) -> list[Quadro]:
    linhas = [x for x in map(_limpa, texto.splitlines()) if x]
    nums = [_numeros(x) if len(x) <= 160 else [] for x in linhas]
    out: list[Quadro] = []
    i = 0
    while i < len(linhas):
        antes = " \n ".join(linhas[max(0, i - 6):i])
        if deitado := _deitado(linhas, nums, i):
            cols, fim, nomes = deitado
            out.append(Quadro(cols, antes, i, fim, nomes))
            i = fim
            continue
        if len(nums[i]) < 2 or nums[i][0][0] != 1:
            i += 1
            continue
        filas, fim, j = [nums[i]], i + 1, i + 1
        while j < len(linhas) and j - fim <= PAGINA:
            if j - fim > RODAPE and (j - 1 <= i or linhas[j - 1] != linhas[i - 1]):
                j += 1
                continue
            if len(nums[j]) >= 2 and nums[j][0][0] == len(filas) + 1:
                filas.append(nums[j])
                fim = j + 1
            elif len(nums[j]) >= 2 and nums[j][0][0] == 1:
                break
            j += 1
        if len(filas) >= MINIMO and (cols := _colunas(filas, antes)):
            out.append(Quadro(cols, antes, i, fim, _do_cabecalho(linhas[max(0, i - 12):i], len(cols))))
            i = fim
        else:
            i += 1
    return out


def _deitado(linhas: list[str], nums: list[list[tuple[float, bool]]], i: int) -> tuple[list[list[float]], int, list[str]] | None:
    cab = _numeros(re.sub(r"^(?:pos(?:icao|ition)?|colocacao|lugar)\b\.?", "", linhas[i]))
    n = len(cab)
    if n < MINIMO or [x for x, _ in cab] != list(range(1, n + 1)) or not (
            sum(o for _, o in cab) >= n - 1 or linhas[i].startswith(("pos", "coloca", "lugar"))):
        return None
    cols, nomes, fim, j = [], [], i + 1, i + 1
    while j < len(linhas) and j - fim < 4:
        so_pontos = re.sub(r"^(?:\d{1,2} ?[ªºa]? ?etapa|etapa|pontuacao|pontos|points|pts)\b\.?", "", linhas[j])
        valores = [x for x, _ in _numeros(so_pontos)]
        if len(valores) == n and _desce(valores):
            cols.append(valores)
            etapa = next((m for x in reversed(linhas[fim:j + 1]) if (m := re.match(r"(\d{1,2}) ?[ªºa]? ?etapa", x))), None)
            nomes.append(f"{int(etapa[1])}ª etapa" if etapa else "")
            fim = j + 1
        elif valores == list(range(1, len(valores) + 1)) and len(valores) >= MINIMO:
            break
        j += 1
    return (cols, fim, nomes) if cols else None


_DURACAO = re.compile(r"\d{1,2} ?(?:h\b|hs\b|horas?|hours?)|\d{2,3} ?(?:min\b|minut\w+|km\b|voltas|laps)")


def _do_cabecalho(antes: list[str], quantas: int) -> list[str]:
    if quantas == 2 and re.search(r"\bate a\b.{0,80}(?:\bultima\b.{0,30}\betapa|\betapa\b.{0,30}\bultima\b)", " ".join(antes)):
        return ["", "Última etapa"]
    for x in reversed(antes[-3:]):
        x = re.sub(r"^(?:posicao|position|pos|colocacao|lugar)\b\.?", "", x).replace("*", " ")
        x = re.sub(r"(\d ?h?) (?:e|and|et|ou|or|/) (?=\d)", r"\1+", x)
        ms = [m for m in _DURACAO.finditer(x) if m.start() == 0 or x[m.start() - 1] != "+"]
        if len(ms) == quantas >= 2:
            fins = [*(m.start() for m in ms[1:]), len(x)]
            ini = [0, *fins[:-1]]
            return [" ".join(x[a:b].replace("+", " + ").split())[:40] for a, b in zip(ini, fins, strict=True)]
    return []


def _titulo(q: Quadro) -> str:
    for x in reversed(q.contexto.split(" \n ")[-3:]):
        cabecalho = r"\b(?:posic\w+|position|pos|colocac\w+|chegada|de|lugar|pontos|pontuac\w+|points?|pts|por|prova)\b|\W"
        if _numeros(x) or not re.sub(cabecalho, "", x):
            continue
        x = x.strip(" :;.-–—")
        return x if len(x) <= 40 and re.search(r"tabela|table|etapa|round|race|corrida|prova|min\b|hora|\d ?h\b", x) else ""
    return ""


def pontuacao(texto: str) -> dict:
    achados = quadros(texto)
    if not achados:
        return {}
    maior = max(len(q.colunas[0]) for q in achados)
    k = next(i for i, q in enumerate(achados) if len(q.colunas[0]) >= 0.6 * maior)
    q = achados[k]
    out: dict = {"pontos": q.colunas[0]}
    outra = next((c for c in q.colunas[1:] if c != q.colunas[0]), None)
    depois = None
    if outra is None and k + 1 < len(achados) and achados[k + 1].inicio - q.fim <= 25:
        perto = achados[k + 1]
        rotulo = " ".join(perto.contexto.split(" \n ")[-4:])
        if perto.colunas[0] != q.colunas[0] and not _DE_OUTROS.search(rotulo):
            outra, depois = perto.colunas[0], rotulo
    if outra is None:
        return _com_tabelas(out, [(_titulo(x), x.colunas[0]) for x in achados[k + 1:]
                                  if len(x.colunas[0]) >= 0.6 * len(q.colunas[0]) and x.inicio - q.fim <= 60
                                  and not _DE_OUTROS.search(" ".join(x.contexto.split(" \n ")[-4:]))])
    rotulos = depois if depois is not None else q.contexto
    etapas = [int(m[1]) if (m := re.match(r"(\d{1,2})ª etapa", n)) else 0 for n in q.nomes]
    if depois is None and etapas == list(range(1, len(q.colunas) + 1)):
        out = _com_tabelas(out, list(zip(q.nomes[1:], q.colunas[1:], strict=True)))
        listas = [q.colunas[0], *(x["pontos"] for x in out.get("tabelas", []))]
        if vale := {n: i for n, c in zip(etapas, q.colunas, strict=True) if (i := listas.index(c))}:
            out["etapas_da_tabela"] = vale
        return out
    if len(q.colunas) > 2 or q.nomes or not _CORRIDA.search(rotulos):
        nomes = q.nomes if len(q.nomes) == len(q.colunas) else [""] * len(q.colunas)
        return _com_tabelas(out, list(zip(nomes[1:], q.colunas[1:], strict=True)) if depois is None
                            else [(_titulo(achados[k + 1]), outra)])
    out["pontos_2"] = outra
    curta, longa = _CURTA.search(rotulos), _LONGA.search(rotulos)
    if depois is not None and curta:
        out["sprint"] = 2
    elif curta and longa:
        out["sprint"] = 1 if curta.start() < longa.start() else 2
    return out


def _com_tabelas(out: dict, outras: list[tuple[str, list[float]]]) -> dict:
    tabelas: list[dict] = []
    for nome, pontos in outras:
        if pontos != out["pontos"] and all(pontos != x["pontos"] for x in tabelas):
            tabelas.append({"nome": nome, "pontos": pontos})
    return {**out, "tabelas": tabelas} if tabelas else out


def escrita_com_pontos(texto: str, pontos: list[float]) -> bool:
    if len(pontos) < 3:
        return False
    lista = r"\s?(?:pontos?|points?|pts)?\s?[-–—,;/]\s?(?:e |and )?".join(re.escape(f"{p:g}") for p in pontos)
    return any(re.search(r"pont|point|scor", texto[max(0, m.start() - 300):m.end() + 60], re.I)
               for m in re.finditer(rf"(?<![\d.,]){lista}(?![\d])", texto))


def sem_quebra(texto: str) -> str:
    out: list[str] = []
    for x in (y.strip() for y in texto.splitlines()):
        if out and len(out[-1]) >= 45 and x and (x[0].islower() or x[0] == "(") and not re.search(r"[.;:!?]$", out[-1]) \
                and not re.match(r"[a-z]\)", x):
            out[-1] += " " + x
        elif x:
            out.append(x)
    return "\n".join(out)
