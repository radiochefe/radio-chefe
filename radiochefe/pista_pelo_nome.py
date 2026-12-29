from __future__ import annotations

import re
import unicodedata
from difflib import SequenceMatcher

_OUTRO = re.compile(r"extern|outer|intern[ao]$|inner|histor|classic|alternat|curt[ao]|short|long[ao]?$|bugatti|nascar|moto"
                    r"|club|national|nacional|kart|bend|junior|indy$|oval|nordschleife|horas|semchicane|chicane|loop|revers|stadium|rally"
                    r"|19\d\d|200\d|201[0-5]|[123]00$")
_PEQUENA = frozenset(("chicane", "semchicane", "inner", "loop", "bend"))
_SOBRA = re.compile(r"201[6-9]|202\d|\d{1,2}|\d+(?:km|h|a|o|st|nd|rd|th)|1000|500|km|milhas|miles|gp|grande|grand|premio|prix"
                    r"|modern[ao]?|circuito?|autodromo|internacional|international|raceway|park|full|completa|etapa|round|rodada|stage|race|corrida"
                    r"|final|sprint|stock|rolex|de|do|da|dos|das|of|the|at|no|na|sem|without|em|com|with")
_APELIDOS = tuple((re.compile(rf"\b(?:{de})\b"), para) for de, para in (
    (r"(?:sem|no|without) (?:a |the )?chicanes?|nc", "semchicane"), (r"chicanes", "chicane"),
    (r"petit le mans", "road atlanta"), (r"campo grande", "campogrande"),
    (r"le mans circuit des 24 heures du mans|24 heures du mans|(?:circuito? )?(?:de )?la sarthe|le ?mans", "lemans"),
    (r"spa ?franco?r?champs|francorchamps|spa", "spa"),
    (r"red bull ring|a1 ring|zeltweg|spielberg", "spielberg"),
    (r"suzuka|kansai", "kansai"),
    (r"(?:monte|mount|mt) panorama|bathurst", "bathurst"),
    (r"monte ?carlo|azure(?: circuit)?|circuito? de monaco|monaco", "azure"),
    (r"jose carlos pace|interlagos|sao paulo", "interlagos"),
    (r"(?:barcelona )?(?:de )?catalun[yh]?[a]|montmelo|barcelona", "barcelona"),
    (r"enzo e dino ferrari|imola", "imola"),
    (r"autodromo nazionale(?: di)?(?: monza)?|monza", "monza"),
    (r"gilles villeneuve|montreal", "montreal"),
    (r"estoril|cascais", "cascais"),
    (r"mogi guacu|velo ?citta", "velocitta"),
    (r"vir|virginia", "virginia"),
    (r"daytona(?: international)?(?: speedway)?(?: sports? ?cars?(?: course)?| road course)?", "daytona"),
    (r"canadian tire motorsport|mosport", "mosport"),
    (r"nuerburgring|nurburg ?ring|nurburg", "nurburgring"), (r"hockenheim(?: ?ring)?", "hockenheim"),
    (r"mazda raceway|laguna seca", "lagunaseca")))
_PAISES = {p: pista for pista, nomes in {
    "spielberg": "austria austrian", "kansai": "japao japan japanese", "spa": "belgica belgium belgian",
    "monza": "italia italy italian", "interlagos": "brasil brazil brazilian brasileiro",
    "silverstone": "inglaterra england british britain inglesa grabretanha greatbritain reinounido",
    "barcelona": "espanha spain spanish", "istanbul": "turquia turkey turkish", "montreal": "canada canadian canadense",
    "imola": "sanmarino emilia emiliaromagna", "kyalami": "southafrica africasul southafrican",
    "": "alemanha germany german portugal portuguese eua usa australia australian"}.items() for p in nomes.split()}

_LUGARES = frozenset(para.replace(" ", "") for _, para in _APELIDOS) | frozenset(p for p in _PAISES.values() if p) | frozenset(
    """silverstone istanbul kyalami adelaide brandshatch donington oulton snetterton cadwell curitiba cascavel londrina guapore
    campogrande santacruzsul santacruz taruma velopark goiania brasilia jacarepagua salvador curvelo buskerud jerez sebring
    watkinsglen roadamerica roadatlanta longbeach indianapolis cordoba buenosaires termasriohondo interlagos""".split())


