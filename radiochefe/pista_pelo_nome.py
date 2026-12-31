from __future__ import annotations

import re
import unicodedata
from difflib import SequenceMatcher
from functools import lru_cache

_OUTRO = re.compile(r"extern|outer|intern[ao]$|inner|histor|classic|alternat|curt[ao]|short|long[ao]?$|bugatti|nascar|moto"
                    r"|club|national|nacional|kart|bend|junior|indy$|oval|nordschleife|horas|semchicane|chicane|loop|revers|stadium|rally"
                    r"|19\d\d|200\d|201[0-5]|[123]00$")
_PEQUENA = frozenset(("chicane", "semchicane", "inner", "loop", "bend"))
_SOBRA = re.compile(r"201[6-9]|202\d|\d{1,2}|\d+(?:km|h|a|o|st|nd|rd|th)|1000|500|km|milhas|miles|gp|grande|grand|premio|prix"
                    r"|modern[ao]?|circuito?|autodromo|internacional|international|raceway|park|full|completa|etapa|round|rodada|stage|race|corrida"
                    r"|final|sprint|stock|rolex|speedway|motorsports?|racetrack|street|rua|urbano|pista|oficial|de|do|da|dos|das|of|the|at|no|na|sem|without|em|com|with")
_APELIDOS = tuple((re.compile(rf"\b(?:{de})\b"), para) for de, para in (
    (r"(?:sem|no|without) (?:a |the )?chicanes?|nc", "semchicane"), (r"chicanes", "chicane"),
    (r"(?<=indianapolis) road course", ""),
    (r"(?:ayrton )?senna", "ayrtonsenna"), (r"(?:nelson )?piquet", "nelsonpiquet"),
    (r"rio grande do sul", "gauchas"), (r"porto alegre", "portoalegre"), (r"minas gerais", "minasgerais"),
    (r"mato grosso do sul", "campogrande"), (r"estados unidos|united states", "eua"),
    (r"(?:jose )?carlos pace|autodromo paulistano|interlagos|sao paulo", "interlagos"),
    (r"orlando moura|campo grande", "campogrande"),
    (r"mogi guacu|velo ?citt?a", "velocitta"),
    (r"santa cruz(?: do sul)?", "santacruzsul"), (r"zilmar beux|cascavel", "cascavel"), (r"pinhais|curitiba|aic", "curitiba"),
    (r"viamao|taruma", "taruma"), (r"(?:fueltech )?velopark|nova santa rita", "velopark"),
    (r"(?:dr )?nelson luiz barros?|vitacir paludo|guapore", "guapore"),
    (r"(?:circuito )?dos cristais|curvelo", "curvelo"),
    (r"(?:banco de brasilia|brb)(?: brasilia)?|emilio medici|distrito federal|brasilia", "brasilia"),
    (r"rio ?centro|rio de janeiro|(?:gp|autodromo|etapa) do rio|jacarepagua", "jacarepagua"),
    (r"centro administrativo da bahia|cab|salvador", "salvador"),
    (r"galeao(?: airport)?|aeroporto do galeao", "galeao"), (r"foz do iguacu|foz", "foz"),
    (r"(?:kartodromo )?(?:da )?granja viana|kgv", "granjaviana"),
    (r"(?:juan y )?oscar(?: alfredo)?(?: y juan)? galvez|buenos aires", "buenosaires"),
    (r"oscar cabalen|cabalen|alta gracia|cordoba", "cordoba"),
    (r"termas(?: de)?(?: rio)?(?: hondo)?|rio hondo|santiago del estero", "termasriohondo"),
    (r"yahuarcocha|ibarra", "ibarra"),
    (r"petit le mans|michelin raceway(?: road atlanta)?|braselton|road ?atlanta", "roadatlanta"),
    (r"elkhart lake|road ?america", "roadamerica"),
    (r"gilles villeneuve|(?:ile|ilha) notre dame|montreal", "montreal"),
    (r"canadian tire motorsports?(?: park)?|ctmp|bowmanville|mosport", "mosport"),
    (r"vir|virginia", "virginia"),
    (r"daytona(?: international)?(?: speedway)?(?: beach)?(?: sports? ?cars?(?: course)?| road course)?", "daytona"),
    (r"the brickyard|brickyard|indy 500|ims|indianapolis(?: motor)?(?: speedway)?", "indianapolis"),
    (r"(?:weathertech|mazda) raceway(?: laguna seca)?|monterey|laguna seca", "lagunaseca"),
    (r"watkins ?glen|the glen", "watkinsglen"),
    (r"long ?beach", "longbeach"), (r"tricky triangle|long pond|pocono", "pocono"),
    (r"auto ?club(?: speedway)?|california speedway|fontana", "fontana"),
    (r"world ?wide technology|wwtr?|(?:saint|st) louis|gateway(?: international)?", "gateway"),
    (r"burke lakefront(?: airport)?|cleveland", "cleveland"),
    (r"le mans circuit des 24 heures du mans|24 heures du mans|(?:circuito? )?(?:de )?la sarthe|le ?mans", "lemans"),
    (r"spa ?franco?r?champs|francorchamps|stavelot|spa", "spa"),
    (r"red bull ring|a1 ring|zeltweg|spielberg", "spielberg"), (r"o(?:e)?sterreichring", "spielberg historic"),
    (r"monte ?carlo|azure(?: circuit)?|circuito? de monaco|monaco", "azure"),
    (r"(?:barcelona )?(?:de )?catalun[yh]?[a]|montmelo|barcelona", "barcelona"),
    (r"(?:autodromo )?(?:internazionale )?enzo e dino ferrari|imola", "imola"),
    (r"autodromo nazionale(?: di)?(?: monza)?|templo da velocidade|temple of speed|monza", "monza"),
    (r"fernanda pires da silva|estoril|cascais", "cascais"),
    (r"angel nieto|jerez(?: de la frontera)?", "jerez"),
    (r"inferno verde|green hell|gruene hoelle|grune holle", "nurburgring nordschleife"),
    (r"nuerburgring|nurburg ?ring|nurburg", "nurburgring"), (r"hockenheim(?: ?ring)?", "hockenheim"),
    (r"hungaroring|budapeste?|mogyorod", "hungaroring"),
    (r"(?:intercity )?istanbul(?: park)?|tuzla", "istanbul"),
    (r"northamptonshire", "silverstone"), (r"fawkham|kent|brands ?hatch", "brandshatch"),
    (r"cheshire|little budworth|oulton(?: ?park)?", "oulton"),
    (r"norfolk", "snetterton"), (r"lincolnshire|cadwell(?: ?park)?", "cadwell"),
    (r"leicestershire|(?:castle )?donington(?: ?park)?", "donington"),
    (r"suzuka|kansai", "kansai"),
    (r"(?:monte|mount|mt) panorama|bathurst", "bathurst"),
    (r"victoria park|adelaide", "adelaide"), (r"midrand|joh?annesburgo?|joanesburgo|kyalami", "kyalami")))
