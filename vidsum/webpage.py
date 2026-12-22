"""0.17.3: streszczanie stron internetowych (artykuł, przepis, poradnik) — czwarty kafelek „Strona”.

Bez nowych bibliotek (aktualizacja zostaje „tylko kod”): strona pobierana urllib, treść wyciągana parserem HTML ze
standardowej biblioteki (najpierw <article>/<main>, bez menu, stopki, skryptów i reklamowych bloków), a przepis —
dokładnie — z danych strukturalnych schema.org/Recipe (JSON-LD), które większość stron z przepisami ma w kodzie
(składniki „recipeIngredient”, kroki „recipeInstructions”, czasy, porcje). Streszczenie: ten sam lokalny model
tekstowy co przy filmach (albo Claude, gdy wybrany silnik Claude), ten sam schemat danych (vidsum.summary/1).

Folder wyniku jak przy filmach: na wierzchu raport.md, raport.html, miniatura.jpg; reszta w „techniczne/”.
"""
from __future__ import annotations

import datetime as dt
import html
import json
import re
import shutil
import time
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

from . import __version__

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/131.0 Safari/537.36")
MAX_BYTES = 6_000_000
MAX_TEXT = 60_000            # znaków treści zapisanej w raporcie
MIN_TEXT = 200             # 0.17.5: mniej znaków tekstu → łagodniejsza druga próba
PROMPT_TEXT = 14_000         # znaków treści dla lokalnego modelu (4B — dłuższy tekst gubi szczegóły)


class PageError(RuntimeError):
    pass


def is_page_link(s: str) -> bool:
    return bool(re.match(r"https?://[^\s/]+\.[^\s/]+", str(s or "").strip(), re.I))


_MEDIA_EXT = re.compile(r"\.(mp4|m4v|mov|mkv|webm|avi|mp3|m4a|wav|ogg|opus|flac|aac|m3u8|mpd)$", re.I)
_IES = None


def link_kind(url: str) -> str:
    """0.17.4: „film” — link, który yt-dlp zna (YouTube, Instagram, TikTok, Facebook, X, Vimeo… ponad 1700 serwisów)
    albo bezpośredni plik wideo/audio; „strona” — zwykła strona internetowa (artykuł, przepis); „inne” — nie link."""
    global _IES
    u = str(url or "").strip()
    if not is_page_link(u):
        return "inne"
    if _MEDIA_EXT.search(urllib.parse.urlsplit(u).path):
        return "film"
    try:
        if _IES is None:
            from yt_dlp.extractor import gen_extractor_classes
            _IES = [ie for ie in gen_extractor_classes() if ie.ie_key() != "Generic"]
        return "film" if any(ie.suitable(u) for ie in _IES) else "strona"
    except Exception:            # yt-dlp niedostępny — nie zgadujemy, zostaje wybrany kafelek
        return "inne"


# ---------------------------------------------------------------- pobieranie
def fetch(url: str, timeout: float = 30) -> tuple[str, str, str | None]:
    """Zwraca (html, adres końcowy po przekierowaniach, typ treści)."""
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "pl,en;q=0.8",
                                               "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.5",
                                               "Accept-Encoding": "gzip, deflate"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read(MAX_BYTES + 1)
            ctype = r.headers.get("Content-Type") or ""
            enc_hdr = (r.headers.get("Content-Encoding") or "").lower()
            final = r.geturl()
        if "gzip" in enc_hdr or raw[:2] == b"\x1f\x8b":      # 0.17.5: skompresowana odpowiedź
            import gzip
            raw = gzip.decompress(raw)
        elif "deflate" in enc_hdr:
            import zlib
            try:
                raw = zlib.decompress(raw)
            except zlib.error:
                raw = zlib.decompress(raw, -zlib.MAX_WBITS)
    except urllib.error.HTTPError as e:
        raise PageError(f"Strona odpowiedziała błędem {e.code}"
                        + (" — blokuje automatyczne pobieranie albo wymaga logowania." if e.code in (401, 403, 429) else ".")) from e
    except (OSError, ValueError, EOFError) as e:
        raise PageError(f"Nie udało się pobrać strony ({type(e).__name__}: {e}).") from e
    if ctype and not re.search(r"html|xml|text/plain", ctype, re.I):
        raise PageError(f"To nie jest strona internetowa (typ: {ctype.split(';')[0]}).")
    m = re.search(r"charset=([\w-]+)", ctype, re.I) or re.search(rb'<meta[^>]+charset=["\']?([\w-]+)', raw[:4096], re.I)
    enc = (m.group(1).decode() if isinstance(m.group(1), bytes) else m.group(1)) if m else "utf-8"
    try:
        text = raw[:MAX_BYTES].decode(enc, errors="replace")
    except LookupError:
        text = raw[:MAX_BYTES].decode("utf-8", errors="replace")
    return text, final, ctype or None


