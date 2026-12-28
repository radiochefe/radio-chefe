from __future__ import annotations

import logging

log = logging.getLogger(__name__)

FALSOS = ("mapeador", "mapper", "cable", "vb-audio")


def nome_inteiro(curto: str, dispositivos) -> str:
    if len(curto) < 31:
        return curto
    nomes = {d["name"] for d in dispositivos if len(d["name"]) > len(curto) and d["name"].startswith(curto)}
    return nomes.pop() if len(nomes) == 1 else curto.rstrip()


def listar(sd) -> list[dict]:
    padrao = sd.default.device[1] if sd.default.device else None
    vistos, out = set(), []
    todos = sd.query_devices()
    for i, d in enumerate(todos):
        nome = d["name"]
        if (d["max_output_channels"] <= 0 or nome in vistos or any(f in nome.lower() for f in FALSOS)
                or sd.query_hostapis(d["hostapi"])["name"] != "MME"):
            continue
        vistos.add(nome)
        out.append({"id": nome, "nome": nome_inteiro(nome, todos), "padrao": i == padrao})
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
