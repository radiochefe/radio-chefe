from __future__ import annotations

import logging
from pathlib import Path

import yaml

from radiochefe import idioma
from radiochefe.core.arquivo import gravar_inteiro
from radiochefe.speech_in.commands import CommandSet, _sem_lugares, normalize

log = logging.getLogger(__name__)

TITULOS: dict[str, tuple[str, str]] = {
    "combustivel": ("Combustível", "Combustível e box"),
    "estrategia": ("Estratégia", "Combustível e box"),
    "economizar": ("Quanto falta economizar", "Combustível e box"),
    "parar_agora": ("Se eu parar agora", "Combustível e box"),
    "opcoes_estrategia": ("Opções de estratégia", "Combustível e box"),
    "posicao_virtual": ("Posição virtual", "Combustível e box"),
    "tempo": ("Quanto falta", "Corrida"),
    "visao_geral": ("Visão geral", "Corrida"),
    "regras": ("Regras da sessão", "Corrida"),
    "track_limits": ("Limite de pista", "Corrida"),
    "campeonato": ("Campeonato", "Corrida"),
    "clima": ("Clima e temperatura da pista", "Clima e pista"),
    "volta_guiada": ("Volta guiada (nomes das curvas)", "Clima e pista"),
    "tempo_volta": ("Tempo de volta", "Tempos e ritmo"),
    "ritmo": ("Ritmo", "Tempos e ritmo"),
    "volta_perfeita": ("Volta perfeita", "Tempos e ritmo"),
    "consistencia": ("Consistência", "Tempos e ritmo"),
    "melhorar": ("Onde posso melhorar", "Tempos e ritmo"),
    "dano": ("Dano", "Carro e pneus"),
    "pneus": ("Pneus", "Carro e pneus"),
    "freios": ("Freios", "Carro e pneus"),
    "pressao": ("Pressão dos pneus", "Carro e pneus"),
    "acerto": ("Acerto do carro (cambagem e pressão)", "Carro e pneus"),
    "classe_frente": ("Carro da frente", "Rivais"),
    "classe_tras": ("Carro de trás", "Rivais"),
    "rival_frente": ("Rival à frente", "Rivais"),
    "rival_tras": ("Rival atrás", "Rivais"),
    "rivais_pararam": ("Rivais já pararam", "Rivais"),
    "rivais_pararam_frente": ("Rivais à frente já pararam", "Rivais"),
    "rivais_pararam_tras": ("Rivais atrás já pararam", "Rivais"),
    "lider": ("Líder", "Rivais"),
    "piloto_info": ("Informações de um piloto", "Rivais"),
    "repete": ("Repetir a última fala", "Controle do rádio"),
    "parar_fala": ("Parar de falar", "Controle do rádio"),
    "volume_mais": ("Volume mais alto", "Controle do rádio"),
    "volume_menos": ("Volume mais baixo", "Controle do rádio"),
    "nivel_silencio": ("Silêncio (só o urgente)", "Controle do rádio"),
    "nivel_necessario": ("Essencial", "Controle do rádio"),
    "nivel_normal": ("Normal", "Controle do rádio"),
    "nivel_fala_mais": ("Detalhado", "Controle do rádio"),
}
TITULOS_EN: dict[str, str] = {
    "combustivel": "Fuel", "estrategia": "Strategy",
    "economizar": "Fuel left to save", "parar_agora": "If I stop now", "opcoes_estrategia": "Strategy options",
    "posicao_virtual": "Virtual position", "tempo": "Time left", "visao_geral": "Overview", "regras": "Session rules",
    "track_limits": "Track limits", "clima": "Weather and track temperature", "volta_guiada": "Guided lap (corner names)",
    "tempo_volta": "Lap time", "ritmo": "Pace", "volta_perfeita": "Perfect lap", "consistencia": "Consistency",
    "melhorar": "Where can I improve", "dano": "Damage", "pneus": "Tyres", "freios": "Brakes",
    "pressao": "Tyre pressures", "acerto": "Car setup (camber and pressure)",
    "classe_frente": "Car ahead", "classe_tras": "Car behind", "rival_frente": "Rival ahead",
    "rival_tras": "Rival behind", "rivais_pararam": "Have the rivals pitted", "lider": "Leader",
    "piloto_info": "Info on a driver", "campeonato": "Championship", "rivais_pararam_frente": "Have the rivals ahead pitted",
    "rivais_pararam_tras": "Have the rivals behind pitted",
    "repete": "Repeat the last message", "parar_fala": "Stop talking", "volume_mais": "Volume up",
    "volume_menos": "Volume down", "nivel_silencio": "Silence (urgent only)", "nivel_necessario": "Essential",
    "nivel_normal": "Normal", "nivel_fala_mais": "Detailed",
}
GRUPOS_EN = {"Combustível e box": "Fuel and pit", "Corrida": "Race", "Clima e pista": "Weather and track",
             "Tempos e ritmo": "Times and pace", "Carro e pneus": "Car and tyres", "Rivais": "Rivals",
             "Controle do rádio": "Radio control", "Outros": "Other"}