# ---------------------------------------------------------------- treść strony
_SKIP = {"script", "style", "noscript", "nav", "footer", "header", "aside", "form", "svg", "button", "select",
         "iframe", "template", "figcaption", "dialog"}
_BLOCK = {"p", "h1", "h2", "h3", "h4", "li", "blockquote", "pre", "td", "dt", "dd"}
_VOID = {"br", "img", "hr", "meta", "link", "input", "source", "wbr", "area", "base", "col", "embed", "track", "param"}
_BAD_CLASS = re.compile(r"(^|[\s_-])(comments?|cookies?|share|sharing|social|newsletter|related|sidebar|advert\w*|ads?|"
                        r"promo\w*|breadcrumbs?|menu|popup|modal|subscribe|footer|header|nav|navbar)([\s_-]|$)", re.I)


class _Text(HTMLParser):
    """Bloki tekstu (nagłówki, akapity, punkty list) z rozróżnieniem, czy leżą w <article>/<main>."""

    def __init__(self, level: int = 0):
        super().__init__(convert_charrefs=True)
        # 0.17.5: 0 — zwykle; 1 — też luźny tekst prosto w <div> (bez <p>); 2 — dodatkowo bez filtrowania po klasach
        self.relaxed = level >= 1
        self.no_class = level >= 2
        self.loose: list[str] = []
        self.stack: list[tuple[str, bool]] = []     # (tag, czy pomijany)
        self.skip = 0
        self.main = 0
        self.blocks: list[dict] = []
        self.cur: list[str] | None = None
        self.cur_tag = ""
        self.cur_main = False
        self.meta: dict[str, str] = {}
        self.ld: list[str] = []
        self._ld = False
        self.title = ""
        self._title = False

    def handle_starttag(self, tag, attrs):
        a = {k: (v or "") for k, v in attrs}
        if tag == "meta":
            k = (a.get("property") or a.get("name") or "").lower()
            if k and a.get("content") and k not in self.meta:
                self.meta[k] = a["content"].strip()
            return
        if tag == "script" and "ld+json" in a.get("type", "").lower():
            self._ld = True
            self.ld.append("")
        if tag == "title":
            self._title = True
        if tag in _VOID:
            if tag == "br" and self.cur is not None:
                self.cur.append(" ")
            return
        # 0.17.5: klasy „menu/sidebar/header…” tylko na elementach-pojemnikach, nigdy na <html>/<body>/<main>/<article>
        # (WordPress daje np. <body class="has-sidebar header-sticky"> — wcześniej wycinało to całą stronę)
        by_class = (not self.no_class and tag not in ("html", "body", "main", "article")
                    and bool(_BAD_CLASS.search(a.get("class", "") + " " + a.get("id", ""))))
        bad = tag in _SKIP or by_class or a.get("aria-hidden") == "true" or ("hidden" in a and not self.relaxed)
        self.stack.append((tag, bad))
        if bad:
            self.skip += 1
        if tag in ("article", "main"):
            self.main += 1
        if tag in _BLOCK and not self.skip:
            self._flush()
            self.cur, self.cur_tag, self.cur_main = [], tag, self.main > 0
        elif self.relaxed and tag in ("div", "section", "span", "td", "br") and self.cur is None:
            self._flush_loose()

    def handle_endtag(self, tag):
        if tag == "script":
            self._ld = False
        if tag == "title":
            self._title = False
        if tag in _VOID or not any(t == tag for t, _ in self.stack):
            return
        while self.stack:                            # domknij też niedomknięte w środku (luźny HTML)
            t, bad = self.stack.pop()
            if bad:
                self.skip -= 1
            if t in ("article", "main"):
                self.main -= 1
            if self.relaxed and t in ("div", "section", "span", "td") and self.cur is None:
                self._flush_loose()
            if t in _BLOCK or t == tag:
                if t in _BLOCK:
                    self._flush()
            if t == tag:
                break

    def handle_data(self, data):
        if self._ld:
            self.ld[-1] += data
            return
        if self._title:
            self.title += data
        if self.cur is not None and not self.skip:
            self.cur.append(data)
        elif self.relaxed and not self.skip and data.strip():
            self.loose.append(data)                  # tekst prosto w <div> (np. Elementor bez <p>)

    def _flush_loose(self):
        txt = re.sub(r"\s+", " ", "".join(self.loose)).strip()
        self.loose = []
        if len(txt) >= 40:
            self.blocks.append({"tag": "p", "tekst": txt, "main": self.main > 0})

    def _flush(self):
        if self.cur is not None:
            txt = re.sub(r"\s+", " ", "".join(self.cur)).strip()
            if txt:
                self.blocks.append({"tag": self.cur_tag, "tekst": txt, "main": self.cur_main})
        self.cur = None

    def close(self):
        super().close()
        self._flush()
        if self.relaxed:
            self._flush_loose()


