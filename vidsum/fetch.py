"""Wejście: plik lokalny albo link (YouTube / Instagram / TikTok / inne) przez yt-dlp."""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from .tools import find_tool

_URL = re.compile(r"^https?://", re.I)


@dataclass
class Source:
    kind: str            # "plik" | "link"
    original: str        # ścieżka albo URL podany przez użytkownika
    path: Path           # lokalny plik do analizy
    title: str | None = None
    uploader: str | None = None
    webpage_url: str | None = None
    subtitles: Path | None = None      # napisy z serwisu (od autora albo automatyczne)
    subtitles_kind: str | None = None  # "autor" | "automatyczne"
    description: str | None = None     # opis od autora (YouTube itd.) — tekst autora, nie analiza
    chapters: list | None = None       # rozdziały od autora: [{"start", "end", "tytul"}]
    thumbnail: Path | None = None      # 0.17.0: okładka filmu z serwisu (jpg) → miniatura.jpg w wynikach
    cookies_used: bool = False         # 0.17.11: pobrane z ciasteczkami (serwis wymagał zalogowania)


# 0.17.11: ciasteczka TYLKO w razie potrzeby. Zawsze najpierw bez nich; gdy serwis odpowie, że post wymaga
# zalogowania — jedna ponowna próba z ciasteczkami z wybranej przeglądarki. yt-dlp czyta je wtedy z dysku do pamięci,
# wysyła wyłącznie do domeny serwisu (np. instagram.com), a po pobraniu czyścimy je z pamięci; niczego nie zapisujemy
# (bez pliku ciasteczek, bez pamięci podręcznej yt-dlp na dysku).
LOGIN_RE = re.compile(r"empty media response|login required|log ?in to|logged.?in|isn't available to everyone|"
                      r"certain audiences|requires? (?:authentication|login|sign.?in)|private (?:video|account|post)|"
                      r"(?:account|post|video) is private|--cookies-from-browser|age.?restrict|Sign in to confirm|"
                      r"use --cookies", re.I)


def needs_login(err) -> bool:
    return bool(LOGIN_RE.search(str(err or "")))


def cookie_opts(opts: dict, cookies_from_browser: str | None) -> dict:
    if cookies_from_browser:
        opts["cookiesfrombrowser"] = (cookies_from_browser,)
        opts["cachedir"] = False                  # nic z tej sesji nie zostaje na dysku
    return opts


def forget_cookies(ydl) -> None:
    try:
        ydl.cookiejar.clear()                     # ciasteczka tylko na czas tego pobrania
    except Exception:
        pass


def _short(e: BaseException) -> str:
    return re.sub(r"\s+", " ", str(e)).strip()[:400]


def with_login_fallback(fn, cookies_from_browser: str | None, log=print, what: str = "Ten post"):
    """fn(cookies) → wynik. Zwraca (wynik, czy_uzyto_ciasteczek)."""
    try:
        return fn(None), False
    except Exception as e:
        if not (cookies_from_browser and needs_login(e)):
            raise
        log(f"  ↪ {what} wymaga zalogowania — ponawiam JEDEN raz z ciasteczkami z przeglądarki "
            f"({cookies_from_browser}); po pobraniu nic z nich nie zostaje")
        try:
            return fn(cookies_from_browser), True
        except Exception as e2:
            raise RuntimeError(f"{_short(e)} || Próba z ciasteczkami ({cookies_from_browser}) też się nie udała: "
                               f"{_short(e2)}") from e2


def is_url(s: str) -> bool:
    return bool(_URL.match(s.strip()))


def resolve(inp: str, workdir: Path, cookies_from_browser: str | None = None, log=print) -> Source:
    if not is_url(inp):
        p = Path(inp).expanduser()
        if not p.is_file():
            raise FileNotFoundError(f"Nie ma takiego pliku: {p}")
        return Source("plik", inp, p.resolve())
    src, used = with_login_fallback(lambda c: download(inp, workdir, c), cookies_from_browser, log)
    src.cookies_used = used
    return src


