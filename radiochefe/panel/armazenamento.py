from __future__ import annotations

import json
import logging
import re
import sqlite3
import time
from datetime import datetime, timedelta
from pathlib import Path

log = logging.getLogger(__name__)

O_QUE = ("gravacoes", "detalhes")
GRAVANDO_AGORA_S = 600
FOLGA_GRAVACAO = timedelta(minutes=3)
_DATA_NO_NOME = re.compile(r"^(\d{4}-\d{2}-\d{2})_(\d{4})")
_MES = re.compile(r"^\d{4}-\d{2}$")
_DETALHE_SQL = ("(SELECT COALESCE(SUM(length(dados)), 0) FROM tracados WHERE sessao = s.id) + "
                "(SELECT COALESCE(SUM(length(texto)) + 40 * COUNT(*), 0) FROM falas WHERE sessao = s.id) + "
                "(SELECT COALESCE(SUM(length(setores)) + 120 * COUNT(*), 0) FROM voltas WHERE sessao = s.id) + "
                "(SELECT COALESCE(SUM(length(detalhe)) + 40 * COUNT(*), 0) FROM eventos WHERE sessao = s.id) + "
                "(SELECT COALESCE(SUM(length(dados)), 0) FROM rastros WHERE sessao = s.id) + "
                "(SELECT COALESCE(SUM(length(dados)), 0) FROM freadas WHERE sessao = s.id) + "
                "(SELECT COALESCE(SUM(length(dados)), 0) FROM transito WHERE sessao = s.id) + "
                "(SELECT COALESCE(SUM(length(dados)) / 2, 0) FROM classificacao WHERE sessao = s.id)")


def _tamanho(p: Path) -> int:
    try:
        return p.stat().st_size
    except OSError:
        return 0


def _banco_bytes(db: Path) -> int:
    return sum(_tamanho(db.with_name(db.name + suf)) for suf in ("", "-wal", "-shm"))


def _quando(arq: Path) -> datetime:
    m = _DATA_NO_NOME.match(arq.name)
    if m:
        try:
            return datetime.strptime(m.group(1) + m.group(2), "%Y-%m-%d%H%M")
        except ValueError:
            pass
    return datetime.fromtimestamp(arq.stat().st_mtime)


def _gravacoes(pasta: Path) -> list[Path]:
    return sorted(pasta.glob("*.rcrec")) if pasta.exists() else []


def _gravando_agora(arq: Path) -> bool:
    try:
        return time.time() - arq.stat().st_mtime < GRAVANDO_AGORA_S
    except OSError:
        return True


def _ler(db: Path) -> sqlite3.Connection | None:
    if not db.exists():
        return None
    return sqlite3.connect(f"{db.resolve().as_uri()}?mode=ro", uri=True)


def _de_campeonato(con: sqlite3.Connection) -> set[str]:
    if not con.execute("SELECT 1 FROM sqlite_master WHERE name = 'campeonatos'").fetchone():
        return set()
    out = set()
    for (dados,) in con.execute("SELECT dados FROM campeonatos"):
        try:
            out |= {str(e["sessao"]) for e in json.loads(dados).get("etapas", []) if e.get("sessao")}
        except (ValueError, TypeError, AttributeError):
            log.exception("campeonato ilegível")
    return out


def _favoritas(db: Path) -> tuple[list[str], list[tuple[datetime, datetime]]]:
    from radiochefe.panel.bridge import agrupar

    con = _ler(db)
    if con is None:
        return [], []
    con.row_factory = sqlite3.Row
    try:
        if not con.execute("SELECT 1 FROM sqlite_master WHERE name = 'favoritas'").fetchone():
            return [], []
        marcadas = {r[0] for r in con.execute("SELECT sessao FROM favoritas")} | _de_campeonato(con)
        sessoes = {r["id"]: dict(r) for r in con.execute("SELECT * FROM sessoes")} if marcadas else {}
    finally:
        con.close()
    ids = {s["id"] for g in agrupar(list(sessoes.values())) if any(s["id"] in marcadas for s in g["grupo"])
           for s in g["grupo"]} | (marcadas & set(sessoes))
    horas = []
    for i in ids:
        try:
            ini = datetime.fromisoformat(sessoes[i]["inicio"])
            fim = datetime.fromisoformat(sessoes[i]["fim"] or sessoes[i]["inicio"])
        except (TypeError, ValueError):
            continue
        horas.append((ini - FOLGA_GRAVACAO, max(fim, ini)))
    return sorted(ids), horas


def _de_favorita(arq: Path, horas: list[tuple[datetime, datetime]]) -> bool:
    if not horas:
        return False
    q = _quando(arq)
    return any(a <= q <= b for a, b in horas)