def _main_blocks(blocks: list[dict]) -> list[dict]:
    main = [b for b in blocks if b["main"]]
    use = main if sum(len(b["tekst"]) for b in main) >= 400 else blocks
    out, seen = [], set()
    for b in use:
        t = b["tekst"]
        heading = b["tag"] in ("h1", "h2", "h3", "h4")
        if (len(t) < 25 and not heading and b["tag"] != "li") or len(t) < 2 or t.lower() in seen:
            continue
        seen.add(t.lower())
        out.append({"rodzaj": "naglowek" if heading else "punkt" if b["tag"] == "li" else "akapit", "tekst": t})
    total, cut = 0, []
    for b in out:
        total += len(b["tekst"])
        if total > MAX_TEXT:
            break
        cut.append(b)
    return cut


# ---------------------------------------------------------------- przepis (schema.org/Recipe w JSON-LD)
def _iso_dur(s) -> str:
    m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:\d+S)?", str(s or "").strip(), re.I)
    if not m or not any(m.groups()):
        return ""
    d, h, mi = (int(x or 0) for x in m.groups())
    h += d * 24
    return " ".join(p for p in (f"{h} h" if h else "", f"{mi} min" if mi else "") if p)


def _texts(x) -> list[str]:
    if x is None:
        return []
    if isinstance(x, str):
        return [html.unescape(re.sub(r"<[^>]+>", " ", x)).strip()]
    if isinstance(x, list):
        return [t for i in x for t in _texts(i)]
    if isinstance(x, dict):
        if x.get("@type") in ("HowToSection",) or "itemListElement" in x:
            name = str(x.get("name") or "").strip()
            inner = _texts(x.get("itemListElement"))
            return ([f"— {name} —"] if name else []) + inner
        return _texts(x.get("text") or x.get("name"))
    return [str(x)]


def _walk(d):
    if isinstance(d, list):
        for i in d:
            yield from _walk(i)
    elif isinstance(d, dict):
        yield d
        for k in ("@graph", "mainEntity", "itemListElement"):
            if k in d:
                yield from _walk(d[k])


def recipe_from_ld(chunks: list[str]) -> dict | None:
    for raw in chunks:
        try:
            data = json.loads(raw.strip().rstrip(";"))
        except (ValueError, TypeError):
            continue
        for d in _walk(data):
            t = d.get("@type")
            if t == "Recipe" or (isinstance(t, list) and "Recipe" in t):
                ingr = [re.sub(r"\s+", " ", x).strip() for x in _texts(d.get("recipeIngredient") or d.get("ingredients"))]
                steps = [re.sub(r"\s+", " ", x).strip() for x in _texts(d.get("recipeInstructions"))]
                y = d.get("recipeYield")
                nut = d.get("nutrition") if isinstance(d.get("nutrition"), dict) else {}
                return {"nazwa": " ".join(_texts(d.get("name")))[:200],
                        "skladniki": [x for x in ingr if x], "kroki": [x for x in steps if x],
                        "czas_przygotowania": _iso_dur(d.get("prepTime")), "czas_gotowania": _iso_dur(d.get("cookTime")),
                        "czas_calkowity": _iso_dur(d.get("totalTime")),
                        "porcje": ", ".join(_texts(y))[:80] if y else "",
                        "kalorie": str(nut.get("calories") or "")[:40]}
    return None


def _run(page_html: str, level: int) -> _Text:
    p = _Text(level)
    try:
        p.feed(page_html)
        p.close()
    except Exception:          # bardzo zepsuty HTML — bierzemy, co zdążyło się wczytać
        pass
    return p


def _ld_article(chunks: list[str]) -> str:
    """Tekst artykułu z danych strukturalnych (schema.org Article/BlogPosting „articleBody”), jeśli strona go podaje."""
    for raw in chunks:
        try:
            data = json.loads(raw.strip().rstrip(";"))
        except (ValueError, TypeError):
            continue
        for d in _walk(data):
            body = d.get("articleBody") if isinstance(d, dict) else None
            if isinstance(body, str) and len(body) > 200:
                return html.unescape(re.sub(r"<[^>]+>", " ", body))
    return ""


