"""0.17.8: odczyt tekstu ze schowka po stronie programu — zapas dla przycisku „Wklej” i menu pod prawym przyciskiem,
gdy okno (WebView2) nie da stronie dostępu do schowka. Tylko odczyt, tylko na żądanie użytkownika (kliknięcie)."""
from __future__ import annotations

import shutil
import subprocess
import sys


def read_text() -> str | None:
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes
        CF_UNICODETEXT = 13
        u32, k32 = ctypes.windll.user32, ctypes.windll.kernel32
        u32.GetClipboardData.restype = wintypes.HANDLE
        k32.GlobalLock.argtypes = [wintypes.HGLOBAL]
        k32.GlobalLock.restype = ctypes.c_void_p
        k32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
        for _ in range(5):                          # schowek bywa chwilowo zajęty przez inny program
            if u32.OpenClipboard(None):
                break
            import time
            time.sleep(0.05)
        else:
            return None
        try:
            h = u32.GetClipboardData(CF_UNICODETEXT)
            if not h:
                return None
            p = k32.GlobalLock(h)
            if not p:
                return None
            try:
                return ctypes.wstring_at(p)
            finally:
                k32.GlobalUnlock(h)
        finally:
            u32.CloseClipboard()
    for cmd in (["wl-paste", "-n"], ["xclip", "-selection", "clipboard", "-o"], ["pbpaste"]):
        if shutil.which(cmd[0]):
            try:
                r = subprocess.run(cmd, capture_output=True, timeout=3)
                return r.stdout.decode("utf-8", "replace") if r.returncode == 0 else None
            except (OSError, subprocess.SubprocessError):
                return None
    return None
