from __future__ import annotations

import json
import logging
import math
import re
import sqlite3
import sys
import threading
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

from radiochefe.core import control
from radiochefe.panel import fotos
from radiochefe.panel.algarismos import algarismos
from radiochefe.storage.rastros import velocidades, velocidades_do_rival
from radiochefe.storage.reports import DB_PATH, TRACE_STEP_M, open_db
from radiochefe.telemetry.model import MODOS_DE_TEMPO, class_family

_TIPOS_DE_CARRO: dict | None = None

log = logging.getLogger(__name__)

APRENDIDO = Path("data/aprendido")
AO_VIVO = Path("data/logs/ao_vivo.jsonl")
SAIDA_RADIO = Path("data/logs/radio_saida.log")
RAIZ = Path.cwd() if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[2]
AVISO_PISTAS, AVISO_PISTAS_NAO = "pistas:novas", "pistas:nao"
EMENDA_M, EMENDA_LADO_M = 300.0, 15.0
VOLTAR_BYTES = 400_000


PARADO_KMH = 5.0
ANDANDO_KMH = 50.0


def _entre(valores: list, k: float) -> int:
    i = min(int(k), len(valores) - 2)
    return round(valores[i] + min(k - i, 1.0) * (valores[i + 1] - valores[i]))


def melhor_da_classe(sessao: dict, classificacao: list[dict]) -> float | None:
    if not sessao.get("multiclasse"):
        return sessao.get("melhor_sessao")
    da_classe = [r["melhor"] for r in classificacao if r.get("classe") == sessao.get("classe") and r.get("melhor")]
    if not da_classe:
        return sessao.get("melhor_sessao")
    return min(da_classe + ([sessao["melhor_volta"]] if sessao.get("melhor_volta") else []))


def sem_sobra_da_sessao(tr: dict) -> dict:
    out = dict(tr)
    for chaves, vel in ((("d", "v", "a", "f", "m", "x", "z"), "v"), (("fd", "fv", "fa", "ff", "fm", "ft", "fs"), "fv")):
        v = tr.get(vel) or []
        if len(v) > 2 and v[0] is not None and v[1] is not None and v[0] < PARADO_KMH and v[1] > ANDANDO_KMH:
            for k in chaves:
                if k in out and isinstance(out[k], list):
                    out[k] = out[k][1:]
    return out


def sem_ponto_solto(tr: dict) -> dict:
    pts = [(i, d, x, z) for i, (d, x, z) in enumerate(zip(tr.get("d", []), tr.get("x", []), tr.get("z", []), strict=False))
           if x is not None and z is not None]
    for (i, d, x, z), (_, d2, x2, z2) in reversed(list(zip(pts[:5], pts[1:6], strict=False))):
        if math.dist((x, z), (x2, z2)) > (d2 - d) * TRACE_STEP_M * 2 + 40:
            vazio = [None] * (i + 1)
            return {**tr, "x": vazio + tr["x"][i + 1:], "z": vazio + tr["z"][i + 1:]}
    return tr


def emendar(tr: dict) -> dict:
    idx = [i for i, (x, z) in enumerate(zip(tr.get("x", []), tr.get("z", []), strict=False)) if x is not None and z is not None]
    n = int(EMENDA_M / TRACE_STEP_M)
    if len(idx) < 4 * n:
        return tr
    xs, zs, ds = list(tr["x"]), list(tr["z"]), tr.get("d") or range(len(tr["x"]))
    fim, ini = idx[-1], idx[0]

    def rumo(a: int, b: int) -> tuple[float, float]:
        dx, dz = xs[b] - xs[a], zs[b] - zs[a]
        m = math.hypot(dx, dz) or 1.0
        return dx / m, dz / m
    (ax, az), (bx, bz) = rumo(idx[-6], fim), rumo(ini, idx[5])
    ux, uz = ax + bx, az + bz
    m = math.hypot(ux, uz) or 1.0
    ux, uz = ux / m, uz / m
    vao = (xs[ini] - xs[fim]) * ux + (zs[ini] - zs[fim]) * uz
    mx, mz = xs[ini] - bx * vao / 2 - xs[fim] - ax * vao / 2, zs[ini] - bz * vao / 2 - zs[fim] - az * vao / 2
    lado = mz * ux - mx * uz
    if not 0 <= vao <= 100 or abs(lado) > EMENDA_LADO_M:
        return tr
    for pontas, base, sinal in ((idx[-n:], fim, 1), (idx[:n], ini, -1)):
        for i in pontas:
            longe = min(abs(ds[i] - ds[base]) * TRACE_STEP_M / EMENDA_M, 1.0)
            k = sinal * lado / 2 * (1 + math.cos(math.pi * longe)) / 2
            xs[i], zs[i] = round(xs[i] - uz * k, 2), round(zs[i] + ux * k, 2)
    return {**tr, "x": xs, "z": zs}


def domingo(d: date) -> date:
    return d - timedelta(days=(d.weekday() + 1) % 7)


def meses_entre(a: date, b: date) -> list[tuple[date, date]]:
    saida = []
    ini = a.replace(day=1)
    while ini <= b:
        prox = (ini + timedelta(days=32)).replace(day=1)
        saida.append((ini, prox - timedelta(days=1)))
        ini = prox
    return saida


def semanas_do_mes(d: date) -> list[tuple[date, date]]:
    (ini, fim), = meses_entre(d, d)
    saida = []
    while ini <= fim:
        sab = min(domingo(ini) + timedelta(days=6), fim)
        saida.append((ini, sab))
        ini = sab + timedelta(days=1)
    return saida


def agora() -> datetime:
    return datetime.now()


RE_CIRCUITO_LONGO = re.compile(r"^(\w+) Circuit de \1-\w+\s*")

RE_PARK = re.compile(r"^(\w+) Park \1\b")