def parse(page_html: str, url: str) -> dict:
    p = _run(page_html, 0)
    m = p.meta
    host = urllib.parse.urlsplit(url).hostname or ""
    blocks = _main_blocks(p.blocks)
    for level in (1, 2):                                          # 0.17.5: prawie nic — łagodniejsze próby
        if sum(len(b["tekst"]) for b in blocks) >= MIN_TEXT:
            break
        b2 = _main_blocks(_run(page_html, level).blocks)
        if sum(len(b["tekst"]) for b in b2) > sum(len(b["tekst"]) for b in blocks):
            blocks = b2
    if sum(len(b["tekst"]) for b in blocks) < MIN_TEXT:
        body = _ld_article(p.ld)
        if body:
            blocks = [{"rodzaj": "akapit", "tekst": x.strip()} for x in re.split(r"\n\s*\n|(?<=[.!?])\s{2,}", body) if len(x.strip()) > 20]
    title = (m.get("og:title") or re.sub(r"\s+", " ", p.title).strip()
             or next((b["tekst"] for b in blocks if b["rodzaj"] == "naglowek"), "") or host)
    img = m.get("og:image") or m.get("twitter:image") or ""
    return {"tytul": html.unescape(title)[:300], "strona": m.get("og:site_name") or re.sub(r"^www\.", "", host),
            "opis": html.unescape(m.get("og:description") or m.get("description") or "")[:600],
            "autor": m.get("author") or m.get("article:author") or "",
            "obraz": urllib.parse.urljoin(url, img) if img else "",
            "jezyk": "", "bloki": blocks, "przepis": recipe_from_ld(p.ld)}


# ---------------------------------------------------------------- streszczenie
PAGE_PROMPT = """Jesteś asystentem, który czyta stronę internetową za użytkownika i mówi mu konkretnie, co z niej wynika.
Dostajesz treść strony w ponumerowanych blokach [A1], [A2]… (nagłówki, akapity, punkty list). Treść może być w dowolnym
języku — odpowiadasz po polsku.

Odpowiedz WYŁĄCZNIE poprawnym JSON-em (bez komentarzy i bez ```), według schematu:
{{
 "typ": "przepis" | "trening" | "poradnik" | "wyklad" | "dokument" | "inne",
 "tytul": "krótki tytuł po polsku (3–6 słów)",
 "tytul_akcent": "druga, krótka część tytułu (2–4 słowa)",
 "teza": "jedno zdanie: o czym jest strona i co z niej wynika",
 "streszczenie": ["akapit 1", "akapit 2", "akapit 3 (opcjonalnie)"],
 "co_masz_zrobic": {{
   "skladniki": [{{"nazwa": "...", "ilosc": "... albo brak danych", "zrodlo": "strona"}}],
   "kroki": [{{"t": 0, "tekst": "...", "zrodlo": "strona"}}],
   "sprzet": ["..."], "czas": "...",
   "cwiczenia": [{{"nazwa": "...", "serie": "...", "powtorzenia": "...", "t": 0, "technika": "...", "zrodlo": "strona"}}],
   "wskazowki": ["..."], "bledy": ["..."], "wnioski": ["3–7 najważniejszych wniosków lub działań"],
   "fakty": [{{"t": 0, "tekst": "jeden konkretny fakt [A12]", "rodzaj": "liczba|osoba|data|miejsce|fakt", "zrodlo": "strona"}}]
 }},
 "najwazniejsze": [{{"t": 0, "tytul": "krótki tytuł", "opis": "1–2 zdania z odwołaniem [A…]", "zrodlo": "strona"}}],
 "szczera_ocena": "2–4 zdania (szacunek): czy warto, co wartościowe, czego brakuje, co wątpliwe",
 "czego_nie_wiadomo": ["..."],
 "pytania": ["3–5 pytań, które czytelnik mógłby zadać"]
}}

Zasady (obowiązkowe):
1. Wypełnij tylko pola pasujące do typu (przepis → skladniki/kroki/sprzet/czas; trening → cwiczenia/wskazowki/bledy;
   poradnik → kroki; dokument/artykuł → fakty i wnioski; inne → wnioski). Pozostałe zostaw puste.
2. Kroki i składniki tylko wtedy, gdy strona naprawdę je podaje — niczego nie dopisuj od siebie.
3. Niczego nie zmyślaj. Brak informacji → „brak danych”. W opisach dodawaj odwołania do bloków, np. [A7].
4. Pomiń reklamy, zachęty do subskrypcji, komentarze i nawigację, jeśli trafiły do treści.
5. 3–6 pozycji „najwazniejsze”.

Metadane: {meta}

TREŚĆ STRONY:
{text}
"""


def page_text(blocks: list[dict], limit: int | None = None) -> str:
    out, n = [], 0
    for i, b in enumerate(blocks, 1):
        line = f"[A{i}] " + ("## " if b["rodzaj"] == "naglowek" else "- " if b["rodzaj"] == "punkt" else "") + b["tekst"]
        n += len(line) + 1
        if limit and n > limit:
            out.append(f"[…] (dalsza część strony pominięta — {len(blocks) - i + 1} bloków)")
            break
        out.append(line)
    return "\n".join(out)


def _apply_recipe(d: dict, rec: dict) -> None:
    """Składniki i kroki z danych strukturalnych strony są dokładne — zastępują to, co odczytał model."""
    c = d.setdefault("co_masz_zrobic", {})
    if rec.get("skladniki"):
        c["skladniki"] = [{"nazwa": x, "ilosc": "", "zrodlo": "strona"} for x in rec["skladniki"]]
    if rec.get("kroki"):
        c["kroki"] = [{"t": 0, "tekst": x, "zrodlo": "strona"} for x in rec["kroki"]]
    czas = rec.get("czas_calkowity") or " + ".join(x for x in (rec.get("czas_przygotowania"), rec.get("czas_gotowania")) if x)
    if czas:
        c["czas"] = czas
    if rec.get("skladniki") or rec.get("kroki"):
        d["typ"] = "przepis"