def e_pista(nome: str) -> bool:
    return bool(_lugar(_partes(nome)[0]))


def _lugar(base: str) -> str:
    if base in _LUGARES or len(base) < 5:
        return base if base in _LUGARES else ""
    nota, perto = max((SequenceMatcher(None, base, x, autojunk=False).ratio(), x) for x in _LUGARES)
    return perto if nota >= 0.88 else ""


_NOMES = {
    "lemans": "Le Mans", "spa": "Spa-Francorchamps", "azure": "Azure Circuit", "imola": "Ímola", "velocitta": "Velo Città",
    "nurburgring": "Nürburgring", "hockenheim": "Hockenheim", "lagunaseca": "Laguna Seca", "roadatlanta": "Road Atlanta",
    "roadamerica": "Road America", "brandshatch": "Brands Hatch", "oulton": "Oulton Park", "cadwell": "Cadwell Park",
    "donington": "Donington Park", "campogrande": "Campo Grande", "santacruzsul": "Santa Cruz do Sul",
    "santacruz": "Santa Cruz do Sul", "taruma": "Tarumã", "goiania": "Goiânia", "brasilia": "Brasília",
    "jacarepagua": "Jacarepaguá", "guapore": "Guaporé", "watkinsglen": "Watkins Glen", "longbeach": "Long Beach",
    "indianapolis": "Indianápolis", "cordoba": "Córdoba", "buenosaires": "Buenos Aires",
    "termasriohondo": "Termas de Río Hondo", "virginia": "Virginia"}
_PROVA = re.compile(r"\d|\b(?:horas?|hours?|milhas|miles|petit"
                    r"|final|finale|sprint|endurance|rolex|corrida|race|etapa|round)\b|[•|(]", re.I)


def nome_certo(nome: str) -> str:
    nome = " ".join((nome or "").split())
    base, outro = _partes(nome)
    if len(base) < 3 or outro or _PROVA.search(nome):
        return nome
    if not (base := _lugar(base)):
        return nome
    return _NOMES.get(base) or base.capitalize()


def _partes(nome: str) -> tuple[str, frozenset[str]]:
    t = "".join(c for c in unicodedata.normalize("NFKD", nome or "") if not unicodedata.combining(c)).lower()
    t = " ".join(re.findall(r"[a-z0-9]+", t))
    t = re.sub(r"\b\d+ ?(?:h|hrs?|horas|hours|hour|heures)\b", "horas", t) if "heures du mans" not in t else t
    for de, para in _APELIDOS:
        t = de.sub(para, t)
    palavras = list(dict.fromkeys(t.split()))
    outro = {p for p in palavras if _OUTRO.match(p)}
    outro -= {"horas"}
    if "horas" in palavras and "nurburgring" in palavras:
        outro |= {"horas", "nordschleife"}
    resto = [p for p in palavras if p not in outro and p != "horas" and not _SOBRA.fullmatch(p)]
    sem_pais = [p for p in resto if p not in _PAISES]
    base = "".join(sem_pais)
    if not base or "".join(resto) in _PAISES:
        base = _PAISES.get("".join(resto), "")
    return base, frozenset(outro)


def mesma_pista(nome: str, pistas: list[tuple[str, str]], desenho: bool = False) -> str | None:
    base, outro = _partes(nome)
    if len(base) < 3:
        return None
    todas = [(pid, *_partes(dela)) for pid, dela in pistas]
    for serve in (lambda o: o == outro, lambda o: not outro and o <= _PEQUENA,
                  lambda o: desenho and outro | o <= {"chicane", "semchicane"}):
        melhor, nota = None, 0.86
        for pid, b, o in todas:
            if serve(o) and (n := 1.0 if b == base else SequenceMatcher(None, base, b, autojunk=False).ratio()) > nota:
                melhor, nota = pid, n
        if melhor:
            return melhor
    return None
