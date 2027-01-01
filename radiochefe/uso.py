from __future__ import annotations

import json
import logging
import os
import re
import secrets
import threading
import time
import urllib.request
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import urlparse

from radiochefe import __version__, instalado
from radiochefe.core import rede
from radiochefe.core.arquivo import gravar_inteiro

log = logging.getLogger(__name__)
ENDERECO = "https://radio-chefe-numeros.radiochefe.workers.dev/uso"
ARQUIVO = Path("data/uso.json")
ESPERA_INICIO_S, ENTRE_TENTATIVAS_S = 30.0, 1800.0


def endereco_ok(url: str) -> bool:
    u = urlparse(url)
    return u.scheme == "https" and (u.hostname or "").endswith(".radiochefe.workers.dev")


def _hoje() -> str:
    return (datetime.now(UTC) - timedelta(hours=3)).date().isoformat()


def _ler() -> dict:
    try:
        d = json.loads(ARQUIVO.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return d if isinstance(d, dict) and re.fullmatch(r"[0-9a-f]{32}", str(d.get("id"))) else {}


def _gravar(d: dict) -> None:
    ARQUIVO.parent.mkdir(parents=True, exist_ok=True)
    gravar_inteiro(ARQUIVO, json.dumps(d))


def conta_aqui() -> bool:
    return instalado.instalado() and not os.environ.get("CI") and not os.environ.get("RC_SEM_CONTAGEM")


def codigo() -> str | None:
    c = str(_ler().get("id", ""))[:8].upper()
    return f"{c[:4]}-{c[4:]}" if c else None


class _SemRedirecionar(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _enviar(dados: dict, timeout: float = 10.0) -> bool:
    if not endereco_ok(ENDERECO):
        return False
    req = urllib.request.Request(ENDERECO, data=json.dumps(dados).encode("ascii"), method="POST",
                                 headers={"User-Agent": "RadioChefe", "Content-Type": "application/json"})
    with urllib.request.build_opener(rede.https(), _SemRedirecionar()).open(req, timeout=timeout) as r:
        return r.status == 200


enviar = _enviar


def avisar() -> bool:
    d, hoje = _ler(), _hoje()
    if d.get("enviado") == hoje:
        return False
    if not d:
        d = {"id": secrets.token_hex(16)}
        _gravar(d)
    if not enviar({"id": d["id"], "versao": __version__, "origem": "loja" if instalado.da_loja() else "site"}):
        return False
    _gravar({**d, "enviado": hoje})
    return True


def iniciar(permitido: Callable[[], bool], em_sessao: Callable[[], bool]) -> threading.Thread | None:
    if not conta_aqui():
        return None

    def laco():
        time.sleep(ESPERA_INICIO_S)
        while True:
            try:
                if permitido() and not em_sessao():
                    avisar()
            except Exception as e:  # noqa: BLE001 - contagem nunca atrapalha o programa
                log.debug("Contagem de uso não foi agora: %s", type(e).__name__)
            time.sleep(ENTRE_TENTATIVAS_S)
    t = threading.Thread(target=laco, name="uso", daemon=True)
    t.start()
    return t
