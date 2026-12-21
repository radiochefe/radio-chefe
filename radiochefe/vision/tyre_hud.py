from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, replace

import numpy as np

from radiochefe.vision import hud_numeros

log = logging.getLogger(__name__)

MIN_W, MAX_W = 8, 90
COR_MIN, SAT_MIN = 110, 0.55
DEGRAU = 14

FALHA = 3


@dataclass(frozen=True, slots=True)
class Modelo:
    nome: str
    dx: float
    dy: float
    alto: float
    asas: tuple[float, float]


MODELOS = (Modelo("original", 7.4, 1.9, 1.65, (-1.52, -0.15)), Modelo("beta", 17.6, 5.2, 2.1, (-2.42, -0.05)))
TOL_W, TOL_X, TOL_Y = 0.16, 0.16, 0.22


@dataclass(frozen=True, slots=True)
class Bloco:
    x0: int
    x1: int
    y0: int
    y1: int
    matiz: float

    @property
    def w(self) -> int:
        return self.x1 - self.x0

    @property
    def cx(self) -> float:
        return (self.x0 + self.x1) / 2


@dataclass(frozen=True, slots=True)
class Hud:
    modelo: str
    pneus: tuple[Bloco, Bloco, Bloco, Bloco]
    asas: tuple[float, float] | None = None

    @property
    def matizes(self) -> tuple[float, ...]:
        return tuple(b.matiz for b in self.pneus)

    @property
    def caixa(self) -> tuple[int, int, int, int]:
        w = max(b.w for b in self.pneus)
        x0, x1 = min(b.x0 for b in self.pneus) - w, max(b.x1 for b in self.pneus) + w
        y0, y1 = min(b.y1 for b in self.pneus) - 3 * w, max(b.y1 for b in self.pneus) + w
        return x0, y0, x1 - x0, y1 - y0


def matiz(rgb) -> float:
    r, g, b = (float(v) for v in rgb)
    mx, mn = max(r, g, b), min(r, g, b)
    if mx == mn:
        return 0.0
    d = mx - mn
    h = (g - b) / d if mx == r else 2 + (b - r) / d if mx == g else 4 + (r - g) / d
    return (h * 60) % 360


