"""0.17.0: raport.md i raport.html na wierzchu folderu wyniku + miniatura.jpg.

Treść raportu to „Raport z filmu” (note.llm_text): metadane, streszczenie, najważniejsze, cytaty, transkrypcja,
napisy z ekranu i opisy kadrów — z jedną zmianą: to, co trzeba zrobić według filmu (składniki, kroki, ćwiczenia,
wskazówki, błędy), trafia NA SAM DÓŁ, w sekcję „Co trzeba zrobić (według filmu)”. Gdy film nic takiego nie zawiera
(np. dokument), tej sekcji nie ma — nic nie jest dopisywane na siłę.

raport.html to ta sama treść do czytania w przeglądarce: z okładką, linkiem do filmu i zdjęciami kadrów
(z folderu „techniczne/kadry”). Jeden plik, bez internetu i bez zewnętrznych czcionek.
"""
from __future__ import annotations

import html
import re
import shutil
from pathlib import Path

from .note import llm_text

TODO_SECTIONS = ("Składniki", "Kroki", "Ćwiczenia", "Wskazówki", "Błędy, których unikać")
TODO_TITLE = "Co trzeba zrobić (według filmu)"


def _split(md: str) -> tuple[str, list[tuple[str, str]]]:
    """Nagłówek (do pierwszego „## ”) i lista sekcji (tytuł, treść)."""
    parts = re.split(r"(?m)^## ", md)
    head, secs = parts[0], []
    for p in parts[1:]:
        title, _, body = p.partition("\n")
        secs.append((title.strip(), body))
    return head, secs


def report_md(a: dict, files_note: bool = True) -> str:
    if a.get("rodzaj_wyniku") == "strona":             # 0.17.3: streszczenie strony internetowej
        from .webpage import page_md
        return page_md(a, files_note)
    return _video_md(a, files_note)


def _video_md(a: dict, files_note: bool = True) -> str:
    head, secs = _split(llm_text(a))
    todo = [(t, b) for t, b in secs if t in TODO_SECTIONS]
    rest = [(t, b) for t, b in secs if t not in TODO_SECTIONS]
    out = [head.rstrip()]
    if files_note:
        out.append("> **W tym folderze:** film, ten raport (raport.md i raport.html), miniatura.jpg; "
                   "szczegóły techniczne (transkrypcja .srt, kadry, analiza.json, przebieg) w folderze „techniczne”.")
    out.append("")
    for t, b in rest:
        out.append(f"## {t}\n{b.rstrip()}\n")
    if todo:
        out.append(f"## {TODO_TITLE}\n")
        for t, b in todo:
            out.append(f"### {t}\n{b.rstrip()}\n")
    return re.sub(r"\n{3,}", "\n\n", "\n".join(out)).strip() + "\n"


# ---------------------------------------------------------------- HTML
_INLINE = [(re.compile(r"\*\*(.+?)\*\*"), r"<strong>\1</strong>"), (re.compile(r"`([^`]+)`"), r"<code>\1</code>"),
           (re.compile(r"(?<![\"'=])(https?://[^\s<)]+)"), r'<a href="\1">\1</a>'),
           (re.compile(r"\[(L\d+(?:,L\d+)*\s+)?(\d{1,2}:\d{2}(?::\d{2})?)\]"), r'<span class="ts">\1\2</span>')]


def _inline(s: str) -> str:
    s = html.escape(s, quote=False)
    for rx, rep in _INLINE:
        s = rx.sub(rep, s)
    return s


