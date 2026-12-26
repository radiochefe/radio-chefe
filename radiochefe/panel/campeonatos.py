from __future__ import annotations

import json
import logging
import math
import re
import sqlite3
import uuid
from datetime import datetime
from pathlib import Path

from radiochefe import campeonato as K
from radiochefe.panel import fotos
from radiochefe.storage.reports import open_db

log = logging.getLogger(__name__)
MAX_NOME = 60


FOTO = re.compile(r"data:image/jpeg;base64,[A-Za-z0-9+/]+={0,2}")
FOTO_MAX = 1_500_000


def _foto(x) -> dict | None:
    if not isinstance(x, dict) or not isinstance(x.get("src"), str) or len(x["src"]) > FOTO_MAX or not FOTO.fullmatch(x["src"]):
        return None
    try:
        px, py, z = (float(x.get(k, padrao)) for k, padrao in (("x", 50), ("y", 50), ("z", 1)))
    except (TypeError, ValueError):
        return None
    if not all(map(math.isfinite, (px, py, z))):
        return None
    return {"src": x["src"], "x": min(max(px, 0), 100), "y": min(max(py, 0), 100), "z": min(max(z, 1), 4)}


def _fundo(x: dict, *textos: str) -> dict | None:
    return _foto(x["foto"]) if "foto" in x else fotos.sugerida(x["id"], x["nome"], *textos)


def _texto(x) -> str:
    return " ".join(str(x or "").split())[:MAX_NOME]