GRUPOS = ["Combustível e box", "Corrida", "Clima e pista", "Tempos e ritmo", "Carro e pneus", "Rivais", "Controle do rádio",
          "Outros"]

_vocab: dict = {}


def _knows_word():
    lingua = idioma.atual()
    if lingua not in _vocab:
        try:
            from radiochefe.speech_in.recognizer import Recognizer

            _vocab[lingua] = Recognizer(["[unk]"]).knows_word
        except Exception as e:  # noqa: BLE001 - sem o modelo de voz, só não confere as palavras
            log.warning("Sem o reconhecedor para conferir as palavras: %s", e)
            _vocab[lingua] = False
    return _vocab[lingua] or None


def titulo(nome: str) -> str:
    if idioma.ingles() and nome in TITULOS_EN:
        return TITULOS_EN[nome]
    return TITULOS.get(nome, (nome.replace("_", " ").capitalize(), "Outros"))[0]


def grupo(nome: str) -> str:
    g = TITULOS.get(nome, ("", "Outros"))[1]
    return GRUPOS_EN.get(g, g) if idioma.ingles() else g


def _chave(frase: str) -> str:
    f = frase.replace("{litros}", "{n}")
    if "{piloto}" in f:
        pre, _, post = f.partition("{piloto}")
        return f"{normalize(pre)}|{{piloto}}|{normalize(post)}"
    if "{n}" in f:
        pre, _, post = f.partition("{n}")
        return f"{normalize(pre)}|{{n}}|{normalize(post)}"
    return normalize(f)


