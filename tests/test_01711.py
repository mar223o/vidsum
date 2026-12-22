"""0.17.11: ciasteczka tylko w razie potrzeby — najpierw zawsze bez nich; przy błędzie „wymaga logowania” jedna
ponowna próba z ciasteczkami; po użyciu czyszczone z pamięci, bez pamięci podręcznej yt-dlp na dysku."""
from __future__ import annotations

import pytest

from vidsum import fetch

LOGIN = ("ERROR: [Instagram] Db3QJ0aMdRc: Instagram sent an empty media response. Check if this post is accessible in "
         "your browser without being logged-in. If it is not, then use --cookies-from-browser or --cookies")
RESTR = "ERROR: [Instagram] C-q4CscOUMY: This content isn't available to everyone: It can't be seen by certain audiences."


@pytest.mark.parametrize("msg,want", [(LOGIN, True), (RESTR, True),
                                      ("Sign in to confirm you're not a bot", True),
                                      ("HTTP Error 429: Too Many Requests", False),
                                      ("No video formats found!", False), ("Unsupported URL: https://x.pl", False)])
def test_needs_login(msg, want):
    assert fetch.needs_login(msg) is want


def _fake_download(calls, fail_without=LOGIN, fail_with=None):
    def dl(url, workdir, cookies=None, subtitles=True):
        calls.append(cookies)
        if cookies is None and fail_without:
            raise RuntimeError(fail_without)
        if cookies and fail_with:
            raise RuntimeError(fail_with)
        return fetch.Source("link", url, workdir / "a.mp4")
    return dl


def test_first_without_cookies_then_once_with(monkeypatch, tmp_path):
    calls, logs = [], []
    monkeypatch.setattr(fetch, "download", _fake_download(calls))
    src = fetch.resolve("https://www.instagram.com/reel/X/", tmp_path, "firefox", logs.append)
    assert calls == [None, "firefox"] and src.cookies_used is True
    assert "wymaga zalogowania" in logs[0] and "JEDEN raz" in logs[0]


def test_no_cookies_when_not_needed(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(fetch, "download", _fake_download(calls, fail_without=None))
    src = fetch.resolve("https://www.instagram.com/reel/X/", tmp_path, "firefox")
    assert calls == [None] and src.cookies_used is False


def test_other_errors_never_use_cookies(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(fetch, "download", _fake_download(calls, fail_without="HTTP Error 429: Too Many Requests"))
    with pytest.raises(RuntimeError, match="429"):
        fetch.resolve("https://www.instagram.com/reel/X/", tmp_path, "firefox")
    assert calls == [None]


def test_cookies_off_shows_original_error(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(fetch, "download", _fake_download(calls))
    with pytest.raises(RuntimeError, match="empty media response"):
        fetch.resolve("https://www.instagram.com/reel/X/", tmp_path, None)
    assert calls == [None]


def test_both_attempts_fail_message(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(fetch, "download", _fake_download(calls, fail_with="ERROR: could not find firefox cookies database"))
    with pytest.raises(RuntimeError) as e:
        fetch.resolve("https://www.instagram.com/reel/X/", tmp_path, "firefox")
    m = str(e.value)
    assert "empty media response" in m and "Próba z ciasteczkami (firefox) też się nie udała" in m and "firefox cookies database" in m


def test_cookies_cleared_and_no_disk_cache(monkeypatch, tmp_path):
    """Prawdziwa funkcja download z udawanym yt-dlp: ciasteczka tylko w drugiej próbie, potem czyszczone."""
    import yt_dlp
    made = []

    class Jar:
        def __init__(self):
            self.cleared = False

        def clear(self):
            self.cleared = True

    class FakeYDL:
        def __init__(self, opts):
            self.params, self.cookiejar = dict(opts), Jar()
            made.append(self)

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def extract_info(self, url, download=False, **k):
            if "cookiesfrombrowser" not in self.params:
                raise yt_dlp.utils.DownloadError(LOGIN)
            return {"id": "X", "title": "t"}

        def process_ie_result(self, info, download=True):
            f = tmp_path / "pobrane_X.mp4"
            f.write_bytes(b"x")
            return {**info, "requested_downloads": [{"filepath": str(f)}]}

        def prepare_filename(self, info):
            return str(tmp_path / "pobrane_X.mp4")
    monkeypatch.setattr(yt_dlp, "YoutubeDL", FakeYDL)
    src = fetch.resolve("https://www.instagram.com/reel/X/", tmp_path, "firefox", lambda m: None)
    assert src.cookies_used and len(made) == 2
    assert "cookiesfrombrowser" not in made[0].params                                   # pierwsza próba bez
    assert made[1].params["cookiesfrombrowser"] == ("firefox",) and made[1].params["cachedir"] is False
    assert made[0].cookiejar.cleared and made[1].cookiejar.cleared                     # wyczyszczone po użyciu


def test_report_marks_login(tmp_path):
    from vidsum.note import llm_text
    md = llm_text({"zrodlo": {"rodzaj": "link", "wejscie": "https://www.instagram.com/reel/X/", "ciasteczka": True,
                              "plik": "a.mp4", "dlugosc_s": 3}})
    assert "Pobrane z logowaniem:** tak" in md
    md2 = llm_text({"zrodlo": {"rodzaj": "link", "wejscie": "https://youtu.be/x", "plik": "a.mp4", "dlugosc_s": 3}})
    assert "logowaniem" not in md2
