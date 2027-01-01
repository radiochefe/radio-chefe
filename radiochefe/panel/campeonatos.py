from __future__ import annotations

import json
import logging
import math
import re
import sqlite3
import uuid
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path

from radiochefe import campeonato as K
from radiochefe.panel import fotos
from radiochefe.pista_pelo_nome import duvida, mesma_pista, nome_certo
from radiochefe.reconhecer import apelidos, classe_escrita, noite
from radiochefe.storage.reports import open_db
from radiochefe.telemetry.model import class_family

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


def _consertar(c: dict) -> dict:
    etapas = c.get("etapas") or []
    for e in [e for e in etapas if e.get("manual") and len(e["resultado"]) == 1]:
        dono = e["resultado"][0]["nome"]
        antes = next((x for x in etapas if x is not e and x.get("manual") and len(x["resultado"]) >= 3
                      and x.get("rodada") and x.get("rodada") == e.get("rodada")
                      and any(r["nome"] == dono for r in x["resultado"])), None)
        if antes:
            for r in antes["resultado"]:
                r["volta"] = r["nome"] == dono
            etapas.remove(e)
            for x in (c.get("regras") or {}).get("calendario") or []:
                if x.get("corridas") == 2 and c["regras"].get("corridas_por_etapa", 1) == 1:
                    x["corridas"] = 0
    return c


