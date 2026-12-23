from __future__ import annotations

import hashlib
import json
import logging
import re
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path
from urllib.parse import urlparse

import yaml

from radiochefe import __version__
from radiochefe.atualizacao import ed25519
from radiochefe.core import rede

log = logging.getLogger(__name__)

PASTA = Path("data/atualizacao")
NOVIDADES = Path(__file__).with_name("novidades.yaml")
REPOSITORIO = "radiochefe/radio-chefe"
CHAVE_PUBLICA = bytes.fromhex("f8cc34505ca322883f404c0e9596428b935e6cf3723876b5a41e0c7c5e56feec")
MANIFESTO = "radiochefe-manifesto.json"
HOSTS = {"api.github.com", "github.com", "objects.githubusercontent.com", "release-assets.githubusercontent.com"}
TAMANHO_MAX = 1024 * 1024 * 1024
INTERVALO = 3600
AO_ABRIR = 10 * 60
TENTATIVAS_ATE_VOLTAR = 3


class Pausado(Exception):
    ...
ARGS_INSTALADOR = ["/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CURRENTUSER"]

NO_SININHO = 10
AVISOS = {
    "baixada": ("Versão mais recente disponível: {versao}. Atualiza com o rádio desligado.",
                "Latest version available: {versao}. It updates while the radio is off."),
    "disponivel": ("Versão {versao} disponível. A atualização automática está desligada nas Configurações.",
                   "Version {versao} is available. Automatic updates are off in Settings."),
    "instalada": ("Atualização instalada: versão {versao}.", "Update installed: version {versao}."),
    "falhou": ("A atualização {versao} não foi instalada. O programa continua na versão {atual}.",
               "Update {versao} was not installed. The program stays on version {atual}."),
    "voltou": ("A versão {versao} não abriu direito: o programa voltou para a {atual}.",
               "Version {versao} didn't open properly: the program went back to {atual}."),
}


def versao_tupla(v: str) -> tuple[int, ...]:
    m = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", (v or "").strip())
    return tuple(int(x) for x in m.groups()) if m else (0,)


def mais_nova(a: str, b: str) -> bool:
    return versao_tupla(a) > versao_tupla(b)