def _empty_summary(info: dict) -> dict:
    return {"schema": "vidsum.summary/1", "typ": "przepis" if info.get("przepis") else "inne",
            "tytul": info["tytul"][:80], "tytul_akcent": "", "teza": info.get("opis") or "", "streszczenie": [],
            "co_masz_zrobic": {"skladniki": [], "kroki": [], "sprzet": [], "czas": "", "cwiczenia": [], "wskazowki": [],
                               "bledy": [], "wnioski": [], "fakty": []},
            "najwazniejsze": [], "momenty": [], "cytaty": [], "rozdzialy": [], "szczera_ocena": "",
            "czego_nie_wiadomo": [], "pytania": []}


# ---------------------------------------------------------------- raporty
TODO_TITLE = "Co trzeba zrobić (według strony)"


def page_md(a: dict, files_note: bool = True) -> str:
    z, st = a.get("zrodlo") or {}, a.get("strona") or {}
    d = (a.get("streszczenie") or {}).get("dane") or {}
    rec = st.get("przepis") or {}
    L = [f"# {z.get('tytul') or 'Strona'}", "",
         f"- **Link do {'posta' if z.get('rodzaj') == 'post' else 'strony'}:** {z.get('link') or z.get('url')}",
         f"- **Strona:** {z.get('autor') or '—'}" + (f" · **autor:** {st['autor_tekstu']}" if st.get("autor_tekstu") else ""),
         f"- **Przygotowane przez:** Vidsumly {(a.get('narzedzie') or {}).get('wersja', '')}, {a.get('utworzono') or ''}", ""]
    if files_note:
        L += ["> **W tym folderze:** ten raport (raport.md i raport.html), miniatura.jpg; zapisana strona i dane "
              "techniczne w folderze „techniczne”.", ""]
    if d.get("teza") or d.get("streszczenie"):
        L += ["## W skrócie [wniosek programu]", ""]
        if d.get("teza"):
            L += [f"**{d['teza']}**", ""]
        L += [p for x in d.get("streszczenie") or [] for p in (x, "")]
    if d.get("najwazniejsze"):
        L += ["## Najważniejsze [wniosek programu]", ""] + [f"- **{x['tytul']}** — {x.get('opis', '')}" for x in d["najwazniejsze"]] + [""]
    c = d.get("co_masz_zrobic") or {}
    for key, head in (("fakty", "Fakty"), ("wnioski", "Wnioski")):
        items = c.get(key) or []
        if items:
            L += [f"## {head} [wniosek programu]", ""] + [f"- {x['tekst'] if isinstance(x, dict) else x}" for x in items] + [""]
    if d.get("szczera_ocena"):
        L += ["## Szczera ocena [wniosek programu]", "", d["szczera_ocena"], ""]
    if not d.get("streszczenie") and a.get("braki"):
        L += ["## Uwagi", ""] + [f"- {g}" for g in a["braki"]] + [""]
    blocks = st.get("bloki") or []
    if blocks:
        L += ["## Treść " + ("posta" if z.get("rodzaj") == "post" else "strony"), "", "> Tekst ze strony bez menu, reklam i stopki. [A12] = blok nr 12 (odwołania w streszczeniu).", ""]
        prev = ""
        for i, b in enumerate(blocks, 1):
            if prev == "punkt" and b["rodzaj"] != "punkt":
                L.append("")                            # koniec listy — akapit nie dokleja się do punktu
            if b["rodzaj"] == "naglowek":
                L += [f"### {b['tekst']}", ""]
            elif b["rodzaj"] == "punkt":
                L.append(f"- {b['tekst']} `[A{i}]`")
            else:
                L += [f"{b['tekst']} `[A{i}]`", ""]
            prev = b["rodzaj"]
        L.append("")
    todo = []
    if c.get("skladniki"):
        todo += ["### Składniki", ""] + [f"- {x['nazwa']}" + (f" — {x['ilosc']}" if x.get("ilosc") and x["ilosc"] != "brak danych" else "")
                                         for x in c["skladniki"]] + [""]
    if c.get("sprzet"):
        todo += ["### Sprzęt", ""] + [f"- {x}" for x in c["sprzet"]] + [""]
    extra = [x for x in (f"czas: {c['czas']}" if c.get("czas") else "", f"porcje: {rec['porcje']}" if rec.get("porcje") else "",
                         f"kalorie: {rec['kalorie']}" if rec.get("kalorie") else "") if x]
    if extra:
        todo += ["### Czas i porcje", "", "- " + " · ".join(extra), ""]
    if c.get("kroki"):
        todo += ["### Kroki", ""]
        n = 0
        for x in c["kroki"]:
            m = re.fullmatch(r"— (.+) —", x["tekst"])
            if m:                                       # sekcja przepisu (HowToSection), np. „Sos”, „Ciasto”
                todo += ["", f"**{m.group(1)}**", ""]
            else:
                n += 1
                todo.append(f"{n}. {x['tekst']}")
        todo.append("")
    if c.get("cwiczenia"):
        todo += ["### Ćwiczenia", ""] + [f"- **{x['nazwa']}** {x.get('serie', '')} {x.get('powtorzenia', '')}".rstrip() for x in c["cwiczenia"]] + [""]
    if c.get("wskazowki"):
        todo += ["### Wskazówki", ""] + [f"- {x}" for x in c["wskazowki"]] + [""]
    if c.get("bledy"):
        todo += ["### Błędy, których unikać", ""] + [f"- {x}" for x in c["bledy"]] + [""]
    if todo:
        src = "dane przepisu zapisane w kodzie strony (dokładne)" if rec.get("skladniki") or rec.get("kroki") else "odczytane z treści strony"
        L += [f"## {TODO_TITLE}", "", f"Źródło: {src}.", ""] + todo
    return "\n".join(L).rstrip() + "\n"


