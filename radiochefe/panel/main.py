from __future__ import annotations

import sys
from pathlib import Path

PAGINA = Path(__file__).with_name("web") / "index.html"


def _idioma_do_navegador(lingua: str) -> None:
    try:
        import webview.platforms.edgechromium as ec

        original = ec.CoreWebView2CreationProperties

        def com_idioma():
            props = original()
            props.Language = lingua
            return props

        ec.CoreWebView2CreationProperties = com_idioma
    except Exception:  # noqa: BLE001 - outro motor de navegador ou versão sem a opção: segue no idioma do Windows
        pass


def _registro() -> None:
    try:
        import faulthandler
        import logging
        from logging.handlers import RotatingFileHandler

        pasta = Path("data/logs")
        pasta.mkdir(parents=True, exist_ok=True)
        fh = RotatingFileHandler(pasta / "painel.log", maxBytes=500_000, backupCount=2, encoding="utf-8")
        fh.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
        raiz = logging.getLogger()
        raiz.addHandler(fh)
        raiz.setLevel(logging.INFO)
        faulthandler.enable(open(pasta / "painel_falhas.log", "a", encoding="utf-8"))  # noqa: SIM115 - fica aberto
    except Exception:  # noqa: BLE001 - sem registro o painel abre igual
        pass


def main() -> int:
    _registro()
    if not PAGINA.exists():
        print(f"O painel não foi gerado ainda ({PAGINA}). Na pasta panel-ui: npm install e npm run build.")
        return 1
    try:
        import webview
    except ImportError:
        print("Falta o pywebview: pip install -r requirements.txt")
        return 1
    from radiochefe.panel.bridge import Bridge
    from radiochefe.panel.janela import FUNDOS, ajustar, app_id, fechar_uma_vez, lembrar

    app_id()

    bridge = Bridge()
    from radiochefe.core import control

    try:
        if bridge._atualizador().ao_abrir(control.running_pid(bridge.run) is not None):
            return 0
    except Exception:  # noqa: BLE001 - atualização nunca impede o painel de abrir
        pass
    tema = bridge.perfil()["tema"]
    from radiochefe import idioma

    _idioma_do_navegador(idioma.L("pt-BR", "en-US"))
    fechar_uma_vez()
    janela = webview.create_window(idioma.titulo_janela(), url=PAGINA.resolve().as_uri(), js_api=bridge,
                                   width=1360, height=860, min_size=(980, 640), background_color=FUNDOS[tema])
    bridge._janela = janela
    lembrar(janela)


    def _config():
        c = bridge._cfg().atuais()
        return c.atualizar_automatico, c.canal_beta

    bridge._atualizador().iniciar(_config, bridge._em_sessao)
    from radiochefe import uso

    def _pode_contar() -> bool:
        c = bridge._cfg().atuais()
        return c.contar_uso and c.boas_vindas_feita

    uso.iniciar(_pode_contar, bridge._em_sessao)
    janela.events.shown += lambda: ajustar(janela, tema)
    webview.start(http_server=False, private_mode=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
