from __future__ import annotations

import re
from typing import Any

_NUM = {"um": 1, "uma": 1, "one": 1, "dois": 2, "duas": 2, "two": 2, "tres": 3, "three": 3, "quatro": 4, "four": 4, "cinco": 5,
        "five": 5, "seis": 6, "six": 6, "sete": 7, "seven": 7, "oito": 8, "eight": 8, "nove": 9, "nine": 9, "dez": 10, "ten": 10,
        "onze": 11, "eleven": 11, "doze": 12, "twelve": 12, "quinze": 15, "fifteen": 15, "vinte": 20, "twenty": 20}
_N = r"(\d{1,2}|" + "|".join(_NUM) + r")(?: ?\(\w+\))?"
_NAO = r"\b(?:nao|sem|nenhum\w*|ninguem|no|not|without|never|nem)\b"
_EQUIPE = r"\bequipes?\b|\bteams?\b|construt|constructor|manufact"
_VMR = r"volta mais rapida|melhor volta|\bvmr\b|fastest (?:race )?lap|best (?:race )?lap"
_QUALI = (r"\bqualif\w*|\bqual[iy]\b|\bclassificatori[oa]s?\b|\bq[123]\b|tomada de tempos?|\bno grid\b|\b(?:do|on the) grid\b|"
          r"grid de largada|starting grid|sessao de classificacao|treino de classificacao")
_SEGUIDA = r"(?<![\d.,])\d{1,2}(?:[.,]5)?(?:\s*(?:[-–/,;]|\be\b|\band\b)\s*\d{1,2}(?:[.,]5)?){1,14}(?![\d%]|[.,]\d)"


def _n(t: str) -> int:
    return int(t) if t.isdigit() else _NUM.get(t, 0)


def _pt(t: str) -> float:
    return float(t.replace(",", "."))


def _pares(f: str) -> list[float]:
    ordem = r"(\d{1,2}) ?(?:º|ª|°|o\b|a\b|st\b|nd\b|rd\b|th\b)"
    pts = r"(\d{1,2}(?:[.,]5)?)"
    depois = re.findall(rf"{pts} ?(?:pontos?|pts?|points?)? ?(?:para|pro|ao|for|to)(?: o| a| the)? {ordem}", f)
    antes = re.findall(rf"{ordem}(?: (?:lugar|colocado|place|do grid|no grid|on the grid|na quali\w*))?[\s:=.–-]*{pts}"
                       r"(?! ?(?:º|ª|°|o\b|a\b|st\b|nd\b|rd\b|th\b|[.,]?\d|%))", f)
    por = {int(p): _pt(v) for v, p in depois} if len(depois) >= len(antes) else {int(p): _pt(v) for p, v in antes}
    da_pole = rf"\bpole(?:[ -]position)?[\s:=–-]*{pts} ?(?:pontos?|pts?|points?)\b|" \
              rf"{pts} (?:pontos?|pts?|points?) (?:para|pela|for)(?: a| the)? pole"
    if 1 not in por and (m := re.search(da_pole, f)):
        por[1] = _pt(m[1] or m[2])
    return [por[k] for k in sorted(por)] if len(por) >= 2 and sorted(por) == list(range(1, len(por) + 1)) else []


def _serve(pontos: list[float]) -> bool:
    return len(pontos) >= 2 and pontos[0] > 0 and all(a >= b for a, b in zip(pontos, pontos[1:], strict=False))


def _sobre_a_quali(f: str) -> bool:
    if re.search(_EQUIPE, f) or re.search(r"\bminutos?\b|\bminutes?\b|\d ?min\b|\bpneus?\b|\btyres?\b|eliminad|\d ?:\d\d", f):
        return False
    if re.search(_QUALI, f):
        return True
    return bool(re.match(r"\W*(?:pontos? (?:da|na) |pontuacao (?:da|na) )?classificacao\s*[:=–-]", f))


