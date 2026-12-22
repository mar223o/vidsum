"""0.17.8: samodzielna aktualizacja yt-dlp (PyPI, sha256) oraz wklejanie: przycisk „Wklej” i menu pod prawym przyciskiem."""
from __future__ import annotations

import hashlib
import io
import json
import os
import subprocess
import sys
import threading
import time
import urllib.request
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from tests.test_0173_strona import app  # noqa: F401  (fiksura)

ROOT = Path(__file__).parent.parent


def _wheel(version: str, extra: dict | None = None) -> bytes:
    b = io.BytesIO()
    files = {"yt_dlp/__init__.py": f"__version__ = {version!r}\nNOWY = True\n",
             "yt_dlp/version.py": f"__version__ = {version!r}\n",
             f"yt_dlp-{version}.dist-info/METADATA": "Name: yt-dlp\n", **(extra or {})}
    with zipfile.ZipFile(b, "w") as z:
        for k, v in files.items():          # stała data — te same bajty przy każdym zapytaniu (suma sha256 z „PyPI”)
            z.writestr(zipfile.ZipInfo(k, date_time=(2020, 1, 1, 0, 0, 0)), v)
    return b.getvalue()


@pytest.fixture()
def pypi():
    state = {"version": "2099.1.1", "bad_sha": False, "extra": {"yt_dlp/../ZLY.py": "x"}, "hits": 0}

    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            state["hits"] += 1
            base = f"http://127.0.0.1:{self.server.server_address[1]}"
            whl = _wheel(state["version"], state["extra"])
            if self.path.startswith("/pypi"):
                sha = "0" * 64 if state["bad_sha"] else hashlib.sha256(whl).hexdigest()
                body = json.dumps({"info": {"version": state["version"], "requires_python": state.get("py")}, "urls": [
                    {"packagetype": "sdist", "filename": "yt_dlp.tar.gz", "url": base + "/x.tgz", "digests": {"sha256": "1"}},
                    {"packagetype": "bdist_wheel", "filename": f"yt_dlp-{state['version']}-py3-none-any.whl",
                     "url": base + "/whl", "digests": {"sha256": sha}}]}).encode()
            else:
                body = whl
            self.send_response(200); self.end_headers(); self.wfile.write(body)

        def log_message(self, *a):
            pass
    s = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    state["url"] = f"http://127.0.0.1:{s.server_address[1]}/pypi/yt-dlp/json"
    yield state
    s.shutdown()


