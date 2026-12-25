from __future__ import annotations

import errno
import json
import os
import shutil
import sqlite3
import time
from pathlib import Path

from radiochefe.core.control import process_alive

BANCO = "radiochefe.db"
TRAZIDOS = "trazidos.json"
NAO_LEVA = {BANCO, BANCO + "-wal", BANCO + "-shm", "models", "run", "tts_cache"}
PASTAS = ("recordings", "aprendido", "pistas_detectadas", "feedback")
TABELAS = ("voltas", "falas", "tracados", "classificacao", "eventos", "rastros", "freadas", "transito")
ESPERA_S = 600.0
EM_USO_S = 60.0


def levar(origem: str, destino: str) -> str:
    if origem.endswith((".rcrec", ".exe")):
        try:
            os.link(origem, destino)
            return destino
        except OSError:
            pass
    shutil.copy2(origem, destino)
    with open(destino, "r+b") as f:
        os.fsync(f.fileno())
    return destino


def _sem_espaco(e: OSError) -> bool:
    return e.errno == errno.ENOSPC or getattr(e, "winerror", None) in (39, 112)


def _levar_o_que_der(origem: str, destino: str) -> str:
    try:
        return levar(origem, destino)
    except OSError as e:
        if _sem_espaco(e):
            raise
        Path(destino).unlink(missing_ok=True)
        return destino


def _de_outro_vivo(pid: str) -> bool:
    return pid.isdigit() and int(pid) != os.getpid() and process_alive(int(pid))


def _outro_mudando(nova: Path) -> bool:
    return any(_de_outro_vivo(obra.name.rpartition("-")[2]) for obra in nova.glob("data.copiando-*"))


def _limpar_sobras(nova: Path) -> None:
    for sobra in nova.glob("data.copiando-*"):
        if not _de_outro_vivo(sobra.name.rpartition("-")[2]):
            shutil.rmtree(sobra, ignore_errors=True)


def _arquivos(data: Path) -> dict[str, Path]:
    return {f.relative_to(data).as_posix(): f for p in PASTAS for f in (data / p).rglob("*") if f.is_file()}


def _sessoes(banco: Path, tabela: str = "sessoes") -> set[str]:
    if not banco.exists():
        return set()
    con = sqlite3.connect(banco, timeout=5)
    try:
        return {r[0] for r in con.execute(f"SELECT id FROM {tabela}")}  # nosec B608
    except sqlite3.OperationalError:
        return set()
    finally:
        con.close()


def _em_uso(arq: Path) -> bool:
    return arq.exists() and time.time() - arq.stat().st_mtime < EM_USO_S


def _anotar_trazidos(data: Path, arquivos: set[str]) -> None:
    prov = data / f"{TRAZIDOS}.{os.getpid()}"
    prov.write_text(json.dumps({"arquivos": sorted(arquivos)}), encoding="utf-8")
    prov.replace(data / TRAZIDOS)


def _ja_trazidos(data: Path) -> set[str]:
    try:
        return set(json.loads((data / TRAZIDOS).read_text(encoding="utf-8"))["arquivos"])
    except (OSError, ValueError, KeyError):
        return set()


def _lembrar(con: sqlite3.Connection, ids: set[str]) -> None:
    con.execute("CREATE TABLE IF NOT EXISTS trazidas (id PRIMARY KEY)")
    con.executemany("INSERT OR IGNORE INTO trazidas VALUES (?)", [(i,) for i in ids])


def _copiar_banco(de: Path, para: Path) -> None:
    a, b = sqlite3.connect(de, timeout=5), sqlite3.connect(para)
    try:
        a.backup(b)
        if (r := b.execute("PRAGMA quick_check").fetchone()[0]) != "ok":
            raise OSError(f"o banco copiado não passou na conferência: {r}")
        if b.execute("SELECT 1 FROM sqlite_master WHERE name = 'sessoes'").fetchone():
            _lembrar(b, {x[0] for x in b.execute("SELECT id FROM sessoes")})
            b.commit()
    finally:
        a.close()
        b.close()


def trazer(antiga: Path, nova: Path) -> str | None:
    data = nova / "data"
    fim = time.monotonic() + ESPERA_S
    while not data.exists() and _outro_mudando(nova) and time.monotonic() < fim:
        time.sleep(0.3)
    if not (antiga / "data").is_dir():
        return None
    if data.exists():
        try:
            _limpar_sobras(nova)
            return _completar(antiga, nova)
        except Exception as e:  # noqa: BLE001 - os dados da nova estão inteiros: segue neles e tenta na próxima
            return f"  não completou com a pasta antiga: {e!r}"
    obra = nova / f"data.copiando-{os.getpid()}"
    try:
        _limpar_sobras(nova)
        raiz = str(antiga / "data")
        shutil.copytree(raiz, obra, copy_function=_levar_o_que_der,
                        ignore=lambda pasta, nomes: NAO_LEVA.intersection(nomes) if pasta == raiz else set())
        if (antiga / "data" / BANCO).exists():
            _copiar_banco(antiga / "data" / BANCO, obra / BANCO)
        vieram = _conferidos(antiga / "data", obra)
        _anotar_trazidos(obra, vieram)
        if (antiga / "user").is_dir():
            shutil.copytree(antiga / "user", nova / "user", copy_function=levar, dirs_exist_ok=True)
        _por_no_lugar(obra, data)
    except Exception as e:
        shutil.rmtree(obra, ignore_errors=True)
        if data.exists():
            return None
        raise OSError(f"não trouxe os dados de {antiga}: {e!r}") from e
    faltou = len(_arquivos(antiga / "data").keys() - vieram)
    return f"  dados trazidos de {antiga}" + (f" ({faltou} arquivos ficam para a próxima abertura)" if faltou else "")


