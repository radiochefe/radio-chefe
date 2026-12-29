from __future__ import annotations

import ctypes
import json
import logging
import sys
import threading
from pathlib import Path

log = logging.getLogger(__name__)

DWMWA_USE_IMMERSIVE_DARK_MODE = 20
DWMWA_BORDER_COLOR = 34
DWMWA_CAPTION_COLOR = 35
DWMWA_TEXT_COLOR = 36
ICONE = Path("data/run/radiochefe.ico")
LUGAR = Path("data/run/janela.json")

BARRAS = {"claro": (0, "#ffffff", "#0f172a", "#e2e8f0"), "escuro": (1, "#0e0f12", "#f2f1ee", "#1f2228")}
FUNDOS = {"claro": "#f4f7fb", "escuro": "#0a0b0d"}


def _colorref(hexcor: str) -> int:
    r, g, b = int(hexcor[1:3], 16), int(hexcor[3:5], 16), int(hexcor[5:7], 16)
    return r | (g << 8) | (b << 16)


def pintar_barra(hwnd: int, tema: str = "escuro") -> bool:
    if sys.platform != "win32" or not hwnd:
        return False
    escuro, barra, texto, borda = BARRAS.get(tema, BARRAS["escuro"])
    dwm = ctypes.windll.dwmapi
    ok = True
    for attr, valor in ((DWMWA_USE_IMMERSIVE_DARK_MODE, escuro), (DWMWA_CAPTION_COLOR, _colorref(barra)),
                        (DWMWA_TEXT_COLOR, _colorref(texto)), (DWMWA_BORDER_COLOR, _colorref(borda))):
        v = ctypes.c_int(valor)
        if dwm.DwmSetWindowAttribute(ctypes.c_void_p(hwnd), attr, ctypes.byref(v), ctypes.sizeof(v)) != 0:
            ok = False
    return ok


def pintar(janela, tema: str) -> bool:
    try:
        return pintar_barra(int(janela.native.Handle.ToInt64()), tema)
    except Exception:  # noqa: BLE001 - visual
        log.exception("Não consegui repintar a barra da janela")
        return False


def icone() -> Path | None:
    try:
        if not ICONE.exists():
            from radiochefe.core.tray import _icone

            ICONE.parent.mkdir(parents=True, exist_ok=True)
            _icone().save(ICONE, format="ICO", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64)])
        return ICONE.resolve()
    except Exception:  # noqa: BLE001
        return None


APP_ID = "MarcelocAraujo.RadioChefe.Painel"


def piscar(hwnd: int | None) -> bool:
    if sys.platform != "win32" or not hwnd:
        return False
    try:
        from ctypes import wintypes

        class FLASHWINFO(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.UINT), ("hwnd", wintypes.HWND), ("dwFlags", wintypes.DWORD),
                        ("uCount", wintypes.UINT), ("dwTimeout", wintypes.DWORD)]

        flashw_tray, flashw_timernofg = 0x2, 0xC
        info = FLASHWINFO(ctypes.sizeof(FLASHWINFO), hwnd, flashw_tray | flashw_timernofg, 0, 0)
        ctypes.windll.user32.FlashWindowEx(ctypes.byref(info))
        return True
    except Exception:  # noqa: BLE001 - visual: nunca derruba o painel
        log.exception("Não consegui piscar o ícone na barra de tarefas")
        return False


def app_id() -> bool:
    if sys.platform != "win32":
        return False
    try:
        return ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(ctypes.c_wchar_p(APP_ID)) == 0
    except Exception:  # noqa: BLE001 - visual
        return False


def ajustar(janela, tema: str = "escuro") -> None:
    try:
        form = janela.native
        hwnd = int(form.Handle.ToInt64())
        janela._rc_hwnd = hwnd
        pintar_barra(hwnd, tema)
        ico = icone()
        if ico is not None:
            from System import Action
            from System.Drawing import Icon

            form.Invoke(Action(lambda: setattr(form, "Icon", Icon(str(ico)))))
    except Exception:  # noqa: BLE001 - visual: nunca impede a janela de abrir
        log.exception("Não consegui ajustar a barra da janela")


