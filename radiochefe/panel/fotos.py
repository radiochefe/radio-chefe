from __future__ import annotations

import base64
import zlib
from functools import lru_cache
from pathlib import Path

PASTA = Path(__file__).with_name("media") / "fotos"
TEMAS = ("formula", "prototipo", "gt", "turismo", "caminhao", "kart", "box", "pista", "bandeira", "pneus")
ALTURA = {"formula-1": 68, "formula-2": 38, "formula-3": 62, "formula-4": 68, "prototipo-1": 68, "prototipo-2": 62,
          "prototipo-3": 66, "gt-1": 36, "gt-2": 58, "gt-3": 78, "gt-4": 62, "turismo-1": 45, "turismo-2": 52, "kart-1": 62,
          "box-1": 42, "pista-3": 62, "bandeira-1": 40}
PALAVRAS = {
    "kart": ("kart",),
    "formula": ("formula", "fórmula", "f1", "f3", "indy", "mp4/"),
    "prototipo": ("lmp", "lmdh", "hypercar", "protótipo", "prototipo", "endurance", "resist", "le mans", "wec", "24 h"),
    "caminhao": ("truck", "caminh"),
    "turismo": ("stock", "turismo", "marcas", "nascar"),
    "gt": ("gt",),
}


@lru_cache(maxsize=1)
def nomes() -> tuple[str, ...]:
    ordem = {t: i for i, t in enumerate(TEMAS)}
    return tuple(sorted((p.stem for p in PASTA.glob("*.jpg")), key=lambda n: (ordem.get(n.split("-")[0], 99), n)))


def _uri(arquivo: Path) -> str:
    return "data:image/jpeg;base64," + base64.b64encode(arquivo.read_bytes()).decode("ascii")


@lru_cache(maxsize=1)
def galeria() -> list[dict]:
    return [{"id": n, "tema": n.split("-")[0], "y": ALTURA.get(n, 50), "src": _uri(PASTA / "mini" / f"{n}.jpg")} for n in nomes()]


@lru_cache(maxsize=32)
def foto(nome: str) -> str | None:
    return _uri(PASTA / f"{nome}.jpg") if nome in nomes() else None


def sugerida(chave: str, *textos: str) -> dict | None:
    tudo = " ".join(textos).lower()
    tema = next((t for t, ps in PALAVRAS.items() if any(p in tudo for p in ps)), None)
    temas = (tema,) if tema else ("pista", "bandeira")
    cabem = [n for n in nomes() if n.split("-")[0] in temas]
    if not cabem:
        return None
    nome = cabem[zlib.crc32(chave.encode()) % len(cabem)]
    return {"src": foto(nome), "x": 50, "y": ALTURA.get(nome, 50), "z": 1}