def _protegidos(con: sqlite3.Connection) -> set[tuple[str, int]]:
    out = set()
    for sid, n in con.execute(
            "SELECT v.sessao, v.n FROM voltas v JOIN sessoes s ON s.id = v.sessao "
            "JOIN tracados t ON t.sessao = v.sessao AND t.n = v.n WHERE v.valida = 1 AND v.tempo > 0 "
            "AND v.tempo = (SELECT MIN(v2.tempo) FROM voltas v2 JOIN sessoes s2 ON s2.id = v2.sessao "
            "JOIN tracados t2 ON t2.sessao = v2.sessao AND t2.n = v2.n WHERE v2.valida = 1 AND v2.tempo > 0 "
            "AND s2.pista_id = s.pista_id AND s2.carro = s.carro)"):
        out.add((sid, n))
    return out


def resumo(db: Path, pasta: Path) -> dict:
    meses: dict[str, dict] = {}
    fav, horas = _favoritas(db)

    def mes(m: str) -> dict:
        return meses.setdefault(m, {"mes": m, "gravacoes": 0, "grav_bytes": 0, "sessoes": 0, "det_bytes": 0,
                                    "fica_grav": 0, "fica_det": 0})

    grav = _gravacoes(pasta)
    for a in grav:
        x = mes(_quando(a).strftime("%Y-%m"))
        x["gravacoes"] += 1
        x["grav_bytes"] += _tamanho(a)
        if _de_favorita(a, horas):
            x["fica_grav"] += _tamanho(a)
    con = _ler(db)
    n_sessoes = 0
    if con is not None:
        try:
            for m, n, det in con.execute(
                    "SELECT substr(s.inicio, 1, 7), COUNT(*), "
                    f"COALESCE(SUM({_DETALHE_SQL}), 0) FROM sessoes s WHERE s.inicio IS NOT NULL "
                    "AND COALESCE(s.compactada, 0) = 0 GROUP BY 1"):  # nosec B608 - _DETALHE_SQL é fixo, sem dado de fora
                if m and _MES.match(m):
                    x = mes(m)
                    x["sessoes"] += n
                    x["det_bytes"] += int(det or 0)
                    n_sessoes += n
            for sid in fav:
                r = con.execute(f"SELECT substr(s.inicio, 1, 7), {_DETALHE_SQL} FROM sessoes s WHERE s.id = ? "  # nosec B608
                                "AND COALESCE(s.compactada, 0) = 0", (sid,)).fetchone()
                if r and r[0] in meses:
                    meses[r[0]]["fica_det"] += int(r[1] or 0)
        except sqlite3.Error:
            log.exception("Não consegui ler o banco para o armazenamento")
        finally:
            con.close()
    g_bytes = sum(_tamanho(a) for a in grav)
    banco = _banco_bytes(db)
    return {"gravacoes": {"n": len(grav), "bytes": g_bytes}, "relatorios": {"n": n_sessoes, "bytes": banco},
            "total_bytes": g_bytes + banco, "meses": sorted(meses.values(), key=lambda x: x["mes"], reverse=True)}


def _validar(meses: list, o_que: list) -> tuple[set[str], set[str]]:
    ms = {m for m in (meses or []) if isinstance(m, str) and _MES.match(m)}
    oq = {o for o in (o_que or []) if o in O_QUE}
    return ms, oq


def _alvos(meses: set[str], o_que: set[str], db: Path, pasta: Path):
    fav, horas = _favoritas(db)
    arquivos = [a for a in _gravacoes(pasta) if "gravacoes" in o_que and _quando(a).strftime("%Y-%m") in meses
                and not _gravando_agora(a) and not _de_favorita(a, horas)]
    sessoes: list[str] = []
    det_bytes = 0
    con = _ler(db) if "detalhes" in o_que and meses else None
    if con is not None:
        try:
            marcas = ",".join("?" * len(meses))
            for sid, tam in con.execute(
                    f"SELECT s.id, {_DETALHE_SQL} FROM sessoes s WHERE substr(s.inicio, 1, 7) IN ({marcas}) "  # nosec B608
                    "AND COALESCE(s.compactada, 0) = 0", sorted(meses)):
                if sid in fav:
                    continue
                sessoes.append(sid)
                det_bytes += tam or 0
        finally:
            con.close()
    return arquivos, sessoes, det_bytes


def previa(meses: list, o_que: list, db: Path, pasta: Path) -> dict:
    ms, oq = _validar(meses, o_que)
    arquivos, sessoes, det = _alvos(ms, oq, db, pasta)
    return {"gravacoes": len(arquivos), "sessoes": len(sessoes), "bytes": sum(_tamanho(a) for a in arquivos) + det}


