from __future__ import annotations

import json
import os
import shutil
import time
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from radiochefe import pasta_unica as P

PEDIDO = "mudar.json"
COPIANDO = " (copiando)"
VOLTANDO = " (voltando)"
FOLGA = 200_000_000
NAO_LEVA = {PEDIDO, "run", "tts_cache"}
NUVEM = ("onedrive", "dropbox", "google drive", "icloud")


class Recusa(Exception):
    ...


def _e_atalho(p: Path) -> bool:
    return p.is_symlink() or p.is_junction()


def _ler(link: Path) -> Path:
    s = os.readlink(link)
    return Path(s[4:] if s.startswith("\\\\?\\") else s)


def real(casa: Path) -> Path:
    return _ler(casa) if casa.is_junction() else casa


def destino_sumiu(casa: Path) -> Path | None:
    if casa.is_junction() and not casa.exists():
        return _ler(casa)
    return None


def _arquivos(raiz: Path) -> dict[str, Path]:
    out: dict[str, Path] = {}
    for pasta, subpastas, arqs in os.walk(raiz):
        atual = Path(pasta)
        subpastas[:] = [d for d in subpastas if not _e_atalho(atual / d) and d not in NAO_LEVA]
        for a in arqs:
            f = atual / a
            rel = f.relative_to(raiz).as_posix()
            if a in NAO_LEVA or _e_atalho(f) or a.startswith(P.BANCO):
                continue
            out[rel] = f
    return out


def _tamanho(raiz: Path) -> int:
    banco = raiz / "data" / P.BANCO
    return sum(f.stat().st_size for f in _arquivos(raiz).values()) + (banco.stat().st_size if banco.exists() else 0)


def info(casa: Path) -> dict:
    r = real(casa)
    try:
        livre = shutil.disk_usage(r).free
    except OSError:
        livre = None
    pedido = _pedido(r)
    return {"pasta": str(r), "padrao": not casa.is_junction(), "bytes": _tamanho(r) if r.exists() else 0,
            "livre": livre, "pendente": pedido.get("para") if pedido else None}


def _pedido(raiz: Path) -> dict | None:
    try:
        return json.loads((raiz / PEDIDO).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _copiar(de: Path, para: Path) -> None:
    para.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(de, para)
    with open(para, "r+b") as f:
        os.fsync(f.fileno())
    if para.stat().st_size != de.stat().st_size:
        raise OSError(f"{para.name} ficou incompleto")


def _alvo(casa: Path, escolhida: Path) -> Path:
    if escolhida.resolve() == casa.parent.resolve():
        return casa.with_name(casa.name + VOLTANDO)
    return escolhida / casa.name


def copiar(casa: Path, escolhida: Path, andou: Callable[[int, int], None] = lambda *_: None) -> dict:
    atual, escolhida = real(casa).resolve(), escolhida.resolve()
    alvo = _alvo(casa, escolhida)
    if alvo.resolve() == atual or (alvo.name.endswith(VOLTANDO) and not casa.is_junction()):
        raise Recusa("mesma")
    if atual in alvo.parents or alvo == atual:
        raise Recusa("dentro")
    if any(n in str(escolhida).lower() for n in NUVEM):
        raise Recusa("nuvem")
    if alvo.exists() and any(alvo.iterdir()):
        raise Recusa("ocupada")
    banco = atual / "data" / P.BANCO
    itens = _arquivos(atual)
    if not banco.exists() and not itens:
        raise Recusa("vazio")
    total = _tamanho(atual)
    if shutil.disk_usage(escolhida).free < total + FOLGA:
        raise Recusa("espaco")
    obra = alvo.with_name(alvo.name + COPIANDO)
    _apagar(obra)
    try:
        (obra / "data").mkdir(parents=True)
        feito = 0
        if banco.exists():
            P._copiar_banco(banco, obra / "data" / P.BANCO)
            feito = banco.stat().st_size
        andou(feito, total)
        for rel, f in itens.items():
            _copiar(f, obra / rel)
            feito += f.stat().st_size
            andou(feito, total)
        if alvo.exists():
            alvo.rmdir()
        obra.rename(alvo)
    except BaseException:
        _apagar(obra)
        raise
    agora = datetime.now().isoformat(timespec="seconds")
    (atual / PEDIDO).write_text(json.dumps({"para": str(alvo), "quando": agora, "copiado": time.time()},
                                           ensure_ascii=False), encoding="utf-8")
    return {"pasta": str(alvo), "bytes": total}


def cancelar(casa: Path) -> None:
    atual = real(casa)
    pedido = _pedido(atual)
    (atual / PEDIDO).unlink(missing_ok=True)
    if pedido and (alvo := Path(pedido["para"])).exists() and alvo.resolve() != atual.resolve():
        _apagar(alvo)


def _apagar(p: Path) -> None:
    if not p.exists() and not _e_atalho(p):
        return
    if _e_atalho(p):
        os.rmdir(p) if p.is_junction() else p.unlink()
        return
    for pasta, subpastas, _arqs in os.walk(p, topdown=True):
        atual = Path(pasta)
        for d in list(subpastas):
            if _e_atalho(atual / d):
                os.rmdir(atual / d) if (atual / d).is_junction() else (atual / d).unlink()
                subpastas.remove(d)
    shutil.rmtree(p)


def _atualizar(de: Path, para: Path, desde: float) -> None:
    for rel, f in _arquivos(de).items():
        alvo = para / rel
        if not alvo.exists() or f.stat().st_mtime > desde:
            _copiar(f, alvo)
    banco = de / "data" / P.BANCO
    mudou = any(b.exists() and b.stat().st_mtime > desde for b in (banco, banco.with_name(P.BANCO + "-wal")))
    if banco.exists() and mudou:
        novo = para / "data" / f"{P.BANCO}.novo"
        for s in ("", "-wal", "-shm", "-journal"):
            novo.with_name(novo.name + s).unlink(missing_ok=True)
        P._copiar_banco(banco, novo)
        for s in ("-wal", "-shm"):
            (para / "data" / (P.BANCO + s)).unlink(missing_ok=True)
        novo.replace(para / "data" / P.BANCO)


def _junção(link: Path, alvo: Path) -> None:
    import _winapi

    _winapi.CreateJunction(str(alvo), str(link))


def concluir(casa: Path) -> str | None:
    atual = real(casa)
    pedido = _pedido(atual) if atual.exists() else None
    if not pedido:
        return None
    alvo = Path(pedido["para"])
    if not alvo.is_dir() or not (alvo / "data").is_dir():
        (atual / PEDIDO).unlink(missing_ok=True)
        return f"mudança cancelada: {alvo} não está lá"
    _atualizar(atual, alvo, float(pedido.get("copiado", 0)))
    voltando = alvo.name.endswith(VOLTANDO)
    if casa.is_junction():
        os.rmdir(casa)
        velha = atual
    else:
        velha = casa.with_name(f"{casa.name} (antiga {int(time.time())})")
        casa.rename(velha)
    try:
        if voltando:
            alvo.rename(casa)
        else:
            _junção(casa, alvo)
    except BaseException:
        if not casa.exists() and not _e_atalho(casa):
            if velha != atual:
                velha.rename(casa)
            else:
                _junção(casa, velha)
        raise
    (velha / PEDIDO).unlink(missing_ok=True)
    try:
        _apagar(velha)
    except OSError as e:
        return f"dados em {alvo if not voltando else casa}; a pasta antiga {velha} ficou ({e})"
    return f"dados mudados para {casa if voltando else alvo}"
