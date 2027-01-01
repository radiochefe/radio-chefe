from __future__ import annotations

import logging
from datetime import date
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field, ValidationError, field_validator

log = logging.getLogger(__name__)

ARQUIVO = Path("user/settings.yaml")

MODELO = """\
# Configurações pessoais do Rádio Chefe (este arquivo não vai para o GitHub).
# Se algo estiver errado aqui, o programa avisa no log e usa o valor padrão.

nome: ""                      # como o engenheiro te chama
modo: completo                # desligado | analise (só grava/aprende, calado) | completo (fala)
nivel_fala: 3                 # 1 silêncio (só emergência) | 2 só o necessário | 3 normal | 4 fala mais
voz: pt_BR-cadu-medium        # troque nas Configurações do painel
voz_en: en_GB-northern_english_male-medium   # a voz quando o idioma é inglês
velocidade_voz: 1.0           # 1.0 normal; 1.1 um pouco mais rápido
efeito_radio: true            # bipe + voz de rádio
volume: 0.8                   # 0.0 a 1.5 (1.0 = 100%; acima: caixa de som). Só o do Rádio Chefe, nunca o dos amigos
alto_falante: null            # por onde sai a voz do rádio; null = padrão do Windows (troque nas Configurações)
telemetria_hz: 15             # leituras por segundo (10 a 20)

# Escuta (comandos de voz)
escuta: true                  # false = ele só fala, não escuta o microfone
microfone: null               # null = microfone padrão do Windows (troque nas Configurações)
botao_volante: null           # o botão para chamar o Rádio Chefe (as Configurações descobrem)
# Botão para falar SÓ com o Rádio Chefe: muta seu microfone só na call (precisa do VB-CABLE), abre a escuta
# e desmuta sozinho quando ele termina de responder (ou se você não falar nada). null = desligado
botao_mute_call: null
ponte_call: true              # usa o cabo virtual VB-CABLE, se instalado, para o botão acima

# Leitura das regras da sessão na tela do jogo (parada obrigatória, pneus, pit, limites) — só nos menus
ler_tela: true

# Sistema
gravar: true                  # grava cada sessão em data/recordings (para a análise depois); false = não grava
abrir_jogo: false             # true = abre o AMS2 pelo Steam quando você abre o Rádio Chefe
fechar_com_o_jogo: false      # true = fecha o Rádio Chefe quando o jogo fecha (false = espera o jogo de novo)
bandeja: true                 # ícone perto do relógio: mudo, nível de fala, pastas, sair
atualizar_automatico: true    # baixa a versão nova do GitHub e instala com o rádio desligado (false = só avisa)
canal_beta: false             # true = recebe as versões de teste antes (testers da liga)
contar_uso: true              # uma vez por dia manda um número sorteado, a versão e Store/site (false = não manda nada)

# Calls com amigos: espera ninguém estar falando e se cala se alguém começar (nunca mexe no volume deles)
calls: true
apps_de_voz: null             # null = Discord, qualquer navegador, WhatsApp, Teams, Zoom, TeamSpeak...
esperar_call: true            # false = não espera os amigos/narração (só espera você parar de falar)
falar_por_cima: true          # false = nem emergência nem aviso importante falam por cima de quem está falando

"""


VOZES_QUE_SAIRAM = {"pt_BR-jeff-medium": "pt_BR-cadu-medium", "en_US-norman-medium": "en_US-hfc_male-medium",
                    "pt_BR-dii-medium": "pt_BR-helena-medium"}


class Settings(BaseModel):
    nome: str = ""
    memoria_ok: bool | None = None
    boas_vindas_feita: bool = False
    tema: Literal["claro", "escuro"] = "escuro"
    idioma: Literal["pt-BR", "en"] = "pt-BR"
    modo: Literal["desligado", "analise", "completo"] = "completo"
    nivel_fala: int = Field(3, ge=1, le=4)
    fala_combustivel: bool = True
    fala_estrategia: bool = True
    fala_pneus: bool = True
    fala_clima: bool = True
    fala_rivais: bool = True
    fala_ritmo: bool = True
    fala_tempos: bool = True
    fala_curvas: bool = True
    fala_treino: bool = True
    fala_campeonato: bool = True
    voz: str = "pt_BR-cadu-medium"
    voz_en: str = "en_GB-northern_english_male-medium"
    velocidade_voz: float = Field(1.0, ge=0.7, le=1.5)
    efeito_radio: bool = True
    volume: float = Field(0.8, ge=0.0, le=1.5)
    telemetria_hz: int = Field(15, ge=10, le=20)
    escuta: bool = True
    ler_tela: bool = True
    gravar: bool = True
    abrir_jogo: bool = False
    fechar_com_o_jogo: bool = False
    bandeja: bool = True
    atualizar_automatico: bool = True
    canal_beta: bool = False
    contar_uso: bool = True
    calls: bool = True
    apps_de_voz: list[str] | None = None
    esperar_call: bool = True
    falar_por_cima: bool = True
    microfone: int | str | None = None
    alto_falante: str | None = None
    botao_volante: int | str | None = None
    botao_mute_call: int | str | None = None
    ponte_call: bool = True

    @field_validator("nome", mode="before")
    @classmethod
    def _nome_de_numero(cls, v):
        return str(v) if isinstance(v, int | float | date) else v

    @field_validator("botao_volante", "botao_mute_call", mode="before")
    @classmethod
    def _botao(cls, v):
        from radiochefe.speech_in.controles import valido

        return valido(v)

    @field_validator("voz", "voz_en")
    @classmethod
    def _voz_que_saiu(cls, v: str) -> str:
        return VOZES_QUE_SAIRAM.get(v, v)

    @property
    def voz_atual(self) -> str:
        return self.voz_en if self.idioma == "en" else self.voz


def so_validas(dados: dict) -> dict:
    if not isinstance(dados, dict):
        return {}
    try:
        Settings(**dados)
        return dados
    except ValidationError as e:
        ruins = {str(x["loc"][0]) for x in e.errors() if x["loc"]}
        log.error("Configurações com valor errado, no padrão: %s", ", ".join(sorted(ruins)))
        return {k: v for k, v in dados.items() if k not in ruins}


def load_settings(path: Path = ARQUIVO) -> Settings:
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(MODELO, encoding="utf-8")
        log.info("Criado %s com as configurações padrão.", path)
    try:
        return Settings(**so_validas(yaml.safe_load(path.read_text(encoding="utf-8")) or {}))
    except (yaml.YAMLError, ValidationError, TypeError, ValueError, OSError) as e:
        log.error("Erro em %s, usando o padrão: %s", path, e)
        return Settings()
