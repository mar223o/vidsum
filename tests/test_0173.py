"""0.17.3: kadr z chwili, w której nie ma już obrazu (dźwięk dłuższy niż wideo — częste w rolkach z Instagrama).
Na Windows ffmpeg kończył się błędem -22 („Could not open encoder before EOF”), na Linuksie po cichu nie zapisywał
pliku — w obu przypadkach cała analiza padała."""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from vidsum.media import extract_frame, video_stream_duration
from vidsum.tools import ToolError, find_tool


@pytest.fixture(scope="module")
def long_audio(tmp_path_factory) -> Path:
    p = tmp_path_factory.mktemp("la") / "obraz 2 s, dźwięk 6 s.mp4"
    subprocess.run([find_tool("ffmpeg"), "-v", "error", "-f", "lavfi", "-i", "testsrc=size=320x240:rate=25:duration=2",
                    "-f", "lavfi", "-i", "sine=frequency=440:duration=6", "-map", "0:v", "-map", "1:a",
                    "-c:v", "mpeg4", "-q:v", "5", "-c:a", "aac", "-y", str(p)], check=True)
    return p


def _jpeg(p: Path) -> bool:
    return p.is_file() and p.read_bytes()[:2] == b"\xff\xd8"


def test_video_shorter_than_file(long_audio):
    assert abs(video_stream_duration(long_audio) - 2.0) < 0.1


@pytest.mark.parametrize("t", [0.5, 2.5, 4.0, 5.9])
def test_frame_after_video_end_uses_last_picture(long_audio, tmp_path, t):
    out = extract_frame(long_audio, t, tmp_path / f"k{t}.jpg", width=256)
    assert _jpeg(out)


def test_no_picture_at_all_gives_clear_error(tmp_path):
    audio = tmp_path / "sam_dzwiek.m4a"
    subprocess.run([find_tool("ffmpeg"), "-v", "error", "-f", "lavfi", "-i", "sine=duration=2", "-c:a", "aac",
                    "-y", str(audio)], check=True)
    with pytest.raises(ToolError, match="Nie udało się zapisać kadru z 1.00 s"):
        extract_frame(audio, 1.0, tmp_path / "k.jpg")


def test_full_analysis_of_long_audio_video(long_audio, tmp_path):
    from vidsum.cli import main
    rc = main(["--bez-ocr", str(long_audio), "-o", str(tmp_path), "--obraz", "brak", "--streszczenie", "brak"])
    assert rc == 0
    tech = next(tmp_path.glob("*/techniczne"))
    assert all(_jpeg(k) for k in (tech / "kadry").glob("*.jpg")) and list((tech / "kadry").glob("*.jpg"))
    assert _jpeg(tech.parent / "miniatura.jpg")


# ---- 0.17.3: telefon (ntfy), blokada usypiania, okładka i link w kolejce
import json  # noqa: E402
import threading  # noqa: E402
import time  # noqa: E402
import urllib.request  # noqa: E402
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer  # noqa: E402


@pytest.fixture()
def ntfy():
    got, status = [], {"code": 200}

    class H(BaseHTTPRequestHandler):
        def do_POST(self):
            got.append((self.path, self.headers.get("Content-Type"),
                        json.loads(self.rfile.read(int(self.headers["Content-Length"])).decode("utf-8"))))
            self.send_response(status["code"]); self.end_headers(); self.wfile.write(b"{}")

        def log_message(self, *a):
            pass
    s = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{s.server_address[1]}", got, status
    s.shutdown()


def test_phone_publishes_json_to_server_root(ntfy):
    from vidsum import notify
    url, got, status = ntfy
    assert notify.phone("vidsumly-abc_1", 'Gotowe: "żółć"', "Analiza pełna", url) == (True, "")
    path, ctype, body = got[0]
    assert path == "/" and ctype == "application/json"
    assert body == {"topic": "vidsumly-abc_1", "title": 'Gotowe: "żółć"', "message": "Analiza pełna", "tags": ["film_projector"]}
    status["code"] = 429
    ok, err = notify.phone("vidsumly-abc_1", "a", "b", url)
    assert not ok and "429" in err
    assert notify.phone("zła nazwa!", "a", "b", url)[0] is False and len(got) == 2     # nic nie wysłano
    assert notify.phone("x" * 65, "a", "b", url)[0] is False
    assert notify.phone("ok", "a", "b", "ftp://zly")[0] is False


