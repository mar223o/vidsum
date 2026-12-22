"""0.17.6: analiza posta bez filmu — zdjęcie / karuzela / tekst (Instagram, TikTok, Facebook, X, Reddit…).

Kiedy: link, który yt-dlp zna, ale nie ma w nim filmu („No video formats found”, „No media found”…). Wtedy:
- Reddit — publiczne dane wpisu w JSON (dopisanie „.json” do adresu): tytuł, treść, zdjęcia, najlepsze komentarze;
- pozostałe serwisy — informacje z yt-dlp bez pobierania filmu (opis/podpis, autor, zdjęcia), a gdy to nie wyjdzie —
  metadane strony (og:description, og:image).
Zdjęcia: techniczne/obrazy/N.jpg + opis modelem obrazu (ten sam co dla kadrów). Raport i folder jak przy stronie.
"""
from __future__ import annotations

import html
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from .webpage import UA, PageError, build_result, fetch, parse

NO_VIDEO = re.compile(r"No video formats found|No media found|There (?:is|'s) no video|does not contain (?:a )?video|"
                      r"This post does not have a video", re.I)


def is_no_video_error(msg: str) -> bool:
    return bool(NO_VIDEO.search(str(msg or "")))


def _host(url: str) -> str:
    return re.sub(r"^(www|old|m|new)\.", "", (urllib.parse.urlsplit(url).hostname or "").lower())


def _service(url: str) -> str:
    h = _host(url)
    for key, name in (("instagram.com", "Instagram"), ("tiktok.com", "TikTok"), ("reddit.com", "Reddit"),
                      ("redd.it", "Reddit"), ("facebook.com", "Facebook"), ("fb.watch", "Facebook"),
                      ("x.com", "X"), ("twitter.com", "X"), ("threads.net", "Threads")):
        if h == key or h.endswith("." + key):
            return name
    return h or "post"


def _blocks_from_text(text: str) -> list[dict]:
    out = []
    for para in re.split(r"\n\s*\n", text or ""):
        lines = [x.strip() for x in para.splitlines() if x.strip()]
        if not lines:
            continue
        if all(re.match(r"^([-•*·]|\d+[.)])\s+", x) for x in lines) and len(lines) > 1:
            out += [{"rodzaj": "punkt", "tekst": re.sub(r"^([-•*·]|\d+[.)])\s+", "", x)} for x in lines]
        else:
            out.append({"rodzaj": "akapit", "tekst": " ".join(lines)})
    return out


# ------------------------------------------------------------------ Reddit
def reddit_json_url(url: str) -> str:
    p = urllib.parse.urlsplit(url)
    path = p.path.rstrip("/")
    if not path.endswith(".json"):
        path += ".json"
    return urllib.parse.urlunsplit((p.scheme or "https", p.netloc, path, "raw_json=1&limit=12", ""))


