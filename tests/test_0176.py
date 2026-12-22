"""0.17.6: posty bez filmu (zdjęcie, karuzela, tekst — Instagram, TikTok, Reddit…) i czytelniejsze błędy w kolejce."""
from __future__ import annotations

import functools
import json
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, SimpleHTTPRequestHandler, ThreadingHTTPServer

import pytest

from tests.test_0173_strona import _post, _wait_done, app  # noqa: F401  (fiksura app)
from vidsum import post
from vidsum.tools import find_tool

IG_ERR = ("DownloadError: ERROR: [Instagram] DcO8SjqFFE9: No video formats found!; please report this issue on "
          "https://github.com/yt-dlp/yt-dlp/issues?q= , filling out the appropriate issue template. Confirm you are "
          "on the latest version using yt-dlp -U")


@pytest.fixture(scope="module")
def imgs(tmp_path_factory):
    d = tmp_path_factory.mktemp("img")
    for i, c in enumerate(("red", "blue"), 1):
        subprocess.run([find_tool("ffmpeg"), "-v", "error", "-f", "lavfi", "-i", f"color=c={c}:s=320x320", "-frames:v", "1",
                        "-y", str(d / f"{i}.png")], check=True)
    reddit = [{"data": {"children": [{"kind": "t3", "data": {
        "title": "Najlepsza owsianka na masę?", "author": "kuchcik", "subreddit": "Polska_Kuchnia",
        "selftext": "Szukam przepisu.\n\n- 100 g płatków\n- 300 ml mleka\n- banan",
        "gallery_data": {"items": [{"media_id": "a1"}, {"media_id": "b2"}]},
        "media_metadata": {"a1": {"s": {"u": "/img/1.png?x=1&amp;y=2"}}, "b2": {"s": {"u": "/img/2.png"}}}}}]}},
        {"data": {"children": [
            {"kind": "t1", "data": {"author": "ania", "score": 3, "body": "Dodaj masło orzechowe."}},
            {"kind": "t1", "data": {"author": "bartek", "score": 50, "body": "Gotuj na mleku, nie na wodzie."}},
            {"kind": "t1", "data": {"author": "x", "score": 99, "body": "[deleted]"}},
            {"kind": "more", "data": {}}]}}]

    class H(SimpleHTTPRequestHandler):
        def do_GET(self):
            if self.path.startswith("/r/") and ".json" in self.path:
                base = f"http://127.0.0.1:{self.server.server_address[1]}"
                b = json.dumps(reddit).replace('"/img/', '"' + base + "/img/").encode()
                self.send_response(200); self.send_header("Content-Type", "application/json"); self.end_headers()
                self.wfile.write(b)
                return
            if self.path.startswith("/img/"):
                self.path = "/" + self.path.split("/img/")[1].split("?")[0]
            return super().do_GET()

        def log_message(self, *a):
            pass
    s = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(H, directory=str(d)))
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{s.server_address[1]}"
    s.shutdown()


def test_no_video_error_detection():
    assert post.is_no_video_error(IG_ERR)
    assert post.is_no_video_error("ERROR: [Reddit] abc: No media found")
    assert not post.is_no_video_error("HTTP Error 429: Too Many Requests")


def test_instagram_photo_and_carousel_from_ytdlp_info():
    single = {"id": "DcO8", "description": "Owsianka z jabłkiem 🍎\n\nSkładniki:\n- 80 g płatków\n- 1 jabłko",
              "uploader": "fitkuchnia", "thumbnails": [{"url": "https://cdn/small.jpg", "width": 150, "height": 150},
                                                      {"url": "https://cdn/big.jpg", "width": 1080, "height": 1350}]}
    p = post.post_from_info(single)
    assert p["obrazy"] == ["https://cdn/big.jpg"] and p["autor"] == "fitkuchnia"
    assert [b["tekst"] for b in p["bloki"]] == ["Owsianka z jabłkiem 🍎", "Składniki:", "- 80 g płatków", "- 1 jabłko"] or \
        any(b["rodzaj"] == "punkt" for b in p["bloki"]) or "80 g płatków" in json.dumps(p["bloki"], ensure_ascii=False)
    car = {"_type": "playlist", "description": "Karuzela: 3 śniadania", "uploader": "x",
           "entries": [{"thumbnail": "https://cdn/1.jpg"}, {"thumbnail": "https://cdn/2.jpg"}, {"thumbnail": "https://cdn/1.jpg"}]}
    assert post.post_from_info(car)["obrazy"] == ["https://cdn/1.jpg", "https://cdn/2.jpg"]