class Campeonatos:
    def __init__(self, db: Path) -> None:
        self.db = db

    def _todos(self, tabela: str = "campeonatos") -> list[dict]:
        con = open_db(self.db)
        try:
            out = []
            for (dados,) in con.execute(f"SELECT dados FROM {tabela}"):  # nosec B608 - tabela fixa
                try:
                    out.append(json.loads(dados))
                except ValueError:
                    log.exception("campeonato ilegível")
            return sorted(out, key=lambda c: c.get("criado", ""), reverse=True)
        finally:
            con.close()

    def _um(self, cid: str) -> dict | None:
        return next((c for c in self._todos() if c["id"] == cid), None)

    def _guardar(self, c: dict, tabela: str = "campeonatos") -> dict:
        try:
            con = open_db(self.db)
            try:
                with con:
                    con.execute(f"INSERT OR REPLACE INTO {tabela} VALUES (?,?)",  # nosec B608 - tabela fixa
                                (c["id"], json.dumps(c, ensure_ascii=False)))
            finally:
                con.close()
        except sqlite3.Error:
            log.exception("não consegui guardar o campeonato")
            return {"ok": False}
        return {"ok": True, "id": c["id"]}

    def ligas(self) -> list[dict]:
        return [{"id": x["id"], "nome": x["nome"], "cor": self._cor(x.get("cor")), "foto": _fundo(x),
                 "finalizada": bool(x.get("finalizado"))}
                for x in self._todos("ligas")]

    def liga_salvar(self, lid: str | None, nome, cor, foto=None) -> dict:
        velha = next((x for x in self._todos("ligas") if x["id"] == lid), None)
        if not _texto(nome) or (lid and velha is None):
            return {"ok": False}
        base = velha or {"id": uuid.uuid4().hex, "criado": datetime.now().isoformat(timespec="seconds")}
        return self._guardar({**base, "nome": _texto(nome), "cor": self._cor(cor), "foto": _foto(foto)}, "ligas")

    def liga_apagar(self, lid: str, com_campeonatos: bool = False) -> dict:
        for c in self._todos():
            if c.get("liga") != lid:
                continue
            if not (self.apagar(c["id"]) if com_campeonatos else self._guardar({**c, "liga": None}))["ok"]:
                return {"ok": False}
        return self.apagar(lid, "ligas")

    def finalizar(self, qual: str, sim: bool, tabela: str = "campeonatos") -> dict:
        x = next((x for x in self._todos(tabela) if x["id"] == qual), None)
        return self._guardar({**x, "finalizado": sim}, tabela) if x else {"ok": False}

    def _liga(self, lid) -> str | None:
        return lid if any(x["id"] == lid for x in self._todos("ligas")) else None

    def lista(self, meu_nome: str) -> list[dict]:
        out = []
        for c in self._todos():
            classe = self._classe(c)
            linhas = K.tabela(c, classe)["linhas"]
            eu = next((x for x in linhas if x["voce"]), None)
            mostra = [x for i, x in enumerate(linhas) if i < 3 or x["voce"]]
            if len(mostra) > 3:
                mostra = [*mostra[:2], eu]
            ultima = c["etapas"][-1] if c["etapas"] else {}
            out.append({"id": c["id"], "nome": c["nome"], "cor": self._cor(c.get("cor")), "foto": _fundo(c, *K.classes(c)),
                        "liga": c.get("liga"), "finalizado": bool(c.get("finalizado")), "etapas": len(c["etapas"]),
                        "ultima": ultima.get("nome"), "pista_id": ultima.get("pista_id"),
                        "topo": [{"pos": x["pos"], "nome": meu_nome if x["voce"] else x["nome"], "pontos": x["pontos"],
                                  "voce": x["voce"]} for x in mostra],
                        "previstas": c["regras"]["etapas_previstas"],
                        "lider": None if not linhas else meu_nome if linhas[0]["voce"] else linhas[0]["nome"],
                        "pos": eu["pos"] if eu else None, "pontos": eu["pontos"] if eu else None,
                        "atras": eu["atras"] if eu else None, "pilotos": len(linhas)})
        return out

    @staticmethod
    def _cor(cor) -> str:
        return cor if cor in K.CORES else K.CORES[0]

    @staticmethod
    def _classe(c: dict) -> str | None:
        cs = K.classes(c) if c.get("por_classe") else []
        return cs[0] if cs else None

    def abrir(self, cid: str, meu_nome: str) -> dict | None:
        c = self._um(cid)
        if c is None:
            return None
        cs = K.classes(c)
        tabelas = {k or "": self._com_evolucao(K.tabela(c, k)) for k in (cs if c.get("por_classe") else [None])}
        return {**c, "cor": self._cor(c.get("cor")), "foto": _fundo(c, *cs), "classes": cs, "eu": meu_nome, "chave_eu": K.VOCE,
                "tabelas": tabelas or {"": self._com_evolucao(K.tabela(c, None))}}

    @staticmethod
    def _com_evolucao(t: dict) -> dict:
        return {**t, "evolucao": K.evolucao(t["linhas"])}

    def novo(self, nome: str, cor: str = "", regras: dict | None = None,
             liga: str | None = None, foto=None) -> dict:
        nome = _texto(nome)
        if not nome:
            return {"ok": False, "erro": "nome"}
        regras = {**K.REGRAS, **(regras or {})}
        return self._guardar({"id": uuid.uuid4().hex, "nome": nome, "criado": datetime.now().isoformat(timespec="seconds"),
                              "cor": self._cor(cor), "foto": _foto(foto), "regras": K.limpar_regras(regras), "por_classe": False,
                              "liga": self._liga(liga), "etapas": [], "iguais": {}})

    def apagar(self, cid: str, tabela: str = "campeonatos") -> dict:
        try:
            con = open_db(self.db)
            try:
                with con:
                    con.execute(f"DELETE FROM {tabela} WHERE id = ?", (cid,))  # nosec B608 - tabela fixa
            finally:
                con.close()
        except sqlite3.Error:
            log.exception("não consegui apagar o campeonato")
            return {"ok": False}
        return {"ok": True}

    def por(self, cid: str, sessao: dict, classificacao: list[dict]) -> dict:
        c = self._um(cid)
        if c is None:
            return {"ok": False}
        if any(e.get("sessao") == sessao["id"] for e in c["etapas"]):
            return {"ok": True, "id": cid}
        if sessao.get("multiclasse") and not c["etapas"]:
            c["por_classe"] = True
        c["etapas"].append({"sessao": sessao["id"], "nome": str(sessao.get("pista") or "").replace("_", " "),
                            "pista": sessao.get("pista"), "pista_id": sessao.get("pista_id"),
                            "data": sessao.get("inicio"), "peso": 1, "ajustes": {},
                            "resultado": K.resultado_da_corrida(classificacao)})
        c["etapas"].sort(key=lambda e: e.get("data") or "")
        return self._guardar(c)

    def tirar(self, cid: str, sid: str) -> dict:
        c = self._um(cid)
        if c is None:
            return {"ok": False}
        c["etapas"] = [e for e in c["etapas"] if e.get("sessao") != sid]
        return self._guardar(c)

    def da_corrida(self, sid: str) -> list[dict]:
        fechadas = {x["id"] for x in self._todos("ligas") if x.get("finalizado")}
        out = [({"id": c["id"], "nome": c["nome"], "tem": any(e.get("sessao") == sid for e in c["etapas"])},
                c.get("finalizado") or c.get("liga") in fechadas) for c in self._todos()]
        return [x for x, fim in out if x["tem"] or not fim]

    def salvar(self, cid: str, m: dict) -> dict:
        c = self._um(cid)
        if c is None:
            return {"ok": False}
        if "nome" in m and _texto(m["nome"]):
            c["nome"] = _texto(m["nome"])
        if "cor" in m:
            c["cor"] = self._cor(m["cor"])
        if "foto" in m:
            c["foto"] = _foto(m["foto"])
        if "liga" in m:
            c["liga"] = self._liga(m["liga"])
        if "regras" in m:
            c["regras"] = K.limpar_regras(m["regras"])
        if "por_classe" in m:
            c["por_classe"] = bool(m["por_classe"])
        if isinstance(m.get("iguais"), dict):
            nomes = {r["nome"] for e in c["etapas"] for r in e["resultado"]}
            limpo = {k: v for k, v in m["iguais"].items() if k in nomes and v in nomes and k != v and k != K.VOCE}
            c["iguais"] = {k: v for k, v in limpo.items() if v not in limpo}
        if isinstance(m.get("etapa"), dict):
            e = next((x for x in c["etapas"] if x["sessao"] == m["etapa"].get("sessao")), None)
            if e is None:
                return {"ok": False}
            self._mudar_etapa(e, m["etapa"])
        return self._guardar(c)

    @staticmethod
    def _mudar_etapa(e: dict, m: dict) -> None:
        if _texto(m.get("nome")):
            e["nome"] = _texto(m["nome"])
        if "peso" in m:
            e["peso"] = K._num(m["peso"], 10) or 1
        por_nome = {r["nome"]: r for r in e["resultado"]}
        if isinstance(m.get("ajustes"), dict):
            e["ajustes"] = {n: K._num(v) for n, v in m["ajustes"].items() if n in por_nome and K._num(v)}
        if isinstance(m.get("ordem"), list):
            ordem = [n for n in dict.fromkeys(m["ordem"]) if n in por_nome]
            ordem += [n for n in por_nome if n not in ordem]
            e["resultado"] = [{**por_nome[n], "pos": i} for i, n in enumerate(ordem, 1)]
            por_nome = {r["nome"]: r for r in e["resultado"]}
        for campo in ("fora", "dsq"):
            if isinstance(m.get(campo), list):
                for n, r in por_nome.items():
                    r[campo] = n in m[campo]
