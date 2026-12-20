from __future__ import annotations

import json
import logging
import os
import shutil
import threading
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from radiochefe import __version__
from radiochefe import pasta_unica as P
from radiochefe.storage.reports import open_db

log = logging.getLogger(__name__)

NOME = "Radio Chefe - copia"
COPIANDO = " (copiando)"
FICHA = "copia.json"
ULTIMA = "ultima_copia.json"
FOLGA = 50_000_000


class Recusa(Exception):
    ...


def _itens(raiz: Path, com_gravacoes: bool) -> dict[str, Path]:
    data = raiz / "data"
    itens = {f"data/{r}": f for r, f in P._arquivos(data).items()
             if f.suffix != ".copiando" and (com_gravacoes or not r.startswith("recordings/"))
             and not (f.suffix == ".rcrec" and P._em_uso(f))}
    return itens | {f"user/{f.name}": f for f in (raiz / "user").glob("*.yaml")}


def _tamanho(itens: dict[str, Path]) -> int:
    return sum(f.stat().st_size for f in itens.values())


def info(raiz: Path) -> dict:
    banco = raiz / "data" / P.BANCO
    b = banco.stat().st_size if banco.exists() else 0
    sem = b + _tamanho(_itens(raiz, False))
    try:
        ultima = json.loads((raiz / "data" / ULTIMA).read_text(encoding="utf-8"))["quando"]
    except (OSError, ValueError, KeyError):
        ultima = None
    return {"sessoes": len(P._sessoes(banco)), "bytes_sem": sem, "bytes_com": b + _tamanho(_itens(raiz, True)),
            "ultima": ultima}


def _copiar(de: Path, para: Path) -> None:
    para.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(de, para)
    with open(para, "r+b") as f:
        os.fsync(f.fileno())
    if para.stat().st_size != de.stat().st_size:
        raise OSError(f"{para.name} ficou incompleto")


def _provisorio(raiz: Path) -> Path:
    prov = raiz / "data" / f"{P.BANCO}.{os.getpid()}.copiando"
    _tirar(prov)
    return prov


def _tirar(banco: Path) -> None:
    for s in ("", "-wal", "-shm", "-journal"):
        banco.with_name(banco.name + s).unlink(missing_ok=True)


def _mesmo_disco(a: Path, b: Path) -> bool:
    return a.resolve().drive.lower() == b.resolve().drive.lower()


def guardar(raiz: Path, destino: Path, com_gravacoes: bool, andou: Callable[[int, int], None] = lambda *_: None) -> dict:
    raiz, destino = raiz.resolve(), destino.resolve()
    if destino == raiz or raiz in destino.parents:
        raise Recusa("dentro")
    banco = raiz / "data" / P.BANCO
    itens = _itens(raiz, com_gravacoes)
    if not banco.exists() and not itens:
        raise Recusa("vazio")
    total = _tamanho(itens) + (banco.stat().st_size if banco.exists() else 0)
    if shutil.disk_usage(destino).free < total + FOLGA:
        raise Recusa("espaco")
    agora = datetime.now()
    final = destino / f"{NOME} {agora:%Y-%m-%d %H%M}"
    n = 2
    while final.exists():
        final, n = destino / f"{NOME} {agora:%Y-%m-%d %H%M} ({n})", n + 1
    obra = final.with_name(final.name + COPIANDO)
    shutil.rmtree(obra, ignore_errors=True)
    try:
        (obra / "data").mkdir(parents=True)
        feito = sessoes = 0
        if banco.exists():
            prov = _provisorio(raiz)
            try:
                P._copiar_banco(banco, prov)
                _copiar(prov, obra / "data" / P.BANCO)
                sessoes = len(P._sessoes(prov))
            finally:
                _tirar(prov)
            feito = banco.stat().st_size
        andou(feito, total)
        for rel, f in itens.items():
            tam = f.stat().st_size
            _copiar(f, obra / rel)
            feito += tam
            andou(feito, total)
        grav = sum(1 for r in itens if r.startswith("data/recordings/"))
        ficha = {"programa": "Radio Chefe", "versao": __version__, "quando": agora.isoformat(timespec="seconds"),
                 "sessoes": sessoes, "gravacoes": grav, "arquivos": {r: (obra / r).stat().st_size for r in itens}}
        (obra / FICHA).write_text(json.dumps(ficha, ensure_ascii=False, indent=1), encoding="utf-8")
        obra.rename(final)
    except BaseException:
        shutil.rmtree(obra, ignore_errors=True)
        raise
    try:
        (raiz / "data" / ULTIMA).write_text(json.dumps({"quando": ficha["quando"]}), encoding="utf-8")
    except OSError:
        pass
    return {"pasta": str(final), "sessoes": sessoes, "gravacoes": grav, "mesmo_disco": _mesmo_disco(raiz, final)}


