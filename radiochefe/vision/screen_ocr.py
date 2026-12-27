from __future__ import annotations

import asyncio
import ctypes
import ctypes.wintypes as W
import logging
import threading
from dataclasses import dataclass, field

log = logging.getLogger(__name__)

_user32 = ctypes.WinDLL("user32", use_last_error=True)
_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_psapi = ctypes.WinDLL("psapi", use_last_error=True)


@dataclass(slots=True)
class OcrLine:
    text: str
    x: float
    y: float
    w: float
    h: float
    words: list[tuple[str, float, float]] = field(default_factory=list)


def _process_name(pid: int) -> str:
    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    h = _kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not h:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(512)
        size = W.DWORD(512)
        if _kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
            return buf.value.rsplit("\\", 1)[-1].lower()
        return ""
    finally:
        _kernel32.CloseHandle(h)


def find_game_window(process_names: tuple[str, ...]) -> int | None:
    names = {n.lower() for n in process_names}
    found: list[tuple[int, int]] = []

    @ctypes.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)
    def cb(hwnd, _lp):
        if not _user32.IsWindowVisible(hwnd):
            return True
        pid = W.DWORD()
        _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if _process_name(pid.value) in names:
            r = W.RECT()
            _user32.GetClientRect(hwnd, ctypes.byref(r))
            found.append((r.right * r.bottom, hwnd))
        return True

    _user32.EnumWindows(cb, 0)
    return max(found)[1] if found else None


def window_client_rect(hwnd: int) -> tuple[int, int, int, int] | None:
    r = W.RECT()
    if not _user32.GetClientRect(hwnd, ctypes.byref(r)) or r.right <= 0 or r.bottom <= 0:
        return None
    pt = W.POINT(0, 0)
    _user32.ClientToScreen(hwnd, ctypes.byref(pt))
    return pt.x, pt.y, r.right, r.bottom


def capture(rect: tuple[int, int, int, int]):
    import mss
    from PIL import Image

    left, top, w, h = rect
    with mss.mss() as s:
        shot = s.grab({"left": left, "top": top, "width": w, "height": h})
    return Image.frombytes("RGB", shot.size, shot.rgb)


_motores: dict[str, object] = {}
_UMA_POR_VEZ = threading.Lock()


def _motor(lang: str):
    if lang in _motores:
        return _motores[lang]
    from winrt.windows.globalization import Language
    from winrt.windows.media.ocr import OcrEngine

    motor = OcrEngine.try_create_from_language(Language(lang)) if OcrEngine.is_language_supported(Language(lang)) else None
    if motor is None:
        motor = OcrEngine.try_create_from_user_profile_languages()
        log.warning("leitor de tela sem %s neste Windows: %s", lang,
                    f"usando {motor.recognizer_language.language_tag}" if motor is not None else "a tela do jogo não será lida")
    _motores[lang] = motor
    return motor


async def _ocr_async(img, lang: str) -> list[OcrLine]:
    from winrt.windows.graphics.imaging import BitmapPixelFormat, SoftwareBitmap
    from winrt.windows.storage.streams import DataWriter

    rgba = img.convert("RGBA")
    r, g, b, a = rgba.split()
    from PIL import Image

    bgra = Image.merge("RGBA", (b, g, r, a))
    writer = DataWriter()
    writer.write_bytes(bgra.tobytes())
    buf = writer.detach_buffer()
    bitmap = SoftwareBitmap.create_copy_from_buffer(buf, BitmapPixelFormat.BGRA8, img.width, img.height)
    engine = _motor(lang)
    if engine is None:
        return []
    result = await engine.recognize_async(bitmap)
    lines = []
    for line in result.lines:
        words = list(line.words)
        if not words:
            continue
        xs = [w.bounding_rect.x for w in words]
        ys = [w.bounding_rect.y for w in words]
        x2 = [w.bounding_rect.x + w.bounding_rect.width for w in words]
        y2 = [w.bounding_rect.y + w.bounding_rect.height for w in words]
        lines.append(OcrLine(line.text, min(xs), min(ys), max(x2) - min(xs), max(y2) - min(ys),
                             [(w.text, w.bounding_rect.x, w.bounding_rect.width) for w in words]))
    return lines


def ocr(img, lang: str = "pt-BR", upscale: float = 1.5) -> list[OcrLine]:
    from PIL import Image

    big = img.resize((int(img.width * upscale), int(img.height * upscale)), Image.LANCZOS) if upscale != 1 else img
    with _UMA_POR_VEZ:
        lines = asyncio.run(_ocr_async(big, lang))
    for ln in lines:
        ln.x, ln.y, ln.w, ln.h = ln.x / upscale, ln.y / upscale, ln.w / upscale, ln.h / upscale
        ln.words = [(t, x / upscale, w / upscale) for t, x, w in ln.words]
    return lines