def page_html(a: dict, thumb: str | None = None, img_src=None) -> str:
    """img_src(plik) → adres zdjęcia z posta w HTML (domyślnie „techniczne/obrazy/N.jpg” obok raportu)."""
    from .report import CSS, _inline, _md_to_html, _split
    md = page_md(a, files_note=False)
    head, secs = _split(md)
    pics = (a.get("strona") or {}).get("obrazy") or []
    src = img_src or (lambda f: "techniczne/" + f)
    gallery = ("<h2>Zdjęcia</h2><div class=\"frames\">" + "".join(
        f'<figure><img loading="lazy" src="{html.escape(src(p["file"]))}" alt="Zdjęcie {i}"><figcaption>'
        f'<b>Zdjęcie {i}</b>{(" — " + html.escape(p["opis"])) if p.get("opis") else ""}'
        f'{("<br><i>Napisy: " + html.escape(" | ".join(p["tekst"])) + "</i>") if p.get("tekst") else ""}</figcaption></figure>'
        for i, p in enumerate(pics, 1)) + "</div>") if pics else ""
    title_line, _, head_rest = head.partition("\n")
    title = title_line.lstrip("# ").strip()
    parts = [f'<section class="todo">{_md_to_html("## " + t + chr(10) + b)}</section>' if t == TODO_TITLE
             else _md_to_html("## " + t + "\n" + b) for t, b in secs]
    if gallery:                                      # zdjęcia przed „Co trzeba zrobić” (to zostaje na samym dole)
        at = next((i for i, (t, _) in enumerate(secs) if t == TODO_TITLE), len(parts))
        parts.insert(at, gallery)
    link = (a.get("zrodlo") or {}).get("link")
    top_img = f'<img src="{html.escape(thumb)}" alt="Miniatura strony">' if thumb else ""
    is_post = (a.get("zrodlo") or {}).get("rodzaj") == "post"
    open_link = f'<a class="film" href="{html.escape(link)}">↗ Otwórz {"post" if is_post else "stronę"}</a>' if link else ""
    return (f"<!DOCTYPE html><html lang=\"pl\"><head><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
            f"<title>{html.escape(title)}</title><style>{CSS}</style></head><body><main>"
            f"<div class=\"top\">{top_img}<div><h1>{_inline(title)}</h1>{_md_to_html(head_rest)}{open_link}</div></div>"
            + "\n".join(parts) + "</main></body></html>\n")


def claude_prompt(a: dict) -> str:
    z = a.get("zrodlo") or {}
    return ("Poniżej treść strony internetowej (bloki [A1]…). Streść ją po polsku: o czym jest, najważniejsze punkty "
            "z odwołaniami [A…], a jeśli to przepis lub poradnik — składniki i kroki (tylko te, które strona podaje).\n\n"
            f"Tytuł: {z.get('tytul')}\nLink do strony: {z.get('link')}\n\n"
            + page_text((a.get("strona") or {}).get("bloki") or []))


def _download_image(url: str, dest: Path) -> bool:
    if not re.match(r"https?://", url or ""):
        return False
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=20) as r:
            data = r.read(8_000_000)
    except (OSError, ValueError):
        return False
    if data[:3] == b"\xff\xd8\xff":
        dest.write_bytes(data)
        return True
    tmp = dest.with_suffix(".src")
    tmp.write_bytes(data)
    try:
        from .tools import find_tool, run
        run([find_tool("ffmpeg"), "-y", "-v", "error", "-i", str(tmp), "-frames:v", "1",
             "-vf", "scale='min(1280,iw)':-2", "-q:v", "3", str(dest)], timeout=60)
        return dest.is_file() and dest.stat().st_size > 0
    except Exception:
        return False
    finally:
        tmp.unlink(missing_ok=True)


