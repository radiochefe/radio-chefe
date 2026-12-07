from __future__ import annotations

import json
from pathlib import Path

from radiochefe.panel import feedback
from radiochefe.tracks.model import PASTA, TrackMap, file_name, load_track

NOMES_MAX = 1500
DADOS_MAX = 6800
PONTOS_MAX = 500


def falta_no_programa(pista_id: str, rascunhos: Path, jogo: str = "ams2") -> bool:
    nome = file_name(pista_id)
    return not (PASTA / jogo / nome).exists() and (rascunhos / jogo / nome).exists()


def _copias() -> list[tuple[Path, dict]]:
    if not feedback.PASTA.is_dir():
        return []
    lidas = ((a, feedback._ler(a)) for a in sorted(feedback.PASTA.glob("*_outro.json")))
    return [(a, d) for a, d in lidas if d and d.get("pista_id")]


def situacoes() -> dict[str, str]:
    out: dict[str, str] = {}
    for _, d in _copias():
        if out.get(d["pista_id"]) != "enviada":
            out[d["pista_id"]] = "enviada" if d.get("enviado") else "guardada"
    return out


def dados(mapa: TrackMap, pontos: list[tuple[float, float, float]], jogo: str = "ams2") -> str:
    base = {"rc_pista": 1, "jogo": jogo, "id": mapa.track_id, "circuito": mapa.circuito, "m": mapa.comprimento_m,
            "curvas": [[c.n, round(c.inicio_m), round(c.fim_m), (c.sentido or "")[:1]] for c in mapa.corners]}
    n = min(len(pontos), PONTOS_MAX)
    while True:
        p = [pontos[i * len(pontos) // n] for i in range(n)]
        texto = json.dumps({**base, "d": [round(a) for a, _, _ in p], "x": [round(b) for _, b, _ in p],
                            "z": [round(c) for _, _, c in p]}, ensure_ascii=False, separators=(",", ":"))
        if len(texto) <= DADOS_MAX or n <= 20:
            return texto
        n = int(n * 0.85)


def enviar(pista_id: str, rascunhos: Path, pontos: list[tuple[float, float, float]], nomes: str = "") -> dict:
    if not falta_no_programa(pista_id, rascunhos):
        return {"ok": False, "situacao": None}
    if situacoes().get(pista_id) == "enviada":
        return {"ok": True, "situacao": "enviada"}
    mapa = load_track(pista_id, pasta=rascunhos)
    if mapa is None or not mapa.corners or len(pontos) < 10:
        return {"ok": False, "situacao": None}
    mensagem = f"Pista nova: {pista_id} ({len(mapa.corners)} curvas)"
    nomes = (nomes or "").strip()[:NOMES_MAX]
    if nomes:
        mensagem += f"\n\nNomes das curvas, escritos por quem enviou:\n{nomes}"
    for arq, d in _copias():
        if d["pista_id"] == pista_id:
            arq.unlink(missing_ok=True)
    arq = feedback.salvar_local("outro", mensagem, "", dados(mapa, pontos), enviado=False)
    d = {**(feedback._ler(arq) or {}), "pista_id": pista_id}
    arq.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    if not feedback.configurado():
        return {"ok": True, "situacao": "guardada", "erro": feedback._texto_falha("rede")}
    try:
        feedback._mandar(arq)
    except feedback.FalhaEnvio as e:
        return {"ok": True, "situacao": "guardada", "erro": feedback._texto_falha(e.motivo)}
    return {"ok": True, "situacao": "enviada"}