def download(url: str, workdir: Path, cookies_from_browser: str | None = None, subtitles: bool = True) -> Source:
    import yt_dlp  # import leniwy — nie potrzebny przy plikach lokalnych

    workdir.mkdir(parents=True, exist_ok=True)
    opts = {
        # nazwa pliku z ID (bez tytułu) — brak problemów ze znakami w nazwach
        "outtmpl": str(workdir / "pobrane_%(id)s.%(ext)s"),
        # do 720p wystarcza do rozpoznania czynności, a jest kilka razy mniejsze
        "format": "bv*[height<=720]+ba/b[height<=720]/bv*+ba/b",
        "merge_output_format": "mp4",
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "ffmpeg_location": str(Path(find_tool("ffmpeg")).parent),
        # 0.17.0: okładka filmu (np. do importu przepisu do innej aplikacji) — jako jpg; brak okładki nie jest błędem
        "writethumbnail": True,
        "postprocessors": [{"key": "FFmpegThumbnailsConvertor", "format": "jpg", "when": "before_dl"}],
    }
    # napisy wybieramy dopiero po odczytaniu informacji o filmie (język oryginału), zob. choose_subtitle_lang
    cookie_opts(opts, cookies_from_browser)        # 0.17.11: tylko przy ponownej próbie (with_login_fallback)
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
          try:
            info = ydl.extract_info(url, download=False)
            if info.get("_type") == "playlist" and info.get("entries"):
                info = info["entries"][0]
            choice = choose_subtitle_lang(info) if subtitles else None
            if choice:
                # tylko napisy w JĘZYKU ORYGINAŁU (od autora albo automatyczne rozpoznanie mowy) — nigdy tłumaczenia
                ydl.params.update({"writesubtitles": True, "writeautomaticsub": True, "subtitlesformat": "vtt",
                                   "subtitleslangs": [choice[0]]})
            info = ydl.process_ie_result(info, download=True)
            files = [Path(d["filepath"]) for d in info.get("requested_downloads", []) if d.get("filepath")]
            path = files[0] if files else Path(ydl.prepare_filename(info))
          finally:
            forget_cookies(ydl)
    except Exception as e:
        if subtitles and "subtitle" in str(e).lower():   # np. HTTP 429 przy napisach — pobierz bez nich
            return download(url, workdir, cookies_from_browser, subtitles=False)
        raise
    if not path.is_file():
        raise RuntimeError("yt-dlp nie zwrócił pobranego pliku.")
    sub, kind = pick_subtitles(info)
    thumbs = [Path(t["filepath"]) for t in info.get("thumbnails") or [] if t.get("filepath")]
    thumbs += sorted(workdir.glob(f"pobrane_{info.get('id', '')}*.jpg"))
    thumb = next((t for t in thumbs if t.is_file()), None)
    return Source("link", url, path.resolve(), info.get("title"), info.get("uploader"),
                  info.get("webpage_url") or url, sub, kind, (info.get("description") or "").strip()[:5000] or None,
                  author_chapters(info), thumb)


def author_chapters(info: dict) -> list | None:
    """Rozdziały, które autor sam podał (YouTube „chapters”) — dokładne, więc pokazywane osobno od rozdziałów modelu."""
    out = []
    for c in info.get("chapters") or []:
        try:
            out.append({"start": round(float(c["start_time"]), 1), "end": round(float(c["end_time"]), 1),
                        "tytul": str(c.get("title") or "").strip()[:200]})
        except (KeyError, TypeError, ValueError):
            continue
    return out or None


def fetch_comments(url: str, limit: int = 40, cookies_from_browser: str | None = None) -> list[dict]:
    """Komentarze widzów (na żądanie, tylko linki): najpopularniejsze, bez pobierania filmu.
    Zwraca [{"autor", "tekst", "polubienia", "odpowiedz"}] — tekst widzów, nie fakty o filmie."""
    import yt_dlp
    opts = {"skip_download": True, "getcomments": True, "quiet": True, "no_warnings": True,
            "extractor_args": {"youtube": {"max_comments": [str(limit), "all", "0"], "comment_sort": ["top"]}}}
    def run(cookies):
        with yt_dlp.YoutubeDL(cookie_opts(dict(opts), cookies)) as ydl:
            try:
                return ydl.extract_info(url, download=False)
            finally:
                forget_cookies(ydl)
    info, _ = with_login_fallback(run, cookies_from_browser, log=lambda m: None)
    return parse_comments(info.get("comments") or [], limit)


def parse_comments(raw: list[dict], limit: int = 40) -> list[dict]:
    out = []
    for c in raw:
        text = str(c.get("text") or "").strip()
        if not text:
            continue
        out.append({"autor": str(c.get("author") or "").strip(), "tekst": text[:1500],
                    "polubienia": int(c.get("like_count") or 0), "odpowiedz": c.get("parent") not in (None, "root")})
    out.sort(key=lambda x: (x["odpowiedz"], -x["polubienia"]))
    return out[:limit]


def choose_subtitle_lang(info: dict) -> tuple[str, str] | None:
    """Który język napisów pobrać: (kod, "autor"|"automatyczne") albo None (wtedy Whisper).

    Transkrypcja ma być ZAWSZE w języku oryginału. Napisy od autora w innym języku i automatyczne
    tłumaczenia YouTube (np. „pl” dla filmu po angielsku) to przekłady — tych nie bierzemy.
    """
    manual = set((info.get("subtitles") or {}).keys()) - {"live_chat"}
    auto = set((info.get("automatic_captions") or {}).keys())
    orig = (info.get("language") or "").strip()
    ob = orig.split("-")[0].lower()
    if orig:
        for cand in (orig, ob):
            if cand in manual:
                return cand, "autor"
        for cand in (f"{orig}-orig", f"{ob}-orig"):
            if cand in auto:
                return cand, "automatyczne"
    origs = sorted(a for a in auto if a.endswith("-orig"))   # „-orig” = rozpoznanie mowy w języku filmu
    if len(origs) == 1:
        return origs[0], "automatyczne"
    if ob and ob in auto:
        return ob, "automatyczne"
    return None


def pick_subtitles(info: dict) -> tuple[Path | None, str | None]:
    """Pobrany plik napisów i jego rodzaj (po choose_subtitle_lang pobierany jest najwyżej jeden)."""
    req = info.get("requested_subtitles") or {}
    have = {lang: Path(d["filepath"]) for lang, d in req.items() if d.get("filepath") and Path(d["filepath"]).is_file()}
    choice = choose_subtitle_lang(info)
    if not choice or choice[0] not in have:
        return None, None
    return have[choice[0]], choice[1]
