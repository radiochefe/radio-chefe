from __future__ import annotations

import ctypes
import ctypes.wintypes as W
from dataclasses import dataclass

BROWSERS = ("chrome.exe", "msedge.exe", "firefox.exe", "opera.exe", "opera_gx.exe", "opera_air.exe", "brave.exe",
            "vivaldi.exe", "chromium.exe", "thorium.exe", "browser.exe", "librewolf.exe", "waterfox.exe", "floorp.exe",
            "zen.exe", "Arc.exe", "iexplore.exe")
DEFAULT_APPS = ("Discord.exe", "DiscordPTB.exe", "DiscordCanary.exe", *BROWSERS, "WhatsApp.exe",
                "WhatsApp.Root.exe", "Messenger.exe", "Viber.exe", "mumble.exe", "CiscoCollabHost.exe", "Telegram.exe",
                "Teams.exe",
                "ms-teams.exe", "Zoom.exe", "TeamSpeak.exe", "ts3client_win64.exe", "TeamSpeak 5.exe", "Skype.exe",
                "Slack.exe", "Signal.exe", "Element.exe", "Guilded.exe")

NAO_E_CALL = ("obs64.exe", "obs32.exe", "streamlabs", "voicemeeter", "steelseries", "sonar", "wavelink", "nvidia", "nvcontainer",
              "rtx voice", "krisp", "razer", "ghub", "audacity.exe", "reaper.exe", "svchost.exe", "rundll32.exe",
              "explorer.exe", "python", "radiochefe", "radio chefe")
JOGOS = ("steamapps", "epic games", "ea games", "riot games", "xboxgames", "automobilista")
CHAVE_MIC = r"Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\microphone\NonPackaged"

TH32CS_SNAPPROCESS = 0x00000002


class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [("dwSize", W.DWORD), ("cntUsage", W.DWORD), ("th32ProcessID", W.DWORD),
                ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", W.DWORD), ("cntThreads", W.DWORD),
                ("th32ParentProcessID", W.DWORD), ("pcPriClassBase", ctypes.c_long), ("dwFlags", W.DWORD),
                ("szExeFile", ctypes.c_wchar * 260)]


_k32 = ctypes.WinDLL("kernel32", use_last_error=True)
_k32.CreateToolhelp32Snapshot.restype = W.HANDLE
_k32.Process32FirstW.argtypes = [W.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
_k32.Process32NextW.argtypes = [W.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]


@dataclass(frozen=True, slots=True)
class Proc:
    pid: int
    parent: int
    name: str


def list_processes() -> list[Proc]:
    snap = _k32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    out: list[Proc] = []
    if not snap or snap == W.HANDLE(-1).value:
        return out
    try:
        e = PROCESSENTRY32W()
        e.dwSize = ctypes.sizeof(PROCESSENTRY32W)
        ok = _k32.Process32FirstW(snap, ctypes.byref(e))
        while ok:
            out.append(Proc(e.th32ProcessID, e.th32ParentProcessID, e.szExeFile))
            ok = _k32.Process32NextW(snap, ctypes.byref(e))
    finally:
        _k32.CloseHandle(snap)
    return out


def e_call(caminho: str) -> str | None:
    c = caminho.replace("#", "\\").lower()
    nome = c.rsplit("\\", 1)[-1]
    if not nome.endswith(".exe") or any(x in c for x in JOGOS) or any(x in nome for x in NAO_E_CALL):
        return None
    return nome


def usando_o_microfone() -> list[str]:
    import winreg

    out = []
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, CHAVE_MIC) as raiz:
            for i in range(winreg.QueryInfoKey(raiz)[0]):
                nome = winreg.EnumKey(raiz, i)
                with winreg.OpenKey(raiz, nome) as k:
                    if winreg.QueryValueEx(k, "LastUsedTimeStop")[0] == 0 and (exe := e_call(nome)):
                        out.append(exe)
    except OSError:
        pass
    return out


def voice_app_roots(apps: tuple[str, ...] | list[str] = DEFAULT_APPS) -> list[Proc]:
    wanted = {a.lower() for a in apps}
    procs = list_processes()
    by_pid = {p.pid: p for p in procs}
    roots = []
    for p in procs:
        if p.name.lower() not in wanted:
            continue
        parent = by_pid.get(p.parent)
        if parent is not None and parent.name.lower() == p.name.lower():
            continue
        roots.append(p)
    return roots