def _safe(name: str) -> str:
    s = re.sub(r'[<>:"/\\|?*\x00-\x1f#]+', " ", name)
    return re.sub(r"\s+", "_", s).strip("._ ")[:60] or "strona"


# ---------------------------------------------------------------- całość
def analyze_page(url: str, opt, log=print) -> Path:
    """Strona → folder wyniku. Zwraca folder „techniczne” (jak analiza filmu)."""
    t0 = time.time()
    url = url.strip()
    if not is_page_link(url):
        raise PageError("To nie wygląda na link do strony (musi zaczynać się od http:// albo https://).")
    log(f"▶ Strona: {url}")
    log("  [1/3] pobieranie strony…")
    page, final, _ = fetch(url)
    info = parse(page, final)
    t_fetch = round(time.time() - t0, 1)
    nchars = sum(len(b["tekst"]) for b in info["bloki"])
    log(f"        „{info['tytul'][:80]}” — {len(info['bloki'])} bloków tekstu ({nchars} znaków)"
        + (", przepis w danych strony" if info["przepis"] else ""))
    if nchars < MIN_TEXT and not info["przepis"]:
        diag = Path(opt.out_root) / "_diagnostyka"
        saved = ""
        try:                                         # 0.17.5: zapis strony, żeby dało się sprawdzić, co przyszło
            diag.mkdir(parents=True, exist_ok=True)
            f = diag / f"strona_{_safe(urllib.parse.urlsplit(final).hostname or 'x')}_{int(time.time())}.html"
            f.write_text(page, encoding="utf-8")
            saved = f" Zapisałem pobraną stronę do sprawdzenia: {f}"
        except OSError:
            pass
        raise PageError(f"Na stronie prawie nie ma tekstu do streszczenia ({len(page)} znaków HTML, {nchars} znaków "
                        "tekstu) — strona może wczytywać treść skryptem albo wymagać logowania." + saved)
    return build_result(url, final, info, page, opt, log, t0, t_fetch)


def _describe_images(images: list[str], out: Path, opt, log) -> list[dict]:
    """0.17.6: zdjęcia z posta → techniczne/obrazy/N.jpg + opis modelem obrazu (ten sam co dla kadrów filmów)."""
    if not images:
        return []
    (out / "obrazy").mkdir(exist_ok=True)
    res: list[dict] = []
    for i, u in enumerate(images[:10], 1):
        f = out / "obrazy" / f"{i}.jpg"
        if _download_image(u, f):
            res.append({"file": f"obrazy/{i}.jpg", "url": u, "opis": "", "tekst": []})
    if not res:
        return res
    if getattr(opt, "vision", "ollama") != "ollama":    # Claude albo bez opisu obrazu — zdjęcia bez opisu
        return res
    log(f"        opis zdjęć ({len(res)})…")
    try:
        from .llm import LLMError, Ollama
        eng = Ollama(getattr(opt, "vision_model", None) or "qwen3-vl:4b-instruct", getattr(opt, "ollama_host", None))
        eng.ensure(log)
        for r in res:
            d = eng.describe_frame(out / r["file"], f"zdjęcie {r['file'].split('/')[-1][:-4]}")
            r["opis"] = " ".join(x for x in [d.get("scena") or "", "; ".join(d.get("czynnosci") or [])] if x).strip()
            r["tekst"] = [x for x in (d.get("tekst_na_ekranie") or []) + (d.get("napisy_na_przedmiotach") or []) if x]
    except Exception as e:      # model obrazu niedostępny — zdjęcia zostają bez opisu
        log(f"        ! opis zdjęć: {e}")
    return res