def quali(texto: str, limpo: str) -> tuple[list[float], str]:
    linhas, simples = texto.split("\n"), limpo.split("\n")
    if len(linhas) != len(simples):
        return [], texto
    for i, f in enumerate(simples):
        if not _sobre_a_quali(f):
            continue
        fala = re.search(r"\bpont|\bpoints?\b|\bpts\b|\bbonus\b|\bscor", f) \
            or re.match(r"\W*(?:classificacao|qual[iy]\w*)\s*[:=–-]", f)
        if not fala or re.search(r"\b(?:corrida|prova|race|sprint|bateria)s?\b", f):
            continue
        corte = re.search(_SEGUIDA, f)
        nums = [_pt(x) for x in re.findall(r"\d{1,2}(?:[.,]5)?", corte[0])] if corte and not re.search(r"\d ?[º°ª]", f) else []
        if _serve(pares := _pares(f)) or _serve(nums):
            return pares if _serve(pares) else nums, "\n".join([*linhas[:i], *linhas[i + 1:]])
        fim = i + 1
        while fim < len(simples) and re.match(r"\W*(?:p ?)?\d{1,2} ?(?:[º°ª]|o\b|st\b|nd\b|rd\b|th\b|lugar|-|:)", simples[fim]):
            fim += 1
        p = _pares(", ".join(simples[i + 1:fim])) if not re.search(r"\d", f) and fim - i > 2 else []
        if _serve(p) and len(p) == fim - i - 1:
            return p, "\n".join([*linhas[:i], *linhas[fim:]])
    return [], texto


def _contam(frases: list[str]) -> tuple[int, bool]:
    o_que = (r"(resultados?(?: de (?:corridas?|provas?))?|etapas?|corridas?|provas?|baterias?|pontuacoes|results?|scores?|"
             r"rounds?|races?)")
    vale = (r"\bcont[ae]|\bval\w+|consider|\bsom[ae]|\bsoma\w*|aproveit|\bcount|\bsum|\badd|\btotal|computad|classificacao final|"
            r"melhores\b.*(?:campeonato|classificacao|cada piloto)")
    for f in frases:
        if re.search(_EQUIPE, f) or re.search(_NAO + r"[^,]{0,20}\bmelhores", f):
            continue
        m = re.search(rf"\b{_N} melhores {o_que}\b|\bmelhores {_N} {o_que}\b|\bbest {_N} {o_que}\b|\b{_N} best {o_que}\b", f)
        if m and re.search(vale, f):
            g = [x for x in m.groups() if x]
            if 2 <= (n := _n(g[0])) <= 60:
                return n, bool(re.search(r"corrida|prova|bateria|race", g[1]))
    return 0, False


def _volta_top(frases: list[str]) -> int | None:
    for i, f in enumerate(frases):
        if not re.search(_VMR, f):
            continue
        depois = frases[i + 1] if i + 1 < len(frases) else ""
        if re.match(r"\W*(?:somente|apenas|desde que|so\b|only|as long as|provided|"
                    r"(?:para|to) (?:receber|ganhar|pontuar|score))", depois):
            f = f"{f} {depois}"
        if m := re.search(rf"\btop[ -]?{_N}\b|\b{_N} primeir[oa]s\b|\bprimeir[oa]s {_N}\b|\bfirst {_N}\b|"
                          r"\bate (?:o |a )?(\d{1,2}) ?[ºª°o] (?:lugar|posicao|colocad)|"
                          r"\b(\d{1,2})(?:st|nd|rd|th) or (?:better|higher)|"
                          r"\bzona de ponto|\bpoints[ -](?:scoring|paying) position|\bin the points\b|\bposicao pontuavel", f):
            g = next((x for x in m.groups() if x), "")
            return _n(g) if g else 0
    return None


def _participacao(frases: list[str]) -> tuple[float, str] | None:
    v = rf"{_N} (?:participation )?(?:pontos?|points?|pts?)\b"
    for f in frases:
        if re.search(_EQUIPE, f) or re.search(r"\d ?%|minim|maxim|perd|penal|puni|convidad|licen", f):
            continue
        resto = re.search(r"\bdemais\b|\boutros (?:pilotos|colocados)|\btodos os outros|\ball (?:the )?other|"
                          r"\bremaining (?:drivers|finish)|\brestantes\b|\beveryone else\b|"
                          r"\bfora d(?:o|a) (?:top|zona|tabela)", f)
        todos = re.search(r"\b(?:ponto|point)s? (?:extra |bonus )?(?:de|por|pela|for) "
                          r"(?:participa|presenca|comparec|largar|attend|start)|"
                          r"\bparticipation points?|\bpontuacao de participacao|"
                          r"\b(?:por|pela|for) (?:participa\w+|presenca|attend\w*)", f)
        completa = re.search(r"\b(?:todos?|quem|cada piloto|qualquer piloto|every|all|any)\b[^,]{0,40}?"
                             r"(?:complet|termin|cruz|finish)\w*|\bpor (?:completar|terminar)\b|\bfor finishing\b", f)
        outro = _VMR + r"|\bpole\b|\blider|\bled?\b|incident|limp|clean"
        if not (resto or todos or completa) or re.search(_NAO, f) or re.search(outro, f):
            continue
        m = re.search(v, f)
        if m or todos and re.search(r"\bponto de participacao|participation point\b", f):
            if len(re.findall(r"\d+ ?(?:pontos?|points?|pts?)\b", f)) > 1:
                continue
            quem = "resto" if resto else "completou" if completa else "todos"
            return float(_n(m[1]) if m else 1), quem
    return None