@pytest.fixture()
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    monkeypatch.setenv("OLLAMA_HOST", "http://127.0.0.1:9")
    from vidsum import gui, notify
    toasts = []
    monkeypatch.setattr(notify, "toast", lambda t, b: toasts.append((t, b)) or True)
    a = gui.App(tmp_path / "wyniki", "tok")
    a.toasts = toasts
    return a


def _done(app, title, ok=True):
    from vidsum.gui import Job
    from vidsum.pipeline import Options
    j = Job(f"j{len(app.notices)}{title[:3]}", "https://youtu.be/x", "x", Options(), None)
    j.status, j.partial["meta"] = ("gotowe" if ok else "blad"), {"tytul": title}
    j.error = None if ok else "DownloadError: HTTP 429"
    app.job_ended(j)


def _wait(pred, s=3):
    end = time.time() + s
    while time.time() < end and not pred():
        time.sleep(0.02)
    return pred()


def test_phone_channel_independent_of_windows(app, ntfy):
    url, got, _ = ntfy
    app.save_settings({"ntfy_serwer": url, "ntfy_kanal": "vidsumly-test", "telefon": "kazdy", "powiadomienia": "wylaczone"})
    _done(app, "Frytki z piekarnika")
    assert _wait(lambda: len(got) == 1)
    assert got[0][2]["title"] == "Gotowe: Frytki z piekarnika" and app.toasts == []          # Windows wyłączone
    app.save_settings({"telefon_tytul": False, "powiadomienia": "kazdy"})
    _done(app, "Tajny przepis", ok=False)
    assert _wait(lambda: len(got) == 2)
    assert "Tajny" not in json.dumps(got[1][2], ensure_ascii=False)                            # bez tytułu na telefonie
    assert _wait(lambda: app.toasts and "Tajny przepis" in app.toasts[-1][0])                  # Windows z tytułem
    assert app.phone_last["ok"] is True


def test_phone_off_without_valid_topic(app, ntfy):
    url, got, _ = ntfy
    app.save_settings({"ntfy_serwer": url, "ntfy_kanal": "", "telefon": "kazdy"})
    _done(app, "A")
    time.sleep(0.3)
    assert got == []


def test_phone_test_endpoint(app, ntfy):
    from vidsum import gui
    url, got, status = ntfy
    app.save_settings({"ntfy_serwer": url, "ntfy_kanal": "vidsumly-test"})
    s = ThreadingHTTPServer(("127.0.0.1", 0), gui.make_handler(app))
    threading.Thread(target=s.serve_forever, daemon=True).start()
    req = urllib.request.Request(f"http://127.0.0.1:{s.server_address[1]}/api/telefon/test", data=b"{}",
                                 headers={"X-Token": "tok"}, method="POST")
    with urllib.request.urlopen(req) as r:
        assert json.loads(r.read())["ok"] is True
    assert got[0][2]["title"] == "Vidsumly: test"
    status["code"] = 500
    with pytest.raises(urllib.error.HTTPError) as e:
        urllib.request.urlopen(req)
    assert e.value.code == 502
    s.shutdown()


def test_worker_keeps_computer_awake_only_while_working(app, monkeypatch):
    from vidsum import gui, power
    calls = []
    # tylko wywołania z wątku TEJ kolejki (na Windows kończyły się w tle kolejki z wcześniejszych testów)
    monkeypatch.setattr(power, "keep_awake", lambda on: (threading.current_thread() is app.worker.thread
                                                         and calls.append(on)) or True)
    gate = threading.Event()
    monkeypatch.setattr(gui, "analyze", lambda src, opt, log: gate.wait(5) and None)
    from vidsum.gui import Job
    from vidsum.pipeline import Options
    for i in range(2):
        app.worker.submit(Job(f"w{i}", f"C:/f{i}.mp4", f"f{i}", Options(), None))
    assert _wait(lambda: calls == [True])           # pierwszy film: blokada raz
    gate.set()
    assert _wait(lambda: calls == [True, False])    # po ostatnim: zdjęta (drugi film nie zdejmował po drodze)
    app.save_settings({"nie_usypiaj": False})
    gate.clear(); gate.set()
    app.worker.submit(Job("w9", "C:/f9.mp4", "f9", Options(), None))
    time.sleep(0.4)
    assert calls == [True, False]                    # wyłączone w ustawieniach — bez blokady


