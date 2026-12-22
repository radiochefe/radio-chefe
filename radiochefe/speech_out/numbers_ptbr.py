from __future__ import annotations

import math

_UNIDADES_M = ["zero", "um", "dois", "três", "quatro", "cinco", "seis", "sete", "oito", "nove",
               "dez", "onze", "doze", "treze", "catorze", "quinze", "dezesseis", "dezessete",
               "dezoito", "dezenove"]
_DEZENAS = ["", "", "vinte", "trinta", "quarenta", "cinquenta", "sessenta", "setenta", "oitenta", "noventa"]
_CENTENAS = ["", "cento", "duzentos", "trezentos", "quatrocentos", "quinhentos", "seiscentos",
             "setecentos", "oitocentos", "novecentos"]
_ORDINAIS_M = ["", "primeiro", "segundo", "terceiro", "quarto", "quinto", "sexto", "sétimo",
               "oitavo", "nono", "décimo"]


def _fem(palavra: str) -> str:
    if palavra == "um":
        return "uma"
    if palavra == "dois":
        return "duas"
    if palavra.endswith("entos"):
        return palavra[:-5] + "entas"
    return palavra


def extenso(n: int, feminino: bool = False) -> str:
    n = int(round(n))
    if n < 0:
        return "menos " + extenso(-n, feminino)
    if n < 20:
        w = _UNIDADES_M[n]
        return _fem(w) if feminino else w
    if n < 100:
        d, u = divmod(n, 10)
        return _DEZENAS[d] + ("" if u == 0 else " e " + extenso(u, feminino))
    if n == 100:
        return "cem"
    if n < 1000:
        c, r = divmod(n, 100)
        cent = _CENTENAS[c]
        if feminino:
            cent = _fem(cent)
        return cent + ("" if r == 0 else " e " + extenso(r, feminino))
    if n < 1_000_000:
        m, r = divmod(n, 1000)
        mil = "mil" if m == 1 else extenso(m, feminino) + " mil"
        if r == 0:
            return mil
        liga = " e " if r < 100 or r % 100 == 0 else " "
        return mil + liga + extenso(r, feminino)
    return str(n)


def ordinal(n: int) -> str:
    return _ORDINAIS_M[n] if 1 <= n <= 10 else f"número {extenso(n)}"


def quantidade(n: int, singular: str, plural: str, feminino: bool = False) -> str:
    return f"{extenso(n, feminino)} {singular if n == 1 else plural}"


def voltas(n: float) -> str:
    k = int(n)
    if k <= 0:
        return "menos de uma volta"
    return quantidade(k, "volta", "voltas", feminino=True)


def voltas_aprox(n: float) -> str:
    if n < 0.3:
        return "menos de meia volta"
    if n < 0.75:
        return "meia volta"
    k, frac = int(n), n - int(n)
    if frac >= 0.75:
        return "quase " + quantidade(k + 1, "volta", "voltas", feminino=True)
    return quantidade(k, "volta", "voltas", feminino=True)


def voltas_que_faltam(n: float) -> str:
    return voltas_aprox(n) if n < 0.75 else quantidade(max(math.ceil(n - 0.05), 1), "volta", "voltas", feminino=True)


def faltam_voltas(n: float) -> str:
    txt = voltas_que_faltam(n)
    plural = not txt.startswith(("uma ", "meia", "menos"))
    return ("faltam " if plural else "falta ") + txt


def na_volta(volta: int, atual: int) -> str:
    falta = volta - atual
    if falta <= 0:
        return "nesta volta"
    if falta == 1:
        return "na próxima volta"
    return f"daqui a {quantidade(falta, 'volta', 'voltas', True)}" if falta <= 3 else f"na volta {extenso(volta, True)}"


def no_fim_da_volta(volta: int, atual: int) -> str:
    falta = volta - atual
    if falta <= 1:
        return "no fim desta volta" if falta <= 0 else "no fim da próxima volta"
    return na_volta(volta, atual) if falta <= 3 else f"no fim da volta {extenso(volta, True)}"


def litros(x: float) -> str:
    x = max(x, 0.0)
    if x < 0.75:
        return "meio litro"
    if x < 10:
        inteiro, frac = int(x), x - int(x)
        if frac >= 0.75:
            inteiro, frac = inteiro + 1, 0.0
        base = quantidade(inteiro, "litro", "litros")
        return base + (" e meio" if 0.25 <= frac < 0.75 else "")
    return quantidade(round(x), "litro", "litros")


def litros_por_volta(x: float) -> str:
    if x < 0.95:
        decimos = max(1, round(x * 10))
        if decimos == 5:
            return "meio litro"
        return quantidade(decimos, "décimo", "décimos") + " de litro"
    return litros(x)


def consumo(x: float) -> str:
    d = round(x * 10)
    if d < 10:
        return litros_por_volta(x)
    inteiro, dec = divmod(d, 10)
    if dec == 0:
        return quantidade(inteiro, "litro", "litros")
    if dec == 5:
        return quantidade(inteiro, "litro", "litros") + " e meio"
    return f"{extenso(inteiro)} vírgula {extenso(dec)} litros"


def segundos(x: float) -> str:
    x = abs(x)
    if x < 0.095:
        c = round(x * 100)
        if c >= 1:
            return quantidade(c, "centésimo", "centésimos")
        return quantidade(max(1, round(x * 1000)), "milésimo", "milésimos")
    if x < 1:
        d = max(1, round(x * 10))
        if d < 10:
            return quantidade(d, "décimo", "décimos")
        x = 1.0
    if x < 10:
        s, d = int(x), round((x - int(x)) * 10)
        if d == 10:
            s, d = s + 1, 0
        base = quantidade(s, "segundo", "segundos")
        return base + (f" e {quantidade(d, 'décimo', 'décimos')}" if d else "")
    return quantidade(round(x), "segundo", "segundos")


def tempo_volta(t: float) -> str:
    tt = round(t, 1)
    m = int(tt // 60)
    s = tt - 60 * m
    si = int(s)
    d = int(round((s - si) * 10)) % 10
    seg = extenso(si) if si >= 10 or m == 0 else f"zero {extenso(si)}"
    if m == 0:
        return f"{seg} segundos" + (f" e {extenso(d)}" if d else "")
    return f"{extenso(m)}, {seg}" + (f", {extenso(d)}" if d else " cravado")


def minutos(x_seg: float) -> str:
    m = max(1, round(x_seg / 60))
    return quantidade(m, "minuto", "minutos")
