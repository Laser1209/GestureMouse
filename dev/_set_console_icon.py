# -*- coding: utf-8 -*-
"""Set console (CMD) window icon to GM_LOGO.ico via Win32 API.

Works on Windows 7+ in both cmd.exe and PowerShell hosted console windows.
Safe fallback: if anything fails, prints a skip line and exits 0 so bat never aborts.

Implementation:
  1) Extract HICON from the .ico file (LR_LOADFROMFILE | LR_DEFAULTSIZE).
  2) Try two methods in order:
       A) user32.SendMessageTimeoutW(WM_SETICON) to the foreground console window
          (GetForegroundWindow() - user just double-clicked bat so it's the active one)
       B) kernel32.SetConsoleIcon(HICON)  [Win10+]
  Method A works on ALL Windows versions; method B is a best-effort backup.

Usage:  python _set_console_icon.py  D:\\path\\to\\GM_LOGO.ico
"""
import ctypes
import os
import sys

WM_SETICON = 0x0080
ICON_SMALL = 0
ICON_BIG = 1
LR_LOADFROMFILE = 0x00000010
LR_DEFAULTSIZE = 0x00000040
SMTO_ABORTIFHUNG = 0x0002
SMTO_NORMAL = 0x0000

SendMessageTimeoutW = ctypes.windll.user32.SendMessageTimeoutW
LoadImageW = ctypes.windll.user32.LoadImageW
GetForegroundWindow = ctypes.windll.user32.GetForegroundWindow
GetConsoleWindow = getattr(ctypes.windll.kernel32, "GetConsoleWindow", None)

if GetConsoleWindow is not None:
    GetConsoleWindow.restype = ctypes.c_void_p

LoadImageW.restype = ctypes.c_void_p
LoadImageW.argtypes = [
    ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_uint,
    ctypes.c_int, ctypes.c_int, ctypes.c_uint,
]
SendMessageTimeoutW.argtypes = [
    ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_void_p,
    ctypes.c_uint, ctypes.c_uint, ctypes.POINTER(ctypes.c_void_p),
]
SendMessageTimeoutW.restype = ctypes.c_void_p


def set_console_icon(ico_path: str) -> str:
    if not os.path.exists(ico_path):
        return f"skip: ico missing ({ico_path})"
    # IMAGE_ICON = 1
    hicon_big = LoadImageW(None, ico_path, 1, 0, 0,
                           LR_LOADFROMFILE | LR_DEFAULTSIZE)
    hicon_small = LoadImageW(None, ico_path, 1, 0, 0,
                             LR_LOADFROMFILE | LR_DEFAULTSIZE)
    if not hicon_big:
        return f"skip: LoadImageW FAILED (invalid ico? {ico_path})"

    res = []

    # ---- Method A: SendMessage WM_SETICON to the console HWND ----
    hwnd = None
    if GetConsoleWindow is not None:
        try:
            hwnd = ctypes.c_void_p(GetConsoleWindow()).value
        except Exception:
            hwnd = None
    if not hwnd:
        try:
            hwnd = ctypes.c_void_p(GetForegroundWindow()).value
        except Exception:
            hwnd = None

    if hwnd:
        timeout_ms = 1000
        result_ptr = ctypes.c_void_p()
        ok_big = SendMessageTimeoutW(
            hwnd, WM_SETICON, ICON_BIG, ctypes.c_void_p(hicon_big),
            SMTO_ABORTIFHUNG | SMTO_NORMAL, timeout_ms, ctypes.byref(result_ptr),
        )
        ok_small = SendMessageTimeoutW(
            hwnd, WM_SETICON, ICON_SMALL, ctypes.c_void_p(hicon_small),
            SMTO_ABORTIFHUNG | SMTO_NORMAL, timeout_ms, ctypes.byref(result_ptr),
        )
        res.append(f"WM_SETICON big={bool(ok_big)} small={bool(ok_small)}")
    else:
        res.append("WM_SETICON skip: no console hwnd")

    # ---- Method B: SetConsoleIcon (Win10+, undocumented but widely used) ----
    try:
        SetConsoleIcon = ctypes.windll.kernel32.SetConsoleIcon
        SetConsoleIcon.restype = ctypes.c_int
        SetConsoleIcon.argtypes = [ctypes.c_void_p]
        r = SetConsoleIcon(ctypes.c_void_p(hicon_small))
        res.append(f"SetConsoleIcon={bool(r)}")
    except Exception as e:  # noqa: BLE001
        res.append(f"SetConsoleIcon skip (old Win): {e.__class__.__name__}")

    return "ok: " + " | ".join(res)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("[CON_ICON] skip: missing ico path arg")
        sys.exit(0)
    msg = set_console_icon(sys.argv[1])
    if msg.startswith("ok"):
        print(f"[CON_ICON] {msg} file={sys.argv[1]}")
    else:
        print(f"[CON_ICON] {msg}")
    sys.exit(0)