def cabe(lugar: dict, telas: list[tuple[int, int, int, int]]) -> bool:
    x, y, w = lugar["x"], lugar["y"], lugar["w"]
    return any(x < tx + tw - 120 and x + w > tx + 120 and ty - 20 <= y < ty + th - 80 for tx, ty, tw, th in telas)


def lugar_guardado(arquivo: Path | None = None) -> dict | None:
    try:
        d = json.loads((arquivo or LUGAR).read_text(encoding="utf-8"))
        lugar = {k: int(d[k]) for k in ("x", "y", "w", "h")}
        return {**lugar, "cheia": bool(d.get("cheia"))} if 300 <= lugar["w"] <= 20_000 and 300 <= lugar["h"] <= 20_000 else None
    except (OSError, ValueError, TypeError, KeyError):
        return None


def lembrar(janela) -> None:
    guardado = lugar_guardado()
    trava, relogio = threading.Lock(), [None]

    def abrir():
        from System.Drawing import Rectangle
        from System.Windows.Forms import FormStartPosition, FormWindowState, Screen

        telas = [(s.WorkingArea.X, s.WorkingArea.Y, s.WorkingArea.Width, s.WorkingArea.Height) for s in Screen.AllScreens]
        if guardado and cabe(guardado, telas):
            form = janela.native
            form.StartPosition = FormStartPosition.Manual
            form.Bounds = Rectangle(*(guardado[k] for k in ("x", "y", "w", "h")))
            if guardado["cheia"]:
                form.WindowState = FormWindowState.Maximized

    def guardar():
        try:
            form = janela.native
            estado = int(form.WindowState)
            if estado == 1:
                return
            b = form.Bounds if estado == 0 else form.RestoreBounds
            novo = {"x": b.X, "y": b.Y, "w": b.Width, "h": b.Height, "cheia": estado == 2}
            with trava:
                if novo != lugar_guardado():
                    LUGAR.parent.mkdir(parents=True, exist_ok=True)
                    outro = LUGAR.with_suffix(".novo")
                    outro.write_text(json.dumps(novo), encoding="utf-8")
                    outro.replace(LUGAR)
        except Exception:  # noqa: BLE001 - lembrar o tamanho nunca atrapalha a janela
            log.exception("Não consegui guardar o lugar da janela")

    def mexeu(*_):
        with trava:
            if relogio[0]:
                relogio[0].cancel()
            relogio[0] = threading.Timer(0.6, guardar)
            relogio[0].daemon = True
            relogio[0].start()

    def ligar():
        janela.events.resized += mexeu
        janela.events.moved += mexeu

    janela.events.before_show += abrir
    janela.events.shown += ligar
    janela.events.closing += guardar


def fechar_uma_vez() -> None:
    try:
        from webview.platforms import winforms

        instancias = winforms.BrowserView.instances
        form = winforms.BrowserView.BrowserForm
        ao_fechar, antes_de_fechar = form.on_close, form.on_closing

        def on_closing(self, sender, args):
            if self.uid in instancias:
                antes_de_fechar(self, sender, args)
            else:
                args.Cancel = True

        def on_close(self, *args):
            if self.uid not in instancias:
                return
            try:
                ao_fechar(self, *args)
            except Exception as e:  # noqa: BLE001 - o Windows encerrou a janela no meio: sai do mesmo jeito
                log.warning("fechando a janela: %s", e)
                winforms.WinForms.Application.Exit()

        form.on_closing, form.on_close = on_closing, on_close
    except Exception as e:  # noqa: BLE001 - outra versão do pywebview: a janela abre e fecha como antes
        log.warning("fechar uma vez só: %s", e)