def _conferidos(de: Path, obra: Path) -> set[str]:
    vieram = _arquivos(obra)
    return {r for r, f in _arquivos(de).items()
            if r in vieram and not _em_uso(f) and vieram[r].stat().st_size == f.stat().st_size}


def _por_no_lugar(obra: Path, data: Path) -> None:
    for tentativa in range(20):
        try:
            obra.rename(data)
            return
        except PermissionError:
            if data.exists() or tentativa == 19:
                raise
            time.sleep(0.25)


def _completar(antiga: Path, nova: Path) -> str | None:
    de, para = antiga / "data", nova / "data"
    arqs = _ja_trazidos(para)
    for sobra in [*(f for f in _arquivos(para).values() if f.suffix == ".copiando"), *para.glob(BANCO + ".*.copiando")]:
        if not _de_outro_vivo(sobra.name.split(".")[-2]):
            sobra.unlink(missing_ok=True)
    novos = {r: f for r, f in _arquivos(de).items() if r not in arqs and not _em_uso(f)}
    copiados, vieram = 0, set()
    for rel, f in novos.items():
        alvo = para / rel
        menor = alvo.exists() and alvo.suffix == ".rcrec" and alvo.stat().st_size < f.stat().st_size
        if alvo.exists() and not menor:
            vieram.add(rel)
            continue
        alvo.parent.mkdir(parents=True, exist_ok=True)
        prov = alvo.with_name(f"{alvo.name}.{os.getpid()}.copiando")
        try:
            prov.unlink(missing_ok=True)
            _com_nome(f, prov)
            os.replace(prov, alvo)
        except OSError:
            prov.unlink(missing_ok=True)
            continue
        vieram.add(rel)
        copiados += 1
    if not (nova / "user" / "settings.yaml").exists() and (antiga / "user" / "settings.yaml").is_file():
        (nova / "user").mkdir(parents=True, exist_ok=True)
        levar(str(antiga / "user" / "settings.yaml"), str(nova / "user" / "settings.yaml"))
    if vieram:
        arqs |= vieram
        _anotar_trazidos(para, arqs)
    mexendo = _em_uso(de / BANCO) or _em_uso(de / (BANCO + "-wal"))
    faltam = set() if mexendo else _sessoes(de / BANCO) - _sessoes(para / BANCO, "trazidas")
    if faltam and not (para / BANCO).exists():
        prov = para / f"{BANCO}.{os.getpid()}.copiando"
        prov.unlink(missing_ok=True)
        _copiar_banco(de / BANCO, prov)
        os.replace(prov, para / BANCO)
        juntadas = len(faltam)
    else:
        juntadas = _juntar_sessoes(de / BANCO, para / BANCO, faltam) if faltam else 0
    return f"  da pasta antiga: +{juntadas} sessões, +{copiados} arquivos" if juntadas or copiados else None


def _com_nome(f: Path, prov: Path) -> None:
    if f.suffix == ".rcrec":
        try:
            os.link(f, prov)
            return
        except OSError:
            pass
    shutil.copy2(f, prov)
    if prov.stat().st_size != f.stat().st_size:
        raise OSError(f"{f.name} veio incompleto")


def _juntar_sessoes(de: Path, para: Path, ids: set[str]) -> int:
    a, b = sqlite3.connect(de, timeout=5), sqlite3.connect(para, timeout=15, isolation_level=None)
    try:
        b.execute("BEGIN IMMEDIATE")
        tem = {r[0] for r in b.execute("SELECT id FROM sessoes")}
        entram = sorted(ids - tem)
        for tabela, chave in (("sessoes", "id"), *((t, "sessao") for t in TABELAS)):
            cols_a = [r[1] for r in a.execute(f"PRAGMA table_info({tabela})")]
            cols_b = {r[1] for r in b.execute(f"PRAGMA table_info({tabela})")}
            cols = [c for c in cols_a if c in cols_b]
            if not cols:
                continue
            nomes, marcas = ", ".join(cols), ", ".join("?" * len(cols))
            for sid in entram:
                linhas = a.execute(f"SELECT {nomes} FROM {tabela} WHERE {chave} = ?", (sid,)).fetchall()  # nosec B608
                b.executemany(f"INSERT INTO {tabela} ({nomes}) VALUES ({marcas})", linhas)  # nosec B608
        for tabela in ("campeonatos", "ligas"):
            if all(x.execute("SELECT 1 FROM sqlite_master WHERE name = ?", (tabela,)).fetchone() for x in (a, b)):
                b.executemany(f"INSERT OR IGNORE INTO {tabela} (id, dados) VALUES (?,?)",  # nosec B608 - tabela fixa
                              a.execute(f"SELECT id, dados FROM {tabela}").fetchall())  # nosec B608
        _lembrar(b, ids)
        b.execute("COMMIT")
        return len(entram)
    except Exception:
        if b.in_transaction:
            b.execute("ROLLBACK")
        raise
    finally:
        a.close()
        b.close()
