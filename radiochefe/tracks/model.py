from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from radiochefe import idioma

log = logging.getLogger(__name__)

PASTA = Path("rules/tracks")


def file_name(track_id: str) -> str:
    return re.sub(r"[^\w-]", "_", track_id.replace(":", "__")) + ".yaml"


@dataclass(slots=True)
class Corner:
    n: int
    nome: str
    inicio_m: float
    fim_m: float
    ultrapassagem: bool = False
    sentido: str | None = None
    famosa: bool | None = None
    nome_en: str | None = None

    def nome_idioma(self) -> str:
        return self.nome_en if self.nome_en and idioma.ingles() else self.nome

    def falada(self) -> str:
        famosa = self.famosa if self.famosa is not None else _norm(self.nome) in FAMOSAS
        numerada = self.nome.lower().startswith("curva ") and self.nome[6:].isdigit()
        return self.nome_idioma() if famosa or numerada else f"Curva {self.n}"


def _norm(nome: str) -> str:
    return " ".join(nome.lower().replace("'", "").split())


FAMOSAS = {_norm(n) for n in (
    "S do Senna", "Curva do Sol", "Descida do Lago", "Ferradura", "Laranjinha", "Pinheirinho", "Bico de Pato",
    "Mergulho", "Junção", "Café", "Subida dos Boxes",
    "Sainte Dévote", "Massenet", "Casino", "Mirabeau", "Lowes", "Portier", "Túnel", "Tabac", "Piscina", "La Rascasse",
    "La Source", "Eau Rouge", "Raidillon", "Kemmel", "Les Combes", "Pouhon", "Blanchimont", "Bus Stop",
    "Variante del Rettifilo", "Curva Grande", "Variante della Roggia", "Lesmo 1", "Lesmo 2", "Variante Ascari",
    "Parabólica",
    "Abbey", "Copse", "Maggots", "Becketts", "Stowe", "Club", "Luffield",
    "Tamburello", "Villeneuve", "Tosa", "Piratella", "Acque Minerali", "Variante Alta", "Rivazza",
    "Corkscrew", "Hell Corner", "Skyline", "Forrest's Elbow", "Muro dos Campeões", "S do Schumacher",
    "Paddock Hill", "Craner Curves",
)}


def numeros_falados(corners: list[Corner]) -> list[tuple[Corner, int | str]]:
    def do_nome(c: Corner) -> int | None:
        return int(c.nome[6:]) if c.nome.lower().startswith("curva ") and c.nome[6:].isdigit() else None

    ordem = sorted(corners, key=lambda c: c.inicio_m)
    tomados = {n for c in ordem if (n := do_nome(c)) is not None}
    return [(c, do_nome(c) or ("•" if c.n in tomados else c.n)) for c in ordem]


@dataclass
class TrackMap:
    track_id: str
    circuito: str
    corners: list[Corner] = field(default_factory=list)
    fonte: str = ""
    comprimento_m: float | None = None
    alinhar: bool = False

    def spoken_corners(self) -> list[Corner]:
        out: list[Corner] = []
        for c in sorted(self.corners, key=lambda c: c.inicio_m):
            if out and out[-1].nome.strip().lower() == c.nome.strip().lower():
                continue
            out.append(c)
        return out

    def corner_at(self, distance_m: float) -> Corner | None:
        for c in self.corners:
            if c.inicio_m <= distance_m <= c.fim_m:
                return c
        return None


def load_track(track_id: str, game: str = "ams2", pasta: Path = PASTA) -> TrackMap | None:
    path = pasta / game / file_name(track_id)
    if not path.exists():
        return None
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        corners = [Corner(n=int(c.get("n", i + 1)), nome=str(c["nome"]), inicio_m=float(c["inicio_m"]),
                          fim_m=float(c["fim_m"]), ultrapassagem=bool(c.get("ultrapassagem", False)),
                          sentido=c.get("sentido"), famosa=c.get("famosa"),
                          nome_en=str(c["nome_en"]) if c.get("nome_en") else None)
                   for i, c in enumerate(data.get("curvas") or [])]
        return TrackMap(track_id=data.get("track_id", track_id), circuito=data.get("circuito") or track_id,
                        corners=corners, fonte=data.get("fonte", ""), comprimento_m=data.get("comprimento_m"),
                        alinhar=bool(data.get("alinhar", False)))
    except (yaml.YAMLError, KeyError, TypeError, ValueError) as e:
        log.error("Erro no arquivo da pista %s: %s", path, e)
        return None


def save_track(track: TrackMap, game: str = "ams2", header: str = "", pasta: Path = PASTA) -> Path:
    path = pasta / game / file_name(track.track_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {
        "track_id": track.track_id,
        "circuito": track.circuito,
        "fonte": track.fonte,
        "comprimento_m": track.comprimento_m,
        **({"alinhar": True} if track.alinhar else {}),
        "curvas": [{k: v for k, v in {"n": c.n, "nome": c.nome, "nome_en": c.nome_en, "inicio_m": round(c.inicio_m),
                                      "fim_m": round(c.fim_m),
                                      "ultrapassagem": c.ultrapassagem or None, "sentido": c.sentido, "famosa": c.famosa}.items()
                    if v is not None} for c in track.corners],
    }
    text = yaml.safe_dump(data, allow_unicode=True, sort_keys=False, width=120)
    path.write_text((header + "\n" if header else "") + text, encoding="utf-8")
    return path
