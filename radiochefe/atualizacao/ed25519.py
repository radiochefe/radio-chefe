from __future__ import annotations

import hashlib

p = 2**255 - 19
L = 2**252 + 27742317777372353535851937790883648493
d = -121665 * pow(121666, p - 2, p) % p
_I = pow(2, (p - 1) // 4, p)


def _h(m: bytes) -> bytes:
    return hashlib.sha512(m).digest()


def _add(P, Q):
    x1, y1, z1, t1 = P
    x2, y2, z2, t2 = Q
    a = (y1 - x1) * (y2 - x2) % p
    b = (y1 + x1) * (y2 + x2) % p
    c = 2 * t1 * t2 * d % p
    dd = 2 * z1 * z2 % p
    e, f, g, h = b - a, dd - c, dd + c, b + a
    return (e * f % p, g * h % p, f * g % p, e * h % p)


def _mul(s: int, P):
    Q = (0, 1, 1, 0)
    while s > 0:
        if s & 1:
            Q = _add(Q, P)
        P = _add(P, P)
        s >>= 1
    return Q


def _igual(P, Q) -> bool:
    if (P[0] * Q[2] - Q[0] * P[2]) % p != 0:
        return False
    return (P[1] * Q[2] - Q[1] * P[2]) % p == 0


def _recuperar_x(y: int, sinal: int) -> int | None:
    if y >= p:
        return None
    x2 = (y * y - 1) * pow(d * y * y + 1, p - 2, p)
    if x2 == 0:
        return None if sinal else 0
    x = pow(x2, (p + 3) // 8, p)
    if (x * x - x2) % p != 0:
        x = x * _I % p
    if (x * x - x2) % p != 0:
        return None
    if (x & 1) != sinal:
        x = p - x
    return x


_gy = 4 * pow(5, p - 2, p) % p
_gx = _recuperar_x(_gy, 0)
G = (_gx, _gy, 1, _gx * _gy % p)


def _comprimir(P) -> bytes:
    zinv = pow(P[2], p - 2, p)
    x, y = P[0] * zinv % p, P[1] * zinv % p
    return int.to_bytes(y | ((x & 1) << 255), 32, "little")


def _descomprimir(s: bytes):
    if len(s) != 32:
        return None
    y = int.from_bytes(s, "little")
    sinal = y >> 255
    y &= (1 << 255) - 1
    x = _recuperar_x(y, sinal)
    if x is None:
        return None
    return (x, y, 1, x * y % p)


def _segredo(chave_privada: bytes) -> tuple[int, bytes]:
    h = _h(chave_privada)
    a = int.from_bytes(h[:32], "little")
    a &= (1 << 254) - 8
    a |= 1 << 254
    return a, h[32:]


def chave_publica(chave_privada: bytes) -> bytes:
    a, _ = _segredo(chave_privada)
    return _comprimir(_mul(a, G))


def assinar(chave_privada: bytes, msg: bytes) -> bytes:
    a, prefixo = _segredo(chave_privada)
    A = _comprimir(_mul(a, G))
    r = int.from_bytes(_h(prefixo + msg), "little") % L
    R = _comprimir(_mul(r, G))
    h = int.from_bytes(_h(R + A + msg), "little") % L
    s = (r + h * a) % L
    return R + int.to_bytes(s, 32, "little")


def conferir(chave_publica_: bytes, msg: bytes, assinatura: bytes) -> bool:
    try:
        if len(chave_publica_) != 32 or len(assinatura) != 64:
            return False
        A = _descomprimir(chave_publica_)
        R = _descomprimir(assinatura[:32])
        if A is None or R is None:
            return False
        s = int.from_bytes(assinatura[32:], "little")
        if s >= L:
            return False
        h = int.from_bytes(_h(assinatura[:32] + chave_publica_ + msg), "little") % L
        return _igual(_mul(s, G), _add(R, _mul(h, A)))
    except Exception:  # noqa: BLE001 - dado estranho = assinatura inválida
        return False
