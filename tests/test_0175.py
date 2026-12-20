"""0.17.5: „Na stronie prawie nie ma tekstu” na stronie, która tekst ma (dietetycy.org.pl, artykuł o płatkach owsianych).
Prawdopodobne przyczyny, każda odtworzona tutaj: klasy w rodzaju „has-sidebar / header-sticky” na <body> (filtr
menu/sidebar wycinał całą stronę), tekst prosto w <div> bez <p> (Elementor), odpowiedź skompresowana gzipem,
treść tylko w danych strukturalnych (articleBody)."""
from __future__ import annotations

import gzip
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from vidsum import webpage

TXT = ("Śniadanie to najważniejszy posiłek dnia. Owies to skarbnica witamin, składników mineralnych, substancji "
       "odżywczych, jak i biologicznie czynnych. Płatki owsiane zawierają średnio w 100 gramach około 13g białka "
       "roślinnego, około 65 g węglowodanów, w tym około 14 g błonnika, oraz około 7 g tłuszczu.")

WORDPRESS = f"""<html><head><title>Płatki owsiane na super śniadanie</title></head>
<body class="post-template-default single single-post has-sidebar header-sticky">
<div id="page" class="site"><header class="site-header"><nav class="main-navigation"><p>Start Diety Przepisy Kontakt i inne linki menu</p></nav></header>
<div id="content" class="site-content"><div class="entry-content">
<h2>Wartości odżywcze płatków owsianych</h2><p>{TXT}</p>
<h2>Najważniejsze korzyści dla zdrowia</h2><ul><li>dłuższe uczucie sytości</li><li>niższy indeks glikemiczny</li></ul>
</div></div><aside class="widget-area sidebar"><p>Najnowsze wpisy z bloga, polecane artykuły i tagi serwisu.</p></aside></div></body></html>"""

ELEMENTOR = f"""<html><head><title>Płatki</title></head><body class="elementor-page">
<div class="elementor-widget-container"><div class="elementor-text-editor">{TXT}<br>Beta-glukan to rozpuszczalny błonnik, który według autorów wspiera zdrowie metaboliczne i pomaga w kontroli glikemii.</div></div>
</body></html>"""

LD_ONLY = ('<html><head><title>Płatki</title><script type="application/ld+json">'
           '{"@context":"https://schema.org","@type":"BlogPosting","headline":"Płatki","articleBody":"' + TXT + ' ' + TXT + '"}'
           '</script></head><body><div id="root"></div><script>render()</script></body></html>')


def test_body_classes_do_not_hide_whole_page():
    i = webpage.parse(WORDPRESS, "https://dietetycy.org.pl/platki-owsiane-na-super-sniadanie/")
    text = " ".join(b["tekst"] for b in i["bloki"])
    assert "13g białka" in text and "dłuższe uczucie sytości" in text
    assert "Kontakt i inne linki menu" not in text and "Najnowsze wpisy" not in text       # menu i sidebar nadal poza


def test_text_directly_in_div_without_p():
    i = webpage.parse(ELEMENTOR, "https://x.pl/a")
    text = " ".join(b["tekst"] for b in i["bloki"])
    assert "13g białka" in text and "Beta-glukan to rozpuszczalny" in text


def test_article_body_from_structured_data():
    i = webpage.parse(LD_ONLY, "https://x.pl/a")
    assert sum(len(b["tekst"]) for b in i["bloki"]) > 300 and "13g białka" in i["bloki"][0]["tekst"]


@pytest.fixture()
def gz_server():
    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            body = gzip.compress(WORDPRESS.encode("utf-8"))
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=UTF-8")
            self.send_header("Content-Encoding", "gzip")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass
    s = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{s.server_address[1]}/platki/"
    s.shutdown()


def test_gzip_response(gz_server):
    page, final, ctype = webpage.fetch(gz_server)
    assert "13g białka" in page and final == gz_server


def test_failure_saves_page_for_diagnosis(tmp_path):
    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            b = b"<html><body><div id=app></div><script>render()</script></body></html>"
            self.send_response(200); self.send_header("Content-Type", "text/html"); self.end_headers(); self.wfile.write(b)

        def log_message(self, *a):
            pass
    s = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=s.serve_forever, daemon=True).start()

    class Opt:
        out_root, summary = tmp_path, "brak"
    with pytest.raises(webpage.PageError, match="Zapisałem pobraną stronę") as e:
        webpage.analyze_page(f"http://127.0.0.1:{s.server_address[1]}/x", Opt())
    s.shutdown()
    saved = list((tmp_path / "_diagnostyka").glob("strona_*.html"))
    assert len(saved) == 1 and "render()" in saved[0].read_text(encoding="utf-8") and str(saved[0]) in str(e.value)