class _SoGitHub(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not _url_ok(newurl):
            raise urllib.error.URLError(f"redirecionamento recusado: {urlparse(newurl).hostname}")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _url_ok(url: str) -> bool:
    u = urlparse(url)
    return u.scheme == "https" and (u.hostname or "") in HOSTS


def abrir_url(url: str, timeout: float = 20.0):
    if not _url_ok(url):
        raise ValueError(f"endereço fora do GitHub: {url}")
    req = urllib.request.Request(url, headers={"User-Agent": "RadioChefe-updater", "Accept": "*/*"})
    return urllib.request.build_opener(rede.https(), _SoGitHub()).open(req, timeout=timeout)


def rodar_instalador(arquivo: Path) -> None:
    flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    subprocess.Popen([str(arquivo), *ARGS_INSTALADOR], creationflags=flags, close_fds=True)


_GRAVANDO = threading.Lock()
GRAVAR_TENTATIVAS = 5


class Atualizador:
    def __init__(self, pasta: Path = PASTA, repositorio: str = REPOSITORIO, chave: bytes | None = None,
                 versao: str = __version__, novidades: Path = NOVIDADES,
                 abrir: Callable = abrir_url, instalar_com: Callable[[Path], None] = rodar_instalador,
                 agora: Callable[[], float] = time.time,
                 modelos: Callable[[], str | None] | None = None, loja: bool | None = None) -> None:
        self.pasta = pasta
        if loja is None:
            from radiochefe.instalado import da_loja

            loja = da_loja()
        self.loja = loja
        self.repositorio = repositorio
        self.chave = chave if chave is not None else CHAVE_PUBLICA
        self.versao = versao
        self.novidades = novidades
        self._abrir = abrir
        self._instalar_com = instalar_com
        self._agora = agora
        if modelos is None:
            from radiochefe.instalado import impressao_modelos as modelos
        self._modelos = modelos
        self._trava = threading.Lock()
        self._testes: list[str] | None = None
        self.situacao = "parado"
        self.encontrada: str | None = None

    @property
    def _arq(self) -> Path:
        return self.pasta / "estado.json"

    def _ler(self) -> dict:
        try:
            dados = json.loads(self._arq.read_text(encoding="utf-8"))
            return dados if isinstance(dados, dict) else {}
        except (OSError, ValueError):
            return {}

    def _gravar(self, dados: dict) -> None:
        self.pasta.mkdir(parents=True, exist_ok=True)
        tmp = self._arq.with_suffix(".tmp")
        with _GRAVANDO:
            for tentativa in range(GRAVAR_TENTATIVAS):
                try:
                    tmp.write_text(json.dumps(dados, ensure_ascii=False, indent=1), encoding="utf-8")
                    tmp.replace(self._arq)
                    return
                except PermissionError:
                    if tentativa == GRAVAR_TENTATIVAS - 1:
                        raise
                    time.sleep(0.2 * (tentativa + 1))

    def _avisar(self, dados: dict, chave: str, **vars) -> None:
        vars.setdefault("atual", self.versao)
        dados.setdefault("avisos", []).insert(0, {"id": f"aviso:{chave}:{vars.get('versao', '')}:{int(self._agora())}",
                                                  "chave": chave, "vars": vars, "quando": int(self._agora())})
        del dados["avisos"][30:]

    def _versoes(self) -> list[dict]:
        try:
            lista = yaml.safe_load(self.novidades.read_text(encoding="utf-8")) or []
        except (OSError, yaml.YAMLError):
            return []
        return [v for v in lista if isinstance(v, dict) and not mais_nova(str(v.get("versao")), self.versao)]

    def notificacoes(self, idioma: str = "pt-BR") -> dict:
        en = idioma == "en"
        with self._trava:
            dados = self._ler()
            if "lidas" not in dados:
                dados["lidas"] = [f"versao:{v['versao']}" for v in self._versoes() if str(v["versao"]) != self.versao]
                self._gravar(dados)
        lidas = set(dados.get("lidas", []))
        itens = []
        instaladas: dict[str, int] = {}
        for a in dados.get("avisos", []):
            if a.get("chave") == "instalada":
                instaladas.setdefault(str(a.get("vars", {}).get("versao", "")), a.get("quando") or 0)
        for a in dados.get("avisos", []):
            if a.get("chave") == "instalada":
                continue
            modelo = AVISOS.get(a.get("chave"))
            if a.get("chave") in ("baixada", "disponivel") and not mais_nova(a.get("vars", {}).get("versao", ""), self.versao):
                continue
            if modelo:
                itens.append({"id": a["id"], "tipo": "aviso", "chave": a["chave"], "quando": a.get("quando"),
                              "textos": [modelo[1 if en else 0].format(**a.get("vars", {}))],
                              "lida": a["id"] in lidas})
        for v in self._versoes()[:NO_SININHO]:
            vid = f"versao:{v['versao']}"
            itens.append({"id": vid, "tipo": "versao", "versao": str(v["versao"]), "data": str(v.get("data", "")),
                          "textos": list(v.get("en" if en else "pt-BR") or v.get("pt-BR") or []),
                          "instalada": instaladas.get(str(v["versao"])), "lida": vid in lidas})
        testes = set(dados.get("testes", []))
        for i in itens:
            i["teste"] = i.get("versao") in testes
        pendente = dados.get("pendente")
        return {"teste": self.versao in testes, "pendente_teste": bool(pendente) and pendente.get("versao") in testes,
                "itens": itens, "nao_lidas": sum(not i["lida"] for i in itens), "versao": self.versao,
                "pendente": pendente.get("versao") if pendente else None, "situacao": self.situacao,
                "encontrada": self.encontrada, "repositorio": bool(self.repositorio), "loja": self.loja}

    def lidas(self) -> set[str]:
        with self._trava:
            return set(self._ler().get("lidas", []))

    def marcar_lidas(self, ids: list[str]) -> None:
        with self._trava:
            dados = self._ler()
            dados["lidas"] = sorted(set(dados.get("lidas", [])) | {str(i) for i in ids})[-200:]
            self._gravar(dados)

    def _json(self, url: str):
        with self._abrir(url) as r:
            return json.loads(r.read(2_000_000).decode("utf-8"))

    def _bytes(self, url: str, limite: int = 200_000) -> bytes:
        with self._abrir(url) as r:
            return r.read(limite)

    def buscar(self, beta: bool = False) -> dict | None:
        if not self.repositorio:
            return None
        if beta:
            return self._buscar_na_lista()
        base = f"https://github.com/{self.repositorio}/releases/latest/download/"
        man = self._manifesto(self._bytes(base + MANIFESTO), self._bytes(base + MANIFESTO + ".sig", 1000), None, None)
        if man is not None:
            self._testes = [v for v in self._ler().get("testes", []) if mais_nova(v, str(man["versao"]))]
        if man is None or not mais_nova(str(man["versao"]), self.versao):
            return None
        man = self._escolher(man, None)
        man["url"] = f"https://github.com/{self.repositorio}/releases/download/v{man['versao']}/{man['arquivo']}"
        return man

    def _buscar_na_lista(self) -> dict | None:
        lancamentos = self._json(f"https://api.github.com/repos/{self.repositorio}/releases?per_page=10")
        if isinstance(lancamentos, list):
            self._testes = [str(r.get("tag_name", "")).lstrip("v") for r in lancamentos
                            if r.get("prerelease") and not r.get("draft")]
        melhor = None
        for rel in lancamentos if isinstance(lancamentos, list) else []:
            if rel.get("draft"):
                continue
            tag = str(rel.get("tag_name", ""))
            if mais_nova(tag, self.versao) and (melhor is None or mais_nova(tag, melhor["tag_name"])):
                melhor = rel
        if melhor is None:
            return None
        anexos = {a.get("name"): a.get("browser_download_url") for a in melhor.get("assets", [])}
        if MANIFESTO not in anexos or MANIFESTO + ".sig" not in anexos:
            log.warning("Versão %s sem manifesto assinado: ignorada.", melhor["tag_name"])
            return None
        man = self._manifesto(self._bytes(anexos[MANIFESTO]), self._bytes(anexos[MANIFESTO + ".sig"], 1000),
                              melhor["tag_name"], anexos)
        if man is not None:
            man = self._escolher(man, anexos)
            man["url"] = anexos[man["arquivo"]]
        return man

    def _manifesto(self, corpo: bytes, assinatura_hex: bytes, tag: str | None, anexos: dict | None) -> dict | None:
        try:
            assinatura = bytes.fromhex(assinatura_hex.strip().decode("ascii"))
        except (ValueError, UnicodeDecodeError):
            assinatura = b""
        if not ed25519.conferir(self.chave, corpo, assinatura):
            log.warning("Manifesto %s com assinatura inválida: ignorado.", tag or "do último lançamento")
            return None
        try:
            man = json.loads(corpo.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return None
        arquivo = str(man.get("arquivo", ""))
        ok = (isinstance(man, dict) and re.fullmatch(r"\d+(\.\d+){1,3}", str(man.get("versao", "")))
              and (tag is None or versao_tupla(str(man.get("versao"))) == versao_tupla(tag))
              and re.fullmatch(r"[\w.\-]+\.exe", arquivo) and (anexos is None or arquivo in anexos)
              and re.fullmatch(r"[0-9a-f]{64}", str(man.get("sha256", "")))
              and isinstance(man.get("tamanho"), int) and 0 < man["tamanho"] <= TAMANHO_MAX)
        if not ok:
            log.warning("Manifesto %s não bate com o lançamento: ignorado.", tag or "do último lançamento")
            return None
        return man

    def _escolher(self, man: dict, anexos: dict | None) -> dict:
        at = man.get("atualizacao")
        if not isinstance(at, dict):
            return man
        arquivo = str(at.get("arquivo", ""))
        ok = (re.fullmatch(r"[\w.\-]+\.exe", arquivo) and (anexos is None or arquivo in anexos)
              and re.fullmatch(r"[0-9a-f]{64}", str(at.get("sha256", "")))
              and re.fullmatch(r"[0-9a-f]{64}", str(at.get("modelos", "")))
              and isinstance(at.get("tamanho"), int) and 0 < at["tamanho"] <= TAMANHO_MAX)
        if not ok or self._modelos() != at["modelos"]:
            return man
        return {**man, "arquivo": arquivo, "sha256": at["sha256"], "tamanho": at["tamanho"], "completo": man["arquivo"]}

    def baixar(self, man: dict, em_sessao: Callable[[], bool] = lambda: False) -> Path | None:
        destino = self.pasta / "baixando" / man["arquivo"]
        destino.parent.mkdir(parents=True, exist_ok=True)
        h = hashlib.sha256()
        total = 0
        try:
            with self._abrir(man["url"], timeout=60) as r, open(destino, "wb") as f:
                while True:
                    if em_sessao():
                        raise Pausado
                    self.situacao = "baixando"
                    bloco = r.read(256 * 1024)
                    if not bloco:
                        break
                    total += len(bloco)
                    if total > man["tamanho"]:
                        raise ValueError("maior que o tamanho do manifesto")
                    h.update(bloco)
                    f.write(bloco)
                    time.sleep(0.01)
            if total != man["tamanho"] or h.hexdigest() != man["sha256"]:
                raise ValueError("SHA-256 ou tamanho não bate com o manifesto assinado")
        except Exception:
            destino.unlink(missing_ok=True)
            raise
        final = self.pasta / "pronta" / man["arquivo"]
        final.parent.mkdir(parents=True, exist_ok=True)
        for velho in final.parent.glob("*.exe"):
            velho.unlink(missing_ok=True)
        destino.replace(final)
        return final

    def _arquivo_ok(self, pendente: dict) -> bool:
        arq = Path(pendente.get("caminho", ""))
        if not arq.is_file() or arq.stat().st_size != pendente.get("tamanho"):
            return False
        h = hashlib.sha256()
        with open(arq, "rb") as f:
            for bloco in iter(lambda: f.read(1024 * 1024), b""):
                h.update(bloco)
        return h.hexdigest() == pendente.get("sha256")

    def ciclo(self, automatico: bool = True, beta: bool = False, em_sessao: Callable[[], bool] = lambda: False,
              forcar: bool = False, ao_abrir: bool = False) -> None:
        if self.loja:
            return
        dados = self._ler()
        if not forcar and self._agora() - dados.get("ultima_busca", 0) < (AO_ABRIR if ao_abrir else INTERVALO):
            return
        if em_sessao():
            return
        self.situacao = "procurando"
        try:
            self._ciclo(automatico, beta, em_sessao)
        finally:
            if self.situacao in ("procurando", "baixando"):
                self.situacao = "parado"

    def _ciclo(self, automatico: bool, beta: bool, em_sessao: Callable[[], bool]) -> None:
        try:
            man = self.buscar(beta)
            self.encontrada = str(man["versao"]) if man else None
            dados = self._ler()
            dados["ultima_busca"] = int(self._agora())
            if self._testes is not None:
                dados["testes"] = self._testes
            pular = set(dados.get("pular", []))
            if man is None or man["versao"] in pular or (dados.get("pendente") or {}).get("versao") == man["versao"]:
                self._gravar(dados)
                return
            if not automatico:
                if dados.get("disponivel_avisada") != man["versao"]:
                    dados["disponivel_avisada"] = man["versao"]
                    self._avisar(dados, "disponivel", versao=man["versao"])
                self._gravar(dados)
                return
            self._gravar(dados)
            arq = self.baixar(man, em_sessao)
            dados = self._ler()
            dados["pendente"] = {"versao": man["versao"], "caminho": str(arq), "sha256": man["sha256"],
                                 "tamanho": man["tamanho"], "novidades": man.get("novidades", {})}
            self._avisar(dados, "baixada", versao=man["versao"])
            self._gravar(dados)
            log.info("Atualização %s baixada e conferida.", man["versao"])
        except Pausado:
            dados = self._ler()
            dados["ultima_busca"] = 0
            self._gravar(dados)
            self.situacao = "pausado"
            return
        except Exception as e:  # noqa: BLE001 - sem rede ou GitHub fora: tenta de novo amanhã, sem incomodar
            log.info("Atualização: não deu para procurar/baixar agora (%s).", e)
            self.situacao = "erro"
            return

    def pode_instalar(self, radio_ligado: bool) -> bool:
        if self.loja:
            return False
        pendente = self._ler().get("pendente")
        return bool(pendente) and not radio_ligado and mais_nova(pendente["versao"], self.versao)

    def instalar(self, radio_ligado: bool) -> bool:
        if radio_ligado or self.loja:
            return False
        dados = self._ler()
        pendente = dados.get("pendente")
        if not pendente or not mais_nova(pendente["versao"], self.versao):
            return False
        if not self._arquivo_ok(pendente):
            log.warning("Instalador da versão %s não confere mais: apagado.", pendente["versao"])
            Path(pendente.get("caminho", "")).unlink(missing_ok=True)
            dados.pop("pendente", None)
            self._gravar(dados)
            return False
        atual = self.pasta / "instaladores" / "atual.exe"
        anterior = None
        if atual.exists():
            anterior = atual.with_name("anterior.exe")
            atual.replace(anterior)
        dados["instalando"] = {"versao": pendente["versao"], "de": self.versao, "caminho": pendente["caminho"],
                               "anterior": str(anterior) if anterior else None, "tentativas": 0}
        dados.pop("pendente", None)
        self._gravar(dados)
        log.info("Instalando a versão %s.", pendente["versao"])
        self._instalar_com(Path(pendente["caminho"]))
        return True

    def ao_abrir(self, radio_ligado: bool) -> bool:
        if self.loja:
            return False
        dados = self._ler()
        inst = dados.get("instalando")
        if inst:
            if self.versao == inst["versao"]:
                inst["tentativas"] = inst.get("tentativas", 0) + 1
                if inst["tentativas"] > TENTATIVAS_ATE_VOLTAR:
                    return self._voltar(dados, inst)
                self._gravar(dados)
                return False
            if self.versao == inst.get("de"):
                self._avisar(dados, "falhou", versao=inst["versao"])
                dados.setdefault("pular", []).append(inst["versao"])
                dados.pop("instalando", None)
                self._gravar(dados)
                return False
            dados.pop("instalando", None)
            self._gravar(dados)
            return False
        if self.pode_instalar(radio_ligado):
            return self.instalar(radio_ligado)
        return False

    def confirmar(self) -> None:
        dados = self._ler()
        inst = dados.get("instalando")
        if not inst or self.versao != inst["versao"]:
            return
        pasta = self.pasta / "instaladores"
        pasta.mkdir(parents=True, exist_ok=True)
        try:
            Path(inst["caminho"]).replace(pasta / "atual.exe")
        except OSError:
            pass
        if inst.get("anterior"):
            Path(inst["anterior"]).unlink(missing_ok=True)
        self._avisar(dados, "instalada", versao=inst["versao"])
        dados.pop("instalando", None)
        self._gravar(dados)

    def _voltar(self, dados: dict, inst: dict) -> bool:
        dados.setdefault("pular", []).append(inst["versao"])
        dados.pop("instalando", None)
        anterior = Path(inst["anterior"]) if inst.get("anterior") else None
        self._avisar(dados, "voltou", versao=inst["versao"], atual=inst.get("de", ""))
        if anterior and anterior.exists():
            anterior.replace(anterior.with_name("atual.exe"))
            self._gravar(dados)
            log.warning("A versão %s não abriu direito: voltando para a %s.", inst["versao"], inst.get("de"))
            self._instalar_com(anterior.with_name("atual.exe"))
            return True
        self._gravar(dados)
        return False

    def iniciar(self, config: Callable[[], tuple[bool, bool]], em_sessao: Callable[[], bool]) -> threading.Thread:
        def laco():
            time.sleep(20)
            primeira = True
            while True:
                try:
                    automatico, beta = config()
                    self.ciclo(automatico and bool(getattr(sys, "frozen", False)), beta, em_sessao, ao_abrir=primeira)
                    primeira = False
                except Exception:  # noqa: BLE001
                    log.exception("Erro no ciclo de atualização")
                time.sleep(600)
        t = threading.Thread(target=laco, name="atualizacao", daemon=True)
        t.start()
        return t
