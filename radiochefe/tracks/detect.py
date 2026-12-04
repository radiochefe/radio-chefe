from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

STEP_M = 5.0
SMOOTH_POS_M = 20.0
SMOOTH_CURV_M = 30.0
MIN_CURVATURE = 1 / 400
MIN_TURN_DEG = 18.0
MERGE_GAP_M = 35.0
PAD_M = 15.0
SPLIT_VALLEY = 0.4
SPLIT_MIN_M = 40.0


@dataclass(slots=True)
class DetectedCorner:
    inicio_m: float
    fim_m: float
    apice_m: float
    giro_graus: float
    sentido_sinal: int
    vel_min_kmh: float | None


LEFT_SIGN = 1


def _smooth(y: np.ndarray, window_pts: int) -> np.ndarray:
    if window_pts < 2:
        return y
    k = np.ones(window_pts) / window_pts
    pad = window_pts
    yp = np.concatenate([y[-pad:], y, y[:pad]])
    return np.convolve(yp, k, mode="same")[pad:-pad]


def detect_corners(samples: list[tuple[float, float, float, float]], length: float) -> list[DetectedCorner]:
    pts = sorted((d, x, z, v) for d, x, z, v in samples if 0 <= d <= length)
    if len(pts) < 50:
        return []
    d = np.array([p[0] for p in pts])
    grid = np.arange(0, length, STEP_M)
    x = np.interp(grid, d, [p[1] for p in pts])
    z = np.interp(grid, d, [p[2] for p in pts])
    v = np.interp(grid, d, [p[3] for p in pts])
    w = max(int(SMOOTH_POS_M / STEP_M), 1)
    x, z = _smooth(x, w), _smooth(z, w)
    heading = np.unwrap(np.arctan2(np.gradient(z), np.gradient(x)))
    curv = _smooth(np.gradient(heading) / STEP_M, max(int(SMOOTH_CURV_M / STEP_M), 1))

    segs: list[list[int]] = []
    for i, k in enumerate(curv):
        if abs(k) < MIN_CURVATURE:
            continue
        s = 1 if k > 0 else -1
        if segs and segs[-1][1] == i - 1 and segs[-1][2] == s:
            segs[-1][1] = i
        else:
            segs.append([i, i, s])
    merged: list[list[int]] = []
    for seg in segs:
        if merged and merged[-1][2] == seg[2] and (seg[0] - merged[-1][1]) * STEP_M <= MERGE_GAP_M:
            merged[-1][1] = seg[1]
        else:
            merged.append(list(seg))
    def split(a: int, b: int) -> list[tuple[int, int]]:
        edge = int(SPLIT_MIN_M / STEP_M)
        if b - a < 2 * edge:
            return [(a, b)]
        inner = np.abs(curv[a + edge:b - edge + 1])
        v = a + edge + int(np.argmin(inner))
        left, right = np.abs(curv[a:v]).max(), np.abs(curv[v + 1:b + 1]).max()
        small, big = min(left, right), max(left, right)
        long_enough = min(v - a, b - v) * STEP_M >= 2 * SPLIT_MIN_M
        tight_then_sweep = small < 0.35 * big and abs(curv[v]) < 0.65 * small and long_enough
        if abs(curv[v]) < SPLIT_VALLEY * small or tight_then_sweep:
            return split(a, v) + split(v + 1, b)
        return [(a, b)]

    pieces = [(a2, b2, s) for a, b, s in merged for a2, b2 in split(a, b)]
    out: list[DetectedCorner] = []
    for a, b, s in pieces:
        turn = abs(heading[b] - heading[a]) * 180 / math.pi
        if turn < MIN_TURN_DEG:
            continue
        apex = a + int(np.argmax(np.abs(curv[a:b + 1])))
        out.append(DetectedCorner(
            inicio_m=max(grid[a] - PAD_M, 0.0), fim_m=min(grid[b] + PAD_M, length), apice_m=float(grid[apex]),
            giro_graus=round(turn), sentido_sinal=s, vel_min_kmh=round(float(v[a:b + 1].min()) * 3.6)))
    return out


def sentido(c: DetectedCorner) -> str:
    return "esquerda" if c.sentido_sinal == LEFT_SIGN else "direita"


def detect_from_laps(laps: list[list[tuple[float, float, float, float]]], length: float) -> list[DetectedCorner]:
    results = [detect_corners(lap, length) for lap in laps]
    results = [r for r in results if r]
    if not results:
        return []
    counts = sorted(len(r) for r in results)
    median = counts[len(counts) // 2]
    return min(results, key=lambda r: (abs(len(r) - median), -len(r)))
