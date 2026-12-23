from __future__ import annotations

import base64
import binascii
import json
import platform
import re
import sqlite3
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

from radiochefe import __version__, idioma
from radiochefe.core import rede

PASTA = Path("data/feedback")
AO_VIVO = Path("data/logs/ao_vivo.jsonl")
DB = Path("data/radiochefe.db")
MAX_CORRIDAS = 3

PORTEIRO = "https://radio-chefe-feedback.radiochefe.workers.dev/"
DIAG_MAX = 7000
MSG_MAX = 4000
PENDENTES_POR_VEZ = 5
IMAGENS_MAX = 3
IMAGEM_B64_MAX = 700_000
_ASSINATURA = {"image/jpeg": b"\xff\xd8\xff", "image/png": b"\x89PNG\r\n\x1a\n"}

TIPOS = {"erro": "Erro / bug", "sugestao": "Sugestão", "elogio": "Elogio", "outro": "Outro"}


_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+")
_CHAMADA = re.compile(r"\s*(r[aá]dio\s+chef|radio\s+chef)", re.I)
_USUARIO = re.compile(r"([A-Za-z]:)?[\\/]Users[\\/][^\\/\s]+", re.I)


def limpar(texto: str) -> str:
    casa = str(Path.home())
    for c in {casa, casa.replace("\\", "/")}:
        texto = re.sub(re.escape(c), "~", texto, flags=re.I)
    texto = _USUARIO.sub("~", texto)
    return _EMAIL.sub("<e-mail>", texto)


def _cabecalho() -> list[str]:
    return [f"Rádio Chefe {__version__}", f"{platform.system()} {platform.release()} ({platform.version()})",
            f"Python {platform.python_version()}"]


def _ao_vivo(ao_vivo: Path) -> list[dict]:
    out = []
    for arq in (ao_vivo.with_suffix(".1.jsonl"), ao_vivo):
        try:
            linhas = arq.read_text(encoding="utf-8").splitlines()
        except OSError:
            continue
        for raw in linhas:
            try:
                out.append(json.loads(raw))
            except ValueError:
                continue
    return out


def diagnostico(ao_vivo: Path = AO_VIVO, linhas: int = 30, sessoes: list[str] | None = None, db: Path = DB) -> str:
    texto = _diagnostico(ao_vivo, linhas, sessoes, db)
    nome = _nome_do_piloto()
    if len(nome) >= 2:
        texto = re.sub(rf"\b{re.escape(nome)}\b", "<nome>", texto, flags=re.I)
    return texto


def _nome_do_piloto() -> str:
    try:
        from radiochefe.panel.configuracoes import Configuracoes

        return (Configuracoes().atuais().nome or "").strip()
    except Exception:  # noqa: BLE001
        return ""


def _diagnostico(ao_vivo: Path, linhas: int, sessoes: list[str] | None, db: Path) -> str:
    partes = _cabecalho()
    escolhidas = list(dict.fromkeys(s for s in (sessoes or []) if isinstance(s, str)))[:MAX_CORRIDAS]
    if escolhidas:
        orcamento = (DIAG_MAX - 300) // len(escolhidas)
        registros = _ao_vivo(ao_vivo)
        for sid in escolhidas:
            partes.append("")
            partes.append(_bloco_corrida(sid, db, registros, orcamento))
        return "\n".join(partes)
    for d in _ao_vivo(ao_vivo)[-linhas:]:
        partes.append(limpar(f"{str(d.get('hora', ''))[11:19]} {d.get('tipo')}: {str(d.get('texto', ''))[:120]}"))
    return "\n".join(partes)


def _mmss(t: float) -> str:
    t = max(int(t or 0), 0)
    return f"{t // 60:02d}:{t % 60:02d}"


def _bloco_corrida(sid: str, db: Path, registros: list[dict], orcamento: int) -> str:
    try:
        con = sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True)
    except sqlite3.Error:
        return f"== corrida {sid[:8]}: banco indisponível"
    try:
        s = con.execute("SELECT pista, tipo, inicio, fim, carro, classe, largada, chegada, carros, voltas, melhor_volta, "
                        "abandono, punicao_s, multiclasse FROM sessoes WHERE id = ?", (sid,)).fetchone()
        if not s:
            return f"== corrida {sid[:8]}: não encontrada"
        falas = con.execute("SELECT t, chave, texto FROM falas WHERE sessao = ? ORDER BY t", (sid,)).fetchall()
        eventos = con.execute("SELECT t, volta, tipo, detalhe FROM eventos WHERE sessao = ? ORDER BY t", (sid,)).fetchall()
    except sqlite3.Error as e:
        return f"== corrida {sid[:8]}: erro no banco ({e})"
    finally:
        con.close()
    pista, tipo, inicio, fim, carro, classe, larg, cheg, carros, voltas, melhor, aband, pun, multi = s
    cab = (f"== {pista} · {tipo} · {str(inicio or '')[:16].replace('T', ' ')} até {str(fim or '')[11:16]} · {carro or '?'}"
           f"{f' ({classe})' if classe else ''} · largou P{larg or '?'} chegou P{cheg or '?'} de {carros or '?'}"
           f" · {voltas or 0} voltas{' · multiclasse' if multi else ''}{' · abandonou' if aband else ''}"
           f"{f' · punição {pun:.0f}s' if pun else ''} · id {sid[:8]}")
    linhas = [f"{_mmss(t)} V{v} {tp}{(' ' + d[:80]) if d else ''}" for t, v, tp, d in eventos if tp != "trecho"]
    linhas += [f"{_mmss(t)} [{chave}] {texto[:110]}" for t, chave, texto in falas]
    try:
        ini, fi = datetime.fromisoformat(inicio), datetime.fromisoformat(fim or inicio)
        for d in registros:
            texto = str(d.get("texto", ""))
            if not (d.get("tipo") == "entendeu" or (d.get("tipo") == "ouviu" and _CHAMADA.match(texto))):
                continue
            h = datetime.fromisoformat(str(d.get("hora")))
            if ini <= h <= fi:
                linhas.append(f"{_mmss((h - ini).total_seconds())} {d.get('tipo')}: {texto[:80]}")
    except (TypeError, ValueError):
        pass
    linhas.sort()
    total = len(linhas)
    corpo = [limpar(x) for x in linhas]
    tamanho = sum(len(x) + 1 for x in corpo)
    if corpo and len(cab) + tamanho > orcamento:
        cabem = max(int(len(corpo) * (orcamento - len(cab) - 40) / tamanho), 1)
        corpo = [corpo[int(i * len(corpo) / cabem)] for i in range(cabem)]
        while corpo and len(cab) + sum(len(x) + 1 for x in corpo) > orcamento:
            corpo.pop()
    if len(corpo) < total:
        cab += f" · {len(corpo)} de {total} linhas"
    return "\n".join([cab, *corpo])