class Campeonatos:
    def __init__(self, db: Path) -> None:
        self.db = db

    def _todos(self, tabela: str = "campeonatos") -> list[dict]:
        con = open_db(self.db)
        try:
            out = []
            for (dados,) in con.execute(f"SELECT dados FROM {tabela}"):  # nosec B608 - tabela fixa
                try:
                    out.append(_consertar(json.loads(dados)))
                except ValueError:
                    log.exception("campeonato ilegível")
            if tabela == "campeonatos":
                self._achar_pistas(con, out)
            return sorted(out, key=lambda c: c.get("criado", ""), reverse=True)
        finally:
            con.close()

    @staticmethod
    def _achar_pistas(con: sqlite3.Connection, camps: list[dict]) -> None:
        agenda = [x for c in camps for x in (c.get("regras") or {}).get("calendario") or [] if x.get("nome")]
        for x in agenda:
            x["nome"] = nome_certo(x["nome"])
        faltam = [e for c in camps for e in c.get("etapas") or []
                  if e.get("manual") and not e.get("pista_id") and not e.get("sem_desenho")] + agenda
        if not faltam:
            return
        from radiochefe.panel.bridge import nome_pista
        from radiochefe.tracks.desenhos import desenhos

        pistas = [(pid, nome_pista(nome)) for pid, nome in con.execute(
            "SELECT pista_id, pista FROM sessoes WHERE pista_id != '' GROUP BY pista_id ORDER BY MAX(inicio) DESC")]
        tem = {pid for pid, _ in pistas}
        pistas += [(pid, d["nome"]) for pid, d in desenhos().items() if pid not in tem]
        for e in faltam:
            e["pista_id"] = mesma_pista(e.get("nome") or "", pistas)

    def pista_da_etapa(self, x: dict, contorno) -> dict:
        con = open_db(self.db, readonly=True)
        try:
            self._achar_pistas(con, [{"regras": {"calendario": [x]}}])
        finally:
            con.close()
        return {**x, "contorno": contorno(x["pista_id"]) if x.get("pista_id") else "", "duvida": duvida(x["nome"])}

    def _filtrados(self, camp: str) -> list[dict]:
        return [c for c in self._todos() if camp in ("", "todos", c["id"], f"liga:{c.get('liga')}")]

    def para_filtrar(self) -> list[dict]:
        ligas = {x["id"]: x["nome"] for x in self._todos("ligas")}
        grupos: dict[str, list[dict]] = {}
        for c in self._todos():
            if any(K.meu_resultado(c, e) for e in c.get("etapas") or []):
                grupos.setdefault(c["liga"] if c.get("liga") in ligas else "", []).append({"id": c["id"], "nome": c["nome"]})
        return [{"id": k, "nome": ligas.get(k, ""), "camps": v} for k, v in sorted(grupos.items(), key=lambda g: not g[0])]

    def oficiais(self, camp: str = "") -> dict[str, dict]:
        out: dict[str, dict] = {}
        for c in self._filtrados(camp):
            etapas = K._com_classe(c.get("etapas") or [])
            for e in etapas:
                if e.get("manual") or (r := K.meu_resultado({**c, "etapas": etapas}, e)) is None:
                    continue
                tem = {k: any(x.get(k) for x in e["resultado"]) for k in ("pole", "volta")}
                out.setdefault(e["sessao"], {"chegada": None if r.get("dsq") else r["pos"], "abandono": bool(r.get("fora")),
                                             "pole": bool(r.get("pole")) if tem["pole"] else None,
                                             "rapida": bool(r.get("volta")) if tem["volta"] else None})
        return out

    def sem_radio(self, camp: str = "") -> list[dict]:
        out: dict[tuple, dict] = {}
        gravadas = self._classes_gravadas()
        for c in self._filtrados(camp):
            etapas = K._com_classe(c.get("etapas") or [])
            suas = Counter(x for e in etapas if (x := gravadas.get(e["sessao"])))
            do_camp = suas.most_common(1)[0][0] if suas else classe_escrita(c)
            for e in etapas:
                if not e.get("manual") or (r := K.meu_resultado({**c, "etapas": etapas}, e)) is None:
                    continue
                chegou = None if r.get("dsq") else r["pos"]
                chave = ((e.get("data") or e["sessao"]), e.get("pista_id") or e["nome"], r["pos"], len(e["resultado"]))
                out.setdefault(chave, {
                    "inicio": e.get("data") or "", "pista_id": e.get("pista_id"), "pista": e["nome"], "carro": None,
                    "classe": r["classe"] or do_camp, "voltas": None, "comprimento": None, "melhor_volta": None,
                    "melhor_sessao": None, "largada": r.get("largada"), "largada_classe": None, "chegada": chegou,
                    "chegada_classe": None, "abandono": bool(r.get("fora")), "quali_pos": r.get("quali_pos"),
                    "pole": bool(r.get("pole")) if any(x.get("pole") for x in e["resultado"]) else None,
                    "rapida": bool(r.get("volta")), "modo": "online" if c.get("liga") else None})
        return list(out.values())

    def _classes_gravadas(self) -> dict[str, str]:
        try:
            con = open_db(self.db, readonly=True)
            try:
                return {s: class_family(c) for s, c in con.execute("SELECT id, classe FROM sessoes WHERE tipo = 'corrida'") if c}
            finally:
                con.close()
        except sqlite3.Error:
            return {}

    def _um(self, cid: str) -> dict | None:
        return next((c for c in self._todos() if c["id"] == cid), None)

    def _por_voltas(self, c: dict) -> None:
        faltam = [e for e in c["etapas"] if e.get("sessao") and any("voltas" not in r for r in e["resultado"])]
        if not c["regras"].get("percentual") or not faltam:
            return
        con = open_db(self.db)
        try:
            for e in faltam:
                for (dados,) in con.execute("SELECT dados FROM classificacao WHERE sessao = ?", (e["sessao"],)):
                    voltas = {r["nome"]: r["voltas"] for r in K.resultado_da_corrida(json.loads(dados))}
                    for r in e["resultado"]:
                        if r["nome"] in voltas:
                            r.setdefault("voltas", voltas[r["nome"]])
        except (sqlite3.Error, ValueError, TypeError):
            log.exception("voltas da corrida ilegíveis")
        finally:
            con.close()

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
        if x and tabela == "campeonatos":
            x["reaberto"] = not sim
        return self._guardar({**x, "finalizado": sim}, tabela) if x else {"ok": False}

    def _liga(self, lid) -> str | None:
        return lid if any(x["id"] == lid for x in self._todos("ligas")) else None

    def lista(self, meu_nome: str) -> list[dict]:
        out = []
        for c in self._todos():
            classe = self._classe(c)
            linhas = K.tabela(c, classe)["linhas"]
            eu = next((x for x in linhas if x["voce"]), None)
            meu = self._meu_nome_nele(c, meu_nome)
            mostra = [x for i, x in enumerate(linhas) if i < 3 or x["voce"]]
            if len(mostra) > 3:
                mostra = [*mostra[:2], eu]
            ultima = c["etapas"][-1] if c["etapas"] else {}
            out.append({"id": c["id"], "nome": c["nome"], "cor": self._cor(c.get("cor")), "foto": _fundo(c, *K.classes(c)),
                        "liga": c.get("liga"), "finalizado": bool(c.get("finalizado")), "etapas": (K.rodadas(c) or [[0]])[-1][0],
                        "ultima": ultima.get("nome"), "pista_id": ultima.get("pista_id"),
                        "topo": [{"pos": x["pos"], "nome": meu if x["voce"] else x["nome"], "pontos": x["pontos"],
                                  "voce": x["voce"]} for x in mostra],
                        "previstas": (n := c["regras"]["etapas_previstas"]) and max(n, (K.rodadas(c) or [[0]])[-1][0]),
                        "lider": None if not linhas else meu if linhas[0]["voce"] else linhas[0]["nome"],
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
        quais = K.rodadas(c)
        return {**c, "regras": self._agenda_das_corridas(c, quais), "cor": self._cor(c.get("cor")), "foto": _fundo(c, *cs),
                "classes": cs, "eu": self._meu_nome_nele(c, meu_nome), "chave_eu": K.VOCE,
                "rodadas": quais, "parecidos": K.nomes_parecidos(c),
                "tabelas": tabelas or {"": self._com_evolucao(K.tabela(c, None))}}

    @staticmethod
    def _agenda_das_corridas(c: dict, quais: list[list[int]]) -> dict:
        agenda = [dict(x) for x in c["regras"].get("calendario") or []]
        for e, r in zip(c.get("etapas") or [], quais, strict=True):
            while len(agenda) < r[0] <= 100:
                agenda.append(K._da_agenda({}))
            x = agenda[r[0] - 1]
            if r[1] != 1:
                continue
            dia = e.get("data") or ""
            tem = {"nome": e.get("nome") or "", "data": dia[:10] if e.get("manual") else noite(dia)}
            if auto := [k for k, v in tem.items() if v and not x.get(k)]:
                x.update({k: tem[k] for k in auto}, auto=auto)
                if "nome" in auto:
                    x["pista_id"] = e.get("pista_id")
            onde, dita = str(e.get("pista_id") or ""), str(x.get("pista_id") or "")
            if onde and dita and onde.split(":")[0] != dita.split(":")[0]:
                x.update(nome=tem["nome"] or x["nome"], pista_id=onde)
        return {**c["regras"], "calendario": agenda}

    def _meu_nome_nele(self, c: dict, meu_nome: str) -> str:
        ids = [e["sessao"] for e in reversed(c.get("etapas") or []) if not e.get("manual")]
        try:
            con = open_db(self.db, readonly=True)
            try:
                for sid in ids:
                    for (dados,) in con.execute("SELECT dados FROM classificacao WHERE sessao = ?", (sid,)):
                        for x in json.loads(dados) or []:
                            if x.get("voce") and x.get("nome"):
                                return _texto(x["nome"])
            finally:
                con.close()
        except (sqlite3.Error, ValueError, TypeError):
            log.exception("não consegui ler o seu nome nas corridas do campeonato")
        return c.get("apelido") or meu_nome

    @staticmethod
    def _com_evolucao(t: dict) -> dict:
        return {**t, "evolucao": K.evolucao(t["linhas"])}

    def novo(self, nome: str, cor: str = "", regras: dict | None = None,
             liga: str | None = None, foto=None, corridas=None, por_classe: bool = False,
             meus: list[str] | None = None, gravadas: list | None = None) -> dict:
        nome = _texto(nome)
        if not nome:
            return {"ok": False, "erro": "nome"}
        regras = {**K.REGRAS, **(regras or {})}
        c = {"id": uuid.uuid4().hex, "nome": nome, "criado": datetime.now().isoformat(timespec="seconds"),
             "cor": self._cor(cor), "foto": _foto(foto), "regras": K.limpar_regras(regras), "por_classe": bool(por_classe),
             "liga": self._liga(liga), "etapas": [], "iguais": {}, "equipes": {}, "apelido": _texto((meus or [""])[0])}
        if not self._por_lidas(c, corridas if isinstance(corridas, list) else [], meus or [], gravadas):
            return {"ok": False, "erro": "corrida"}
        return self._guardar(c)

    def acrescentar(self, cid: str, corridas, meus: list[str], gravadas: list | None = None) -> dict:
        c = self._um(cid)
        if c is None or not isinstance(corridas, list) or not corridas:
            return {"ok": False}
        if c.get("apelido"):
            meus = [c["apelido"], *meus]
        return self._guardar(c) if self._por_lidas(c, corridas, meus, gravadas) else {"ok": False}

    def _por_lidas(self, c: dict, corridas: list, meus: list[str], gravadas: list | None) -> bool:
        antes, novas = list(c["etapas"]), []
        ultima = None
        for d, g in zip(corridas, gravadas or [None] * len(corridas), strict=True):
            nova = self._etapa_a_mao(c, d if isinstance(d, dict) else {}, meus)
            if nova is None:
                return False
            if ultima and not g and ultima["data"][:10] == nova["data"][:10] != "":
                nova["data"] = (datetime.fromisoformat(ultima["data"]) + timedelta(seconds=1)).isoformat(timespec="seconds")
            if g:
                largou = {(K.VOCE if r.get("voce") else r.get("nome")): r.get("largada") for r in g["classificacao"]}
                for r in nova["resultado"]:
                    r["largada"] = largou.get(r["nome"])
                nova = {**{k: v for k, v in nova.items() if k != "manual"}, "sessao": g["id"], "pista": g["pista"],
                        "pista_id": g["pista_id"], "data": g["inicio"], "oficial": True}
            igual = next((e for e in antes if g and e["sessao"] == g["id"]), None)
            igual = igual or self._do_mesmo_dia(antes, nova, corridas) or next(
                (e for e in antes if e.get("manual") and nova["data"] and e.get("data", "")[:10] == nova["data"][:10]), None)
            if igual:
                lugar = K.rodadas(c)[c["etapas"].index(igual)][0]
                antes.remove(igual)
                c["etapas"].remove(igual)
                if not igual.get("manual") and nova.get("manual"):
                    largou = apelidos([r["nome"] for r in nova["resultado"]], [r["nome"] for r in igual["resultado"]])
                    grid = {r["nome"]: r.get("largada") for r in igual["resultado"]}
                    for r in nova["resultado"]:
                        r["largada"] = grid.get(largou.get(r["nome"], ""))
                    nova = {**{k: v for k, v in nova.items() if k != "manual"}, "oficial": True,
                            **{k: igual.get(k) for k in ("sessao", "pista", "pista_id", "data")}}
                elif not nova.get("pista_id"):
                    nova["pista_id"] = igual.get("pista_id")
                if "rodada" in nova or "rodada" in igual:
                    nova["rodada"] = lugar
                nova = {**nova, "peso": igual["peso"], "ajustes": {**{n: v for n, v in igual["ajustes"].items()
                                                                     if any(r["nome"] == n for r in nova["resultado"])},
                                                                  **nova["ajustes"]}}
            c["etapas"].append(nova)
            novas.append(nova)
            ultima = nova
        self._arrumar(c)
        K.regra_do_treino(c, novas)
        K.pelo_documento(c, novas)
        carros = {_texto(r.get("carro")) for d in corridas for r in d["resultado"] if isinstance(r, dict) and r.get("carro")}
        c["carros"] = sorted({*(c.get("carros") or []), *carros} - {""})[:60]
        return True

    @staticmethod
    def _do_mesmo_dia(etapas: list[dict], nova: dict, corridas: list) -> dict | None:
        dia = nova["data"][:10]
        if not dia or sum(1 for d in corridas if isinstance(d, dict) and str(d.get("data") or "")[:10] == dia) != 1:
            return None
        do_dia = [e for e in etapas if noite(e.get("data") or "") == dia and not e.get("manual")]
        return do_dia[0] if len(do_dia) == 1 else None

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
        if sessao.get("tipo", "corrida") != "corrida":
            return {"ok": False, "erro": "so_corrida"}
        if any(e.get("sessao") == sessao["id"] for e in c["etapas"]):
            return {"ok": True, "id": cid}
        if sessao.get("multiclasse") and all(e.get("manual") for e in c["etapas"]):
            c["por_classe"] = True
        c["etapas"].append({"sessao": sessao["id"], "nome": str(sessao.get("pista") or "").replace("_", " "),
                            "pista": sessao.get("pista"), "pista_id": sessao.get("pista_id"),
                            "data": sessao.get("inicio"), "peso": 1, "ajustes": {},
                            "resultado": [{**r, "equipe": c.get("equipes", {}).get(r["nome"], "")}
                                          for r in K.resultado_da_corrida(classificacao)]})
        self._no_lugar(c, c["etapas"][-1])
        self._arrumar(c)
        return self._guardar(c)

    def a_mao(self, cid: str, d: dict, meus: list[str]) -> dict:
        c = self._um(cid)
        if c is None:
            return {"ok": False}
        velha = next((e for e in c["etapas"] if e.get("manual") and e["sessao"] == d.get("sessao")), None)
        if d.get("sessao") and velha is None:
            return {"ok": False}
        nova = self._etapa_a_mao(c, d, [c.get("apelido") or "", *meus], velha)
        if nova is None:
            return {"ok": False}
        if velha:
            c["etapas"][c["etapas"].index(velha)] = nova
        else:
            c["etapas"].append(nova)
            self._no_lugar(c, nova)
        self._arrumar(c)
        return self._guardar(c)

    def _no_lugar(self, c: dict, nova: dict) -> None:
        dia, regras = noite(nova.get("data") or ""), K.limpar_regras(c["regras"])
        outras = [e for e in c["etapas"] if e is not nova]
        if nova.get("rodada") or not dia or any(x["nome"] or x["data"] for x in regras["calendario"]) \
                or not any(e.get("rodada") for e in outras):
            return
        c["etapas"] = outras
        self._escrever_rodadas(c)
        c["etapas"] = [*outras, nova]
        irmas = [e["rodada"] for e in outras if noite(e.get("data") or "") == dia and nova.get("pista_id")
                 and e.get("pista_id") == nova["pista_id"]]
        if irmas and irmas.count(irmas[-1]) < K.corridas_da(regras, irmas[-1]):
            nova["rodada"] = irmas[-1]
            return
        depois = [e["rodada"] for e in outras if noite(e.get("data") or "") > dia]
        dias = [noite(e.get("data") or "") for e in sorted(outras, key=lambda e: e["rodada"])]
        if not depois or dias != sorted(dias):
            return
        n = min(depois)
        if n > 1 and all(e["rodada"] != n - 1 for e in outras):
            nova["rodada"] = n - 1
            return
        for e in outras:
            e["rodada"] += e["rodada"] >= n
        nova["rodada"] = n

    @staticmethod
    def _etapa_a_mao(c: dict, d: dict, meus: list[str], velha: dict | None = None) -> dict | None:
        conhecidos = {r["nome"].casefold(): r["nome"] for e in c["etapas"] for r in e["resultado"] if r["nome"] != K.VOCE}
        resultado = K.resultado_a_mao(d.get("resultado"), conhecidos, meus)
        nome = _texto(d.get("nome"))
        rodada = int(max(0, K._num(d.get("rodada"), 100)))
        agenda = c["regras"].get("calendario") or []
        quando = d.get("data") or (agenda[rodada - 1]["data"] if 0 < rodada <= len(agenda) else "")
        try:
            data = datetime.strptime(str(quando or "")[:10], "%Y-%m-%d").isoformat(timespec="seconds")
        except ValueError:
            data = ""
        if not nome or not resultado:
            return None
        nova = {**(velha or {"sessao": f"manual-{uuid.uuid4().hex}", "manual": True, "peso": 1, "ajustes": {}}),
                "nome": nome, "pista": nome, "pista_id": _texto(d.get("pista_id")) or None,
                "data": data, "resultado": resultado}
        if velha and velha.get("nome") != nome:
            nova.pop("sem_desenho", None)
        if isinstance(d.get("junto"), bool):
            nova["junto"] = d["junto"]
        if rodada:
            nova["rodada"] = rodada
        times = c.setdefault("equipes", {})
        for r in resultado:
            if r.get("equipe"):
                times[r["nome"]] = r["equipe"]
            elif times.get(r["nome"]) and not velha:
                r["equipe"] = times[r["nome"]]
        nomes = {r["nome"] for r in resultado}
        nova["ajustes"] = {n: v for n, v in nova["ajustes"].items() if n in nomes}
        eu = {n.casefold() for n in meus if n}

        def dele(n: object) -> str:
            t = _texto(n)
            return K.VOCE if t.casefold() in eu else conhecidos.get(t.casefold(), t)

        doc = {dele(r.get("nome")): r for r in d["resultado"] if isinstance(r, dict)}
        punidos = {n: v for n, r in doc.items() if n in nomes and (v := K._num(r.get("ajuste")))}
        oficiais = {n: K._num(r["pontos"]) for n, r in doc.items() if r.get("pontos") is not None and n not in punidos}
        if not any(oficiais.values()):
            oficiais = {}
        partes = ("treino", "quali", "mais_rapida")
        nova["doc"] = {n: {"pontos": oficiais.get(n), **{k: K._num(r.get(k)) for k in partes}}
                       for n, r in doc.items() if n in nomes and (n in oficiais or any(r.get(k) for k in partes))}
        nova["ajustes"].update({**K.pelos_pontos(resultado, oficiais, K.limpar_regras(c["regras"])), **punidos})
        if isinstance(d.get("nao_largou"), list):
            nova["nao_largou"] = [x for n in d["nao_largou"][:K.MAX_POSICOES] if (x := dele(n)) and x not in nomes]
        return nova

    @staticmethod
    def _arrumar(c: dict) -> None:
        c["etapas"].sort(key=lambda e: e.get("data") or "")
        ordem: dict[tuple[str, str], int] = {}
        for i, e in enumerate(c["etapas"]):
            ordem.setdefault((noite(e.get("data") or ""), e.get("pista_id") or ""), i)
        c["etapas"].sort(key=lambda e: (noite(e.get("data") or ""), ordem[noite(e.get("data") or ""), e.get("pista_id") or ""]))
        n = {id(e): r[0] for e, r in zip(c["etapas"], K.rodadas(c), strict=True)}
        c["etapas"].sort(key=lambda e: n[id(e)])

    @staticmethod
    def _escrever_rodadas(c: dict) -> None:
        for e, r in zip(c["etapas"], K.rodadas(c), strict=True):
            e["rodada"] = r[0]
            e.pop("junto", None)

    def _trocar_etapas(self, c: dict, de, para) -> None:
        a, b = (int(max(0, K._num(x, 100))) for x in (de, para))
        if a and b and a != b:
            self._escrever_rodadas(c)
            for e in c["etapas"]:
                e["rodada"] = {a: b, b: a}.get(e["rodada"], e["rodada"])
            c["etapas"].sort(key=lambda e: e["rodada"])

    def _mudar_de_etapa(self, c: dict, e: dict, m: dict) -> None:
        self._escrever_rodadas(c)
        n = int(max(0, K._num(m.get("rodada"), 100))) or e["rodada"]
        c["etapas"].remove(e)
        dela = [x for x in c["etapas"] if x["rodada"] == n]
        vez = int(max(1, K._num(m.get("vez"), 100))) if m.get("vez") else len(dela) + 1
        e["rodada"] = n
        dela.insert(vez - 1, e)
        c["etapas"] = sorted([x for x in c["etapas"] if x["rodada"] != n] + dela, key=lambda x: x["rodada"])

    def previsao(self, cid: str, classe: str | None, piloto: str | None) -> dict | None:
        from radiochefe.previsao import prever

        c = self._um(cid)
        return prever(c, classe if c.get("por_classe") and classe in K.classes(c) else None, piloto) if c else None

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
            self._por_voltas(c)
            K.pelo_documento(c, c["etapas"], mudou_regra=True)
        if isinstance(m.get("equipe"), dict):
            self._mudar_equipe(c, m["equipe"])
        if "por_classe" in m:
            c["por_classe"] = bool(m["por_classe"])
        if isinstance(m.get("diferentes"), list):
            c["diferentes"] = [[_texto(n) for n in p] for p in m["diferentes"][:200] if isinstance(p, list) and len(p) == 2]
        if isinstance(m.get("convidados"), list):
            nomes = {r["nome"] for e in c["etapas"] for r in e["resultado"]} - {K.VOCE}
            c["convidados"] = [n for n in dict.fromkeys(str(x) for x in m["convidados"][:200]) if n in nomes]
        if isinstance(m.get("iguais"), dict):
            nomes = {r["nome"] for e in c["etapas"] for r in e["resultado"]}
            limpo = {k: v for k, v in m["iguais"].items() if k in nomes and v in nomes and k != v and k != K.VOCE}
            for k in limpo:
                for _ in limpo:
                    limpo[k] = limpo.get(limpo[k], limpo[k])
            c["iguais"] = {k: v for k, v in limpo.items() if v not in limpo}
        if isinstance(m.get("etapa"), dict):
            e = next((x for x in c["etapas"] if x["sessao"] == m["etapa"].get("sessao")), None)
            if e is None:
                return {"ok": False}
            self._mudar_etapa(e, m["etapa"])
            if m["etapa"].get("rodada") or m["etapa"].get("vez"):
                self._mudar_de_etapa(c, e, m["etapa"])
        if m.get("nao_e"):
            c["nao_sao"] = [*(c.get("nao_sao") or []), str(m["nao_e"])][-200:]
        if isinstance(m.get("trocar"), list) and len(m["trocar"]) == 2:
            self._trocar_etapas(c, *m["trocar"])
        return self._guardar(c)

    @staticmethod
    def _mudar_equipe(c: dict, m: dict) -> None:
        nome, equipe = str(m.get("nome") or ""), _texto(m.get("equipe"))[:40]
        nomes = {nome, *(k for k, v in (c.get("iguais") or {}).items() if v == nome)}
        for e, r in zip(c["etapas"], K.rodadas(c), strict=True):
            for x in e["resultado"]:
                if x["nome"] in nomes and r[0] >= K._num(m.get("desde"), 100):
                    x["equipe"] = equipe
        c["equipes"] = {**(c.get("equipes") or {}), **dict.fromkeys(nomes, equipe)}

    @staticmethod
    def _mudar_etapa(e: dict, m: dict) -> None:
        if _texto(m.get("nome")):
            e["nome"] = _texto(m["nome"])
        if isinstance(m.get("junto"), bool):
            e["junto"] = m["junto"]
            e.pop("rodada", None)
        if "pista_id" in m and e.get("manual"):
            e["pista_id"] = _texto(m["pista_id"]) or None
            e["sem_desenho"] = not e["pista_id"]
        if "peso" in m:
            e["peso"] = K._num(m["peso"], 10) or 1
        por_nome = {r["nome"]: r for r in e["resultado"]}
        if isinstance(m.get("ajustes"), dict):
            novos = {n: K._num(v) for n, v in m["ajustes"].items() if n in por_nome and K._num(v)}
            for n in [n for n in e.get("doc") or {} if novos.get(n, 0) != e["ajustes"].get(n, 0)]:
                del e["doc"][n]
            e["ajustes"] = novos
        if isinstance(m.get("ordem"), list):
            ordem = [n for n in dict.fromkeys(m["ordem"]) if n in por_nome]
            ordem += [n for n in por_nome if n not in ordem]
            e["resultado"] = [{**por_nome[n], "pos": i} for i, n in enumerate(ordem, 1)]
            por_nome = {r["nome"]: r for r in e["resultado"]}
        for campo in ("pole", "volta", "treino"):
            dono = por_nome.get(m[campo].get("nome")) if isinstance(m.get(campo), dict) else None
            if dono:
                for r in e["resultado"]:
                    if r["classe"] == dono["classe"]:
                        r[campo] = r is dono and bool(m[campo].get("sim"))
        for campo in ("fora", "dsq"):
            if isinstance(m.get(campo), list):
                for n, r in por_nome.items():
                    r[campo] = n in m[campo]
