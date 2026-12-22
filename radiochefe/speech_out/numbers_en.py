from __future__ import annotations

import math

_UNIDADES = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven",
             "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen"]
_DEZENAS = ["", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]
_ORDINAIS = ["", "first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth", "ninth", "tenth"]


def extenso(n: int, feminino: bool = False) -> str:  # noqa: ARG001 - mesma assinatura do português
    n = int(round(n))
    if n < 0:
        return "minus " + extenso(-n)
    if n < 20:
        return _UNIDADES[n]
    if n < 100:
        d, u = divmod(n, 10)
        return _DEZENAS[d] + ("" if u == 0 else "-" + _UNIDADES[u])
    if n < 1000:
        c, r = divmod(n, 100)
        return f"{_UNIDADES[c]} hundred" + ("" if r == 0 else " and " + extenso(r))
    if n < 1_000_000:
        m, r = divmod(n, 1000)
        mil = f"{extenso(m)} thousand"
        if r == 0:
            return mil
        return mil + (" and " if r < 100 else " ") + extenso(r)
    return str(n)


def ordinal(n: int) -> str:
    return _ORDINAIS[n] if 1 <= n <= 10 else f"number {extenso(n)}"


def quantidade(n: int, singular: str, plural: str, feminino: bool = False) -> str:  # noqa: ARG001
    return f"{extenso(n)} {singular if n == 1 else plural}"


def voltas(n: float) -> str:
    k = int(n)
    if k <= 0:
        return "less than a lap"
    return quantidade(k, "lap", "laps")


def voltas_aprox(n: float) -> str:
    if n < 0.3:
        return "less than half a lap"
    if n < 0.75:
        return "half a lap"
    k, frac = int(n), n - int(n)
    if frac >= 0.75:
        return "almost " + quantidade(k + 1, "lap", "laps")
    return quantidade(k, "lap", "laps")


def voltas_que_faltam(n: float) -> str:
    return voltas_aprox(n) if n < 0.75 else quantidade(max(math.ceil(n - 0.05), 1), "lap", "laps")


def faltam_voltas(n: float) -> str:
    return voltas_que_faltam(n) + " to go"


def na_volta(volta: int, atual: int) -> str:
    falta = volta - atual
    if falta <= 0:
        return "this lap"
    if falta == 1:
        return "next lap"
    return f"in {extenso(falta)} laps" if falta <= 3 else f"on lap {extenso(volta)}"


def no_fim_da_volta(volta: int, atual: int) -> str:
    falta = volta - atual
    if falta <= 1:
        return "at the end of this lap" if falta <= 0 else "at the end of next lap"
    return na_volta(volta, atual) if falta <= 3 else f"at the end of lap {extenso(volta)}"


def litros(x: float) -> str:
    x = max(x, 0.0)
    if x < 0.75:
        return "half a litre"
    if x < 10:
        inteiro, frac = int(x), x - int(x)
        if frac >= 0.75:
            inteiro, frac = inteiro + 1, 0.0
        if 0.25 <= frac < 0.75:
            return f"{extenso(inteiro)} and a half litres"
        return quantidade(inteiro, "litre", "litres")
    return quantidade(round(x), "litre", "litres")


def litros_por_volta(x: float) -> str:
    if x < 0.95:
        decimos = max(1, round(x * 10))
        if decimos == 5:
            return "half a litre"
        return quantidade(decimos, "tenth", "tenths") + " of a litre"
    return litros(x)


def consumo(x: float) -> str:
    d = round(x * 10)
    if d < 10:
        return litros_por_volta(x)
    inteiro, dec = divmod(d, 10)
    if dec == 0:
        return quantidade(inteiro, "litre", "litres")
    if dec == 5:
        return f"{extenso(inteiro)} and a half litres"
    return f"{extenso(inteiro)} point {extenso(dec)} litres"


def segundos(x: float) -> str:
    x = abs(x)
    if x < 0.095:
        c = round(x * 100)
        if c >= 1:
            return quantidade(c, "hundredth", "hundredths")
        return quantidade(max(1, round(x * 1000)), "thousandth", "thousandths")
    if x < 1:
        d = max(1, round(x * 10))
        if d < 10:
            return quantidade(d, "tenth", "tenths")
        x = 1.0
    if x < 10:
        s, d = int(x), round((x - int(x)) * 10)
        if d == 10:
            s, d = s + 1, 0
        if d:
            return f"{extenso(s)} point {extenso(d)} seconds"
        return quantidade(s, "second", "seconds")
    return quantidade(round(x), "second", "seconds")


def tempo_volta(t: float) -> str:
    tt = round(t, 1)
    m = int(tt // 60)
    s = tt - 60 * m
    si = int(s)
    d = int(round((s - si) * 10)) % 10
    seg = extenso(si) if si >= 10 or m == 0 else f"oh {extenso(si)}"
    if m == 0:
        return f"{seg}" + (f" point {extenso(d)}" if d else "") + " seconds"
    return f"{extenso(m)}, {seg}" + (f", {extenso(d)}" if d else " dead on")


def minutos(x_seg: float) -> str:
    m = max(1, round(x_seg / 60))
    return quantidade(m, "minute", "minutes")
