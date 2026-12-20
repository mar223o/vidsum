"""0.17.3: komputer nie zasypia sam, gdy Vidsumly pracuje (analiza, pobieranie, konwersja).

Windows: SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED) z wątku, który pracuje — Windows nie usypia
komputera z powodu bezczynności, dopóki flaga jest ustawiona; zdejmujemy ją, gdy kolejka się opróżni. Ekran może
się normalnie wyłączać (bez ES_DISPLAY_REQUIRED). Ręczne uśpienie (przycisk, zamknięcie klapy, „Uśpij” w menu Start)
działa jak zwykle — tego Windows programom blokować nie pozwala. Poza Windows: nic nie robi.
"""
from __future__ import annotations

import sys

ES_CONTINUOUS = 0x80000000
ES_SYSTEM_REQUIRED = 0x00000001


def keep_awake(on: bool) -> bool:
    """Ustawia (on=True) albo zdejmuje (on=False) blokadę usypiania dla bieżącego wątku. Zwraca True, gdy Windows
    przyjął wywołanie; poza Windows False."""
    if sys.platform != "win32":
        return False
    import ctypes
    flags = ES_CONTINUOUS | (ES_SYSTEM_REQUIRED if on else 0)
    try:
        return ctypes.windll.kernel32.SetThreadExecutionState(ctypes.c_uint(flags)) != 0
    except Exception:
        return False