def _md_to_html(md: str) -> str:
    out, para, lst = [], [], None

    def flush():
        nonlocal para, lst
        if para:
            out.append("<p>" + " ".join(_inline(x) for x in para) + "</p>")
            para = []
        if lst:
            out.append(f"</{lst}>")
            lst = None

    for line in md.splitlines():
        s = line.rstrip()
        m = re.match(r"^(#{1,3}) (.*)$", s)
        if m:
            flush()
            n = len(m.group(1))
            title = m.group(2)
            slug = re.sub(r"\W+", "-", title.lower()).strip("-")[:40]
            out.append(f'<h{n} id="{slug}">{_inline(title)}</h{n}>')
            continue
        if s.startswith(">"):
            flush()
            out.append(f"<blockquote>{_inline(s.lstrip('> ').strip())}</blockquote>")
            continue
        m = re.match(r"^(?:- |(\d+)\. )(.*)$", s)
        if m:
            kind = "ol" if m.group(1) else "ul"
            if para:
                out.append("<p>" + " ".join(_inline(x) for x in para) + "</p>")
                para = []
            if lst != kind:
                if lst:
                    out.append(f"</{lst}>")
                start = int(m.group(1)) if m.group(1) else 1        # 0.17.3: numeracja ciągła po nagłówku sekcji
                out.append(f'<ol start="{start}">' if kind == "ol" and start != 1 else f"<{kind}>")
                lst = kind
            out.append(f"<li>{_inline(m.group(2))}</li>")
            continue
        if not s.strip():
            flush()
            continue
        if lst:
            out.append(f"</{lst}>")
            lst = None
        if re.match(r"^\[L\d+ ", s):                 # linie transkrypcji: każda osobno
            out.append(f'<div class="tl">{_inline(s)}</div>')
            continue
        para.append(s)
    flush()
    return "\n".join(out)


CSS = """
:root{--bg:#F5EFE6;--paper:#FBF8F3;--ink:#0A0A0A;--ink2:#2b2824;--mut:#5c554b;--line:rgba(10,10,10,.12);--acc:#0369A1}
@media (prefers-color-scheme:dark){:root{--bg:#0f1316;--paper:#161b1f;--ink:#F5EFE6;--ink2:#d9d2c6;--mut:#a3acb2;--line:rgba(245,239,230,.14);--acc:#38BDF8}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.6 "Segoe UI",system-ui,-apple-system,sans-serif}
main{max-width:860px;margin:0 auto;padding:32px 22px 80px}
.top{display:grid;grid-template-columns:200px 1fr;gap:22px;align-items:start;margin-bottom:12px}
.top img{width:100%;border-radius:12px;display:block}
.top:not(:has(img)){grid-template-columns:1fr}
h1{font-size:30px;line-height:1.15;letter-spacing:-.02em;margin:0 0 12px}
h2{font-size:20px;margin:34px 0 10px;padding-top:12px;border-top:1px solid var(--line)}
h3{font-size:16px;margin:20px 0 6px}
p,li{color:var(--ink2)}ul,ol{padding-left:22px}li{margin:3px 0}
blockquote{margin:0;padding:2px 0 2px 12px;border-left:2px solid var(--line);color:var(--mut);font-size:13.5px}
a{color:var(--acc)}code{font-family:Consolas,monospace;font-size:.92em}
.ts{font:12.5px Consolas,monospace;color:var(--mut);white-space:nowrap}
.tl{font-size:14.5px;padding:2px 0;color:var(--ink2)}
.film{display:inline-block;margin:6px 0 0;padding:6px 12px;border:1px solid var(--line);border-radius:8px;text-decoration:none}
.frames{display:grid;grid-template-columns:repeat(auto-fill,minmax(180px,1fr));gap:12px;margin:10px 0}
.frames figure{margin:0;background:var(--paper);border:1px solid var(--line);border-radius:10px;overflow:hidden}
.frames img{width:100%;display:block;aspect-ratio:16/10;object-fit:cover;background:#000}
.frames figcaption{padding:8px 10px;font-size:13px;color:var(--ink2)}
.todo{background:var(--paper);border:1px solid var(--line);border-radius:14px;padding:4px 18px 14px;margin-top:34px}
.todo h2{border:0;margin-top:14px}
@media (max-width:640px){.top{grid-template-columns:1fr}}
@media print{body{background:#fff;color:#000}.frames figure,.todo{break-inside:avoid}}
"""