def build_result(url: str, final: str, info: dict, page: str, opt, log, t0: float, t_fetch: float,
                 kind: str = "strona", images: list[str] | None = None, raw_name: str = "strona.html") -> Path:
    """Wspólny koniec dla strony i posta (0.17.6): zdjęcia, streszczenie, analiza.json, raport.md/raport.html."""
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    out = Path(opt.out_root) / f"{_safe(info['tytul'])}_{stamp}" / "techniczne"
    out.mkdir(parents=True, exist_ok=True)
    log(f"  wyniki: {out}")
    (out / raw_name).write_text(page, encoding="utf-8")
    top = out.parent
    obrazy = _describe_images(images or [], out, opt, log)
    for n, r in enumerate(obrazy, 1):                # opisy zdjęć trafiają do treści — model streszcza też je
        info["bloki"].append({"rodzaj": "naglowek", "tekst": f"Zdjęcie {n}"})
        if r["opis"]:
            info["bloki"].append({"rodzaj": "akapit", "tekst": f"[opis zdjęcia — model obrazu] {r['opis']}"})
        if r["tekst"]:
            info["bloki"].append({"rodzaj": "akapit", "tekst": "Napisy na zdjęciu: " + " | ".join(r["tekst"])})
    if not info.get("obraz") and obrazy:
        info["obraz"] = obrazy[0]["url"]
    if obrazy and info["obraz"] == obrazy[0]["url"]:
        shutil.copyfile(out / obrazy[0]["file"], top / "miniatura.jpg")
        has_img = True
    else:
        has_img = bool(info["obraz"]) and _download_image(info["obraz"], top / "miniatura.jpg")
    on_partial = getattr(opt, "on_partial", None)
    if on_partial:                                   # kolejka: tytuł, link i okładka, zanim powstanie streszczenie
        try:
            on_partial("meta", {"tytul": info["tytul"], "autor": info["strona"], "url": url, "dlugosc_s": 0,
                                "miniatura": str(top / "miniatura.jpg") if has_img else None})
        except Exception:
            pass
    braki: list[str] = []
    meta = {"tytuł": info["tytul"], "strona": info["strona"], "link": url, "opis": info["opis"]}
    meta_txt = "; ".join(f"{k}: {v}" for k, v in meta.items() if v)
    data, engine_name, t_s = None, None, time.time()
    summary_mode = getattr(opt, "summary", "auto")
    if summary_mode != "brak":
        log("  [2/3] streszczenie…")
        from .llm import ClaudeCode, LLMError, Ollama
        from .summary import parse_summary
        try:
            if summary_mode == "claude":
                eng, engine_name = ClaudeCode(allow_api_key=getattr(opt, "allow_api_key", False)), "claude-code"
                text = page_text(info["bloki"])
            else:
                eng = Ollama(getattr(opt, "summary_model", None) or opt.text_model, getattr(opt, "ollama_host", None))
                engine_name = f"ollama:{eng.model}"
                eng.ensure(log)
                text = page_text(info["bloki"], PROMPT_TEXT)
            raw = eng.complete(PAGE_PROMPT.format(meta=meta_txt, text=text), as_json=True)
            data = parse_summary(raw, 0.0)
            if not data:
                braki.append("Model nie zwrócił poprawnego streszczenia — w raporcie jest pełna treść strony.")
        except LLMError as e:
            braki.append(f"Model tekstowy niedostępny ({e}) — w raporcie jest pełna treść strony, bez streszczenia.")
            log(f"        ! {e}")
    if data is None:
        data = _empty_summary(info)
    if info["przepis"]:
        _apply_recipe(data, info["przepis"])
    t_sum = round(time.time() - t_s, 1)
    total = round(time.time() - t0, 1)
    a = {"schema": "vidsum.analysis/1", "rodzaj_wyniku": "strona",
         "narzedzie": {"nazwa": "Vidsumly", "wersja": __version__},
         "utworzono": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
         "zrodlo": {"rodzaj": kind, "wejscie": url, "url": final, "link": url, "tytul": info["tytul"],
                    "autor": info["strona"], "plik": None, "dlugosc_s": 0, "film": None, "opis": info["opis"]},
         "ustawienia": {"tryb": "strona", "streszczenie": engine_name or "brak", "whisper": "—", "obraz": "—"},
         "czasy": {"razem_s": total, "pobieranie_s": t_fetch, "streszczenie_s": t_sum},
         "strona": {"bloki": info["bloki"], "przepis": info["przepis"], "obraz": info["obraz"], "obrazy": obrazy,
                    "autor_tekstu": info["autor"]},
         "streszczenie": {"silnik": engine_name, "dane": data}, "braki": braki,
         "kadry": [], "transkrypcja": {"segmenty": [], "jezyk": None}}
    from .summary import to_markdown
    try:
        a["streszczenie"]["markdown"] = to_markdown(data)
    except Exception:
        a["streszczenie"]["markdown"] = ""
    a["prompt_dla_claude"] = claude_prompt(a)
    log("  [3/3] raport…")
    thumb = None
    if has_img:
        shutil.copyfile(top / "miniatura.jpg", out / "okladka.jpg")      # okładka w Bibliotece (w „techniczne”)
        a["kadry"] = [{"t": 0, "file": "okladka.jpg"}]
        thumb = "miniatura.jpg"
    (out / "tekst_strony.md").write_text(page_text(info["bloki"]) + "\n", encoding="utf-8")
    (out / "analiza.json").write_text(json.dumps(a, ensure_ascii=False, indent=1), encoding="utf-8")
    (top / "raport.md").write_text(page_md(a), encoding="utf-8")
    (top / "raport.html").write_text(page_html(a, thumb), encoding="utf-8")
    (out / "przebieg.log").write_text(f"Strona: {url}\nCzas: {total} s\n" + "\n".join(braki) + "\n", encoding="utf-8")
    log(f"  ✔ gotowe w {total:.1f} s")
    return out
