from __future__ import annotations

import logging
from pathlib import Path

import yaml
from pydantic import BaseModel, ValidationError

log = logging.getLogger(__name__)

PASTA = Path("rules/games")


class TrackLimitsRule(BaseModel):
    tipo: str = "avisos"
    limite: float | None = None
    fonte: str | None = None


class FuelRule(BaseModel):
    percentil: float = 75.0
    reserva_voltas: float = 0.5
    reserva_por_volta: float = 0.03
    reserva_maxima: float = 2.0
    reserva_volta_duvidosa: float = 0.5
    reserva_chuva_prevista: float = 1.3
    reserva_voltas_chuva: float = 1.0
    economia_maxima_pct: float = 8.0
    economia_maxima_voltas: float = 2.0


class TyreRule(BaseModel):
    temp_normal_padrao: float = 60.0
    temp_normal_por_classe: dict[str, float] = {}
    temp_normal_por_tipo: dict[str, float] = {}
    frio_abaixo_do_normal: float = 12.0
    frio_pct: float = 0.12
    no_ponto_abaixo_do_normal: float = 5.0
    no_ponto_pct: float = 0.06
    quente_acima_do_normal: float = 10.0
    desgaste_limite: float = 0.50
    avisos_vida: list[int] = [80, 65, 50, 40, 30, 20, 10]


class PitStopRule(BaseModel):
    taxa_abastecimento: float = 2.5
    troca_pneus_s: dict[str, float] = {"gt": 15.0, "prototipo": 15.0, "formula": 4.0, "carro": 15.0,
                                       "caminhao": 20.0}
    por_classe: dict[str, dict[str, float]] = {}

    def tyre_s(self, car_class: str, kind: str) -> float:
        v = self.por_classe.get(car_class, {}).get("troca_pneus_s")
        return v if v else self.troca_pneus_s.get(kind, self.troca_pneus_s.get("carro", 15.0))

    def refuel(self, car_class: str) -> float:
        return self.por_classe.get(car_class, {}).get("taxa_abastecimento") or self.taxa_abastecimento


class BrakeLimits(BaseModel):
    frio: float
    quente: float
    superaquecido: float
    chegada_fria: float = 150
    chegada_quente: float = 600


class MulticlassRule(BaseModel):
    aviso_mais_rapido_s: float = 20.0
    aviso_mais_lento_s: float = 15.0
    zona_minima_m: float = 100.0
    perto_m: float = 15.0
    brigando_m: float = 30.0


class GameRules(BaseModel):
    jogo: str
    nome: str = ""
    track_limits: TrackLimitsRule = TrackLimitsRule()
    drive_through_voltas_para_cumprir: int | None = None
    combustivel: FuelRule = FuelRule()
    tipos_de_carro: dict[str, list[str]] = {}
    pneus: TyreRule = TyreRule()
    parada: PitStopRule = PitStopRule()
    freios: dict[str, BrakeLimits] = {
        "ferro": BrakeLimits(frio=150, quente=850, superaquecido=950, chegada_fria=160, chegada_quente=600),
        "carbono": BrakeLimits(frio=400, quente=1200, superaquecido=1500, chegada_fria=150, chegada_quente=800),
    }
    tipos_de_freio: dict[str, list[str]] = {"carbono": ["formula", "prototipo"]}
    apresentacao_limite_kmh: float = 120.0
    apresentacao_limite_s: float = 5.0
    nomes_de_classe: dict[str, str] = {}
    multiclasse: MulticlassRule = MulticlassRule()


def load_rules(game: str) -> GameRules:
    path = PASTA / f"{game}.yaml"
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        return GameRules(**data)
    except FileNotFoundError:
        log.warning("Sem arquivo de regras para %s; usando o padrão.", game)
    except (yaml.YAMLError, ValidationError, TypeError) as e:
        log.error("Erro em %s, usando o padrão: %s", path, e)
    return GameRules(jogo=game)
