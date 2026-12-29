from __future__ import annotations

import ctypes
import logging
import re
import struct
import sys
import threading
import time
from ctypes import wintypes as W
from dataclasses import dataclass, field

log = logging.getLogger(__name__)

FORMATO = re.compile(r"^(?:[0-9A-F]{4}:[0-9A-F]{4}/[1-9]\d{0,4}|XBOX/[1-9]\d{0,4}|TECLA/[1-9]\d{0,2})$")
DIRECIONAL = 10001
LT, RT = 11, 12
GATILHO = 100
CICLO_S = 0.01
SONY = 0x054C
_GENERICA, _SIMULACAO, _BOTAO, _HAT = 0x01, 0x02, 0x09, 0x39
_JOGO = (0x04, 0x05, 0x08)
_OK = 0x00110000
_XBOX_BITS = (0x1000, 0x2000, 0x4000, 0x8000, 0x0100, 0x0200, 0x0020, 0x0010, 0x0040, 0x0080)
_XBOX_DIRECIONAL = (0x0001, 0x0008, 0x0002, 0x0004)
_XBOX_NOMES = ("A", "B", "X", "Y", "LB", "RB", "View", "Menu", "L3", "R3", "LT", "RT")
_SONY_NOMES = ("quadrado", "X", "círculo", "triângulo", "L1", "R1", "L2", "R2", "Share", "Options", "L3", "R3", "PS",
               "touchpad")
_SONY_EN = ("square", "cross", "circle", "triangle", "L1", "R1", "L2", "R2", "Share", "Options", "L3", "R3", "PS",
            "touchpad")
_SONY_CONTROLES = (0x05C4, 0x09CC, 0x0BA0, 0x0CE6, 0x0DF2)
_SEM_TECLA = {1, 2, 3, 4, 7, 16, 17, 18, 27, 91, 92}


def valido(valor: int | str | None) -> int | str | None:
    if valor is None or valor == "":
        return None
    if isinstance(valor, bool):
        raise ValueError("botão inválido")
    if isinstance(valor, int):
        if 1 <= valor <= 65535:
            return valor
        raise ValueError("botão inválido")
    if valor.isdigit():
        return valido(int(valor))
    if not FORMATO.match(valor.upper()):
        raise ValueError("botão inválido")
    return valor.upper()


def do_direcional(posicao: int, menor: int, maior: int) -> list[int]:
    if not menor <= posicao <= maior or maior <= menor:
        return []
    grau = (posicao - menor) * 360 / (maior - menor + 1)
    return [k for k in range(4) if abs((grau - 90 * k + 180) % 360 - 180) < 60]


def da_sony(relatorio: bytes) -> set[int] | None:
    pos = {0x11: 7, 0x31: 9}.get(relatorio[0] if relatorio else 0)
    if pos is None or len(relatorio) < pos + 3:
        return None
    a, b, c = relatorio[pos:pos + 3]
    bits = a >> 4 | b << 4 | (c & 3) << 12
    return ({i + 1 for i in range(14) if bits >> i & 1} | {DIRECIONAL + k for k in do_direcional(a & 15, 0, 7)})


def do_xbox(botoes: int, lt: int, rt: int) -> set[int]:
    out = {i + 1 for i, bit in enumerate(_XBOX_BITS) if botoes & bit}
    out |= {DIRECIONAL + k for k, bit in enumerate(_XBOX_DIRECIONAL) if botoes & bit}
    return out | ({LT} if lt > GATILHO else set()) | ({RT} if rt > GATILHO else set())


def nome_do_botao(valor: int | str | None, en: bool = False, modelo: str = "") -> str:
    if not valor:
        return ""
    aparelho, _, n_txt = str(valor).rpartition("/")
    n = int(n_txt)
    if aparelho == "TECLA":
        if n in (5, 6):
            return f"Mouse side button {n - 4}" if en else f"Botão lateral {n - 4} do mouse"
        return f"{'Key' if en else 'Tecla'} {_nome_da_tecla(n)}"
    if n >= DIRECIONAL:
        lado = (n - DIRECIONAL) % 10
        texto = (f"D-pad {('up', 'right', 'down', 'left')[lado]}" if en
                 else f"Direcional para {('cima', 'a direita', 'baixo', 'a esquerda')[lado]}") if lado < 4 else str(n)
    else:
        nome = str(n)
        if aparelho == "XBOX" and n <= len(_XBOX_NOMES):
            nome = _XBOX_NOMES[n - 1]
        elif aparelho in {f"{SONY:04X}:{p:04X}" for p in _SONY_CONTROLES} and n <= len(_SONY_NOMES):
            nome = (_SONY_EN if en else _SONY_NOMES)[n - 1]
        texto = f"{'Button' if en else 'Botão'} {nome}"
    modelo = "Xbox" if aparelho == "XBOX" else modelo
    return f"{texto} ({modelo})" if modelo else texto