def test_install_newer_ytdlp_and_throttle(pypi, tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    from vidsum import ytdlp_update as yu
    r = yu.check_and_install(pypi["url"])
    assert r["nowa"] is True and r["wersja"] == "2099.1.1" and r["blad"] is None, r
    ov = yu.active_overlay()
    assert ov and ov.name == "2099.1.1" and (ov / "yt_dlp" / "__init__.py").is_file()
    assert not (ov / "ZLY.py").exists() and not (ov.parent / "ZLY.py").exists()          # ścieżki „..” odrzucone
    assert not list(ov.glob("*.dist-info"))
    assert yu.check_and_install(pypi["url"]).get("pominieto")                            # raz na dobę
    hits = pypi["hits"]
    assert yu.check_and_install(pypi["url"], force=True)["nowa"] is False and pypi["hits"] == hits + 1   # aktualna


def test_bad_checksum_is_rejected(pypi, tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    from vidsum import ytdlp_update as yu
    pypi["bad_sha"] = True
    r = yu.check_and_install(pypi["url"], force=True)
    assert r["nowa"] is False and "sha256" in r["blad"] and yu.active_overlay() is None


def test_newer_ytdlp_is_used_at_startup(pypi, tmp_path):
    env = {**os.environ, "LOCALAPPDATA": str(tmp_path), "PYTHONPATH": str(ROOT)}
    code = ("import sys; from vidsum import ytdlp_update as yu; print(yu.check_and_install(sys.argv[1])['nowa']); "
            "print(yu.activate()); import yt_dlp; print(getattr(yt_dlp, 'NOWY', False))")
    out = subprocess.run([sys.executable, "-c", code, pypi["url"]], env=env, capture_output=True, text=True, timeout=60)
    assert out.stdout.split() == ["True", "2099.1.1", "True"], out.stderr      # zainstalowany i od razu użyty
    code2 = "from vidsum import ytdlp_update as yu; print(yu.activate()); import yt_dlp; print(getattr(yt_dlp, 'NOWY', False))"
    out2 = subprocess.run([sys.executable, "-c", code2], env=env, capture_output=True, text=True, timeout=60)
    assert out2.stdout.split() == ["2099.1.1", "True"], out2.stderr             # następne uruchomienie


def test_older_overlay_than_builtin_is_ignored(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    from vidsum import ytdlp_update as yu
    d = yu._root() / "2000.1.1" / "yt_dlp"
    d.mkdir(parents=True)
    (d / "__init__.py").write_text("")
    (yu._root() / "aktualna.txt").write_text("2000.1.1")
    monkeypatch.delitem(sys.modules, "yt_dlp", raising=False)
    assert yu.activate() is None                     # nowy instalator przyniósł świeższy — stary katalog pomijamy


def _get(base, path):
    with urllib.request.urlopen(urllib.request.Request(base + path, headers={"X-Token": "tok"})) as r:
        return json.loads(r.read())


def test_clipboard_and_ytdlp_endpoints(app, monkeypatch):  # noqa: F811
    from vidsum import clipboard
    monkeypatch.setattr(clipboard, "read_text", lambda: "https://www.instagram.com/reel/ABC/")
    assert _get(app.base, "/api/schowek") == {"tekst": "https://www.instagram.com/reel/ABC/"}
    y = _get(app.base, "/api/ytdlp")
    assert y["wbudowana"] and y["wersja"]


def test_ui_paste_button_and_right_click_menu(app, monkeypatch):  # noqa: F811
    pytest.importorskip("playwright.sync_api")
    from playwright.sync_api import sync_playwright
    from vidsum import clipboard
    monkeypatch.setattr(clipboard, "read_text", lambda: "https://youtu.be/zserwera11")
    with sync_playwright() as p:
        b = p.chromium.launch()
        # 1) przeglądarka daje schowek
        ctx = b.new_context(permissions=["clipboard-read", "clipboard-write"])
        pg = ctx.new_page()
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.goto(app.base + "/?t=tok#/")
        pg.wait_for_selector("#pastebtn")
        pg.evaluate("navigator.clipboard.writeText('  https://www.instagram.com/p/DcPE4oZIBFq/  ')")
        pg.click("#pastebtn")
        pg.wait_for_function("document.querySelector('#links').value.length > 0")
        assert pg.input_value("#links") == "https://www.instagram.com/p/DcPE4oZIBFq/"
        pg.evaluate("navigator.clipboard.writeText('https://youtu.be/drugilink11')")
        pg.click("#pastebtn")                                            # drugi link — w nowej linii
        pg.wait_for_function("document.querySelector('#links').value.includes('drugilink')")
        assert pg.input_value("#links").split("\n") == ["https://www.instagram.com/p/DcPE4oZIBFq/", "https://youtu.be/drugilink11"]
        # menu pod prawym przyciskiem
        pg.fill("#links", "")
        pg.evaluate("navigator.clipboard.writeText('https://www.tiktok.com/@a/video/1')")
        pg.click("#links", button="right")
        pg.wait_for_selector("#ctxmenu")
        assert pg.locator("#ctxmenu button").all_inner_texts()[0].startswith("Wklej")
        assert pg.locator('#ctxmenu [data-c="copy"]').is_disabled()
        pg.click('#ctxmenu [data-c="paste"]')
        pg.wait_for_function("document.querySelector('#links').value.length > 0")
        assert pg.input_value("#links") == "https://www.tiktok.com/@a/video/1" and pg.locator("#ctxmenu").count() == 0
        pg.click("body", button="right", position={"x": 5, "y": 5})     # poza polem tekstowym — bez menu
        assert pg.locator("#ctxmenu").count() == 0
        assert not errors, errors
        ctx.close()
        # 2) przeglądarka odmawia — wkleja program (/api/schowek)
        ctx2 = b.new_context()
        pg2 = ctx2.new_page()
        pg2.goto(app.base + "/?t=tok#/")
        pg2.wait_for_selector("#pastebtn")
        pg2.evaluate("() => { navigator.clipboard.readText = () => Promise.reject(new Error('NotAllowedError')); }")
        pg2.click("#pastebtn")
        pg2.wait_for_function("document.querySelector('#links').value.length > 0")
        assert pg2.input_value("#links") == "https://youtu.be/zserwera11"
        b.close()


def test_skips_version_needing_newer_python(pypi, tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    from vidsum import ytdlp_update as yu
    pypi["py"] = ">=3.99"
    r = yu.check_and_install(pypi["url"], force=True)
    assert r["nowa"] is False and "wymaga Pythona 3.99+" in r["blad"] and yu.active_overlay() is None
    pypi["py"] = f">={sys.version_info[0]}.{sys.version_info[1]}"
    assert yu.check_and_install(pypi["url"], force=True)["nowa"] is True
