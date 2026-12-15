from __future__ import annotations

import logging

log = logging.getLogger(__name__)

FALSOS = ("mapeador", "mapper", "cable", "vb-audio")


def listar(sd) -> list[dict]:
    padrao = sd.default.device[1] if sd.default.device else None
    vistos, out = set(), []
    for i, d in enumerate(sd.query_devices()):
        nome = d["name"]
        if (d["max_output_channels"] <= 0 or nome in vistos or any(f in nome.lower() for f in FALSOS)
                or sd.query_hostapis(d["hostapi"])["name"] != "MME"):
            continue
        vistos.add(nome)
        out.append({"id": nome, "nome": nome, "padrao": i == padrao})
    return out


def indice(sd, nome: str | None) -> int | None:
    if not nome:
        return None
    try:
        for i, d in enumerate(sd.query_devices()):
            if d["name"] == nome and d["max_output_channels"] > 0 and sd.query_hostapis(d["hostapi"])["name"] == "MME":
                return i
    except Exception as e:  # noqa: BLE001 - sem listar, vai pelo padrão
        log.warning("Não consegui listar os alto-falantes: %s", e)
        return None
    log.warning("Alto-falante %s não encontrado: usando o padrão do Windows", nome)
    return None