def test_reddit_gallery_text_and_comments(imgs):
    d = post.reddit_post(imgs + "/r/Polska_Kuchnia/comments/abc/najlepsza_owsianka/?utm=1")
    assert d["tytul"] == "Najlepsza owsianka na masę?" and d["autor"] == "u/kuchcik" and "r/Polska_Kuchnia" in d["strona"]
    assert d["obrazy"] == [imgs + "/img/1.png?x=1&y=2", imgs + "/img/2.png"]                       # &amp; → &
    texts = [b["tekst"] for b in d["bloki"]]
    assert "Szukam przepisu." in texts and "100 g płatków" in texts
    com = texts[texts.index("Najwyżej oceniane komentarze") + 1:]
    assert com[0].startswith("u/bartek (50 pkt)") and not any("[deleted]" in c for c in com)
    assert post.reddit_json_url("https://www.reddit.com/r/a/comments/b/c/?x=1") == \
        "https://www.reddit.com/r/a/comments/b/c.json?raw_json=1&limit=12"


@pytest.fixture()
def fake_models(monkeypatch):
    from vidsum import llm
    seen = {"vision": 0, "prompts": []}
    monkeypatch.setattr(llm.Ollama, "ensure", lambda self, log=print: None)

    def vision(self, image, t_label, light=False):
        seen["vision"] += 1
        return {"scena": f"Miska owsianki z owocami ({t_label})", "czynnosci": [], "tekst_na_ekranie": ["420 kcal"],
                "napisy_na_przedmiotach": []}
    monkeypatch.setattr(llm.Ollama, "describe_frame", vision)
    monkeypatch.setattr(llm.Ollama, "complete", lambda self, p, as_json=False, **k: seen["prompts"].append(p) or json.dumps(
        {"typ": "przepis", "tytul": "Owsianka", "teza": "Post pokazuje owsiankę [A1].", "streszczenie": ["Opis [A1]."],
         "najwazniejsze": [{"t": 0, "tytul": "Kalorie", "opis": "420 kcal na zdjęciu [A5]."}]}))
    return seen


def test_full_post_analysis_with_photos(imgs, tmp_path, monkeypatch, fake_models):
    monkeypatch.setattr(post, "ytdlp_post", lambda u, c=None: post.post_from_info(
        {"description": "Owsianka na masę 💪 zapisz na później!", "uploader": "fitkuchnia",
         "entries": [{"thumbnail": imgs + "/img/1.png"}, {"thumbnail": imgs + "/img/2.png"}]}))

    class Opt:
        out_root, summary, text_model, summary_model, ollama_host = tmp_path, "auto", "gemma3:4b", None, None
        vision, vision_model, allow_api_key, cookies_from_browser = "ollama", "qwen3-vl:4b-instruct", False, None
    url = "https://www.instagram.com/p/DcPE4oZIBFq/?utm_source=ig_web_copy_link"
    tech = post.analyze_post(url, Opt())
    top = tech.parent
    assert sorted(x.name for x in top.iterdir()) == ["miniatura.jpg", "raport.html", "raport.md", "techniczne"]
    assert sorted(x.name for x in (tech / "obrazy").iterdir()) == ["1.jpg", "2.jpg"] and fake_models["vision"] == 2
    a = json.loads((tech / "analiza.json").read_text(encoding="utf-8"))
    assert a["rodzaj_wyniku"] == "strona" and a["zrodlo"]["rodzaj"] == "post" and a["zrodlo"]["link"] == url
    assert "Instagram · fitkuchnia" == a["zrodlo"]["autor"]
    md = (top / "raport.md").read_text(encoding="utf-8")
    assert f"**Link do posta:** {url}" in md and "## Treść posta" in md and "Miska owsianki z owocami" in md
    assert "Napisy na zdjęciu: 420 kcal" in fake_models["prompts"][0]                    # model streszcza też zdjęcia
    h = (top / "raport.html").read_text(encoding="utf-8")
    assert 'src="techniczne/obrazy/1.jpg"' in h and "Otwórz post" in h


