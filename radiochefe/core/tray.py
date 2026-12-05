from __future__ import annotations

import _thread
import logging
import os
from pathlib import Path

from radiochefe import idioma
from radiochefe.idioma import L

log = logging.getLogger(__name__)

NIVEIS = [(1, "Silêncio (só o urgente)"), (2, "Essencial"), (3, "Normal"), (4, "Detalhado")]
NIVEIS_EN = [(1, "Silence (urgent only)"), (2, "Essential"), (3, "Normal"), (4, "Detailed")]


def _icone():
    from PIL import Image, ImageDraw

    n = 256
    img = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    grad = Image.new("RGBA", (n, n))
    gd = ImageDraw.Draw(grad)
    for y in range(n):
        t = y / n
        gd.line([(0, y), (n, y)], fill=(int(255 - 55 * t), int(90 - 61 * t), int(78 - 41 * t), 255))
    mask = Image.new("L", (n, n), 0)
    ImageDraw.Draw(mask).rounded_rectangle((6, 6, n - 6, n - 6), radius=70, fill=255)
    img.paste(grad, (0, 0), mask)
    d = ImageDraw.Draw(img)
    k = n / 48

    def q(*v):
        return [round(x * k) for x in v]

    d.arc(q(12.5, 12, 35.5, 35), start=180, end=360, fill="white", width=round(3.4 * k))
    d.line(q(12.5, 23.5, 12.5, 27), fill="white", width=round(3.4 * k))
    d.line(q(35.5, 23.5, 35.5, 27), fill="white", width=round(3.4 * k))
    d.rounded_rectangle(q(9.5, 24.5, 16.5, 35.5), radius=round(3 * k), fill="white")
    d.rounded_rectangle(q(31.5, 24.5, 38.5, 35.5), radius=round(3 * k), fill="white")
    d.arc(q(13, 30.7, 29, 40.3), start=90, end=180, fill="white", width=round(2.6 * k))
    d.rounded_rectangle(q(20.5, 38, 26.5, 42.6), radius=round(2.3 * k), fill="white")
    d.arc(q(19.5, 16.35, 28.5, 25.35), start=228, end=312, fill="white", width=round(2.2 * k))
    d.arc(q(16, 12.5, 32, 28.5), start=227, end=313, fill="white", width=round(2.2 * k))
    return img.resize((64, 64), Image.LANCZOS)


def _abrir(path: Path) -> None:
    try:
        path.mkdir(parents=True, exist_ok=True)
        os.startfile(str(path.resolve()))        # noqa: S606 - abre no Explorer
    except OSError:
        log.exception("Não consegui abrir %s", path)


def abrir_painel() -> None:
    import subprocess
    import sys

    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        nada = subprocess.DEVNULL
        subprocess.Popen([sys.executable, "-m", "radiochefe.panel"], creationflags=flags, stdin=nada, stdout=nada,
                         stderr=nada)
    except OSError:
        log.exception("Não consegui abrir o painel")


class Tray:
    def __init__(self, engine) -> None:
        self.engine = engine
        self.icon = None

    def start(self) -> bool:
        try:
            import pystray
        except ImportError:
            print("Ícone da bandeja desligado: falta o pystray (pip install -r requirements.txt).")
            return False

        def nivel_item(n: int, texto: str):
            def acao(_icon, _item):
                self.engine.level = n

            return pystray.MenuItem(texto, acao, checked=lambda _i: self.engine.level == n, radio=True)

        menu = pystray.Menu(
            pystray.MenuItem(idioma.nome_programa(), None, enabled=False),
            pystray.Menu.SEPARATOR,
            *[nivel_item(n, t) for n, t in (NIVEIS_EN if idioma.ingles() else NIVEIS)],
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(L("Abrir o painel", "Open the panel"), lambda *_: abrir_painel()),
            pystray.MenuItem(L("Abrir as gravações", "Open the recordings"), lambda *_: _abrir(Path("data/recordings"))),
            pystray.MenuItem(L("Abrir a pasta do programa", "Open the program folder"), lambda *_: _abrir(Path("."))),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(L("Sair", "Quit"), self._sair),
        )
        try:
            self.icon = pystray.Icon("radiochefe", _icone(), idioma.nome_programa(), menu)
            self.icon.run_detached()
        except Exception:  # noqa: BLE001 - sem ícone, o rádio continua
            log.exception("Não consegui criar o ícone da bandeja")
            self.icon = None
            return False
        return True

    def status(self, texto: str) -> None:
        if self.icon is not None:
            try:
                self.icon.title = f"{idioma.nome_programa()}: {texto}"
            except Exception:  # noqa: BLE001
                pass

    def _sair(self, *_):
        log.info("Rádio desligado: Sair no ícone da bandeja")
        self.stop()
        _thread.interrupt_main()

    def stop(self) -> None:
        if self.icon is not None:
            try:
                self.icon.stop()
            except Exception:  # noqa: BLE001
                pass
            self.icon = None