def _blocos(img: np.ndarray) -> list[Bloco]:
    a = img.astype(np.int16)
    mx, mn = a.max(axis=2), a.min(axis=2)
    viva = (mx >= COR_MIN) & ((mx - mn) >= SAT_MIN * mx)
    igual = np.abs(a[:, 1:] - a[:, :-1]).max(axis=2) <= DEGRAU
    liga = np.zeros((a.shape[0], a.shape[1] + 1), dtype=bool)
    liga[:, 1:-1] = igual & viva[:, 1:] & viva[:, :-1]
    d = np.diff(liga.astype(np.int8), axis=1)
    ys, ini = np.nonzero(d == 1)
    _, fim = np.nonzero(d == -1)
    if liga.shape[1] < 3 or len(ini) != len(fim):
        return []
    larg = fim - ini + 1
    ok = (larg >= MIN_W) & (larg <= MAX_W)
    abertos: list[list[int]] = []
    prontos: list[list[int]] = []
    ultima = -1
    for y, x0, x1 in zip(ys[ok].tolist(), ini[ok].tolist(), (fim[ok] + 1).tolist(), strict=True):
        if y != ultima:
            prontos += [b for b in abertos if b[3] < y - FALHA]
            abertos = [b for b in abertos if b[3] >= y - FALHA]
            ultima = y
        for b in abertos:
            tol = max(2, (b[1] - b[0]) // 5)
            if abs(b[0] - x0) <= tol and abs(b[1] - x1) <= tol:
                b[0], b[1], b[3], b[4] = min(b[0], x0), max(b[1], x1), y, b[4] + 1
                break
        else:
            abertos.append([x0, x1, y, y, 1])
    out = []
    for x0, x1, y0, y1, _n in prontos + abertos:
        w, h = x1 - x0, y1 + 1 - y0
        if not (0.7 * w <= h <= 2.5 * w) or w > MAX_W:
            continue
        miolo = a[y0 + h // 4:y1 + 1 - h // 4, x0 + w // 4:x1 - w // 4].reshape(-1, 3)
        if not len(miolo):
            continue
        cor = np.median(miolo, axis=0)
        if (np.abs(miolo - cor).max(axis=1) <= 2 * DEGRAU).mean() < 0.95:
            continue
        out.append(Bloco(x0, x1, y0, y1 + 1, matiz(cor)))
    return out


def _asas(img: np.ndarray, hud: Hud) -> tuple[float, float] | None:
    m = next(x for x in MODELOS if x.nome == hud.modelo)
    de, dd, te, td = hud.pneus
    w = sum(b.w for b in hud.pneus) / 4
    cx = sum(b.cx for b in hud.pneus) / 4
    out = []
    for base, sobe in ((de.y1 + dd.y1) / 2, m.asas[0]), ((te.y1 + td.y1) / 2, m.asas[1]):
        y = base + sobe * w
        faixa = img[max(0, int(y - 0.2 * w)):int(y + 0.2 * w) + 1, int(cx - 0.55 * w):int(cx + 0.55 * w)]
        p = faixa.reshape(-1, 3).astype(np.int16)
        if not len(p):
            return None
        mx = p.max(axis=1)
        viva = (mx >= 100) & ((mx - p.min(axis=1)) >= 0.5 * mx)
        if viva.mean() < 0.25:
            return None
        out.append(matiz(np.median(p[viva], axis=0)))
    return out[0], out[1]


def numeros(img: np.ndarray, hud: Hud) -> tuple[np.ndarray, np.ndarray] | None:
    if hud.modelo != "original":
        return None
    de, dd, te, td = hud.pneus
    w = (dd.cx - de.cx + td.cx - te.cx) / 2 / MODELOS[0].dx
    cx = sum(b.cx for b in hud.pneus) / 4
    lidos = [hud_numeros.semelhanca(img, cx, (a.y1 + b.y1) / 2 + sobe * w, w)
             for a, b, sobe in ((de, dd, hud_numeros.SOBE[0]), (te, td, hud_numeros.SOBE[1]))]
    return None if lidos[0] is None or lidos[1] is None else (lidos[0], lidos[1])


def achar(img: np.ndarray) -> Hud | None:
    blocos = _blocos(img)
    melhor: tuple[float, Hud] | None = None
    for de in blocos:
        for m in MODELOS:
            w = de.w

            def perto(x: float, y: float, w=w, m=m) -> Bloco | None:
                cand = [b for b in blocos if abs(b.w - w) <= max(2, TOL_W * w) and abs(b.cx - x) <= TOL_X * m.dx * w
                        and abs(b.y1 - y) <= max(2, TOL_Y * m.dy * w)]
                return min(cand, key=lambda b: abs(b.cx - x) + abs(b.y1 - y), default=None)

            dd = perto(de.cx + m.dx * w, float(de.y1))
            te = perto(de.cx, de.y1 + m.dy * w) if dd else None
            td = perto(dd.cx, dd.y1 + m.dy * w) if dd and te else None
            if not (dd and te and td) or len({id(x) for x in (de, dd, te, td)}) < 4:
                continue
            q = (de, dd, te, td)
            folga = max(2.0, 0.12 * w)
            erro = max(abs(de.cx - te.cx), abs(dd.cx - td.cx), abs(de.y1 - dd.y1), abs(te.y1 - td.y1))
            if erro > folga or any(b.y1 - b.y0 > (m.alto + 0.35) * w for b in q):
                continue
            nota = w - erro
            if melhor is None or nota > melhor[0]:
                melhor = (nota, Hud(m.nome, q))
    return replace(melhor[1], asas=_asas(img, melhor[1])) if melhor else None


class TyreHudWatcher:

    PASSO_S = 2.0
    PROCURAS_S = (4.0,) * 6 + (20.0,) * 6 + (60.0,)
    FALHAS = 5

    def __init__(self, process_names: tuple[str, ...], na_pista: Callable[[], bool],
                 on_cores: Callable[[tuple[float, ...]], None], on_achou: Callable[[Hud, float], None] | None = None,
                 on_asas: Callable[[tuple[float, float], tuple[np.ndarray, np.ndarray] | None], None] | None = None,
                 com_dano: Callable[[], bool] = lambda: False) -> None:
        self.process_names = process_names
        self.na_pista = na_pista
        self.on_cores = on_cores
        self.on_achou = on_achou
        self.on_asas = on_asas
        self.com_dano = com_dano
        self.img: np.ndarray | None = None
        self.caixa: tuple[int, int, int, int] | None = None
        self.tamanho: tuple[int, int] | None = None
        self.falhas = 0
        self.procuras = 0
        self.proxima = 0.0
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="hud-pneus", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _run(self) -> None:
        while not self._stop.wait(self.PASSO_S):
            try:
                if self.na_pista():
                    self.passo(time.monotonic())
                else:
                    self.procuras, self.proxima = 0, 0.0
            except Exception:  # noqa: BLE001 - ler a tela nunca derruba o rádio
                log.exception("Não consegui ler a HUD dos pneus")
                self._stop.wait(30)

    def _entregar(self, hud: Hud) -> None:
        self.on_cores(hud.matizes)
        if self.on_asas and hud.asas is not None:
            self.on_asas(hud.asas, numeros(self.img, hud) if self.img is not None and self.com_dano() else None)

    def passo(self, agora: float) -> None:
        from radiochefe.vision.screen_ocr import capture, find_game_window, window_client_rect

        if self.caixa is None and agora < self.proxima:
            return
        hwnd = find_game_window(self.process_names)
        rect = window_client_rect(hwnd) if hwnd else None
        if not rect:
            return
        esq, topo, larg, alt = rect
        if self.tamanho != (larg, alt):
            self.caixa, self.tamanho = None, (larg, alt)

        def ler(caixa) -> Hud | None:
            x, y, w, h = caixa
            self.img = np.asarray(capture((esq + x, topo + y, w, h)))
            return achar(self.img)

        if self.caixa is not None:
            hud = ler(self.caixa)
            if hud is not None:
                self.falhas = 0
                self._entregar(hud)
                return
            self.falhas += 1
            if self.falhas >= self.FALHAS:
                self.caixa = None
            return
        t0 = time.perf_counter()
        hud = ler((0, 0, larg, alt))
        custo = time.perf_counter() - t0
        self.proxima = agora + self.PROCURAS_S[min(self.procuras, len(self.PROCURAS_S) - 1)]
        self.procuras += 1
        if hud is None:
            return
        x, y, w, h = hud.caixa
        x0, y0 = max(x, 0), max(y, 0)
        caixa = (x0, y0, min(x + w, larg) - x0, min(y + h, alt) - y0)
        if self._stop.wait(0.4):
            return
        if ler(caixa) is None:
            return
        self.caixa, self.falhas, self.procuras = caixa, 0, 0
        if self.on_achou:
            self.on_achou(hud, custo)
        self._entregar(hud)