_PAISES = {p: pista for pista, nomes in {
    "spielberg": "austria austrian", "kansai": "japao japan japanese", "spa": "belgica belgium belgian",
    "monza": "italia italy italian", "interlagos": "brasil brazil brazilian brasileiro",
    "silverstone": "inglaterra england british britain inglesa grabretanha greatbritain reinounido",
    "barcelona": "espanha spain spanish", "istanbul": "turquia turkey turkish", "montreal": "canada canadian canadense",
    "imola": "sanmarino emilia emiliaromagna", "kyalami": "southafrica africasul southafrican",
    "cascais": "portugal portuguese portugues", "hungaroring": "hungria hungary hungarian", "azure": "monegasco",
    "goiania": "goias", "salvador": "bahia", "curvelo": "minasgerais"}.items() for p in nomes.split()}
_VARIAS = {p: tuple(pistas.split()) for pistas, nomes in {
    "goiania londrina salvador": "ayrtonsenna", "brasilia jacarepagua": "nelsonpiquet",
    "curitiba londrina cascavel foz": "parana", "taruma velopark guapore santacruzsul": "gauchas",
    "taruma velopark": "portoalegre", "nurburgring hockenheim": "alemanha germany german",
    "adelaide bathurst": "australia australian", "buenosaires termasriohondo cordoba": "argentina argentine",
    "indianapolis watkinsglen longbeach": "eua usa american"}.items() for p in nomes.split()}

_LUGARES = frozenset(para.replace(" ", "") for _, para in _APELIDOS) | frozenset(p for p in _PAISES.values() if p) | frozenset(
    """silverstone istanbul kyalami adelaide brandshatch donington oulton snetterton cadwell curitiba cascavel londrina guapore
    campogrande santacruzsul santacruz taruma velopark goiania brasilia jacarepagua salvador curvelo buskerud jerez sebring
    hungaroring pocono gateway fontana cleveland ibarra galeao foz granjaviana ascurra ortona speedland tykki
    watkinsglen roadamerica roadatlanta longbeach indianapolis cordoba buenosaires termasriohondo interlagos""".split())


def e_pista(nome: str) -> bool:
    return bool(_lugar(_partes(nome)[0]))


def duvida(nome: str) -> list[str]:
    achou = _candidatas(_palavras(nome)[0])
    return [_NOMES.get(p) or p.capitalize() for p in achou] if len(achou) > 1 else []