class Comandos:
    def __init__(self, padrao: Path | None = None, usuario: Path | None = None, knows_word=None) -> None:
        self._padrao_fixo = padrao
        self._usuario_fixo = usuario
        self._knows = knows_word

    def _yaml(self, path: Path) -> dict:
        if not path.exists():
            return {}
        try:
            return yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        except yaml.YAMLError:
            return {}

    @property
    def padrao(self) -> Path:
        return self._padrao_fixo or idioma.arquivo_comandos()

    @property
    def usuario(self) -> Path:
        return self._usuario_fixo or idioma.arquivo_comandos_usuario()

    def _padrao(self) -> dict[str, dict]:
        return self._yaml(self.padrao).get("comandos") or {}

    def _meus(self) -> dict[str, dict]:
        return self._yaml(self.usuario).get("comandos") or {}

    def efetivos(self) -> dict[str, list[str]]:
        cs = CommandSet(self.padrao, self.usuario)
        return {n: list(c.phrases) for n, c in cs.commands.items()}

    def listar(self) -> dict:
        padrao, meus, efe = self._padrao(), self._meus(), self.efetivos()
        cs = CommandSet(self.padrao, self.usuario)
        out = []
        for nome, frases in efe.items():
            spec = padrao.get(nome) or {}
            out.append({
                "nome": nome, "titulo": titulo(nome), "grupo": grupo(nome),
                "descricao": str(spec.get("descricao") or cs.commands[nome].description),
                "exemplo": str(spec.get("exemplo") or ""),
                "frases": frases, "padrao": [str(f) for f in spec.get("frases") or []],
                "editado": nome in meus and "frases" in (meus.get(nome) or {}),
                "sempre_ativo": cs.commands[nome].always_on,
            })
        grupos = [GRUPOS_EN[g] for g in GRUPOS] if idioma.ingles() else GRUPOS
        ordem = {g: i for i, g in enumerate(grupos)}
        out.sort(key=lambda c: (ordem.get(c["grupo"], 99), c["titulo"]))
        return {"ativacao": cs.wake, "comandos": out, "grupos": grupos}

    def verificar(self, nome: str, frase: str, ignorar: list | None = None) -> dict:
        frase = " ".join(str(frase).split())
        erros: list[str] = []
        avisos: list[str] = []
        conflito = None
        if not frase:
            return {"ok": False, "erros": [idioma.L("Escreva a frase.", "Type the phrase.")], "avisos": [], "conflito": None,
                    "frase": frase}
        efe = self.efetivos()
        tirar = {(c, _chave(f)) for c, f in (ignorar or [])}
        chave = _chave(frase)
        if normalize(frase).startswith("radio"):
            erros.append(idioma.L("Não pode começar com “rádio”: confunde com a chamada “Rádio Chefe”.",
                                  "It can't start with “radio”: it gets confused with the “Radio Chef” call."))
        if frase.count("{n}") + frase.count("{litros}") > 1:
            erros.append(idioma.L("Só um número por frase ({n}).", "Only one number per phrase ({n})."))
        if any(_chave(f) == chave for f in efe.get(nome, [])):
            erros.append(idioma.L("Essa frase já está neste comando.", "This phrase is already in this command."))
        knows = self._knows if self._knows is not None else _knows_word()
        if knows is not None:
            palavras = [w for w in _sem_lugares(frase).lower().split() if w]
            desconhecidas = [w for w in palavras if not knows(w)]
            if desconhecidas:
                lista = ", ".join(f"“{w}”" for w in desconhecidas)
                erros.append(idioma.L(f"O reconhecedor de voz não conhece: {lista}. Ele nunca entenderia essa frase; "
                                      "tente outra palavra.", f"The voice recognizer doesn't know: {lista}. It would "
                                      "never understand this phrase; try another word."))
        for outro, frases in efe.items():
            if outro == nome:
                continue
            for f in frases:
                if (outro, _chave(f)) in tirar:
                    continue
                k = _chave(f)
                if k == chave:
                    conflito = {"comando": outro, "titulo": titulo(outro), "frase": f}
                elif "{" not in k and "{" not in chave:
                    if f" {chave} " in f" {k} ":
                        avisos.append(idioma.L(
                            f"“{frase}” também aparece dentro de “{f}” ({titulo(outro)}). "
                            f"Quando você falar “{f}”, vale {titulo(outro)}: a frase mais longa ganha.",
                            f"“{frase}” also appears inside “{f}” ({titulo(outro)}). "
                            f"When you say “{f}”, {titulo(outro)} wins: the longest phrase wins."))
                    elif f" {k} " in f" {chave} ":
                        avisos.append(idioma.L(
                            f"“{f}” ({titulo(outro)}) está dentro de “{frase}”. Falando a frase toda, "
                            f"vale este comando; falando só “{f}”, vale {titulo(outro)}.",
                            f"“{f}” ({titulo(outro)}) is inside “{frase}”. Saying the whole phrase triggers "
                            f"this command; saying just “{f}” triggers {titulo(outro)}."))
        return {"ok": not erros and conflito is None, "erros": erros, "avisos": avisos[:3], "conflito": conflito,
                "frase": frase}

    def testar(self, texto: str) -> dict:
        cs = CommandSet(self.padrao, self.usuario)
        t = texto if cs.has_wake(texto) else f"{cs.wake[0]} {texto}"
        intent = cs.match(t)
        if intent is None:
            return {"comando": None}
        return {"comando": intent.name, "titulo": titulo(intent.name), "numero": intent.number}

    def salvar(self, mudancas: dict[str, list[str]]) -> dict:
        efe = self.efetivos()
        novo = {**efe, **{n: [" ".join(str(f).split()) for f in fs if str(f).strip()] for n, fs in mudancas.items()}}
        dono: dict[str, str] = {}
        for nome, frases in novo.items():
            for f in frases:
                k = _chave(f)
                if k in dono and dono[k] != nome:
                    return {"ok": False, "erro": idioma.L(f"“{f}” ficaria em {titulo(dono[k])} e em {titulo(nome)}.",
                                                          f"“{f}” would be in {titulo(dono[k])} and in {titulo(nome)}.")}
                dono[k] = nome
        for nome in mudancas:
            if nome not in efe:
                return {"ok": False, "erro": idioma.L(f"Comando desconhecido: {nome}", f"Unknown command: {nome}")}
            if not novo[nome]:
                return {"ok": False, "erro": idioma.L(f"{titulo(nome)} precisa de pelo menos uma frase.",
                                                      f"{titulo(nome)} needs at least one phrase.")}
        padrao = self._padrao()
        dados = self._yaml(self.usuario)
        meus = dados.setdefault("comandos", {}) or {}
        dados["comandos"] = meus
        for nome in mudancas:
            igual = [str(f) for f in (padrao.get(nome) or {}).get("frases") or []] == novo[nome]
            if igual:
                meus.pop(nome, None)
            else:
                meus.setdefault(nome, {})["frases"] = novo[nome]
        self._gravar(dados)
        return {"ok": True}

    def restaurar(self, nome: str | None = None) -> dict:
        dados = self._yaml(self.usuario)
        meus = dados.get("comandos") or {}
        if nome is None:
            meus = {}
        else:
            meus.pop(nome, None)
        dados["comandos"] = meus
        self._gravar(dados)
        return {"ok": True}

    def _gravar(self, dados: dict) -> None:
        if not dados.get("comandos"):
            dados.pop("comandos", None)
        cab = ("# Suas mudanças nos comandos de voz (feitas pelo painel). Valem por cima de\n"
               "# voice/commands.pt-BR.yaml. Para voltar ao padrão: Restaurar, na tela Comandos.\n")
        corpo = yaml.safe_dump(dados, allow_unicode=True, sort_keys=False, width=110) if dados else ""
        gravar_inteiro(self.usuario, cab + corpo)