def test_worker_falls_back_to_post_when_no_video(app, monkeypatch):  # noqa: F811
    from vidsum import gui
    from vidsum.gui import Job
    called = []

    def no_video(src, opt, log):
        raise RuntimeError(IG_ERR)

    def fake_post(src, opt, log):
        called.append(src)
        d = app.results / "Post_1" / "techniczne"
        d.mkdir(parents=True)
        return d
    monkeypatch.setattr(gui, "analyze", no_video)
    monkeypatch.setattr(post, "analyze_post", fake_post)
    sett = {**app.job_settings(None), "tryb": "pelna"}
    j = Job("pp000001", "https://www.instagram.com/p/DcPE4oZIBFq/", "x", app.options(sett), None)
    j.settings = sett
    app.worker.submit(j)
    job = _wait_done(app)[0]
    assert job.status == "gotowe" and called == ["https://www.instagram.com/p/DcPE4oZIBFq/"]
    assert any("w tym poście nie ma filmu" in x for x in job.log) and job.opt.mode == "strona"


def test_ui_error_copy_hint_links_and_selection(app):  # noqa: F811
    pytest.importorskip("playwright.sync_api")
    from playwright.sync_api import sync_playwright
    from vidsum.gui import Job
    from vidsum.pipeline import Options
    app.worker.set_paused(True)
    url = "https://www.instagram.com/p/DcPE4oZIBFq/?utm_source=ig_web_copy_link"
    j = Job("e0000001", url, url, Options(), None)
    j.status, j.error, j.started, j.finished = "blad", IG_ERR, time.time() - 2, time.time()
    k = Job("e0000002", "https://youtu.be/abc", "https://youtu.be/abc", Options(), None)
    k.status, k.error, k.started, k.finished = "blad", "DownloadError: ERROR: [youtube] abc: HTTP Error 429: Too Many Requests", time.time() - 2, time.time()
    app.worker.jobs.update({j.id: j, k.id: k})
    with sync_playwright() as p:
        b = p.chromium.launch()
        ctx = b.new_context(viewport={"width": 1366, "height": 900}, permissions=["clipboard-read", "clipboard-write"])
        pg = ctx.new_page()
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.goto(app.base + "/?t=tok#/")
        pg.wait_for_selector("#queue .qerr")
        rows = pg.locator("#queue .qi")
        ig = rows.filter(has_text="DcO8SjqFFE9")
        assert "nie ma filmu" in ig.locator(".qhint").inner_text()
        yt = rows.filter(has_text="429")
        assert "wyłącz VPN" in yt.locator(".qhint").inner_text() and "Odczekaj" in yt.locator(".qhint").inner_text()
        a = ig.locator(".qerr a")                                          # link w błędzie — klikalny
        assert a.get_attribute("href") == "https://github.com/yt-dlp/yt-dlp/issues?q=" and a.get_attribute("target") == "_blank"
        name = ig.locator("a.name.nlink")                                  # sam link jako nazwa — klikalny
        assert name.get_attribute("href") == url and name.get_attribute("target") == "_blank"
        ig.locator(".qerr").click(position={"x": 5, "y": 5})
        pg.wait_for_function("document.querySelector('#toast').textContent.includes('Skopiowano błąd')")
        assert pg.evaluate("navigator.clipboard.readText()") == IG_ERR
        # zaznaczenie przetrwa odświeżanie kolejki (co 1,5 s)
        ig.locator(".qerr").evaluate("""e => { const r = document.createRange();
                               r.selectNodeContents(e); const s = getSelection(); s.removeAllRanges(); s.addRange(r); }""")
        time.sleep(3.2)
        assert "No video formats" in pg.evaluate("getSelection().toString()")
        assert not errors, errors
        b.close()