def _nome_da_tecla(vk: int) -> str:
    if sys.platform == "win32":
        u = ctypes.windll.user32
        scan = u.MapVirtualKeyW(vk, 4)
        txt = ctypes.create_unicode_buffer(40)
        if scan and u.GetKeyNameTextW((scan & 0xFF) << 16 | (1 << 24 if scan & 0xFF00 else 0), txt, 40):
            return txt.value
    return str(vk)


class _Registro(ctypes.Structure):
    _fields_ = [("pagina", W.USHORT), ("uso", W.USHORT), ("flags", W.DWORD), ("janela", W.HWND)]


class _NaLista(ctypes.Structure):
    _fields_ = [("handle", W.HANDLE), ("tipo", W.DWORD)]


class _InfoHid(ctypes.Structure):
    _fields_ = [("tamanho", W.DWORD), ("tipo", W.DWORD), ("vendor", W.DWORD), ("produto", W.DWORD), ("versao", W.DWORD),
                ("pagina", W.USHORT), ("uso", W.USHORT), ("_sobra", W.DWORD * 4)]


class _XInput(ctypes.Structure):
    _fields_ = [("pacote", W.DWORD), ("botoes", W.WORD), ("lt", ctypes.c_ubyte), ("rt", ctypes.c_ubyte),
                ("eixos", ctypes.c_short * 4)]


class _Caps(ctypes.Structure):
    _fields_ = [("uso", W.USHORT), ("pagina", W.USHORT), ("entrada", W.USHORT), ("saida", W.USHORT), ("feature", W.USHORT),
                ("_r", W.USHORT * 17), ("nos", W.USHORT), ("botoes_in", W.USHORT), ("valores_in", W.USHORT),
                ("_resto", W.USHORT * 7)]


class Mapa:

    def __init__(self, preparsed: bytes) -> None:
        self._hid = hid = ctypes.WinDLL("hid")
        self._ppd = ctypes.create_string_buffer(preparsed, len(preparsed))
        self._p = ctypes.cast(self._ppd, ctypes.c_void_p)
        for nome in ("HidP_GetCaps", "HidP_GetUsages", "HidP_GetUsageValue", "HidP_GetSpecificValueCaps"):
            getattr(hid, nome).restype = ctypes.c_ulong
        hid.HidP_MaxUsageListLength.restype = ctypes.c_ulong
        hid.HidP_MaxUsageListLength.argtypes = [ctypes.c_int, W.USHORT, ctypes.c_void_p]
        hid.HidP_GetCaps.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        hid.HidP_GetSpecificValueCaps.argtypes = [ctypes.c_int, W.USHORT, W.USHORT, W.USHORT, ctypes.c_void_p,
                                                  ctypes.c_void_p, ctypes.c_void_p]
        hid.HidP_GetUsages.argtypes = [ctypes.c_int, W.USHORT, W.USHORT, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                                       ctypes.c_char_p, W.ULONG]
        hid.HidP_GetUsageValue.argtypes = [ctypes.c_int, W.USHORT, W.USHORT, W.USHORT, ctypes.c_void_p, ctypes.c_void_p,
                                           ctypes.c_char_p, W.ULONG]
        self.maximo = int(hid.HidP_MaxUsageListLength(0, _BOTAO, self._p))
        self._lista = (W.USHORT * max(1, self.maximo))()
        self.hats: list[tuple[int, int, int, int]] = []
        caps, n = _Caps(), W.USHORT(0)
        if hid.HidP_GetCaps(self._p, ctypes.byref(caps)) == _OK and caps.valores_in:
            n = W.USHORT(caps.valores_in)
            buf = ctypes.create_string_buffer(72 * n.value)
            if hid.HidP_GetSpecificValueCaps(0, _GENERICA, 0, _HAT, buf, ctypes.byref(n), self._p) == _OK:
                for k in range(n.value):
                    c = buf.raw[72 * k:72 * (k + 1)]
                    menor, maior = struct.unpack_from("<ii", c, 40)
                    self.hats.append((c[2], struct.unpack_from("<H", c, 6)[0], menor, maior))

    def botoes(self, relatorio: bytes) -> set[int] | None:
        n = W.ULONG(self.maximo)
        fala = self.maximo and self._hid.HidP_GetUsages(0, _BOTAO, 0, self._lista, ctypes.byref(n), self._p, relatorio,
                                                        len(relatorio)) == _OK
        out = set(self._lista[:n.value]) if fala else set()
        for k, (rid, colecao, menor, maior) in enumerate(self.hats):
            v = W.ULONG(0)
            if rid in (0, relatorio[0]) and self._hid.HidP_GetUsageValue(
                    0, _GENERICA, colecao, _HAT, ctypes.byref(v), self._p, relatorio, len(relatorio)) == _OK:
                fala = True
                out |= {DIRECIONAL + 10 * k + d for d in do_direcional(v.value, menor, maior)}
        return out if fala else None


