from __future__ import annotations

import sys


def nick() -> str | None:
    if sys.platform != "win32":
        return None
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as k:
            valor = winreg.QueryValueEx(k, "LastGameNameUsed")[0]
    except OSError:
        return None
    return str(valor).strip() or None
