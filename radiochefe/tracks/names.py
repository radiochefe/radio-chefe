from __future__ import annotations

import re
import unicodedata

from radiochefe import idioma

CIRCUITOS = {
    "Adelaide": "Adelaide", "Azure_Circuit": "Azure", "Bathurst": "Bathurst", "BrandsHatch": "Brands Hatch",
    "CadwellPark": "Cadwell Park", "Daytona": "Daytona", "Donington": "Donington", "Fontana": "Fontana",
    "Gateway": "Gateway", "Snetterton": "Snetterton", "ImolaAMS2": "Ímola", "Indianapolis": "Indianápolis",
    "Interlagos": "Interlagos",
    "Jacarepagua": "Jacarepaguá", "Laguna_Seca": "Laguna Seca", "Long_Beach": "Long Beach",
    "Montreal": "Montreal", "OultonPark": "Oulton Park", "Snetterton_200": "Snetterton",
    "Snetterton_300": "Snetterton", "SpaFrancorchamps": "Spa-Francorchamps", "Spielberg": "Spielberg",
    "Monza": "Monza", "Goiania": "Goiânia", "Curitiba": "Curitiba", "Taruma": "Tarumã", "Kyalami": "Kyalami",
    "Silverstone": "Silverstone", "Cascavel": "Cascavel", "VeloCitta": "Velocitta", "Londrina": "Londrina",
    "SantaCruz": "Santa Cruz do Sul", "Brasilia": "Brasília", "Guapore": "Guaporé", "Cascais": "Cascais",
    "La_Sarthe": "Le Mans", "Kansai": "Kansai", "Mosport": "Mosport", "Road_America": "Road America",
    "Road_Atlanta": "Road Atlanta", "Sebring": "Sebring", "Watkins_Glen": "Watkins Glen",
}


def circuito(track_id: str) -> str:
    local = track_id.split(":")[0]
    return CIRCUITOS.get(local, local.replace("_", " "))


MASCULINOS = {"s", "bico", "pinheirinho", "mergulho", "café", "cafezinho", "grampo", "túnel", "muro", "esses",
              "corkscrew", "dipper", "cutting", "chase", "tri-oval", "laço", "retão", "bus", "hairpin", "raidillon",
              "kemmel", "pouhon", "lago", "arco", "miolo", "esse", "s1", "s2", "bacião", "saca-rolha", "kink", "carrossel",
              "inner", "outer", "chute", "toe", "heel", "triângulo", "climbing", "roller"}


def masculino(nome: str) -> bool:
    primeira = nome.strip().split(" ")[0].lower() if nome.strip() else ""
    return primeira in MASCULINOS


COM_THE = {"s", "esses", "hairpin", "horseshoe", "chicane", "corkscrew", "stop", "dipper", "cutting", "chase",
           "curves", "loop", "tunnel", "pool", "champions", "tri-oval", "mountain", "hook", "kink", "esse",
           "chute", "boot", "carousel", "triangle", "coaster"}


PLURAL = re.compile(r"curvas (\d+) e (\d+)", re.I)


def _sem_acento(nome: str) -> str:
    return "".join(ch for ch in unicodedata.normalize("NFKD", nome) if not unicodedata.combining(ch))


def falado(nome: str) -> str:
    if not idioma.ingles():
        return nome
    if nome.lower().startswith("curva ") and nome[6:].strip().isdigit():
        return f"Turn {nome[6:].strip()}"
    if PLURAL.search(nome):
        return PLURAL.sub(r"turns \1 and \2", nome).replace("chicane das", "chicane at")
    return _sem_acento(nome)


def com_artigo(nome: str) -> str:
    if not idioma.ingles():
        return f"{'as' if PLURAL.match(nome) else 'o' if masculino(nome) else 'a'} {nome}"
    f = falado(nome)
    if f.startswith("chicane at"):
        return f"the {f}"
    if f.lower().startswith("the "):
        return f"the {f[4:]}"
    ultima = f.split(" ")[-1].lower() if f else ""
    return f"the {f}" if ultima in COM_THE else f


def no(nome: str) -> str:
    if idioma.ingles():
        return f"at {com_artigo(nome)}"
    return f"{'nas' if PLURAL.match(nome) else 'no' if masculino(nome) else 'na'} {nome}"


def do(nome: str) -> str:
    if idioma.ingles():
        return f"of {com_artigo(nome)}"
    return f"{'das' if PLURAL.match(nome) else 'do' if masculino(nome) else 'da'} {nome}"