def achar(pasta: Path) -> Path:
    for p in (pasta, *sorted((d for d in pasta.glob(f"{NOME} *") if d.is_dir()), key=lambda d: d.name, reverse=True)):
        try:
            if json.loads((p / FICHA).read_text(encoding="utf-8")).get("programa") == "Radio Chefe":
                return p
        except (OSError, ValueError, AttributeError):
            continue
    raise Recusa("nao_e_copia")


def trazer(raiz: Path, escolhida: Path, andou: Callable[[int, int], None] = lambda *_: None) -> dict:
    raiz, copia = raiz.resolve(), achar(escolhida)
    data = raiz / "data"
    banco, guardado = data / P.BANCO, copia / "data" / P.BANCO
    vazio = not P._sessoes(banco)
    vem = {r: f for r, f in P._arquivos(copia / "data").items() if not (data / r).exists()}
    total = sum(f.stat().st_size for f in vem.values()) + (guardado.stat().st_size if guardado.exists() else 0)
    if shutil.disk_usage(raiz).free < total + FOLGA:
        raise Recusa("espaco")
    data.mkdir(parents=True, exist_ok=True)
    feito = sessoes = 0
    if guardado.exists():
        prov = _provisorio(raiz)
        try:
            _copiar(guardado, prov)
            ids = P._sessoes(prov)
            if banco.exists():
                open_db(banco).close()
                sessoes = P._juntar_sessoes(prov, banco, ids)
            else:
                open_db(prov).close()
                os.replace(prov, banco)
                sessoes = len(ids)
        finally:
            _tirar(prov)
        feito = guardado.stat().st_size
    andou(feito, total)
    grav = 0
    for rel, f in vem.items():
        prov = (data / rel).with_name(f"{f.name}.{os.getpid()}.copiando")
        try:
            _copiar(f, prov)
            os.replace(prov, data / rel)
        finally:
            prov.unlink(missing_ok=True)
        grav += rel.startswith("recordings/")
        feito += f.stat().st_size
        andou(feito, total)
    configuracoes = False
    for f in (copia / "user").glob("*.yaml"):
        alvo = raiz / "user" / f.name
        if alvo.exists() and not vazio:
            continue
        if alvo.exists():
            shutil.copyfile(alvo, alvo.with_name(alvo.name + ".antes"))
        prov = alvo.with_name(alvo.name + ".copiando")
        _copiar(f, prov)
        os.replace(prov, alvo)
        configuracoes = True
    return {"sessoes": sessoes, "gravacoes": grav, "configuracoes": configuracoes}


class Copia:

    def __init__(self) -> None:
        self._trava = threading.Lock()
        self._estado: dict = {"fase": "parado"}

    def estado(self) -> dict:
        return dict(self._estado)

    def ocupado(self) -> bool:
        return self._estado["fase"] in ("guardando", "trazendo", "mudando")

    def comecar(self, fase: str, tarefa: Callable[[Callable[[int, int], None]], dict],
                no_fim: Callable[[], None] = lambda: None) -> dict:
        with self._trava:
            if self.ocupado():
                return self.estado()
            self._estado = {"fase": fase, "feito": 0, "total": 0}

        def andou(feito: int, total: int) -> None:
            self._estado = {"fase": fase, "feito": feito, "total": total}

        def rodar() -> None:
            try:
                r = tarefa(andou)
                no_fim()
                self._estado = {"fase": "pronto", "qual": fase, **r}
            except Recusa as e:
                self._estado = {"fase": "erro", "qual": fase, "erro": str(e)}
            except Exception as e:  # noqa: BLE001 - pendrive tirado, disco cheio: a tela conta, o painel segue
                log.exception("Cópia de segurança")
                cheio = isinstance(e, OSError) and P._sem_espaco(e)
                self._estado = {"fase": "erro", "qual": fase, "erro": "espaco" if cheio else "falhou"}

        threading.Thread(target=rodar, name="copia", daemon=True).start()
        return self.estado()
