from __future__ import annotations

import json
import platform
import re
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

from radiochefe import __version__, idioma
from radiochefe.core import rede

PASTA = Path("data/feedback")
AO_VIVO = Path("data/logs/ao_vivo.jsonl")

PORTEIRO = "https://radio-chefe-feedback.radiochefe.workers.dev/"
DIAG_MAX = 7000
MSG_MAX = 4000
PENDENTES_POR_VEZ = 5

TIPOS = {"erro": "Erro / bug", "sugestao": "Sugestão", "elogio": "Elogio", "outro": "Outro"}


_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+")
_USUARIO = re.compile(r"([A-Za-z]:)?[\\/]Users[\\/][^\\/\s]+", re.I)


def limpar(texto: str) -> str:
    casa = str(Path.home())
    for c in {casa, casa.replace("\\", "/")}:
        texto = re.sub(re.escape(c), "~", texto, flags=re.I)
    texto = _USUARIO.sub("~", texto)
    return _EMAIL.sub("<e-mail>", texto)


def diagnostico(ao_vivo: Path = AO_VIVO, linhas: int = 30) -> str:
    partes = [f"Rádio Chefe {__version__}", f"{platform.system()} {platform.release()} ({platform.version()})",
              f"Python {platform.python_version()}"]
    try:
        tail = ao_vivo.read_text(encoding="utf-8").splitlines()[-linhas:]
        for raw in tail:
            try:
                d = json.loads(raw)
            except ValueError:
                continue
            partes.append(limpar(f"{d.get('hora', '')[11:19]} {d.get('tipo')}: {str(d.get('texto', ''))[:120]}"))
    except OSError:
        pass
    return "\n".join(partes)


def endereco_ok(url: str) -> bool:
    u = urlparse(url)
    return u.scheme == "https" and (u.hostname or "").endswith(".workers.dev")


def configurado() -> bool:
    return endereco_ok(PORTEIRO)


class _SemRedirecionar(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise urllib.error.URLError("redirecionamento recusado")


class FalhaEnvio(Exception):
    def __init__(self, motivo: str) -> None:
        super().__init__(motivo)
        self.motivo = motivo


def _postar(url: str, dados: dict, timeout: float = 15.0) -> dict:
    if not endereco_ok(url):
        raise FalhaEnvio("rede")
    corpo = json.dumps(dados, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=corpo, method="POST",
                                 headers={"User-Agent": "RadioChefe-feedback", "Content-Type": "application/json"})
    try:
        with urllib.request.build_opener(rede.https(), _SemRedirecionar()).open(req, timeout=timeout) as r:
            return json.loads(r.read(4096) or b"{}")
    except urllib.error.HTTPError as e:
        raise FalhaEnvio("limite" if e.code == 429 else "recusado" if 400 <= e.code < 500 else "rede") from e
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise FalhaEnvio("rede") from e


postar = _postar


def salvar_local(tipo: str, mensagem: str, contato: str, diag: str, pasta: Path | None = None,
                 enviado: bool | None = None) -> Path:
    pasta = pasta or PASTA
    pasta.mkdir(parents=True, exist_ok=True)
    tipo = tipo if tipo in TIPOS else "outro"
    arq = pasta / f"{datetime.now():%Y-%m-%d_%H%M%S_%f}_{tipo}.json"
    dados = {"quando": datetime.now().isoformat(timespec="seconds"), "tipo": tipo, "mensagem": mensagem,
             "contato": contato, "diagnostico": diag, "versao": __version__, "idioma": idioma.atual()}
    if enviado is not None:
        dados["enviado"] = enviado
    arq.write_text(json.dumps(dados, ensure_ascii=False, indent=1), encoding="utf-8")
    return arq


def _ler(arq: Path) -> dict | None:
    try:
        d = json.loads(arq.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else None
    except (OSError, ValueError):
        return None


def pendentes(pasta: Path | None = None) -> list[Path]:
    pasta = pasta or PASTA
    if not pasta.is_dir():
        return []
    return [a for a in sorted(pasta.glob("*.json")) if (_ler(a) or {}).get("enviado") is False]


def _pacote(d: dict) -> dict:
    return {"tipo": d.get("tipo", "outro"), "mensagem": str(d.get("mensagem", ""))[:MSG_MAX],
            "contato": str(d.get("contato", ""))[:200], "versao": str(d.get("versao", __version__))[:40],
            "diagnostico": str(d.get("diagnostico", ""))[:DIAG_MAX], "idioma": str(d.get("idioma", ""))[:10]}


def _mandar(arq: Path) -> int | None:
    d = _ler(arq)
    if d is None:
        return None
    r = postar(PORTEIRO, _pacote(d))
    d["enviado"], d["numero"] = True, r.get("numero")
    arq.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    return r.get("numero")


def enviar_pendentes(limite: int = PENDENTES_POR_VEZ) -> dict:
    if not configurado():
        return {"ok": False, "erro": _texto_falha("rede"), "enviados": 0, "pendentes": len(pendentes())}
    n = 0
    try:
        for arq in pendentes()[:limite]:
            _mandar(arq)
            n += 1
    except FalhaEnvio as e:
        return {"ok": False, "erro": _texto_falha(e.motivo), "enviados": n, "pendentes": len(pendentes())}
    return {"ok": True, "enviados": n, "pendentes": len(pendentes())}


def _texto_falha(motivo: str) -> str:
    if motivo == "limite":
        return idioma.L("Muitos envios hoje deste computador. Guardei aqui e mando outro dia.",
                        "Too many messages from this computer today. Saved here; it will go another day.")
    if motivo == "recusado":
        return idioma.L("O envio foi recusado. Guardei aqui no seu PC.", "The message was refused. Saved on your PC.")
    return idioma.L("Não consegui enviar agora (sem internet?). Guardei aqui e mando no próximo Enviar.",
                    "Could not send now (no internet?). Saved here; it goes with your next Send.")


def enviar(tipo: str, mensagem: str, contato: str = "", com_diagnostico: bool = True) -> dict:
    mensagem = (mensagem or "").strip()[:MSG_MAX]
    if len(mensagem) < 5:
        return {"ok": False, "erro": idioma.L("Escreva um pouco mais sobre o que aconteceu.",
                                              "Please write a bit more about what happened.")}
    diag = diagnostico()[:DIAG_MAX] if com_diagnostico else ""
    contato = (contato or "").strip()[:200]
    if not configurado():
        arq = salvar_local(tipo, mensagem, contato, diag)
        return {"ok": True, "enviado": False, "arquivo": str(arq)}
    arq = salvar_local(tipo, mensagem, contato, diag, enviado=False)
    try:
        numero = _mandar(arq)
    except FalhaEnvio as e:
        return {"ok": True, "enviado": False, "falhou": True, "erro": _texto_falha(e.motivo), "arquivo": str(arq),
                "pendentes": len(pendentes())}
    resto = enviar_pendentes()
    return {"ok": True, "enviado": True, "numero": numero, "arquivo": str(arq),
            "reenviados": resto["enviados"], "pendentes": resto["pendentes"]}