def corridas_recentes(db: Path = DB, limite: int = 30) -> list[dict]:
    try:
        con = sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True)
        try:
            rows = con.execute("SELECT s.id, s.pista, s.tipo, s.inicio, s.carro, s.chegada, s.carros, "
                               "(SELECT COUNT(*) FROM falas f WHERE f.sessao = s.id) FROM sessoes s "
                               "ORDER BY s.inicio DESC LIMIT ?", (limite,)).fetchall()
        finally:
            con.close()
    except sqlite3.Error:
        return []
    return [{"id": r[0], "pista": r[1], "tipo": r[2], "inicio": r[3], "carro": r[4], "chegada": r[5], "carros": r[6],
             "falas": r[7]} for r in rows]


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


def imagens_validas(imagens) -> list[dict]:
    out = []
    for im in imagens if isinstance(imagens, list) else []:
        if len(out) >= IMAGENS_MAX or not isinstance(im, dict):
            break
        tipo, dados = im.get("tipo"), im.get("dados")
        if tipo not in _ASSINATURA or not isinstance(dados, str) or not 0 < len(dados) <= IMAGEM_B64_MAX:
            continue
        try:
            inicio = base64.b64decode(dados[:24], validate=True)
            base64.b64decode(dados, validate=True)
        except (binascii.Error, ValueError):
            continue
        if inicio.startswith(_ASSINATURA[tipo]):
            out.append({"tipo": tipo, "dados": dados})
    return out


def salvar_local(tipo: str, mensagem: str, contato: str, diag: str, pasta: Path | None = None,
                 enviado: bool | None = None, imagens: list[dict] | None = None) -> Path:
    pasta = pasta or PASTA
    pasta.mkdir(parents=True, exist_ok=True)
    tipo = tipo if tipo in TIPOS else "outro"
    arq = pasta / f"{datetime.now():%Y-%m-%d_%H%M%S_%f}_{tipo}.json"
    dados = {"quando": datetime.now().isoformat(timespec="seconds"), "tipo": tipo, "mensagem": mensagem,
             "contato": contato, "diagnostico": diag, "versao": __version__, "idioma": idioma.atual()}
    if enviado is not None:
        dados["enviado"] = enviado
    if imagens:
        dados["imagens"] = imagens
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
    pacote = {"tipo": d.get("tipo", "outro"), "mensagem": str(d.get("mensagem", ""))[:MSG_MAX],
              "contato": str(d.get("contato", ""))[:200], "versao": str(d.get("versao", __version__))[:40],
              "diagnostico": str(d.get("diagnostico", ""))[:DIAG_MAX], "idioma": str(d.get("idioma", ""))[:10]}
    imagens = imagens_validas(d.get("imagens"))
    if imagens:
        pacote["imagens"] = imagens
    return pacote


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


def enviar(tipo: str, mensagem: str, contato: str = "", com_diagnostico: bool = True,
           sessoes: list[str] | None = None, ao_vivo: Path = AO_VIVO, db: Path = DB, imagens=None) -> dict:
    mensagem = (mensagem or "").strip()[:MSG_MAX]
    if len(mensagem) < 5:
        return {"ok": False, "erro": idioma.L("Escreva um pouco mais sobre o que aconteceu.",
                                              "Please write a bit more about what happened.")}
    diag = diagnostico(ao_vivo, sessoes=sessoes, db=db)[:DIAG_MAX] if com_diagnostico else ""
    contato = (contato or "").strip()[:200]
    imagens = imagens_validas(imagens)
    if not configurado():
        arq = salvar_local(tipo, mensagem, contato, diag, imagens=imagens)
        return {"ok": True, "enviado": False, "arquivo": str(arq)}
    arq = salvar_local(tipo, mensagem, contato, diag, enviado=False, imagens=imagens)
    try:
        numero = _mandar(arq)
    except FalhaEnvio as e:
        return {"ok": True, "enviado": False, "falhou": True, "erro": _texto_falha(e.motivo), "arquivo": str(arq),
                "pendentes": len(pendentes())}
    resto = enviar_pendentes()
    return {"ok": True, "enviado": True, "numero": numero, "arquivo": str(arq),
            "reenviados": resto["enviados"], "pendentes": resto["pendentes"]}