def nome_pista(nome: str | None) -> str:
    nome = RE_PARK.sub(r"\1 Park", (nome or "").replace("_", " "))
    p = nome.split()
    norm = (nome or "").replace("-", " ").lower().split()
    for k in range(len(norm) // 2, 0, -1):
        if norm[:k] == norm[k:2 * k]:
            n = acc = 0
            while acc < k and n < len(p):
                acc += len(p[n].split("-"))
                n += 1
            return " ".join(p[n:])
    return RE_CIRCUITO_LONGO.sub(r"\1 ", nome or "") if nome else ""


def _row(r: sqlite3.Row) -> dict:
    d = dict(r)
    if "pista" in d:
        d["pista"] = nome_pista(d["pista"])
    if "regras" in d and isinstance(d["regras"], str):
        try:
            d["regras"] = json.loads(d["regras"])
        except ValueError:
            d["regras"] = {}
    return d


ORDEM_SESSAO = {"treino": 0, "time_attack": 0, "dia_teste": 0, "desconhecida": 0, "warmup": 1, "classificacao": 2, "corrida": 3}
GRUPO_HORAS = 3.0
MODO_DO_TIPO = {"time_attack": "online", "dia_teste": "offline"}


REABRIU_S = 120.0


def _mesmo_treino(ult: dict, s: dict, comecou, acabou) -> bool:
    return (s["tipo"] == ult["tipo"] and s["tipo"] in ("treino", "classificacao") and s["pista_id"] == ult["pista_id"]
            and s.get("carro") == ult.get("carro") and comecou is not None and acabou is not None
            and 0 <= (comecou - acabou).total_seconds() <= REABRIU_S
            and bool(ult.get("melhor_volta")) and (s.get("melhor_volta") or 1e9) <= ult["melhor_volta"])


def agrupar(sessoes: list[dict]) -> list[dict]:
    from datetime import datetime

    def quando(s):
        try:
            return datetime.fromisoformat(s["inicio"])
        except (TypeError, ValueError):
            return None

    grupos: list[list[dict]] = []
    for s in sorted(sessoes, key=lambda s: s["inicio"] or ""):
        g = grupos[-1] if grupos else None
        if g is not None:
            ult = g[-1]
            t0, t1 = quando(ult), quando(s)
            perto = t0 is not None and t1 is not None and (t1 - t0).total_seconds() <= GRUPO_HORAS * 3600
            ordem = ORDEM_SESSAO.get(s["tipo"], 0) > ORDEM_SESSAO.get(ult["tipo"], 0)
            sozinho = s["tipo"] in MODOS_DE_TEMPO or ult["tipo"] in MODOS_DE_TEMPO
            if (s["tipo"] == ult["tipo"] and s["tipo"] in ("treino", "classificacao") and s["pista_id"] == ult["pista_id"]
                    and s.get("carro") == ult.get("carro") and perto and (s.get("voltas") == 0 or ult.get("voltas") == 0)):
                if s.get("voltas"):
                    g[-1] = s
                continue
            if _mesmo_treino(ult, s, t1, quando({"inicio": ult.get("fim")})):
                g.append({**s, "parte": sum(1 for x in g if x["tipo"] == s["tipo"]) + 1})
                continue
            if s["pista_id"] == ult["pista_id"] and perto and ordem and not sozinho and not s.get("outra_sala"):
                g.append(s)
                continue
        grupos.append([s])
    out = []
    for g in grupos:
        principal = next((s for s in reversed(g) if s["tipo"] == "corrida"),
                         next(s for s in g if s["tipo"] == g[-1]["tipo"]))
        melhores = [s["melhor_volta"] for s in g if s.get("melhor_volta")]
        out.append({**principal, "grupo": [{"id": s["id"], "tipo": s["tipo"], "inicio": s["inicio"],
                                            "chegada": s.get("chegada_classe") or s.get("chegada"),
                                            "melhor_volta": s.get("melhor_volta"), "voltas": s.get("voltas"),
                                            **({"parte": s["parte"]} if s.get("parte") else {})} for s in g],
                    "melhor_grupo": min(melhores) if melhores else None, "inicio_grupo": g[0]["inicio"]})
    out.sort(key=lambda x: x["inicio_grupo"] or "", reverse=True)
    return out


_MAPAS = Path(__file__).resolve().parents[2] / "rules" / "tracks" / "mapas_ams2.yaml"
_giros: dict[str, float] | None = None
BOX_PONTA_M = 25.0


def _giro(pista_id: str) -> float:
    global _giros
    if _giros is None:
        try:
            import yaml
            _giros = {str(k): float(v) for k, v in (yaml.safe_load(_MAPAS.read_text(encoding="utf-8")) or {}).items()}
        except (OSError, ValueError, TypeError):
            _giros = {}
    return _giros.get(pista_id, 0.0)


def mapa_xy(pista_id: str, xs: list, zs: list) -> tuple[list, list]:
    g = math.radians(_giro(pista_id))
    c, s = math.cos(g), math.sin(g)
    mx, my = [], []
    for x, z in zip(xs, zs, strict=False):
        if x is None or z is None:
            mx.append(None)
            my.append(None)
        else:
            mx.append(round(x * c - z * s, 1))
            my.append(round(x * s + z * c, 1))
    return mx, my

_NOMES_CATEGORIA = {
    "formula": "formula formulas", "prototipo": "prototipo prototipos prototype prototypes",
    "gt": "gt gts", "carro": "turismo e outros touring and others", "caminhao": "caminhao caminhoes truck trucks",
}
_PISTA_EN = (("Histórica", "Historic"), ("Anel Externo", "Outer Ring"), ("(sem chicane)", "(no chicane)"))


def _sem_acento(s: str) -> str:
    import unicodedata

    s = unicodedata.normalize("NFD", s or "")
    return "".join(c for c in s if not unicodedata.combining(c)).lower().replace("_", " ")


def _bate_busca(texto: str, g: dict, categoria: str) -> bool:
    pista = g.get("pista") or ""
    en = pista
    for de, para in _PISTA_EN:
        en = en.replace(de, para)
    alvo = _sem_acento(f"{pista} {en} {g.get('carro') or ''} {g.get('classe') or ''} {_NOMES_CATEGORIA.get(categoria, '')}")
    return all(w in alvo for w in _sem_acento(texto).split())


class Bridge:
    def __init__(self, db_path: Path = DB_PATH, aprendido: Path = APRENDIDO, ao_vivo: Path = AO_VIVO,
                 run: Path = control.RUN) -> None:
        self.db_path = db_path
        self._piscados: set[str] = set()
        self.aprendido = aprendido
        self.ao_vivo_path = ao_vivo
        self.run = run
        self._box_cache: dict[str, list] = {}
        self._curvas_cache: dict[str, list] = {}
        self._con: sqlite3.Connection | None = None
        self._soltas: tuple[int, list[dict]] | None = None
        self._trava_db = threading.RLock()
        self._proc = None

    def _cmds(self):
        self._cfg()
        if getattr(self, "_comandos", None) is None:
            from radiochefe.panel.comandos import Comandos

            self._comandos = Comandos()
        return self._comandos

    def _cfg(self):
        if getattr(self, "_configuracoes", None) is None:
            from radiochefe.panel.configuracoes import Configuracoes

            self._configuracoes = Configuracoes()
            from radiochefe import idioma

            idioma.definir(self._configuracoes.atuais().idioma)
        return self._configuracoes

    def comandos(self) -> dict:
        return self._cmds().listar()

    def comando_verificar(self, nome: str, frase: str, ignorar: list | None = None) -> dict:
        return self._cmds().verificar(nome, frase, ignorar)

    def comandos_salvar(self, mudancas: dict) -> dict:
        r = self._cmds().salvar(mudancas)
        return {**r, **({"lista": self._cmds().listar()} if r.get("ok") else {})}

    def comando_restaurar(self, nome: str | None = None) -> dict:
        self._cmds().restaurar(nome)
        return {"ok": True, "lista": self._cmds().listar()}

    def comando_testar(self, texto: str) -> dict:
        return self._cmds().testar(texto)

    def configuracoes(self, com_microfones: bool = True) -> dict:
        d = self._cfg().listar()
        d["microfones"] = self._cfg().microfones() if com_microfones else []
        return d

    def microfones(self) -> list[dict]:
        return self._cfg().microfones()

    def aparelhos_som(self) -> dict:
        from radiochefe.panel.aparelhos import atualizar
        from radiochefe.panel.configuracoes import LOCUTOR

        atualizar(LOCUTOR, self._teste_mic())
        return {"microfones": self._cfg().microfones(), "alto_falantes": self._cfg().alto_falantes()}

    def _teste_mic(self):
        if getattr(self, "_teste_do_mic", None) is None:
            from radiochefe.panel.teste_microfone import TesteMicrofone

            self._teste_do_mic = TesteMicrofone()
        return self._teste_do_mic

    def mic_teste_comecar(self, microfone: str | None = None, saida: str | None = None) -> dict:
        from radiochefe.panel.configuracoes import LOCUTOR

        LOCUTOR.parar()
        return self._teste_mic().comecar(microfone, saida)

    def mic_teste_estado(self) -> dict:
        return self._teste_mic().estado()

    def mic_teste_parar(self) -> dict:
        return self._teste_mic().parar()

    def mic_teste_soltar(self) -> dict:
        return self._teste_mic().soltar()

    def aquecer_voz(self) -> dict:
        if not getattr(self, "_aquecida", False):
            self._aquecida = True
            cfg = self._cfg()
            s = cfg.atuais()
            vozes = [s.voz_atual] + [v for v in cfg.listar()["vozes"] if v != s.voz_atual]

            def aquecer() -> None:
                try:
                    import sounddevice  # noqa: F401
                except Exception:  # noqa: BLE001
                    pass
                cfg.aquecer_vozes(vozes, s.velocidade_voz)

            threading.Thread(target=aquecer, name="aquecer-voz", daemon=True).start()
        return {"ok": True}

    def configuracao_salvar(self, chave: str, valor) -> dict:
        return self._cfg().salvar(chave, valor)

    def detectar_botao(self) -> dict:
        return self._cfg().detectar_botao()

    def ouvir_voz(self, voz: str, velocidade: float, volume: float, efeito: bool) -> dict:
        return self._cfg().ouvir_voz(voz, velocidade, volume, efeito, saida=self._cfg().atuais().alto_falante)

    def perfil(self) -> dict:
        s = self._cfg().atuais()
        return {"nome": s.nome, "voz": s.voz_atual, "boas_vindas_feita": s.boas_vindas_feita,
                "memoria_ok": self._memoria_ok(s.memoria_ok), "tema": s.tema, "idioma": s.idioma,
                "tem_corridas": bool(self.db_path.exists())}

    def tema_salvar(self, tema: str) -> dict:
        r = self._cfg().salvar("tema", tema)
        janela = getattr(self, "_janela", None)
        if r.get("ok") and janela is not None:
            from radiochefe.panel.janela import pintar

            pintar(janela, tema)
        return r

    def idioma_salvar(self, idioma: str) -> dict:
        r = self._cfg().salvar("idioma", idioma)
        janela = getattr(self, "_janela", None)
        if r.get("ok") and janela is not None:
            from radiochefe import idioma as _idioma

            try:
                janela.set_title(_idioma.titulo_janela())
            except Exception as e:  # noqa: BLE001 - o título é só enfeite
                log.debug("título da janela: %s", e)
        return r

    def falar(self, texto: str, voz: str | None = None, saida: str | None = None) -> dict:
        s = self._cfg().atuais()
        return self._cfg().ouvir_voz(voz or s.voz_atual, s.velocidade_voz, s.volume, s.efeito_radio, texto=texto,
                                    saida=s.alto_falante if saida is None else saida or None)

    def fala_estado(self) -> dict:
        from radiochefe.panel.configuracoes import LOCUTOR

        return LOCUTOR.estado()

    def fala_pausar(self, pausar: bool) -> dict:
        from radiochefe.panel.configuracoes import LOCUTOR

        return LOCUTOR.pausar(pausar)

    def fala_parar(self) -> dict:
        from radiochefe.panel.configuracoes import LOCUTOR

        LOCUTOR.parar()
        return {"ok": True}

    def _memoria_ok(self, resposta: bool | None) -> bool:
        return bool(self._q("SELECT 1 AS ok FROM sessoes LIMIT 1")) if resposta is None else resposta

    def concluir_boas_vindas(self, respostas: dict) -> dict:
        erros = {}
        for chave, valor in (respostas or {}).items():
            r = self._cfg().salvar(chave, valor)
            if not r.get("ok"):
                erros[chave] = r.get("erro")
        self._cfg().salvar("boas_vindas_feita", True)
        return {"ok": not erros, "erros": erros, "perfil": self.perfil()}

    LINKS = {"vbcable": "https://vb-audio.com/Cable/"}

    def abrir_link(self, nome: str) -> dict:
        import os

        url = self.LINKS.get(nome)
        if url is None:
            return {"ok": False, "erro": "link desconhecido"}
        try:
            os.startfile(url)  # noqa: S606 - abre no navegador da pessoa
            return {"ok": True}
        except OSError as e:
            return {"ok": False, "erro": str(e)}

    def feedback_info(self) -> dict:
        from radiochefe.panel import feedback

        corridas = feedback.corridas_recentes(self.db_path)
        return {"configurado": feedback.configurado(), "tipos": feedback.TIPOS,
                "diagnostico": feedback.diagnostico(self.ao_vivo_path, db=self.db_path),
                "pendentes": len(feedback.pendentes()), "corridas": corridas, "max_corridas": feedback.MAX_CORRIDAS}

    def feedback_diagnostico(self, sessoes: list | None = None) -> str:
        from radiochefe.panel import feedback

        return feedback.diagnostico(self.ao_vivo_path, sessoes=sessoes, db=self.db_path)[:feedback.DIAG_MAX]

    def feedback_enviar(self, tipo: str, mensagem: str, contato: str = "", com_diagnostico: bool = True,
                        sessoes: list | None = None, imagens: list | None = None) -> dict:
        from radiochefe.panel import feedback

        return feedback.enviar(tipo, mensagem, contato, com_diagnostico, sessoes, self.ao_vivo_path, self.db_path,
                               imagens=imagens)

    def feedback_reenviar(self) -> dict:
        from radiochefe.panel import feedback

        return feedback.enviar_pendentes()

    @staticmethod
    def _rascunhos() -> Path:
        from radiochefe.engineer.monitors import track_mapper

        return track_mapper.RASCUNHOS

    def pistas_para_enviar(self) -> list[dict]:
        from radiochefe.panel import enviar_pista as E

        feitas = E.situacoes()
        out = []
        for s in self._q("SELECT pista_id, pista, comprimento, MAX(inicio) ultima FROM sessoes GROUP BY pista_id "
                         "ORDER BY ultima DESC"):
            pid = s["pista_id"]
            if not pid or pid in feitas or not E.falta_no_programa(pid, self._rascunhos()):
                continue
            desenho = self.contorno(pid, 90)
            if desenho:
                out.append({"pista_id": pid, "pista": nome_pista(s["pista"]), "comprimento": s["comprimento"],
                            "curvas": len(self._curvas(pid)), "contorno": desenho})
        return out

    def pista_enviar(self, pista_id: str, nomes: str = "") -> dict:
        from radiochefe.panel import enviar_pista as E

        tr = self._melhor_tracado(pista_id) or {}
        pontos = [(d * TRACE_STEP_M, x, z) for d, x, z in
                  zip(tr.get("d", []), tr.get("x", []), tr.get("z", []), strict=False) if x is not None and z is not None]
        return E.enviar(pista_id, self._rascunhos(), pontos, nomes)

    def _envio(self, pista_id: str) -> str | None:
        from radiochefe.panel import enviar_pista as E

        if not E.falta_no_programa(pista_id, self._rascunhos()):
            return None
        return E.situacoes().get(pista_id, "nova")

    def armazenamento(self) -> dict:
        from radiochefe.panel import armazenamento as A
        from radiochefe.telemetry.session_recorder import PASTA
        return A.resumo(self.db_path, getattr(self, "gravacoes", PASTA))

    def armazenamento_previa(self, meses: list, o_que: list) -> dict:
        from radiochefe.panel import armazenamento as A
        from radiochefe.telemetry.session_recorder import PASTA
        return {"ok": True, **A.previa(meses, o_que, self.db_path, getattr(self, "gravacoes", PASTA))}

    def armazenamento_apagar(self, meses: list, o_que: list) -> dict:
        from radiochefe.panel import armazenamento as A
        from radiochefe.telemetry.session_recorder import PASTA
        with self._trava_db:
            if self._con is not None:
                self._con.close()
                self._con = None
        self.__dict__.pop("_caixas", None)
        try:
            return A.apagar(meses, o_que, self.db_path, getattr(self, "gravacoes", PASTA))
        except Exception:  # noqa: BLE001 - erro na limpeza não derruba o painel
            log.exception("Erro na limpeza do armazenamento")
            return {"ok": False}

    def _copia(self):
        if getattr(self, "_copia_seg", None) is None:
            from radiochefe.panel.copia import Copia

            self._copia_seg = Copia()
        return self._copia_seg

    def _escolher_pasta(self) -> Path | None:
        janela = getattr(self, "_janela", None)
        if janela is None:
            return None
        import webview

        r = janela.create_file_dialog(webview.FOLDER_DIALOG)
        return Path(r if isinstance(r, str) else r[0]) if r else None

    def copia_info(self) -> dict:
        from radiochefe.panel import copia
        return copia.info(getattr(self, "_raiz_dados", RAIZ))

    def copia_estado(self) -> dict:
        return self._copia().estado()

    def copia_guardar(self, com_gravacoes: bool = True) -> dict:
        from radiochefe.panel import copia
        raiz = getattr(self, "_raiz_dados", RAIZ)
        if self._copia().ocupado() or (pasta := self._escolher_pasta()) is None:
            return self.copia_estado()
        return self._copia().comecar("guardando", lambda andou: copia.guardar(raiz, pasta, bool(com_gravacoes), andou))

    def copia_trazer(self) -> dict:
        from radiochefe.panel import copia
        raiz = getattr(self, "_raiz_dados", RAIZ)
        if control.running_pid(self.run) is not None:
            return {"fase": "erro", "qual": "trazendo", "erro": "radio"}
        if self._copia().ocupado() or (pasta := self._escolher_pasta()) is None:
            return self.copia_estado()
        return self._copia().comecar("trazendo", lambda andou: copia.trazer(raiz, pasta, andou),
                                      lambda: self.__dict__.pop("_caixas", None))

    def _casa(self) -> Path | None:
        from radiochefe import instalado

        return instalado.pasta_dados() if instalado.instalado() else getattr(self, "_casa_teste", None)

    def _mudanca(self):
        if getattr(self, "_mud", None) is None:
            from radiochefe.panel.copia import Copia

            self._mud = Copia()
        return self._mud

    def pasta_info(self) -> dict:
        from radiochefe import mudar_pasta

        casa = self._casa()
        return {"disponivel": False} if casa is None else {"disponivel": True, **mudar_pasta.info(casa)}

    def pasta_estado(self) -> dict:
        return self._mudanca().estado()

    def pasta_mudar(self) -> dict:
        from radiochefe import mudar_pasta
        from radiochefe.panel import copia

        casa = self._casa()
        if casa is None:
            return {"fase": "erro", "erro": "falhou"}
        if control.running_pid(self.run) is not None:
            return {"fase": "erro", "qual": "mudando", "erro": "radio"}
        if self._mudanca().ocupado() or (pasta := self._escolher_pasta()) is None:
            return self.pasta_estado()

        def tarefa(andou):
            try:
                return mudar_pasta.copiar(casa, pasta, andou)
            except mudar_pasta.Recusa as e:
                raise copia.Recusa(str(e)) from e

        return self._mudanca().comecar("mudando", tarefa)

    def pasta_cancelar(self) -> dict:
        from radiochefe import mudar_pasta

        if (casa := self._casa()) is not None and not self._mudanca().ocupado():
            mudar_pasta.cancelar(casa)
            self._mud = None
        return self.pasta_info()

    def radio_reiniciar(self) -> dict:
        self.radio_desligar("reiniciado para valer a configuração nova")
        return self.radio_ligar()

    def _atualizador(self):
        if getattr(self, "_atu", None) is None:
            from radiochefe.atualizacao.atualizador import Atualizador

            self._atu = Atualizador()
        return self._atu

    def _em_sessao(self) -> bool:
        e = self.radio_estado()
        return bool(e["ligado"] and e.get("status") and e["status"].get("estado") in ("pista", "menu"))

    def notificacoes(self) -> dict:
        try:
            r = self._atualizador().notificacoes(self._cfg().atuais().idioma)
            r["pode_instalar"] = self._atualizador().pode_instalar(control.running_pid(self.run) is not None)
            self._avisar_pistas(r)
            self._avisar_campeonatos(r)
            self._piscar_se_novidade(r)
            return r
        except Exception:  # noqa: BLE001 - o sininho nunca derruba o painel
            log.exception("Erro no sininho")
            return {"itens": [], "nao_lidas": 0}

    def _piscar_se_novidade(self, r: dict) -> None:
        novos = {str(i["id"]) for i in r.get("itens", []) if not i.get("lida")} - self._piscados
        if not novos or self._em_sessao():
            return
        self._piscados |= novos
        from radiochefe.panel.janela import piscar

        piscar(getattr(getattr(self, "_janela", None), "_rc_hwnd", None))

    def _avisar_pistas(self, r: dict) -> None:
        lidas = self._atualizador().lidas()
        pistas = [p for p in self.pistas_para_enviar() if f"pista_nao:{p['pista_id']}" not in lidas]
        if not pistas:
            return
        lida = all(f"pista:{p['pista_id']}" in lidas for p in pistas)
        r["itens"].insert(0, {"id": AVISO_PISTAS, "tipo": "pistas", "pistas": pistas, "textos": [], "lida": lida})
        r["nao_lidas"] += not lida

    def _avisar_campeonatos(self, r: dict) -> None:
        lidas = self._atualizador().lidas()
        agora = datetime.now()
        for a in self._corridas_soltas():
            if a["espera"] and agora - datetime.fromisoformat(a["inicio"]) < timedelta(hours=1) and self._em_sessao():
                continue
            lida = a["id"] in lidas
            r["itens"].insert(0, {**{k: v for k, v in a.items() if k != "espera"}, "lida": lida})
            r["nao_lidas"] += not lida

    def _corridas_soltas(self) -> list[dict]:
        from radiochefe.reconhecer import ler_banco

        with self._trava_db:
            db = self._db()
            if db is None:
                return []
            versao = db.execute("PRAGMA data_version").fetchone()[0]
            if self._soltas is None or self._soltas[0] != versao:
                desde = (datetime.now() - timedelta(days=60)).isoformat()
                achadas = [(s, cs) for s, cs in ler_banco(db).fora() if s["inicio"] > desde][-5:]
                self._soltas = (versao, [
                    {"id": f"camp:{s['id']}", "tipo": "campeonato", "sessao": s["id"], "pista": s["pista"], "inicio": s["inicio"],
                     "textos": [], "campeonatos": [{"id": c["id"], "nome": c["nome"]} for c in cs],
                     "espera": any(x.get("previsto") for x in s["tabela"])} for s, cs in achadas])
            return self._soltas[1]

    def notificacoes_lidas(self, ids: list) -> dict:
        ids = [str(i) for i in ids or []]
        for aviso, marca in ((AVISO_PISTAS, "pista"), (AVISO_PISTAS_NAO, "pista_nao")):
            if aviso in ids:
                ids = [i for i in ids if i != aviso] + [f"{marca}:{p['pista_id']}" for p in self.pistas_para_enviar()]
        self._atualizador().marcar_lidas(ids)
        return self.notificacoes()

    def atualizacao_confirmar(self) -> dict:
        self._atualizador().confirmar()
        return {"ok": True}

    def atualizacao_verificar(self) -> dict:
        atu = self._atualizador()
        if atu.loja:
            return {"ok": False, "motivo": "loja"}
        if self._em_sessao():
            return {"ok": False, "motivo": "sessao"}
        if atu.situacao in ("procurando", "baixando"):
            return {"ok": True}
        c = self._cfg().atuais()
        atu.situacao, atu.encontrada = "procurando", None

        def procurar() -> None:
            try:
                atu.ciclo(automatico=c.atualizar_automatico, beta=c.canal_beta, em_sessao=self._em_sessao, forcar=True)
            finally:
                if atu.situacao == "procurando":
                    atu.situacao = "parado"

        __import__("threading").Thread(target=procurar, daemon=True, name="atualizacao-botao").start()
        return {"ok": True}

    def atualizacao_instalar(self) -> dict:
        if not self._atualizador().instalar(control.running_pid(self.run) is not None):
            return {"ok": False}
        janela = getattr(self, "_janela", None)
        if janela is not None:
            __import__("threading").Timer(0.5, janela.destroy).start()
        return {"ok": True}

    def radio_estado(self) -> dict:
        from radiochefe.core import status

        pid = control.running_pid(self.run)
        st = status.read(self.run / "status.json") if pid is not None else None
        if st and st.get("pista"):
            st["pista"] = nome_pista(st["pista"])
        proc = getattr(self, "_proc", None)
        ligando = pid is None and proc is not None and proc.poll() is None
        n = self._q("SELECT COUNT(*) AS n, CAST(TOTAL(voltas) AS INTEGER) AS v FROM sessoes")
        return {"ligado": pid is not None, "ligando": ligando, "pid": pid, "status": st,
                "sessoes": f"{n[0]['n']}/{n[0]['v']}" if n else None}

    def radio_ligar(self) -> dict:
        import subprocess
        import sys

        if control.running_pid(self.run) is not None:
            return self.radio_estado()
        from radiochefe.idioma import L

        if self._cfg().atuais().modo == "desligado":
            return {"ligado": False, "erro": L("O modo de funcionamento está em “Desligado”. Mude em Configurações > "
                                               "Sistema.", "The operating mode is “Off”. Change it in Settings > "
                                               "System.")}
        exe = Path(sys.executable)
        if exe.name.lower() == "pythonw.exe":
            exe = exe.with_name("python.exe") if exe.with_name("python.exe").exists() else exe
        SAIDA_RADIO.parent.mkdir(parents=True, exist_ok=True)
        anterior = RAIZ / SAIDA_RADIO
        try:
            if anterior.exists() and anterior.stat().st_size:
                anterior.replace(anterior.with_name("radio_saida.anterior.log"))
        except OSError:
            pass
        saida = open(RAIZ / SAIDA_RADIO, "w", encoding="utf-8")
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        env = {**__import__("os").environ, "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1"}
        self._proc = subprocess.Popen([str(exe), "-m", "radiochefe"], cwd=RAIZ, stdin=subprocess.DEVNULL,
                                      stdout=saida, stderr=subprocess.STDOUT, creationflags=flags, env=env)
        for _ in range(40):
            if control.running_pid(self.run) is not None:
                break
            if self._proc.poll() is not None:
                return {"ligado": False, "erro": L("O rádio fechou ao abrir. Tente de novo; se repetir, conte no Feedback.",
                                                   "The radio closed right after opening. Try again; if it keeps "
                                                   "happening, tell us in Feedback.")}
            __import__("time").sleep(0.1)
        return self.radio_estado()

    def radio_desligar(self, motivo: str = "botão Desligar do painel") -> dict:
        import time

        pid = control.running_pid(self.run)
        if pid is None:
            return self.radio_estado()
        control.request_stop(self.run, motivo)
        for _ in range(100):
            if not control.process_alive(pid):
                break
            time.sleep(0.1)
        else:
            try:
                import os
                import signal

                os.kill(pid, signal.SIGTERM)
            except OSError:
                pass
        return self.radio_estado()

    def ao_vivo(self, desde: int = -1) -> dict:
        p = self.ao_vivo_path
        if not p.exists():
            return {"linhas": [], "fim": 0}
        tam = p.stat().st_size
        if desde is None or desde < 0 or desde > tam:
            inicio = max(0, tam - VOLTAR_BYTES)
            with open(p, "rb") as fh:
                fh.seek(inicio)
                bloco = fh.read()
            marca = bloco.rfind(b'"tipo": "radio", "texto": "ligado"')
            if marca >= 0:
                desde = inicio + bloco.rfind(b"\n", 0, marca) + 1
            else:
                desde = inicio + (bloco.find(b"\n") + 1 if inicio else 0)
        with open(p, "rb") as fh:
            fh.seek(desde)
            dados = fh.read(2_000_000)
        corte = dados.rfind(b"\n") + 1
        linhas = []
        for raw in dados[:corte].splitlines():
            try:
                linha = json.loads(raw.decode("utf-8"))
                if linha.get("tipo") in ("falou", "descartou", "ouviu"):
                    linha["texto"] = algarismos(linha.get("texto") or "")
                linhas.append(linha)
            except (ValueError, UnicodeDecodeError):
                continue
        return {"linhas": linhas[-800:], "fim": desde + corte}

    def _db(self) -> sqlite3.Connection | None:
        if self._con is None:
            if not self.db_path.exists():
                return None
            open_db(self.db_path).close()
            self._con = open_db(self.db_path, readonly=True)
        return self._con

    def _q(self, sql: str, args: tuple = ()) -> list[dict]:
        with self._trava_db:
            db = self._db()
            if db is None:
                return []
            linhas = db.execute(sql, args).fetchall()
        return [_row(r) for r in linhas]

    @staticmethod
    def _categoria(classe: str | None, carro: str | None) -> str:
        from radiochefe.config.rules import load_rules
        from radiochefe.engineer import car_parts

        global _TIPOS_DE_CARRO
        if _TIPOS_DE_CARRO is None:
            _TIPOS_DE_CARRO = load_rules("ams2").tipos_de_carro
        return car_parts.car_type(classe or "", carro or "", _TIPOS_DE_CARRO)

    def filtros(self) -> dict:
        carros = [{"carro": r["carro"], "categoria": self._categoria(r["classe"], r["carro"])}
                  for r in self._q("SELECT carro, MAX(classe) AS classe FROM sessoes WHERE carro != '' "
                                   "GROUP BY carro ORDER BY carro")]
        ordem = ["formula", "prototipo", "gt", "carro", "caminhao"]
        return {
            "pistas": self._q("SELECT pista_id, MAX(pista) AS pista FROM sessoes GROUP BY pista_id ORDER BY pista"),
            "carros": carros,
            "categorias": [c for c in ordem if any(x["categoria"] == c for x in carros)],
            "tipos": [r["tipo"] for r in self._q("SELECT DISTINCT tipo FROM sessoes ORDER BY tipo")],
            "ligas": self._camps().para_filtrar(),
        }

    def corridas(self, filtro: dict | None = None) -> list[dict]:
        f = filtro or {}
        where, args = ["1=1"], []
        for campo in ("tipo", "pista_id", "carro"):
            if f.get(campo):
                where.append(f"{campo} = ?")
                args.append(f[campo])
        if f.get("texto"):
            where.append("(pista LIKE ? OR carro LIKE ? OR classe LIKE ?)")
            args += [f"%{f['texto']}%"] * 3
        # nosec B608 - os nomes de coluna são fixos (tupla acima); os valores vão como parâmetro
        linhas = self._q(f"SELECT * FROM sessoes WHERE {' AND '.join(where)} ORDER BY inicio DESC", tuple(args))  # nosec B608
        if f.get("modo") in ("online", "offline"):
            modos = self._modos()
            linhas = [s for s in linhas if modos.get(s["id"]) == f["modo"]]
        return linhas

    def _modos(self) -> dict[str, str]:
        from radiochefe.storage import nick_steam, sala
        n = self._q("SELECT COUNT(*) AS n, MAX(fim) AS fim FROM sessoes")
        chave = (n[0]["n"], n[0]["fim"]) if n else None
        if getattr(self, "_modos_cache", (0, None))[0] != chave:
            cl = {}
            for r in self._q("SELECT c.sessao, c.dados FROM classificacao c JOIN sessoes s ON s.id = c.sessao "
                             "WHERE s.tipo <> 'time_attack'"):
                try:
                    cl[r["sessao"]] = json.loads(r["dados"]) or []
                except (TypeError, ValueError):
                    continue
            sessoes = self._q("SELECT * FROM sessoes")
            modos = sala.modos(cl, {s["id"]: s.get("sala_provas") for s in sessoes}, nick_steam.nick())
            for g in agrupar(sessoes):
                ids = [s["id"] for s in g["grupo"]]
                achados = {modos[i] for i in ids if i in modos}
                if len(achados) == 1:
                    modos.update(dict.fromkeys(ids, achados.pop()))
            self._modos_cache = (chave, modos)
        return self._modos_cache[1]

    def eventos(self, filtro: dict | None = None) -> list[dict]:
        f = dict(filtro or {})
        tipo, modo = f.pop("tipo", None), None
        if tipo in ("online", "offline"):
            tipo, modo = None, tipo
        modos = self._modos() if modo else {}
        todas = self.corridas({})
        multi = {s["id"] for s in todas if s.get("multiclasse")}
        grupos = agrupar(todas)
        fav = self._favoritas()
        out = []
        for g in grupos:
            g["favorita"] = any(s["id"] in fav for s in g["grupo"])
            if tipo == "multiclasse":
                if not any(s["id"] in multi for s in g["grupo"]):
                    continue
            elif tipo and not any(s["tipo"] == tipo for s in g["grupo"]):
                continue
            if modo and MODO_DO_TIPO.get(g["tipo"], modos.get(g["id"])) != modo:
                continue
            if f.get("categoria") and self._categoria(g.get("classe"), g.get("carro")) != f["categoria"]:
                continue
            if f.get("pista_id") and g["pista_id"] != f["pista_id"]:
                continue
            if f.get("carro") and g["carro"] != f["carro"]:
                continue
            if f.get("texto") and not _bate_busca(f["texto"], g, self._categoria(g.get("classe"), g.get("carro"))):
                continue
            out.append(g)
        return out

    def _favoritas(self) -> set[str]:
        return {r["sessao"] for r in self._q("SELECT sessao FROM favoritas")}

    def favoritar(self, sid: str, sim: bool) -> dict:
        grupo = next((g["grupo"] for g in agrupar(self.corridas({})) if any(s["id"] == sid for s in g["grupo"])), None)
        if not grupo:
            return {"ok": False}
        ids = [(s["id"],) for s in grupo]
        try:
            con = open_db(self.db_path)
            try:
                with con:
                    con.executemany("INSERT OR IGNORE INTO favoritas VALUES (?)" if sim else
                                    "DELETE FROM favoritas WHERE sessao = ?", ids)
            finally:
                con.close()
        except sqlite3.Error:
            log.exception("Não consegui guardar a favorita")
            return {"ok": False}
        return {"ok": True, "favorita": bool(sim)}

    def _camps(self):
        from radiochefe.panel.campeonatos import Campeonatos

        return Campeonatos(self.db_path)

    def campeonatos(self) -> list[dict]:
        return [{**c, "contorno": self.contorno(c["pista_id"]) if c["pista_id"] else ""}
                for c in self._camps().lista(self._meu_nome())]

    def campeonato(self, cid: str) -> dict | None:
        c = self._camps().abrir(str(cid), self._meu_nome())
        if c:
            pistas = {e.get("pista_id") for e in [*c["etapas"], *c["regras"]["calendario"]]} - {None}
            c["contornos"] = {p: self.contorno(p) for p in pistas}
        return c

    def campeonato_previsao(self, cid: str, classe: str | None = None, piloto: str | None = None) -> dict | None:
        return self._camps().previsao(str(cid), classe or None, piloto or None)

    def campeonato_novo(self, dados: dict) -> dict:
        d = dados or {}
        meus, corridas = [str(d["eu"])[:60]] if d.get("eu") else self._meus_nomes(), d.get("corridas")
        return self._camps().novo(d.get("nome"), cor=d.get("cor"), regras=d.get("regras"), liga=d.get("liga"),
                                 foto=d.get("foto"), corridas=corridas, por_classe=bool(d.get("por_classe")),
                                 meus=meus, gravadas=self._gravadas(corridas))

    def campeonato_acrescentar(self, cid: str, corridas: list) -> dict:
        return self._camps().acrescentar(str(cid), corridas, self._meus_nomes(), self._gravadas(corridas))

    def _meus_nomes(self) -> list[str]:
        nomes = []
        for s in self._q("SELECT c.dados FROM sessoes s JOIN classificacao c ON c.sessao = s.id WHERE s.tipo = 'corrida' "
                         "ORDER BY s.inicio DESC LIMIT 30"):
            try:
                nomes += [str(x["nome"]) for x in json.loads(s["dados"]) or [] if x.get("voce") and x.get("nome")]
            except (TypeError, ValueError):
                continue
        return [n for n in dict.fromkeys([*nomes, self._meu_nome()]) if n]

    def _gravadas(self, corridas: object) -> list[dict | None]:
        lidas = [d if isinstance(d, dict) else {} for d in corridas] if isinstance(corridas, list) else []
        out: list[dict | None] = [None] * len(lidas)
        notas = []
        for i, d in enumerate(lidas):
            linhas = [r for r in d.get("resultado") or [] if isinstance(r, dict)] if isinstance(d.get("resultado"), list) else []
            ordem = [str(r.get("nome") or "").casefold() for r in linhas]
            if not d.get("data") or len(ordem) < 3:
                continue
            for s in self._q("SELECT s.id, s.pista, s.pista_id, s.inicio, c.dados FROM sessoes s "
                             "JOIN classificacao c ON c.sessao = s.id "
                             "WHERE s.tipo = 'corrida' AND substr(s.inicio, 1, 10) = ?", (str(d["data"])[:10],)):
                try:
                    cl = [x for x in json.loads(s.pop("dados")) or [] if x.get("nome")]
                except (TypeError, ValueError):
                    continue
                na_pista = [str(x["nome"]).casefold() for x in cl]
                comuns = [n for n in ordem if n in na_pista]
                if len(comuns) >= 0.6 * len(ordem):
                    perto = sum(abs(ordem.index(n) - na_pista.index(n)) <= 1 for n in comuns)
                    notas.append((perto / len(ordem), -i, s["id"], {**s, "classificacao": cl}))
        usadas = set()
        for _, i, sid, s in sorted(notas, key=lambda x: x[:3], reverse=True):
            if out[-i] is None and sid not in usadas:
                out[-i] = s
                usadas.add(sid)
        return out

    def fotos_de_corrida(self) -> list[dict]:
        return fotos.galeria()

    def foto_de_corrida(self, nome: str) -> str | None:
        return fotos.foto(str(nome))

    def ligas(self) -> list[dict]:
        return self._camps().ligas()

    def liga_salvar(self, lid: str | None, nome: str, cor: str, foto: dict | None = None) -> dict:
        return self._camps().liga_salvar(lid, nome, cor, foto)

    def liga_apagar(self, lid: str, com_campeonatos: bool = False) -> dict:
        return self._camps().liga_apagar(str(lid), bool(com_campeonatos))

    def liga_finalizar(self, lid: str, sim: bool) -> dict:
        return self._camps().finalizar(str(lid), bool(sim), "ligas")

    def campeonato_finalizar(self, cid: str, sim: bool) -> dict:
        return self._camps().finalizar(str(cid), bool(sim))

    def campeonato_candidatas(self, cid: str) -> list[dict]:
        from radiochefe import campeonato as K
        from radiochefe import reconhecer

        c = self._camps().abrir(str(cid), "")
        dentro = {e["sessao"] for e in c["etapas"]} if c else set()
        regras, quais = K.limpar_regras((c or {}).get("regras")), K.rodadas(c) if c else []
        out = []
        for s in self._q("SELECT s.id, s.pista, s.pista_id, s.inicio, s.carro, s.classe, c.dados FROM sessoes s "
                         "JOIN classificacao c ON c.sessao = s.id WHERE s.tipo = 'corrida' ORDER BY s.inicio DESC LIMIT 200"):
            try:
                cl = json.loads(s.pop("dados")) or []
            except (TypeError, ValueError):
                continue
            if cl:
                pos = next((i for i, x in enumerate(cl, 1) if x.get("voce")), None)
                out.append({**s, "carros": len(cl), "pos": pos, "tem": s["id"] in dentro,
                            "daqui": reconhecer.candidata(c, regras, quais, s) if c else None})
        contornos = {p: self.contorno(p) for p in {x["pista_id"] for x in out}}
        return [{**x, "contorno": contornos[x["pista_id"]]} for x in out]

    def campeonato_salvar(self, cid: str, mudancas: dict) -> dict:
        return self._camps().salvar(str(cid), mudancas or {})

    def campeonato_apagar(self, cid: str) -> dict:
        return self._camps().apagar(str(cid))

    def campeonato_corrida(self, cid: str, sid: str, entra: bool = True) -> dict:
        if not entra:
            return self._camps().tirar(str(cid), str(sid))
        c = self.corrida(sid)
        if not c or not c["classificacao"]:
            return {"ok": False}
        return self._camps().por(str(cid), c["sessao"], c["classificacao"])

    def campeonato_etapa_manual(self, cid: str, dados: dict) -> dict:
        return self._camps().a_mao(str(cid), dados if isinstance(dados, dict) else {}, self._meus_nomes())

    def campeonatos_da_corrida(self, sid: str) -> list[dict]:
        return self._camps().da_corrida(str(sid))

    def ler_regulamento(self, texto: str, nome: str = "", dados: str = "") -> dict:
        from radiochefe.leitura import regras, texto_do_arquivo
        from radiochefe.pista_pelo_nome import nome_certo

        texto = texto_do_arquivo(str(nome), str(dados)) if dados else str(texto)
        achou = regras(texto)
        for x in achou.get("calendario") or []:
            x["nome"] = nome_certo(x["nome"])
        return {"leu": bool(texto.strip()), "regras": achou, "texto": texto.strip()}

    def pista_certa(self, nome: str) -> dict:
        return self._camps().pista_da_etapa({"nome": str(nome)[:60]}, self.contorno)

    def ler_resultado(self, dados: str, conhecidos: list | None = None) -> dict:
        from radiochefe.leitura import casar, ler_resultado

        r = ler_resultado(str(dados))
        nomes = [str(n)[:60] for n in (conhecidos if isinstance(conhecidos, list) else [])[:500]]
        for p, nome in zip(r["pilotos"], casar([p["nome"] for p in r["pilotos"]], [self._meu_nome(), *nomes]), strict=True):
            p["lido"], p["nome"] = p["nome"], nome
        return {**r, "eu": self._meus_nomes()}

    def ler_documento(self, dados: str, nome: str = "") -> dict:
        from radiochefe.leitura import resultado_em_texto
        from radiochefe.leitura_pdf import ler
        from radiochefe.leitura_texto import ler_texto

        pdf = not nome or str(nome).lower().endswith(".pdf")
        r = ler(str(dados)) if pdf else ler_texto(resultado_em_texto(str(nome), str(dados)))
        return {**r, "eu": self._meus_nomes()}

    def ler_texto_resultado(self, texto: str) -> dict:
        from radiochefe.leitura_texto import ler_texto

        return {**ler_texto(str(texto)), "eu": self._meus_nomes()}

    def regras_dos_pdfs(self, corridas: list, por_classe: bool = False) -> dict:
        from radiochefe.regras_dos_pdfs import regras_dos_pdfs

        return regras_dos_pdfs(corridas, bool(por_classe))

    def casar_nomes(self, corridas: list, certos: list) -> list[list[str]]:
        from radiochefe.leitura import casar

        def lista(x: object) -> list[str]:
            return [str(n)[:60] for n in x[:500]] if isinstance(x, list) else []

        return [casar(lista(c), lista(certos)) for c in (corridas if isinstance(corridas, list) else [])[:100]]

    def _meu_nome(self) -> str:
        return str(self.perfil().get("nome") or "")

    def corrida(self, sid: str) -> dict | None:
        s = self._q("SELECT * FROM sessoes WHERE id = ?", (sid,))
        if not s:
            return None
        voltas = self._q("SELECT * FROM voltas WHERE sessao = ? ORDER BY n", (sid,))
        for v in voltas:
            v["setores"] = json.loads(v["setores"] or "[]")
            v["pneus"] = json.loads(v["pneus"]) if v.get("pneus") else None
            v["danos"] = json.loads(v["danos"]) if v.get("danos") else None
            v["acerto"] = json.loads(v["acerto"]) if v.get("acerto") else None
            v["tanque"] = json.loads(v["tanque"]) if v.get("tanque") else None
        com_tracado = [r["n"] for r in self._q("SELECT n FROM tracados WHERE sessao = ? ORDER BY n", (sid,))]
        eventos = self._q("SELECT t, volta, tipo, detalhe FROM eventos WHERE sessao = ? ORDER BY t", (sid,))
        aberta = next((json.loads(e["detalhe"]) for e in eventos if e["tipo"] == "volta_aberta"), None)
        trechos = [{**json.loads(e["detalhe"]), "depois": e["volta"], "t": e["t"]} for e in eventos if e["tipo"] == "trecho"]
        eventos = [e for e in eventos if e["tipo"] not in ("volta_aberta", "trecho")]
        falas = self._q("SELECT t, chave, prioridade, texto FROM falas WHERE sessao = ? ORDER BY t", (sid,))
        try:
            cl = self._q("SELECT dados FROM classificacao WHERE sessao = ?", (sid,))
            classificacao = json.loads(cl[0]["dados"]) if cl else []
        except Exception:  # noqa: BLE001 - banco antigo sem a tabela
            classificacao = []
        s[0]["melhor_sessao"] = melhor_da_classe(s[0], classificacao)
        grupo = next((g["grupo"] for g in agrupar(self.corridas({"pista_id": s[0]["pista_id"]}))
                      if any(x["id"] == sid for x in g["grupo"])), [])
        fr = self._q("SELECT dados FROM freadas WHERE sessao = ?", (sid,))
        return {"molhadas": json.loads(fr[0]["dados"]).get("molhadas") if fr else None, "sessao": s[0], "voltas": voltas,
                "tracados": com_tracado, "eventos": eventos, "falas": falas,
                "classificacao": classificacao, "volta_aberta": aberta, "trechos": trechos,
                "curvas": self._curvas(s[0]["pista_id"]),
                "recorde": self._recorde(s[0]["pista_id"], s[0]["carro"]), "grupo": grupo}

    def tracado(self, sid: str, n: int) -> dict | None:
        r = self._q("SELECT t.dados, s.pista_id FROM tracados t JOIN sessoes s ON s.id = t.sessao "
                    "WHERE t.sessao = ? AND t.n = ?", (sid, int(n)))
        if not r:
            return None
        tr = sem_ponto_solto(sem_sobra_da_sessao(json.loads(r[0]["dados"])))
        liso = emendar(tr)
        tr["mx"], tr["my"] = mapa_xy(r[0]["pista_id"], liso.get("x", []), liso.get("z", []))
        tr["caixa"] = self._caixa_da_sessao(sid, r[0]["pista_id"])
        return tr

    def pilotos_no_tracado(self, sid: str) -> dict | None:
        r = self._q("SELECT r.dados, s.pista_id FROM rastros r JOIN sessoes s ON s.id = r.sessao WHERE r.sessao = ?", (sid,))
        if not r:
            return None
        ns = self._q("SELECT t.n FROM tracados t LEFT JOIN voltas v ON v.sessao = t.sessao AND v.n = t.n WHERE t.sessao = ? "
                     "ORDER BY COALESCE(v.valida, 0) DESC, COALESCE(v.pit, 1), v.tempo", (sid,))
        tr = self.tracado(sid, ns[0]["n"]) if ns else None
        if not tr:
            return None
        return {**json.loads(r[0]["dados"]), "curvas": self._curvas(r[0]["pista_id"]),
                "volta_sua": ns[0]["n"], "tracado": tr}

    def _analise(self, tabela: str, sid: str) -> dict | None:
        r = self._q(f"SELECT a.dados, s.pista_id, s.comprimento FROM {tabela} a JOIN sessoes s ON s.id = a.sessao "  # nosec B608
                    "WHERE a.sessao = ?", (sid,))
        if not r:
            return None
        pista_id = r[0]["pista_id"]
        return {"dados": json.loads(r[0]["dados"]), "pista": r[0]["comprimento"] or 0.0, "curvas": self._curvas(pista_id),
                "mapa": self._mapa(pista_id)}

    def freadas(self, sid: str) -> dict | None:
        from radiochefe.panel.analises import freadas_por_curva

        a = self._analise("freadas", sid)
        if not a:
            return None
        curvas = freadas_por_curva(a["dados"], a["curvas"], a["pista"])
        return {"curvas": curvas, "mapa": (a["mapa"] or {}).get("pontos")} if curvas else None

    def transito(self, sid: str) -> dict | None:
        a = self._analise("transito", sid)
        return {**a["dados"], "curvas": a["curvas"], "mapa": (a["mapa"] or {}).get("pontos")} if a else None

    def _caixa_da_sessao(self, sid: str, pista_id: str) -> list | None:
        cache = self.__dict__.setdefault("_caixas", {})
        if sid in cache:
            return cache[sid]
        limites = []
        for row in self._q("SELECT dados FROM tracados WHERE sessao = ?", (sid,)):
            t = sem_ponto_solto(sem_sobra_da_sessao(json.loads(row["dados"])))
            mx, my = mapa_xy(pista_id, t.get("x", []), t.get("z", []))
            xs, ys = [v for v in mx if v is not None], [v for v in my if v is not None]
            if len(xs) > 50:
                limites.append((min(xs), max(xs), min(ys), max(ys)))
        caixa = None
        if limites:
            caixa = [sorted(v)[len(v) // 2] for v in zip(*limites, strict=True)]
        cache[sid] = caixa
        return caixa

    def comparar(self, voltas: list) -> list[dict]:
        out = []
        for sid, n in voltas[:4]:
            if str(n).startswith("r:"):
                rival = self._volta_do_rival(sid, str(n)[2:])
                if rival:
                    out.append(rival)
                continue
            tr = self.tracado(sid, n)
            meta = self._q("SELECT s.pista, s.pista_id, s.carro, s.tipo, s.inicio, v.tempo, v.setores FROM sessoes s "
                           "LEFT JOIN voltas v ON v.sessao = s.id AND v.n = ? WHERE s.id = ?", (int(n), sid))
            if tr and meta:
                m = dict(meta[0])
                m["setores"] = json.loads(m["setores"] or "[]")
                out.append({"sessao": sid, "n": n, **m, "tracado": tr, "curvas": self._curvas(m["pista_id"])})
        return out

    def _volta_do_rival(self, sid: str, nome: str) -> dict | None:
        d = self.pilotos_no_tracado(sid)
        p = next((p for p in d["pilotos"] if p["nome"] == nome and not p["voce"]), None) if d else None
        if not d or not p:
            return None
        m = self._q("SELECT pista, pista_id, tipo, inicio FROM sessoes WHERE id = ?", (sid,))[0]
        meu, passo = d["tracado"], d["passo"]
        tr = {k: meu.get(k) for k in ("d", "x", "z", "mx", "my", "caixa")}
        metros = [x * TRACE_STEP_M for x in meu["d"]]
        eu = next((q for q in d["pilotos"] if q["voce"]), None)
        volta = self.tracado(sid, eu["n"]) if eu else None
        if p.get("v"):
            vs = [p["v"][0], *p["v"]]
            tr["v"] = [_entre(vs, m / passo) for m in metros]
        elif eu and volta:
            real = dict(zip(volta["d"], volta["v"], strict=True))
            tr["v"] = velocidades_do_rival(p["t"], eu["t"], passo, metros, [real.get(x, 0) for x in meu["d"]])
        else:
            tr["v"] = velocidades(p["t"], passo, metros)
        tr["a"], tr["f"], tr["m"], tr["rival"] = [], [], [], True
        tr["fd"], tr["ft"] = [(k + 1) * passo for k in range(len(p["t"]))], [x / 1000 for x in p["t"]]
        return {"sessao": sid, "n": f"r:{nome}", "rival": nome, "exata": bool(p.get("v")), **m,
                "carro": self._carros_da_tabela(sid).get(nome, ""),
                "tempo": p["tempo"], "setores": [], "tracado": tr, "curvas": d["curvas"]}

    def _carros_da_tabela(self, sid: str) -> dict[str, str]:
        r = self._q("SELECT dados FROM classificacao WHERE sessao = ?", (sid,))
        return {x.get("nome", ""): x.get("carro") or "" for x in (json.loads(r[0]["dados"]) if r else [])}

    def rivais_para_comparar(self, pista_id: str) -> list[dict]:
        out = []
        for s in self._q("SELECT r.dados, s.id, s.tipo, s.inicio FROM rastros r JOIN sessoes s ON s.id = r.sessao "
                         "WHERE s.pista_id = ? AND EXISTS (SELECT 1 FROM tracados t WHERE t.sessao = s.id) "
                         "ORDER BY s.inicio DESC LIMIT 20", (pista_id,)):
            carros = self._carros_da_tabela(s["id"])
            rivais = sorted(({"nome": p["nome"], "tempo": p["tempo"], "carro": carros.get(p["nome"], "")}
                             for p in json.loads(s["dados"])["pilotos"] if not p["voce"]), key=lambda p: p["tempo"])
            if rivais:
                out.append({"sessao": s["id"], "tipo": s["tipo"], "inicio": s["inicio"], "rivais": rivais})
        return out

    def melhores_voltas(self, pista_id: str, carro: str | None = None, limite: int = 12) -> list[dict]:
        args: list = [pista_id]
        extra = ""
        if carro:
            extra = " AND s.carro = ?"
            args.append(carro)
        return self._q(
            "SELECT v.sessao, v.n, v.tempo, s.carro, s.tipo, s.inicio FROM voltas v JOIN sessoes s ON s.id = v.sessao "  # nosec B608
            "JOIN tracados t ON t.sessao = v.sessao AND t.n = v.n "
            f"WHERE s.pista_id = ? AND v.valida = 1 AND v.pit = 0 AND v.tempo > 0{extra} ORDER BY v.tempo LIMIT ?",
            (*args, int(limite)))

    def carros_para_comparar(self, pista_id: str) -> list[dict]:
        return self._q("SELECT s.carro, MIN(v.tempo) AS melhor FROM voltas v JOIN sessoes s ON s.id = v.sessao "
                       "JOIN tracados t ON t.sessao = v.sessao AND t.n = v.n "
                       "WHERE s.pista_id = ? AND v.valida = 1 AND v.pit = 0 AND v.tempo > 0 AND s.carro <> '' "
                       "GROUP BY s.carro ORDER BY s.carro COLLATE NOCASE", (pista_id,))

    def _aprendido(self) -> dict:
        try:
            return json.loads((self.aprendido / "ams2" / "paradas.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def _recorde(self, pista_id: str, carro: str) -> float | None:
        return self._recordes().get(f"{pista_id}|{carro}")

    def _recordes(self) -> dict[str, float]:
        from radiochefe.storage.reports import SQL_RECORDES
        out = dict(self._aprendido().get("recordes") or {})
        for r in self._q(SQL_RECORDES):
            out[r["chave"]] = min(r["tempo"], out.get(r["chave"], r["tempo"]))
        return out

    def _melhor_tracado(self, pista_id: str) -> dict | None:
        r = self._q("SELECT t.dados FROM tracados t JOIN sessoes s ON s.id = t.sessao JOIN voltas v ON v.sessao = t.sessao "
                    "AND v.n = t.n WHERE s.pista_id = ? AND v.valida = 1 AND v.pit = 0 AND v.tempo > 0 "
                    "ORDER BY v.tempo LIMIT 8", (pista_id,))
        inteiras = [x for x in r if (sem_sobra_da_sessao(json.loads(x["dados"])).get("d") or [99])[0] <= 1]
        r = inteiras[:1] or r[:1]
        if not r:
            r = self._q("SELECT t.dados FROM tracados t JOIN sessoes s ON s.id = t.sessao LEFT JOIN voltas v "
                        "ON v.sessao = t.sessao AND v.n = t.n WHERE s.pista_id = ? "
                        "ORDER BY COALESCE(v.pit, 1), COALESCE(v.tempo, 1e9) LIMIT 1", (pista_id,))
        return emendar(sem_ponto_solto(sem_sobra_da_sessao(json.loads(r[0]["dados"])))) if r else None

    def _curvas(self, pista_id: str) -> list[dict]:
        if pista_id not in self._curvas_cache:
            from radiochefe.engineer.monitors.track_mapper import RASCUNHOS
            from radiochefe.tracks.alinhar import alinhar, carregar_pista
            from radiochefe.tracks.model import Corner, load_track, numeros_falados

            pista = carregar_pista(pista_id, RASCUNHOS)
            do_arquivo = None if pista else load_track(pista_id)
            if do_arquivo:
                pista = alinhar(do_arquivo, [Corner(c["n"], c["nome"], c["inicio"], c["fim"])
                                             for c in self._curvas_da_volta(pista_id)])
            if pista and pista.corners:
                curvas = [{"n": n, "nome": c.nome, "nome_en": c.nome_en, "inicio": c.inicio_m, "fim": c.fim_m}
                          for c, n in numeros_falados(pista.corners)]
            else:
                curvas = self._curvas_da_volta(pista_id)
            self._curvas_cache[pista_id] = curvas
        return self._curvas_cache[pista_id]

    def _curvas_da_volta(self, pista_id: str) -> list[dict]:
        from radiochefe.tracks.detect import detect_corners

        tr = self._melhor_tracado(pista_id) or {}
        pts = [(d * TRACE_STEP_M, x, z, v / 3.6) for d, x, z, v in
               zip(tr.get("d", []), tr.get("x", []), tr.get("z", []), tr.get("v", []), strict=False)
               if x is not None and z is not None]
        achadas = detect_corners(pts, pts[-1][0] + TRACE_STEP_M) if pts else []
        return [{"n": i, "nome": f"Curva {i}", "nome_en": None, "inicio": float(c.inicio_m), "fim": float(c.fim_m)}
                for i, c in enumerate(achadas, 1)]

    def _mapa(self, pista_id: str) -> dict | None:
        tr = self._melhor_tracado(pista_id)
        if not tr:
            return None
        mx, my = mapa_xy(pista_id, tr.get("x", []), tr.get("z", []))
        pts = [[x, y, d * TRACE_STEP_M] for x, y, d in zip(mx, my, tr.get("d", []), strict=False) if x is not None]
        return {"pontos": pts, "curvas": self._curvas(pista_id)} if len(pts) >= 10 else None

    def _box(self, pista_id: str) -> list[tuple[float, float]]:
        if pista_id not in self._box_cache:
            try:
                todos = json.loads((self.aprendido / "ams2" / "box.json").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                todos = {}
            pts = todos.get(pista_id) or self._box_de_outra_variante(pista_id, todos)
            mx, my = mapa_xy(pista_id, [p[0] for p in pts], [p[1] for p in pts])
            self._box_cache[pista_id] = list(zip(mx, my, strict=False))
        return self._box_cache[pista_id]

    def _box_de_outra_variante(self, pista_id: str, todos: dict) -> list:
        local = pista_id.split(":")[0]
        tr = self._melhor_tracado(pista_id)
        if not tr:
            return []
        linha = [(x, z) for x, z in zip(tr.get("x", []), tr.get("z", []), strict=False) if x is not None and z is not None]
        for outra, pts in todos.items():
            if outra == pista_id or outra.split(":")[0] != local or len(pts) < 2:
                continue
            pontas = (pts[0], pts[-1])
            if linha and all(min(math.dist(p, q) for q in linha) <= BOX_PONTA_M for p in pontas):
                return pts
        return []

    def _desenho(self, pista_id: str, pontos: int = 160) -> tuple[str, str]:
        tr = self._melhor_tracado(pista_id)
        if not tr:
            return "", ""
        mx, my = mapa_xy(pista_id, tr.get("x", []), tr.get("z", []))
        pts = [(x, y) for x, y in zip(mx, my, strict=False) if x is not None and y is not None]
        if len(pts) < 10:
            return "", ""
        passo = max(1, len(pts) // pontos)
        pts = pts[::passo] + [pts[0]]
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        lado = max(max(xs) - min(xs), max(ys) - min(ys)) or 1.0
        ox = (lado - (max(xs) - min(xs))) / 2 - min(xs)
        oy = (lado - (max(ys) - min(ys))) / 2 - min(ys)

        def svg(lista):
            return " ".join(f"{(x + ox) / lado * 100:.1f},{(lado - (y + oy)) / lado * 100:.1f}" for x, y in lista)
        return svg(pts), svg(self._box(pista_id))

    def contorno(self, pista_id: str, pontos: int = 160) -> str:
        from radiochefe.tracks.desenhos import desenhos

        return self._desenho(pista_id, pontos)[0] or (desenhos().get(pista_id) or {}).get("traco", "")

    def pista(self, pista_id: str) -> dict | None:
        sessoes = self._q("SELECT * FROM sessoes WHERE pista_id = ? ORDER BY inicio DESC", (pista_id,))
        if not sessoes:
            return None
        recordes = self._recordes()
        carros: dict[str, dict] = {}
        for s in sessoes:
            c = carros.setdefault(s["carro"], {"carro": s["carro"], "classe": s["classe"], "melhor": None, "sessoes": 0,
                                               "ultima": s["inicio"]})
            c["sessoes"] += 1
            if s["melhor_volta"] and (c["melhor"] is None or s["melhor_volta"] < c["melhor"]):
                c["melhor"] = s["melhor_volta"]
        for c in carros.values():
            rec = recordes.get(f"{pista_id}|{c['carro']}")
            if rec and (c["melhor"] is None or rec < c["melhor"]):
                c["melhor"] = rec
        salas = [g for g in agrupar(sessoes)]
        comprimento = sessoes[0]["comprimento"]
        voltas = sum(s["voltas"] or 0 for s in sessoes)
        melhor_tr = self._q(
            "SELECT v.sessao, v.n, v.tempo, v.setores, v.valida FROM voltas v JOIN tracados t ON t.sessao = v.sessao AND"
            " t.n = v.n JOIN sessoes s ON s.id = v.sessao WHERE s.pista_id = ? AND (v.valida = 1 OR v.pit = 0)"
            " AND v.tempo > 0 ORDER BY v.valida DESC, v.tempo ASC LIMIT 1", (pista_id,))
        melhor_tracado = None
        if melhor_tr:
            melhor_tracado = dict(melhor_tr[0])
            melhor_tracado["setores"] = json.loads(melhor_tracado["setores"] or "[]")
        return {"pista_id": pista_id, "pista": sessoes[0]["pista"], "comprimento": comprimento,
                "evolucao": self._evolucao({"pista_id": pista_id}),
                "contorno": self.contorno(pista_id, 320),
                "carros": sorted(carros.values(), key=lambda c: c["melhor"] or 1e9),
                "salas": len(salas), "voltas": voltas, "ultima": sessoes[0]["inicio"],
                "km": round(voltas * comprimento / 1000, 1) if comprimento else None,
                "media_chegada": self.estatisticas({"pista_id": pista_id})["media_chegada"],
                "melhor_tracado": melhor_tracado, "mapa": self._mapa(pista_id),
                "envio": self._envio(pista_id)}

    def pistas(self) -> list[dict]:
        sessoes = self._q("SELECT pista_id, pista, carro, tipo, melhor_volta, comprimento, inicio, voltas FROM sessoes")
        recordes = self._recordes()
        por: dict[str, dict] = {}
        for s in sessoes:
            p = por.setdefault(s["pista_id"], {"pista_id": s["pista_id"], "pista": s["pista"], "sessoes": 0,
                                               "comprimento": s["comprimento"], "ultima": s["inicio"], "carros": {}, "km": 0.0})
            p["sessoes"] += 1
            p["km"] += (s["voltas"] or 0) * (s["comprimento"] or p["comprimento"] or 0) / 1000
            p["ultima"] = max(p["ultima"] or "", s["inicio"] or "")
            c = p["carros"].setdefault(s["carro"], {"carro": s["carro"], "sessoes": 0, "melhor": None})
            c["sessoes"] += 1
            if s["melhor_volta"] and (c["melhor"] is None or s["melhor_volta"] < c["melhor"]):
                c["melhor"] = s["melhor_volta"]
        for p in por.values():
            for c in p["carros"].values():
                c["recorde"] = recordes.get(f"{p['pista_id']}|{c['carro']}")
            p["carros"] = sorted(p["carros"].values(), key=lambda c: -c["sessoes"])
            p["km"] = round(p["km"], 1)
            p["contorno"] = self.contorno(p["pista_id"])
        return sorted(por.values(), key=lambda p: p["ultima"] or "", reverse=True)

    def _primeira_corrida(self) -> str:
        r = self._q("SELECT MIN(inicio) AS i FROM sessoes WHERE tipo IN ('corrida', 'classificacao')")
        dias = [(r[0]["i"] if r else "") or "", *(c["inicio"] for c in self._sem_radio({}))]
        return min((d for d in dias if d), default="")[:10]

    def _sem_radio(self, f: dict, camp: str = "") -> list[dict]:
        if f.get("carro"):
            return []
        gravadas = self._q("SELECT pista_id, pista, inicio, tipo FROM sessoes")
        ja = set() if camp else {(g["pista_id"], (g["inicio"] or "")[:10]) for g in gravadas if g["tipo"] == "corrida"}
        nomes = {g["pista_id"]: g["pista"] for g in gravadas}
        return [{**c, "pista": nomes.get(c["pista_id"]) or c["pista"]} for c in self._camps().sem_radio(camp)
                if (c["pista_id"], c["inicio"][:10]) not in ja
                and f.get("pista_id") in (None, "", c["pista_id"]) and f.get("modo") in (None, "", c["modo"])]

    def estatisticas(self, filtro: dict | None = None) -> dict:
        f = dict(filtro or {})
        periodo = f.pop("periodo", "") or ""
        f["tipo"] = "corrida"
        camp = str(f.pop("camp", "") or "")
        a_mao, oficiais = self._sem_radio(f, camp), self._camps().oficiais(camp)
        gravadas = [c for c in self.corridas(f) if not camp or c["id"] in oficiais]
        for c in gravadas:
            if c.get("multiclasse"):
                cl = self._q("SELECT dados FROM classificacao WHERE sessao = ?", (c["id"],))
                c["melhor_sessao"] = melhor_da_classe(c, json.loads(cl[0]["dados"]) or [] if cl else [])
        for c in gravadas:
            if o := oficiais.get(c["id"]):
                c.update(chegada=o["chegada"], chegada_classe=o["chegada"], abandono=o["abandono"], rapida=o["rapida"])
        corridas = sorted(gravadas + a_mao, key=lambda c: c["inicio"] or "", reverse=True)
        qualis = self.corridas({**f, "tipo": "classificacao"})
        dela = {g["id"]: {s["id"] for s in g["grupo"] if s["tipo"] == "classificacao"}
                for g in agrupar(self._q("SELECT * FROM sessoes")) if g["tipo"] == "corrida"}
        if camp:
            do_camp = {q for c in gravadas for q in dela.get(c["id"], ())}
            qualis = [q for q in qualis if q["id"] in do_camp]
        qualis += [{**c, "chegada": c["quali_pos"], "chegada_classe": None} for c in a_mao if c["quali_pos"]]
        so_pole = [c for c in a_mao if not c["quali_pos"] and c["pole"] is not None]
        so_pole += [{**c, "pole": o["pole"]} for c in gravadas
                    if (o := oficiais.get(c["id"])) and o["pole"] is not None and not dela.get(c["id"])]
        hoje = agora().date()
        try:
            ref = date.fromisoformat(f.pop("ref", "") or "")
        except (TypeError, ValueError):
            ref = hoje

        def quando(c):
            return (c["inicio"] or "")[:10]

        if periodo == "semana":
            dom = domingo(ref)
            partes = [(d, d) for d in (dom + timedelta(days=i) for i in range(7))]
        elif periodo == "mes":
            partes = semanas_do_mes(ref)
        elif periodo == "ano":
            partes = meses_entre(date(ref.year, 1, 1), date(ref.year, 12, 31))
        else:
            dias = sorted(d for d in map(quando, corridas + qualis) if d)
            partes = meses_entre(date.fromisoformat(dias[0]), date.fromisoformat(dias[-1])) if dias else []
        partes_iso = [(a.isoformat(), b.isoformat()) for a, b in partes]
        if periodo:
            de, ate = partes_iso[0][0], partes_iso[-1][1]
            corridas = [c for c in corridas if de <= quando(c) <= ate]
            qualis = [q for q in qualis if de <= quando(q) <= ate]
            so_pole = [c for c in so_pole if de <= quando(c) <= ate]

        def pos(c):
            return c["chegada_classe"] or c["chegada"]

        terminadas = [c for c in corridas if pos(c) and not c["abandono"]]
        km = 0.0
        for c in corridas:
            if c["comprimento"] and c["voltas"]:
                km += c["comprimento"] * c["voltas"] / 1000

        def parte(a, b):
            chegou = [pos(c) for c in corridas if a <= quando(c) <= b and pos(c) and not c["abandono"]]
            largou = [pos(q) for q in qualis if a <= quando(q) <= b and pos(q)]
            return {"de": a, "ate": b, "corridas": sum(1 for c in corridas if a <= quando(c) <= b),
                    "vitorias": sum(1 for p in chegou if p == 1), "podios": sum(1 for p in chegou if p <= 3),
                    "media": round(sum(chegou) / len(chegou), 1) if chegou else None,
                    "quali": round(sum(largou) / len(largou), 1) if largou else None}

        ganhos = [(c["largada_classe"] or c["largada"]) - pos(c) for c in terminadas if (c["largada_classe"] or c["largada"])]
        q_pos = [pos(q) for q in qualis if pos(q)]
        rapidas = sum(1 for c in corridas if (c["rapida"] if c.get("rapida") is not None else c["melhor_volta"]
                      and c["melhor_sessao"] and c["melhor_volta"] <= c["melhor_sessao"] + 1e-3))

        def contar(chave):
            n: dict[str, int] = defaultdict(int)
            for c in corridas:
                if chave(c) or "modo" not in c:
                    n[chave(c) or "?"] += 1
            return sorted(({"nome": k, "n": v} for k, v in n.items()), key=lambda x: -x["n"])

        chegadas: dict[str, int] = defaultdict(int)
        for c in terminadas:
            chegadas[f"P{pos(c)}" if pos(c) <= 10 else "P11+"] += 1
        ordem = [f"P{i}" for i in range(1, 11)] + ["P11+"]
        return {
            "corridas": len(corridas), "terminadas": len(terminadas),
            "vitorias": sum(1 for c in terminadas if pos(c) == 1),
            "podios": sum(1 for c in terminadas if pos(c) <= 3),
            "top5": sum(1 for c in terminadas if pos(c) <= 5),
            "abandonos": sum(1 for c in corridas if c["abandono"]),
            "voltas": sum(c["voltas"] or 0 for c in corridas), "km": round(km),
            "ganho_medio": round(sum(ganhos) / len(ganhos), 1) if ganhos else None,
            "media_chegada": round(sum(pos(c) for c in terminadas) / len(terminadas), 1) if terminadas else None,
            "media_quali": round(sum(q_pos) / len(q_pos), 1) if q_pos else None, "qualis": len(q_pos),
            "poles": sum(1 for p in q_pos if p == 1) + sum(1 for c in so_pole if c["pole"]),
            "qualis_pole": len(q_pos) + len(so_pole),
            "voltas_rapidas": rapidas,
            "serie": [parte(a, b) for a, b in partes_iso],
            "periodo": periodo, "ref": ref.isoformat(), "hoje": hoje.isoformat(), "primeira": self._primeira_corrida(),
            "por_classe": [{"classe": x["nome"], "n": x["n"]} for x in contar(lambda c: class_family(c["classe"]))],
            "por_pista": contar(lambda c: nome_pista(c["pista"])),
            "por_carro": contar(lambda c: c["carro"])[:10],
            "chegadas": [{"pos": k, "n": chegadas.get(k, 0)} for k in ordem if chegadas.get(k)],
            "pistas": sorted({c["pista"] for c in corridas}),
            "evolucao": self._evolucao(f, partes_iso[0][0] if periodo else "", partes_iso[-1][1] if periodo else "",
                                       {c["id"] for c in gravadas} | {q["id"] for q in qualis if "id" in q} if camp else None),
        }

    _TIPOS_EVOLUCAO = ("treino", "dia_teste", "classificacao", "corrida", "time_attack")

    def _evolucao(self, f: dict, de: str = "", ate: str = "", so: set[str] | None = None) -> list[dict]:
        base = {k: f[k] for k in ("pista_id", "carro", "modo") if f.get(k)}
        grupos: dict[tuple, list] = defaultdict(list)
        for s in sorted(self.corridas(base), key=lambda x: x["inicio"] or ""):
            dia = (s["inicio"] or "")[:10]
            if s["tipo"] not in self._TIPOS_EVOLUCAO or not s["melhor_volta"] or s["melhor_volta"] <= 0:
                continue
            if (de and not de <= dia <= ate) or (so is not None and s["id"] not in so):
                continue
            grupos[(s["pista_id"], s["carro"])].append(s)
        cartoes = []
        for (pista_id, carro), ss in grupos.items():
            if len(ss) < 2 or not carro:
                continue
            recorde, pontos = None, []
            for s in ss:
                recorde = s["melhor_volta"] if recorde is None else min(recorde, s["melhor_volta"])
                pontos.append({"id": s["id"], "inicio": s["inicio"], "tipo": s["tipo"],
                               "melhor": round(s["melhor_volta"], 3), "recorde": round(recorde, 3)})
            cartoes.append({"pista_id": pista_id, "pista": nome_pista(ss[-1]["pista"]), "carro": carro,
                            "classe": ss[-1]["classe"], "recorde": round(recorde, 3),
                            "caiu": round(ss[0]["melhor_volta"] - recorde, 3), "sessoes": pontos})
        return sorted(cartoes, key=lambda c: c["sessoes"][-1]["inicio"] or "", reverse=True)

    def inicio(self) -> dict:
        return {"tem_dados": self._db() is not None, "ultimas": self.eventos()[:8],
                "estatisticas": self.estatisticas(), "pistas": len(self.pistas())}