def resultado_enxuto(linhas: list[dict], tipo: str) -> list[dict]:
    p1 = min((r.get("pos") or 999 for r in linhas), default=None)
    out = []
    for r in linhas:
        r = {k: v for k, v in r.items() if k != "voltas_det"}
        if tipo not in ("corrida", "time_attack") and not r.get("voce") and r.get("pos") != p1:
            r["melhor"] = r["setores"] = r["setores_melhor"] = None
        out.append(r)
    return out


def _para_a_lixeira(arquivos: list[Path]) -> int:
    if not arquivos:
        return 0
    try:
        import ctypes
        from ctypes import wintypes

        class SHFILEOPSTRUCTW(ctypes.Structure):
            _fields_ = [("hwnd", wintypes.HWND), ("wFunc", wintypes.UINT), ("pFrom", wintypes.LPCWSTR),
                        ("pTo", wintypes.LPCWSTR), ("fFlags", ctypes.c_ushort), ("fAnyOperationsAborted", wintypes.BOOL),
                        ("hNameMappings", ctypes.c_void_p), ("lpszProgressTitle", wintypes.LPCWSTR)]

        fo_delete, allow_undo, no_confirm, silent, no_error_ui = 3, 0x40, 0x10, 0x04, 0x400
        lista = "\0".join(str(a.resolve()) for a in arquivos) + "\0\0"
        op = SHFILEOPSTRUCTW(None, fo_delete, lista, None, allow_undo | no_confirm | silent | no_error_ui, False,
                             None, None)
        if ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op)) != 0:
            log.error("A Lixeira recusou as gravações")
    except (AttributeError, OSError):
        for a in arquivos:
            a.unlink(missing_ok=True)
    return sum(1 for a in arquivos if not a.exists())


def _na_pasta_antiga(arquivos: list[Path]) -> list[Path]:
    from radiochefe import instalado

    antiga = instalado.pasta_antiga() / "data" / "recordings"
    if not instalado.instalado() or not antiga.is_dir():
        return []
    pares = [(a, antiga / a.name) for a in arquivos]
    return [v for a, v in pares if v.is_file() and v.resolve() != a.resolve() and v.stat().st_size == a.stat().st_size]


def apagar(meses: list, o_que: list, db: Path, pasta: Path) -> dict:
    ms, oq = _validar(meses, o_que)
    arquivos, sessoes, _det = _alvos(ms, oq, db, pasta)
    liberado = sum(_tamanho(a) for a in arquivos)
    antigos = _na_pasta_antiga(arquivos)
    removidas = _para_a_lixeira(arquivos)
    _para_a_lixeira(antigos)
    if sessoes:
        import json

        antes = _banco_bytes(db)
        con = sqlite3.connect(db)
        try:
            protegidos = _protegidos(con)
            with con:
                for sid in sessoes:
                    fica = [n for s_, n in protegidos if s_ == sid]
                    marcas = ",".join("?" * len(fica))
                    for tabela in ("tracados", "voltas"):
                        con.execute(f"DELETE FROM {tabela} WHERE sessao = ? AND n NOT IN ({marcas})",  # nosec B608
                                    (sid, *fica))
                    con.execute("DELETE FROM falas WHERE sessao = ?", (sid,))
                    con.execute("DELETE FROM eventos WHERE sessao = ?", (sid,))
                    con.execute("DELETE FROM rastros WHERE sessao = ?", (sid,))
                    con.execute("DELETE FROM freadas WHERE sessao = ?", (sid,))
                    con.execute("DELETE FROM transito WHERE sessao = ?", (sid,))
                    row = con.execute("SELECT c.dados, s.tipo FROM classificacao c JOIN sessoes s ON s.id = c.sessao "
                                      "WHERE c.sessao = ?", (sid,)).fetchone()
                    if row:
                        enxuta = resultado_enxuto(json.loads(row[0]), row[1])
                        con.execute("UPDATE classificacao SET dados = ? WHERE sessao = ?",
                                    (json.dumps(enxuta, ensure_ascii=False), sid))
                    con.execute("UPDATE sessoes SET compactada = 1 WHERE id = ?", (sid,))
            con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            con.execute("VACUUM")
        finally:
            con.close()
        liberado += max(antes - _banco_bytes(db), 0)
    log.info("Limpeza (%s, %s): %d gravações, %d sessões compactadas", sorted(oq), sorted(ms), removidas, len(sessoes))
    return {"ok": True, "gravacoes": removidas, "sessoes": len(sessoes), "bytes": liberado}