def _convidado(frases: list[str]) -> bool | None:
    quem = r"\bconvidad[oa]s?\b|\bwild[ -]?cards?\b|\bguests?\b|\binvited (?:driver|car|entr)"
    for i, f in enumerate(frases):
        if not (re.search(quem, f) and re.search(r"\bpont|\bpoints?\b|\bscor|\beligib|\belegiv", f)
                and re.search(_NAO + r"|ineligib|inelegiv", f)):
            continue
        perto = " ".join(frases[i:i + 3])
        passa = re.search(r"repassad|redistribu|herda\w*|\binherit|\bpromovid|\bsobem?\b|moved? up|"
                          r"next (?:eligible|driver|car|classified)|"
                          r"(?:piloto|carro) (?:seguinte|posterior)|proximo (?:piloto|colocado|classificado)|"
                          r"atribuid[ao]s? a outro|"
                          r"desconsiderad|ignored", perto)
        return bool(passa and not re.search(_NAO + r" (?:\w+ ){0,2}$", perto[max(0, passa.start() - 60):passa.start()]))
    return None


_CRITERIOS = (("etapas", r"\b(?:etapas|provas|corridas|rounds|races) "
                         r"(?:concluid|disputad|pontuad|completad|attended|entered|completed)|"
                         r"\b(?:maior|mais|most|higher)[^,;]{0,15}(?:presenca|participac|attendance|etapas\b)"),
              ("ultima", r"\b(?:ultima|final) (?:prova|etapa|corrida)\b|\b(?:last|final) (?:race|round|event)\b|"
                         r"\bresultado mais recente|most recent (?:result|race)"),
              ("segundos", r"segund[oa]s (?:\(2[ºo°]\) ?)?(?:lugares|colocac|posic)|\b2[ºo°]s? lugares|second[ -]place|"
                           r"colocacoes seguintes|"
                           r"assim (?:sucessivamente|por diante|consecutiv)|count-?back|and so on|sucessivamente"),
              ("podios", r"\bpodios?\b|\bpodiums?\b"), ("poles", r"\bpoles?\b"),
              ("voltas", r"voltas mais rapidas|melhor(?:es)? volta|fastest laps?"),
              ("vitorias", r"\bvitorias?\b|\bvence[ur]|primeiros lugares|\b1[ºo°]s? lugares|"
                           r"\bwins\b|\bvictories|first[ -]places?"))


def _desempate(limpo: str) -> list[str]:
    linhas = [x for x in limpo.split("\n") if x.strip()]
    melhor: list[str] = []
    for i, f in enumerate(linhas):
        if not re.search(r"\bdesempat|\bempat|\btie[ -]?break|\btied?\b|\bties\b", f) \
                or re.search(r"empat\w* (?:no|em|de) tempo|mesmo tempo|same (?:lap )?time|mesma sessao|\bvoto|\bvote", f):
            continue
        ordem: list[str] = []
        falhas = 0
        for j, g in enumerate(linhas[i:i + 24]):
            if re.search(r"mesma sessao|ordem de obtencao|\bq[12]\b|lap times?\b|nao pontua|\blastro|\bballast|\bkg\b", g) \
                    or j and re.search(rf"\b{_N} ?(?:pontos?|points?|pts?)\b", g):
                break
            corte = re.search(r"desempat|empat|\btie", g) if not j else None
            achados = [(m.start(), k) for k, r in _CRITERIOS for m in [re.search(r, g[corte.start():] if corte else g)] if m
                       and not (k == "ultima" and not re.search(r"melhor|resultado|posic|coloca|best|better|result|finish", g))]
            ordem += [k for _, k in sorted(achados)]
            falhas = 0 if achados or not j else falhas + 1
            if falhas > 2 or j and re.match(r"\W*(?:artigo|art\.|capitulo|article|section)\b", g) and not achados:
                break
        ordem = list(dict.fromkeys(ordem))
        junto = ordem.index("segundos") if "segundos" in ordem else 0
        if junto and ordem[junto - 1] == "vitorias":
            del ordem[junto - 1]
        ordem = ["posicoes" if k == "segundos" else k for k in ordem]
        if "posicoes" in ordem:
            corte_ = ordem.index("posicoes")
            ordem = [k for i, k in enumerate(ordem) if i <= corte_ or k not in ("vitorias", "podios")]
        if len(ordem) > len(melhor):
            melhor = ordem
    return melhor