_DO_PAIS = {p: frozenset(pistas.split()) for pistas, nomes in {
    "interlagos goiania londrina salvador brasilia jacarepagua curitiba cascavel campogrande taruma velopark guapore santacruzsul"
    " curvelo velocitta foz granjaviana galeao ascurra": "brasil brazil", "monza imola ortona": "italia italy",
    "silverstone brandshatch donington oulton snetterton cadwell": "inglaterra england",
    "barcelona jerez": "espanha spain", "montreal mosport": "canada", "lemans": "franca france",
    "daytona sebring indianapolis lagunaseca watkinsglen roadamerica roadatlanta longbeach virginia pocono fontana gateway"
    " cleveland": "eua usa"}.items() for p in nomes.split()}


def mesmo_lugar(a: str, b: str) -> bool:
    def quais(nome: str) -> set[str]:
        resto = _palavras(nome)[0]
        base = _lugar(_partes(nome)[0])
        return set(_DO_PAIS.get("".join(resto), ())) | set(_candidatas(resto)) | ({base} if base else set())
    return bool(quais(a) & quais(b))


def _candidatas(resto: list[str]) -> list[str]:
    listas = [_VARIAS.get(p) or ((_PAISES[p],) if p in _PAISES else ()) for p in resto]
    return [p for p in listas[0] if all(p in x for x in listas)] if listas else []


@lru_cache(maxsize=4096)
def _lugar(base: str) -> str:
    if base in _LUGARES or len(base) < 5:
        return base if base in _LUGARES else ""
    s = SequenceMatcher(None, "", base, autojunk=False)
    nota, perto = 0.0, ""
    for x in _LUGARES:
        s.set_seq1(x)
        if s.real_quick_ratio() >= 0.88 and s.quick_ratio() >= 0.88 and (n := SequenceMatcher(
                None, base, x, autojunk=False).ratio()) >= 0.88 and (n, x) > (nota, perto):
            nota, perto = n, x
    return perto


_NOMES = {
    "lemans": "Le Mans", "spa": "Spa-Francorchamps", "azure": "Azure Circuit", "imola": "Ímola", "velocitta": "Velo Città",
    "nurburgring": "Nürburgring", "hockenheim": "Hockenheim", "lagunaseca": "Laguna Seca", "roadatlanta": "Road Atlanta",
    "roadamerica": "Road America", "brandshatch": "Brands Hatch", "oulton": "Oulton Park", "cadwell": "Cadwell Park",
    "donington": "Donington Park", "campogrande": "Campo Grande", "santacruzsul": "Santa Cruz do Sul",
    "santacruz": "Santa Cruz do Sul", "taruma": "Tarumã", "goiania": "Goiânia", "brasilia": "Brasília",
    "jacarepagua": "Jacarepaguá", "guapore": "Guaporé", "watkinsglen": "Watkins Glen", "longbeach": "Long Beach",
    "indianapolis": "Indianápolis", "cordoba": "Córdoba", "buenosaires": "Buenos Aires",
    "termasriohondo": "Termas de Río Hondo", "foz": "Foz do Iguaçu", "granjaviana": "Granja Viana", "galeao": "Galeão",
    "virginia": "Virginia"}
_PROVA = re.compile(r"\d|\b(?:horas?|hours?|milhas|miles|petit"
                    r"|final|finale|sprint|endurance|rolex|corrida|race|etapa|round)\b|[•|(]", re.I)


def nome_certo(nome: str) -> str:
    nome = " ".join((nome or "").split())
    base, outro = _partes(nome)
    if len(base) < 3 or outro or _PROVA.search(re.sub(r"(?i)\ba1.?ring|indy 500", "", nome)):
        return nome
    if not (base := _lugar(base)):
        return nome
    return _NOMES.get(base) or base.capitalize()


def _palavras(nome: str) -> tuple[list[str], set[str]]:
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
    return resto, outro


@lru_cache(maxsize=4096)
def _partes(nome: str) -> tuple[str, frozenset[str]]:
    resto, outro = _palavras(nome)
    base = "".join(p for p in resto if p not in _PAISES and p not in _VARIAS)
    if "".join(resto) in _PAISES:
        base = _PAISES["".join(resto)]
    elif not base and len(so := _candidatas(resto)) == 1:
        base = so[0]
    return base, frozenset(outro)


def mesma_pista(nome: str, pistas: list[tuple[str, str]]) -> str | None:
    base, outro = _partes(nome)
    if len(base) < 3:
        return None
    todas = [(pid, *_partes(dela)) for pid, dela in pistas]
    for serve in (lambda o: o == outro, lambda o: not outro and o <= _PEQUENA):
        melhor, nota = None, 0.86
        for pid, b, o in todas:
            if serve(o) and (n := 1.0 if b == base else SequenceMatcher(None, base, b, autojunk=False).ratio()) > nota:
                melhor, nota = pid, n
        if melhor:
            return melhor
    return None