@dataclass
class Aparelho:
    id: str
    nome: str = ""
    mapa: Mapa | None = None
    apertados: dict[int, set[int]] = field(default_factory=dict)


def _info(handle: int, qual: int) -> bytes:
    u = ctypes.windll.user32
    u.GetRawInputDeviceInfoW.argtypes = [W.HANDLE, W.UINT, ctypes.c_void_p, ctypes.POINTER(W.UINT)]
    u.GetRawInputDeviceInfoW.restype = ctypes.c_int
    n = W.UINT(0)
    u.GetRawInputDeviceInfoW(handle, qual, None, ctypes.byref(n))
    if not n.value:
        return b""
    buf = ctypes.create_string_buffer(n.value * (2 if qual == 0x20000007 else 1))
    if qual == 0x2000000B:
        struct.pack_into("<I", buf, 0, n.value)
    return buf.raw if u.GetRawInputDeviceInfoW(handle, qual, buf, ctypes.byref(n)) > 0 else b""


def _caminho(handle: int) -> str:
    return _info(handle, 0x20000007).decode("utf-16-le", "ignore").split("\0")[0]


def _nome_do_produto(caminho: str) -> str:
    k32, hid = ctypes.WinDLL("kernel32"), ctypes.WinDLL("hid")
    k32.CreateFileW.argtypes = [W.LPCWSTR, W.DWORD, W.DWORD, ctypes.c_void_p, W.DWORD, W.DWORD, W.HANDLE]
    k32.CreateFileW.restype = ctypes.c_void_p
    k32.CloseHandle.argtypes = [ctypes.c_void_p]
    hid.HidD_GetProductString.argtypes = [ctypes.c_void_p, ctypes.c_void_p, W.ULONG]
    hid.HidD_GetProductString.restype = ctypes.c_ubyte
    h = k32.CreateFileW(caminho, 0, 3, None, 3, 0, None)
    if h in (None, ctypes.c_void_p(-1).value):
        return ""
    try:
        txt = ctypes.create_unicode_buffer(127)
        return " ".join(txt.value.split()) if hid.HidD_GetProductString(h, txt, ctypes.sizeof(txt)) else ""
    finally:
        k32.CloseHandle(h)


def _do_xinput(caminho: str) -> bool:
    return "IG_" in caminho.upper()


def _de_jogo(info: bytes) -> tuple[int, int] | None:
    if len(info) < 24:
        return None
    _, tipo, vendor, produto, _, pagina, uso = struct.unpack_from("<IIIIIHH", info)
    return (vendor, produto) if tipo == 2 and (pagina == _GENERICA and uso in _JOGO or pagina == _SIMULACAO) else None


def _xinput():
    for nome in ("xinput1_4", "xinput1_3", "xinput9_1_0"):
        try:
            dll = ctypes.WinDLL(nome)
            dll.XInputGetState.argtypes = [W.DWORD, ctypes.POINTER(_XInput)]
            dll.XInputGetState.restype = W.DWORD
            return dll
        except (OSError, AttributeError):
            continue
    return None


def ligados() -> list[dict]:
    if sys.platform != "win32":
        return []
    u, n, out = ctypes.windll.user32, W.UINT(0), {}
    u.GetRawInputDeviceList(None, ctypes.byref(n), ctypes.sizeof(_NaLista))
    lista = (_NaLista * max(1, n.value))()
    quantos = u.GetRawInputDeviceList(lista, ctypes.byref(n), ctypes.sizeof(_NaLista))
    x = _xinput()
    for d in lista[:max(0, quantos)]:
        qual = _de_jogo(_info(d.handle, 0x2000000B)) if d.tipo == 2 else None
        if qual:
            caminho = _caminho(d.handle)
            if not (x and _do_xinput(caminho)):
                out[f"{qual[0]:04X}:{qual[1]:04X}"] = _nome_do_produto(caminho)
    if x and any(x.XInputGetState(i, ctypes.byref(_XInput())) == 0 for i in range(4)):
        out["XBOX"] = "Xbox"
    return [{"id": i, "nome": nome} for i, nome in out.items()]


