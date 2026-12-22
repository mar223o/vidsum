"""0.17.8: samodzielna aktualizacja yt-dlp.

Aktualizacje „tylko kod” Vidsumly nie zmieniają bibliotek, a yt-dlp trzeba odświeżać często (Instagram, TikTok
i YouTube regularnie zmieniają strony — poprawki wychodzą co kilka tygodni). Program raz na dobę sprawdza najnowszą
wersję na PyPI (oficjalne repozytorium pakietów Pythona), pobiera paczkę .whl (czysty Python), sprawdza jej sumę
sha256 z PyPI i rozpakowuje sam folder `yt_dlp` do <dane programu>/yt-dlp/<wersja>/. Przy starcie ta wersja ma
pierwszeństwo przed wbudowaną (sys.path). Wbudowana zostaje nietknięta — usunięcie folderu przywraca stan z instalatora.
Wysyłamy tylko zapytanie o wersję — żadnych danych użytkownika.
"""
from __future__ import annotations

import hashlib
import io
import json
import re
import shutil
import sys
import time
import urllib.request
import zipfile
from pathlib import Path

PYPI = "https://pypi.org/pypi/yt-dlp/json"
CHECK_EVERY_S = 24 * 3600


def _root() -> Path:
    from .paths import app_dir
    return app_dir() / "yt-dlp"


def _ver(v: str) -> tuple:
    return tuple(int(x) for x in re.findall(r"\d+", v or "")[:4])


def active_overlay() -> Path | None:
    """Folder z nowszym yt-dlp (zapisany w „aktualna.txt”), jeśli jest kompletny."""
    r = _root()
    try:
        name = (r / "aktualna.txt").read_text(encoding="utf-8").strip()
    except OSError:
        return None
    d = r / name
    return d if (d / "yt_dlp" / "__init__.py").is_file() else None


def builtin_version() -> str | None:
    try:
        from importlib.metadata import version
        return version("yt-dlp")
    except Exception:
        return None


def current_version() -> str | None:
    ov = active_overlay()
    return ov.name if ov else builtin_version()


def activate() -> str | None:
    """Przy starcie: nowszy yt-dlp z folderu danych ma pierwszeństwo — o ile yt_dlp nie jest jeszcze wczytany
    i jest nowszy niż wbudowany (nowy instalator może przynieść świeższy)."""
    ov = active_overlay()
    if not ov or "yt_dlp" in sys.modules:
        return None
    if _ver(ov.name) <= _ver(builtin_version() or ""):
        return None
    p = str(ov)
    if p not in sys.path:
        sys.path.insert(0, p)
    return ov.name


def _get(url: str, timeout: float = 60, limit: int = 30_000_000) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "Vidsumly (aktualizacja yt-dlp)"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read(limit + 1)[:limit + 1]


def check_and_install(index_url: str = PYPI, force: bool = False, log=lambda m: None) -> dict:
    """Zwraca {"wersja": zainstalowana, "nowa": True/False, "blad": opis albo None}."""
    r = _root()
    r.mkdir(parents=True, exist_ok=True)
    stamp = r / "sprawdzono.txt"
    try:
        last = float(stamp.read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        last = 0.0
    have = current_version()
    if not force and time.time() - last < CHECK_EVERY_S:
        return {"wersja": have, "nowa": False, "blad": None, "pominieto": True}
    try:
        meta = json.loads(_get(index_url, timeout=30, limit=5_000_000).decode("utf-8"))
        latest = meta["info"]["version"]
        stamp.write_text(str(time.time()), encoding="utf-8")
        if _ver(latest) <= _ver(have or ""):
            return {"wersja": have, "nowa": False, "blad": None}
        need = re.search(r">=\s*(\d+)\.(\d+)", meta["info"].get("requires_python") or "")
        if need and sys.version_info[:2] < (int(need.group(1)), int(need.group(2))):   # 0.17.9: za stary Python
            return {"wersja": have, "nowa": False,
                    "blad": f"yt-dlp {latest} wymaga Pythona {need.group(1)}.{need.group(2)}+ — zostaje {have}"}
        wheel = next(u for u in meta["urls"] if u.get("packagetype") == "bdist_wheel" and u["filename"].endswith("py3-none-any.whl"))
        data = _get(wheel["url"])
        if hashlib.sha256(data).hexdigest() != wheel["digests"]["sha256"]:
            raise ValueError("suma sha256 paczki yt-dlp nie zgadza się z PyPI — nie instaluję")
        tmp = r / f".{latest}.tmp"
        shutil.rmtree(tmp, ignore_errors=True)
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            members = [m for m in z.namelist() if m.startswith("yt_dlp/") and ".." not in m and not m.startswith("/")]
            if "yt_dlp/__init__.py" not in members:
                raise ValueError("paczka yt-dlp bez yt_dlp/__init__.py")
            for m in members:
                z.extract(m, tmp)
        dest = r / latest
        shutil.rmtree(dest, ignore_errors=True)
        tmp.rename(dest)
        (r / "aktualna.txt").write_text(latest, encoding="utf-8")
        for old in r.iterdir():                    # zostaw tylko bieżącą (starsze katalogi mogą być w użyciu — bez błędu)
            if old.is_dir() and old.name not in (latest, ) and not old.name.startswith("."):
                shutil.rmtree(old, ignore_errors=True)
        log(f"yt-dlp zaktualizowany: {have} → {latest} (zadziała po ponownym uruchomieniu albo od razu, jeśli nie był wczytany)")
        if "yt_dlp" not in sys.modules:
            activate()
        return {"wersja": latest, "nowa": True, "blad": None, "poprzednia": have}
    except Exception as e:                         # brak internetu, PyPI niedostępne — zostaje obecna wersja
        return {"wersja": have, "nowa": False, "blad": f"{type(e).__name__}: {e}"[:300]}