def test_power_is_noop_outside_windows():
    import sys
    from vidsum import power
    if sys.platform == "win32":
        pytest.skip("Windows: sprawdzane w tests/win_notify_check.py")
    assert power.keep_awake(True) is False


def test_queue_cover_and_link(app, tmp_path):
    from vidsum import gui
    from vidsum.gui import Job
    from vidsum.pipeline import Options
    cov = tmp_path / "okladka.jpg"
    subprocess.run([find_tool("ffmpeg"), "-v", "error", "-f", "lavfi", "-i", "testsrc=size=64x36", "-frames:v", "1",
                    "-y", str(cov)], check=True)
    j = Job("c1", "https://www.instagram.com/reel/ABC/", "x", Options(), None)
    j.status = "trwa"
    assert j.to_dict()["okladka"] is False and j.to_dict()["link"] == "https://www.instagram.com/reel/ABC/"
    j.partial["meta"] = {"tytul": "Tiramisu", "miniatura": str(cov)}
    app.worker.jobs[j.id] = j
    assert j.to_dict()["okladka"] is True
    s = ThreadingHTTPServer(("127.0.0.1", 0), gui.make_handler(app))
    threading.Thread(target=s.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{s.server_address[1]}"
    with urllib.request.urlopen(urllib.request.Request(base + "/api/zadania/c1/okladka", headers={"X-Token": "tok"})) as r:
        assert r.read()[:2] == b"\xff\xd8"
    # plik z dysku po „Pobierz → Analizuj”: link z ustawień zadania
    k = Job("c2", "C:/Konwersje/a.mp3", "a.mp3", Options(), None)
    k.settings = {"link_zrodla": "https://youtu.be/q"}
    assert k.to_dict()["link"] == "https://youtu.be/q" and Job("c3", "C:/a.mp4", "a", Options(), None).link() is None
    s.shutdown()


def test_ui_long_link_stays_inside_card(app, tmp_path):
    pytest.importorskip("playwright.sync_api")
    from vidsum import gui
    from vidsum.gui import Job
    from vidsum.pipeline import Options
    app.worker.set_paused(True)
    long = "https://dietetycy.org.pl/" + "bardzo-dlugi-adres-strony-" * 6
    j = Job("l1", long, long, Options(), None)
    j.status, j.error, j.started, j.finished = "blad", "DownloadError: ERROR: Unsupported URL: " + long, time.time() - 5, time.time()
    app.worker.jobs[j.id] = j
    k = Job("l2", "https://www.instagram.com/reel/XYZ/?igsh=" + "A" * 80, "x", Options(), None)
    k.status, k.error, k.started, k.finished = "blad", "x", time.time() - 5, time.time()
    k.partial["meta"] = {"tytul": "Video by 60secondstonapoli"}
    app.worker.jobs[k.id] = k
    s = ThreadingHTTPServer(("127.0.0.1", 0), gui.make_handler(app))
    threading.Thread(target=s.serve_forever, daemon=True).start()
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch()
        for w in (1366, 900):
            pg = b.new_page(viewport={"width": w, "height": 900})
            pg.goto(f"http://127.0.0.1:{s.server_address[1]}/?t=tok#/")
            pg.wait_for_selector("#queue .qi")
            boxes = pg.evaluate("""() => [...document.querySelectorAll('#queue .qi')].map(li => {
                const a = li.querySelector('.qacts').getBoundingClientRect();
                const texts = [...li.querySelectorAll('.qmain .name, .qmain .qlink, .qmain .qerr')].map(e => e.getBoundingClientRect().right);
                return {acts: a.left, a_w: a.width, maxText: Math.max(...texts)}; })""")
            for bx in boxes:
                if bx["a_w"]:
                    assert bx["maxText"] <= bx["acts"] + 1, (w, boxes)
            link = pg.locator('#queue .qlink')
            assert link.count() == 1 and link.get_attribute("href").startswith("https://www.instagram.com/reel/XYZ/")
            assert link.get_attribute("target") == "_blank"
            pg.close()
        b.close()
    s.shutdown()