class Controles:

    def __init__(self, ao_apertar, ao_soltar=None, teclas=()) -> None:
        self.ao_apertar, self.ao_soltar = ao_apertar, ao_soltar
        self._teclas = {vk: None for vk in teclas}
        self._aparelhos: dict[int, Aparelho | None] = {}
        self._xbox: dict[int, set[int]] = {}
        self._xbox_procurar = 0.0
        self._parar = threading.Event()
        self.pronto = threading.Event()
        self._linha = threading.Thread(target=self._rodar, name="controles", daemon=True)

    def start(self) -> Controles:
        if sys.platform == "win32":
            self._linha.start()
        else:
            self.pronto.set()
        return self

    def stop(self) -> None:
        self._parar.set()
        if self._linha.is_alive():
            self._linha.join(1.0)

    def mudou(self, ap: Aparelho, relatorio: int, agora: set[int]) -> None:
        antes = ap.apertados.get(relatorio)
        ap.apertados[relatorio] = agora
        for b in sorted(agora - (antes or set())):
            self.ao_apertar(ap.id, ap.nome, b, antes is not None)
        if self.ao_soltar and antes:
            for b in sorted(antes - agora):
                self.ao_soltar(ap.id, ap.nome, b)

    def chegou(self, ap: Aparelho, relatorio: bytes) -> None:
        botoes = ap.mapa.botoes(relatorio) if ap.mapa else None
        if botoes is None and ap.id.startswith(f"{SONY:04X}:"):
            botoes = da_sony(relatorio)
            if botoes is not None:
                self.mudou(ap, 1, botoes)
                return
        if botoes is not None:
            self.mudou(ap, relatorio[0], botoes)

    def _rodar(self) -> None:
        try:
            janela = self._registrar()
        except Exception:  # noqa: BLE001 - sem raw input ainda há Xbox e teclado
            log.exception("Não consegui ouvir os volantes pelo Windows")
            janela = None
        x = _xinput()
        buf = ctypes.create_string_buffer(1 << 16)
        self.pronto.set()
        while not self._parar.is_set():
            try:
                if janela:
                    self._ler(buf)
                if x:
                    self._ler_xbox(x)
                self._ler_teclas()
            except Exception:  # noqa: BLE001 - um aparelho esquisito não pode calar os outros
                log.exception("Erro lendo os controles")
                time.sleep(0.5)
            time.sleep(CICLO_S)
        if janela:
            ctypes.windll.user32.DestroyWindow(janela)

    @staticmethod
    def _registrar():
        u = ctypes.windll.user32
        u.CreateWindowExW.restype = W.HWND
        u.CreateWindowExW.argtypes = [W.DWORD, W.LPCWSTR, W.LPCWSTR, W.DWORD] + [ctypes.c_int] * 4 + [
            W.HWND, W.HMENU, W.HINSTANCE, ctypes.c_void_p]
        u.DestroyWindow.argtypes = [W.HWND]
        janela = u.CreateWindowExW(0, "STATIC", "radiochefe-controles", 0, 0, 0, 0, 0, W.HWND(-3), None, None, None)
        if not janela:
            raise OSError("janela dos controles")
        algum = False
        for pagina, uso, flag in [(_GENERICA, x, 0x100) for x in _JOGO] + [(_SIMULACAO, 0, 0x120)]:
            r = _Registro(pagina, uso, flag, janela)
            algum |= bool(u.RegisterRawInputDevices(ctypes.byref(r), 1, ctypes.sizeof(r)))
        if not algum:
            u.DestroyWindow(janela)
            raise OSError("raw input")
        return janela

    def _ler(self, buf) -> None:
        u = ctypes.windll.user32
        u.GetRawInputBuffer.argtypes = [ctypes.c_void_p, ctypes.POINTER(W.UINT), W.UINT]
        u.GetRawInputBuffer.restype = ctypes.c_int
        for _ in range(20):
            n = W.UINT(len(buf))
            quantos = u.GetRawInputBuffer(buf, ctypes.byref(n), 24)
            if quantos <= 0:
                break
            ultimos: dict[tuple[int, int], bytes] = {}
            pos = 0
            for _i in range(quantos):
                tipo, tamanho, handle = struct.unpack_from("<IIQ", buf, pos)
                if tipo == 2:
                    cada, c = struct.unpack_from("<II", buf, pos + 24)
                    for k in range(c):
                        ini = pos + 32 + k * cada
                        dado = buf[ini:ini + cada]
                        if dado:
                            ultimos[(handle, dado[0])] = dado
                pos += (tamanho + 7) & ~7
            for (handle, _rid), dado in ultimos.items():
                ap = self._aparelho(handle)
                if ap is not None:
                    self.chegou(ap, dado)
        msg = W.MSG()
        while u.PeekMessageW(ctypes.byref(msg), None, 0, 0xFE, 1) or u.PeekMessageW(ctypes.byref(msg), None, 0x100, 0xFFFF, 1):
            u.DispatchMessageW(ctypes.byref(msg))

    def _aparelho(self, handle: int) -> Aparelho | None:
        if handle not in self._aparelhos:
            self._aparelhos[handle] = None
            qual, caminho = _de_jogo(_info(handle, 0x2000000B)), _caminho(handle)
            if qual and not (_do_xinput(caminho) and _xinput()):
                ap = Aparelho(f"{qual[0]:04X}:{qual[1]:04X}", _nome_do_produto(caminho), Mapa(_info(handle, 0x20000005)))
                self._aparelhos[handle] = ap
                log.info("Controle: %s %s, até %d botões", ap.id, ap.nome, ap.mapa.maximo if ap.mapa else 0)
        return self._aparelhos[handle]

    def _ler_xbox(self, x) -> None:
        agora = time.monotonic()
        procurar = agora >= self._xbox_procurar
        if procurar:
            self._xbox_procurar = agora + 3.0
        for i in range(4):
            if i not in self._xbox and not procurar:
                continue
            e = _XInput()
            if x.XInputGetState(i, ctypes.byref(e)) != 0:
                self._xbox.pop(i, None)
                continue
            ap = Aparelho("XBOX", "Xbox", None, {0: self._xbox[i]} if i in self._xbox else {})
            self.mudou(ap, 0, do_xbox(e.botoes, e.lt, e.rt))
            self._xbox[i] = ap.apertados[0]

    def _ler_teclas(self) -> None:
        for vk, antes in self._teclas.items():
            desce = bool(ctypes.windll.user32.GetAsyncKeyState(vk) & 0x8000)
            self._teclas[vk] = desce
            if desce and antes is False:
                self.ao_apertar("TECLA", "", vk, True)