def report_html(a: dict, frames_prefix: str = "techniczne/", thumb: str | None = None, film: str | None = None) -> str:
    if a.get("rodzaj_wyniku") == "strona":
        from .webpage import page_html
        return page_html(a, thumb)
    md = report_md(a, files_note=False)
    head, secs = _split(md)
    title_line, _, head_rest = head.partition("\n")
    title = title_line.lstrip("# ").strip()
    parts = []
    for t, b in secs:
        if t.startswith("Kadry"):                  # opisy kadrów ze zdjęciami
            fr = [k for k in a.get("kadry") or [] if k.get("file")]
            figs = "".join(
                f'<figure><img loading="lazy" src="{html.escape(frames_prefix + k["file"])}" alt="">'
                f'<figcaption><span class="ts">{_ts(k.get("t"))}</span> {html.escape(((k.get("vision") or {}).get("scena") or ""))}</figcaption></figure>'
                for k in fr)
            parts.append(f"<h2>{_inline(t)}</h2><div class=\"frames\">{figs}</div>")
        elif t == TODO_TITLE:
            parts.append(f'<section class="todo">{_md_to_html("## " + t + chr(10) + b)}</section>')
        else:
            parts.append(_md_to_html("## " + t + "\n" + b))
    top_img = f'<img src="{html.escape(thumb)}" alt="Miniatura filmu">' if thumb else ""
    film_link = f'<a class="film" href="{html.escape(film)}">▶ Otwórz film</a>' if film else ""
    return (f"<!DOCTYPE html><html lang=\"pl\"><head><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
            f"<title>{html.escape(title)}</title><style>{CSS}</style></head><body><main>"
            f"<div class=\"top\">{top_img}<div><h1>{_inline(title.replace('Raport z filmu: ', ''))}</h1>{_md_to_html(head_rest)}{film_link}</div></div>"
            + "\n".join(parts) + "</main></body></html>\n")


def _ts(t) -> str:
    t = int(float(t or 0))
    return f"{t // 3600}:{t % 3600 // 60:02d}:{t % 60:02d}" if t >= 3600 else f"{t // 60:02d}:{t % 60:02d}"


def pick_thumbnail_frame(a: dict, tech: Path) -> Path | None:
    """Kadr na miniaturę, gdy serwis nie dał okładki (plik z dysku): opisany kadr najbliżej 1/4 długości
    (początek bywa czarny albo z planszą tytułową)."""
    fr = [k for k in a.get("kadry") or [] if k.get("file") and (tech / k["file"]).is_file()]
    if not fr:
        return None
    dur = float((a.get("zrodlo") or {}).get("dlugosc_s") or 0)
    described = [k for k in fr if (k.get("vision") or {}).get("scena")] or fr
    best = min(described, key=lambda k: abs(float(k.get("t") or 0) - dur / 4))
    return tech / best["file"]


def write_reports(a: dict, top: Path, tech: Path, thumbnail: Path | None = None) -> dict:
    """Zapisuje raport.md, raport.html i miniatura.jpg w `top` (folder wyniku). Zwraca, co powstało."""
    made = {}
    src = thumbnail if thumbnail and Path(thumbnail).is_file() else pick_thumbnail_frame(a, tech)
    if src:
        shutil.copyfile(src, top / "miniatura.jpg")
        made["miniatura"] = "okladka" if src == thumbnail else "kadr"
    film = (a.get("zrodlo") or {}).get("film") or ""
    film_rel = film[3:] if film.startswith("../") else None
    (top / "raport.md").write_text(report_md(a), encoding="utf-8")
    rel = tech.name + "/" if tech.parent == top else ""
    (top / "raport.html").write_text(report_html(a, rel, "miniatura.jpg" if src else None, film_rel), encoding="utf-8")
    made["raporty"] = True
    return made