def reddit_post(url: str, timeout: float = 30) -> dict:
    req = urllib.request.Request(reddit_json_url(url), headers={"User-Agent": "Vidsumly/0.17 (lokalny program)"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = json.loads(r.read(4_000_000).decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        raise PageError(f"Reddit odpowiedział błędem {e.code}"
                        + (" — za dużo zapytań, odczekaj chwilę." if e.code == 429 else ".")) from e
    except (OSError, ValueError) as e:
        raise PageError(f"Nie udało się pobrać wpisu z Reddita ({type(e).__name__}).") from e
    try:
        post = data[0]["data"]["children"][0]["data"]
    except (KeyError, IndexError, TypeError) as e:
        raise PageError("Reddit nie zwrócił wpisu (może być usunięty albo prywatny).") from e
    imgs: list[str] = []
    meta = post.get("media_metadata") or {}
    for it in (post.get("gallery_data") or {}).get("items") or []:
        m = meta.get(it.get("media_id")) or {}
        u = (m.get("s") or {}).get("u") or (m.get("s") or {}).get("gif")
        if u:
            imgs.append(html.unescape(u))
    if not imgs:
        dest = post.get("url_overridden_by_dest") or ""
        if re.search(r"\.(jpe?g|png|webp|gif)(\?|$)", dest, re.I):
            imgs.append(dest)
        else:
            for im in (post.get("preview") or {}).get("images") or []:
                u = (im.get("source") or {}).get("url")
                if u:
                    imgs.append(html.unescape(u))
    comments = []
    try:
        for c in data[1]["data"]["children"]:
            d = c.get("data") or {}
            if c.get("kind") == "t1" and d.get("body") and d.get("body") not in ("[deleted]", "[removed]"):
                comments.append((d.get("score") or 0, d.get("author") or "?", d["body"]))
    except (KeyError, IndexError, TypeError):
        pass
    comments = sorted(comments, key=lambda x: -x[0])[:8]
    blocks = _blocks_from_text(post.get("selftext") or "")
    link_out = post.get("url_overridden_by_dest") or ""
    if link_out and not imgs and "reddit.com" not in link_out:
        blocks.append({"rodzaj": "akapit", "tekst": f"Link we wpisie: {link_out}"})
    if comments:
        blocks.append({"rodzaj": "naglowek", "tekst": "Najwyżej oceniane komentarze"})
        blocks += [{"rodzaj": "punkt", "tekst": f"u/{a} ({s} pkt): {re.sub(r'\s+', ' ', b)[:600]}"} for s, a, b in comments]
    return {"tytul": post.get("title") or "Wpis z Reddita", "autor": f"u/{post.get('author')}" if post.get("author") else "",
            "strona": f"Reddit · r/{post.get('subreddit')}" if post.get("subreddit") else "Reddit",
            "opis": "", "bloki": blocks, "obrazy": imgs, "surowe": json.dumps(data, ensure_ascii=False)[:2_000_000]}


# ------------------------------------------------------------------ yt-dlp (Instagram, TikTok, X, Facebook…)
def _best_thumb(thumbs) -> str | None:
    best, area = None, -1
    for t in thumbs or []:
        u = t.get("url")
        if not u:
            continue
        a = (t.get("width") or 0) * (t.get("height") or 0) or (t.get("preference") or 0)
        if a >= area:
            best, area = u, a
    return best


def ytdlp_post(url: str, cookies_from_browser: str | None = None) -> dict:
    import yt_dlp
    from .fetch import cookie_opts, forget_cookies, with_login_fallback
    opts = {"quiet": True, "no_warnings": True, "skip_download": True, "ignore_no_formats_error": True,
            "noplaylist": False}

    def run(cookies):
        with yt_dlp.YoutubeDL(cookie_opts(dict(opts), cookies)) as ydl:
            try:
                return ydl.extract_info(url, download=False, process=False)
            finally:
                forget_cookies(ydl)
    info, _ = with_login_fallback(run, cookies_from_browser, log=lambda m: None)   # 0.17.11
    return post_from_info(info or {})


def post_from_info(info: dict) -> dict:
    entries = [e for e in (info.get("entries") or []) if isinstance(e, dict)]
    imgs: list[str] = []
    for e in entries or [info]:
        u = _best_thumb(e.get("thumbnails")) or e.get("thumbnail")
        if not u and e.get("url") and re.search(r"\.(jpe?g|png|webp)(\?|$)", str(e["url"]), re.I):
            u = e["url"]
        if u and u not in imgs:
            imgs.append(u)
    if not imgs and (info.get("thumbnail") or info.get("thumbnails")):
        imgs.append(_best_thumb(info.get("thumbnails")) or info["thumbnail"])
    text = info.get("description") or ""
    title = info.get("title") or ""
    if not text and entries:
        text = entries[0].get("description") or ""
    if title and text.startswith(title[:40]):
        title = ""
    autor = info.get("uploader") or info.get("channel") or info.get("uploader_id") or ""
    return {"tytul": (title or (text.split("\n")[0][:90] if text else "") or f"Post {autor}".strip()),
            "autor": autor, "opis": "", "bloki": _blocks_from_text(text), "obrazy": imgs,
            "surowe": json.dumps({k: info.get(k) for k in ("id", "title", "description", "uploader", "timestamp",
                                                           "like_count", "comment_count", "webpage_url")},
                                 ensure_ascii=False, default=str)}


def meta_post(url: str) -> dict:
    """Ostatnia deska: metadane strony posta (og:description — u Instagrama zwykle podpis, og:image — zdjęcie)."""
    page, final, _ = fetch(url)
    i = parse(page, final)
    desc = i.get("opis") or ""
    m = re.search(r':\s*["“](.+)["”]\s*\.?$', desc, re.S)        # IG: „123 likes, 4 comments - autor on …: "podpis"”
    text = m.group(1) if m else desc
    return {"tytul": i["tytul"], "autor": "", "opis": "", "bloki": _blocks_from_text(text) or i["bloki"],
            "obrazy": [i["obraz"]] if i.get("obraz") else [], "surowe": page}


# ------------------------------------------------------------------ całość
def analyze_post(url: str, opt, log=print) -> Path:
    t0 = time.time()
    url = url.strip()
    svc = _service(url)
    log(f"▶ Post ({svc}): {url}")
    log("  [1/3] pobieranie posta (podpis, zdjęcia)…")
    errors = []
    data = None
    tries = [("reddit", reddit_post)] if svc == "Reddit" else []
    tries += [("yt-dlp", lambda u: ytdlp_post(u, getattr(opt, "cookies_from_browser", None))), ("strona", meta_post)]
    for name, fn in tries:
        try:
            d = fn(url)
        except Exception as e:                       # każda droga może zawieść (logowanie, limit, zmiana serwisu)
            errors.append(f"{name}: {str(e)[:200]}")
            continue
        if d.get("bloki") or d.get("obrazy"):
            data = d
            break
        errors.append(f"{name}: brak treści")
    if not data:
        raise PageError(f"Nie udało się odczytać posta ({svc}) — ani tekstu, ani zdjęć. " + " · ".join(errors))
    t_fetch = round(time.time() - t0, 1)
    log(f"        „{data['tytul'][:80]}” — {len(data['bloki'])} bloków tekstu, {len(data['obrazy'])} zdjęć")
    info = {"tytul": data["tytul"][:300] or f"Post ({svc})",
            "strona": svc + (f" · {data['autor']}" if data.get("autor") and svc != "Reddit" else "")
            if not str(data.get("strona", "")).startswith("Reddit") else data["strona"],
            "opis": data.get("opis") or "", "autor": data.get("autor") or "", "obraz": "",
            "bloki": data["bloki"], "przepis": None}
    return build_result(url, url, info, data.get("surowe") or "", opt, log, t0, t_fetch, kind="post",
                        images=data["obrazy"], raw_name="post.json" if svc == "Reddit" else "post.txt")