_botoes: list[Botao] = []
_comum: Controles | None = None
_trava_comum = threading.Lock()


def _para_todos(aparelho: str, nome: str, botao: int, certeza: bool) -> None:
    for b in list(_botoes):
        b.apertou(aparelho, nome, botao, certeza)


def _religar() -> None:
    global _comum
    with _trava_comum:
        if _comum is not None:
            _comum.stop()
        _comum = Controles(_para_todos, teclas={b.numero for b in _botoes if b.aparelho == "TECLA"}).start() if _botoes else None


class Botao:

    def __init__(self, valor: int | str) -> None:
        self.valor = valido(valor)
        aparelho, _, n = str(self.valor).rpartition("/")
        self.aparelho, self.numero = aparelho, int(n)
        self._toques, self._trava = 0, threading.Lock()
        _botoes.append(self)
        _religar()

    def apertou(self, aparelho: str, _nome: str, botao: int, _certeza: bool) -> None:
        if botao == self.numero and self._serve(aparelho):
            with self._trava:
                self._toques += 1

    def _serve(self, aparelho: str) -> bool:
        if self.aparelho == aparelho:
            return True
        if aparelho == "TECLA":
            return False
        if not self.aparelho:
            return True
        return (":" in self.aparelho and aparelho.split(":")[0] == self.aparelho.split(":")[0]
                and self.aparelho not in {a["id"] for a in ligados()})

    def pressed(self) -> bool:
        with self._trava:
            foi, self._toques = self._toques > 0, 0
        return foi

    def close(self) -> None:
        if self in _botoes:
            _botoes.remove(self)
            _religar()


def detectar(espera_s: float = 8.0, controles=Controles) -> dict | None:
    achou: list[dict] = []
    chegou, duvida = threading.Event(), set()

    def guarda(aparelho: str, nome: str, botao: int) -> None:
        if not achou:
            achou.append({"botao": f"{aparelho}/{botao}", "modelo": nome})
            chegou.set()

    def apertou(aparelho: str, nome: str, botao: int, certeza: bool) -> None:
        if certeza:
            guarda(aparelho, nome, botao)
        else:
            duvida.add((aparelho, botao))

    def soltou(aparelho: str, nome: str, botao: int) -> None:
        if (aparelho, botao) in duvida:
            guarda(aparelho, nome, botao)

    c = controles(apertou, soltou, teclas=[vk for vk in range(5, 255) if vk not in _SEM_TECLA]).start()
    try:
        chegou.wait(espera_s)
    finally:
        c.stop()
    return achou[0] if achou else None