AVISOS = {
    "hat_trick": r"hat[ -]?trick|grand (?:slam|chelem)|pole,? (?:vitoria|win)[^.]{0,20}(?:volta mais rapida|fastest lap)",
    "liderar": r"(?:\blidera\w*|\bled?\b|\bleading|\bleads?\b)[^.]{0,40}\b(?:voltas?|laps?)\b|"
               r"\bvoltas? (?:liderad|na lideranca)|\blaps? led\b",
    "limpa": r"(?:sem|zero|0|without|no) (?:incident|punic|penalid|penalt)|corrida limpa|clean race|fair ?play",
    "ganhou_posicoes": r"(?:mais|most|maior numero de) (?:\w+ ){0,2}?(?:posicoes (?:ganhas|conquistadas)|"
                       r"positions gained|ultrapassagens)|"
                       r"\b(?:ganhar|ganhou|recuperar) (?:o )?(?:mais|maior numero de) posicoes|hard charger"}
_BONUS = rf"\b{_N} (?:pontos?|points?|pts?)\b|\b(?:ponto|point|bonus)\b"


def _avisos(frases: list[str]) -> list[str]:
    out = []
    for f in frases:
        ponto = re.search(_BONUS, f) and not re.search(r"\b(?:licen|carteira|cnh|advert)", f)
        if ponto and not re.search(r"\bperde|\bdeduct|penalty points", f):
            out += [k for k, r in AVISOS.items() if re.search(r, f)]
        if re.search(r"(?:metade|50 ?%) d[oa]s? (?:pontos|pontuacao|tabela)|half (?:the )?points|\bmeia pontuacao", f):
            out.append("metade")
        if re.search(r"\bplay-?offs?\b|\bmata-mata\b", f) and not re.search(_NAO, f):
            out.append("playoff")
        if re.search(r"\b(?:falt\w+|ausen\w+|no[ -]?show|absen\w+|nao comparec\w+|w\.?o\.?)\b", f) \
                and re.search(rf"(?:perd\w+|descont\w+|menos|loses?|deduct\w*|minus|-) ?(?:de )?{_N} (?:pontos?|points?)", f):
            out.append("falta")
    return list(dict.fromkeys(out))


def sem_os_melhores(frases: list[str]) -> list[str]:
    return [f for f in frases if not _contam([f])[0] or re.search(r"\bpior|\bworst|\blowest", f)]


def sem_bonus_triplo(frases: list[str]) -> list[str]:
    return [f for f in frases if not re.search(AVISOS["hat_trick"], f)]


def extras_da_liga(limpo: str, frases: list[str], out: dict[str, Any], comprido: bool = False) -> None:
    n, corridas = _contam(frases)
    if n and not out.get("descartes"):
        out["contam"] = n
        out.pop("descartes", None)
        out.setdefault("dsq_descarta", True)
        if corridas and out.get("corridas_por_etapa", 1) > 1:
            out["descarte_corrida"] = True
    if out.get("melhor_volta") and (top := _volta_top(frases)) is not None:
        if top := top or len(out.get("pontos") or []):
            out["volta_top"] = top
    if not comprido and (p := _participacao(frases)):
        out["participacao"], out["participacao_quem"] = p
    if (c := _convidado(frases)) is not None:
        out["convidado_passa"] = c
    if ordem := _desempate(limpo):
        out["desempate"] = ordem
    if avisos := _avisos(frases):
        out["avisos"] = avisos
