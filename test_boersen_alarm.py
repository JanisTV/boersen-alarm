"""Selbsttest für boersen_alarm.py, läuft ohne Internet:  python3 -m unittest -v"""
import contextlib
import datetime as dt
import email.utils
import io
import json
import os
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

os.environ["NO_PROXY"] = os.environ["no_proxy"] = "127.0.0.1,localhost"
import boersen_alarm as na  # noqa: E402

WICHTIG_EN = [
    "Fed cuts interest rates by a quarter point, signals slower pace of easing",
    "Fed holds rates steady, sees two cuts this year",
    "ECB cuts rates for fourth time as euro zone growth stalls",
    "Stocks tumble as Treasury yields spike after hot CPI report",
    "Trump announces 25% tariffs on all imports from Mexico and Canada",
    "Israel launches strikes on Iran; oil prices surge",
    "Israel strikes Iran's nuclear facilities",
    "Russia invades Moldova",
    "Nvidia shares plunge 15% after disappointing guidance",
    "Dow tumbles 800 points in worst day since April",
    "Bank of Japan raises rates to highest level in 17 years",
    "Circuit breaker triggered as S&P 500 drops 7%",
    "Global markets plunge as pandemic fears grow",
    "US inflation rises more than expected in November, CPI shows",
    "Powell says Fed is in no hurry to cut rates",
    "OPEC+ agrees surprise output cut, oil jumps 6%",
    "China retaliates with 34% tariffs on all US goods",
    "Bitcoin crashes 20% in hours as crypto market panics",
    "Silicon Valley Bank collapses in biggest bank failure since 2008",
    "China launches missile attack on Taiwan",
    "Monetary policy decisions",  # so heißt der Zinsentscheid im EZB-Feed
    "Christine Lagarde, Boris Vujčić: Monetary policy statement (with Q&A)",  # EZB-Pressekonferenz
]
UNWICHTIG_EN = [
    "Apple unveils new iPhone at September event",
    "Microsoft earnings beat estimates as cloud growth accelerates",
    "Here are the 5 biggest analyst calls of the day",
    "Why the stock market could rally into year-end",
    "S&P 500 closes at record high as Nvidia gains",
    "Analysts warn of slower growth in European economy",
    "Tesla recalls 200,000 vehicles over software issue",
    "How to protect your portfolio from inflation",
    "Fed's Waller says policy is in a good place",
    "Oil prices edge higher ahead of OPEC meeting",
    "Russia-Ukraine war: what we know on day 1,030",
    "Ukraine war: Russia launches massive attack on energy grid",
    "Israel launches strikes on Gaza",
    "Mortgage rates fall to lowest level since 2022",
    "Isabel Schnabel: Monetary policy in uncertain times",  # EZB-Reden
    "Philip R. Lane: The December 2026 monetary policy decision",
    "Christine Lagarde: Monetary policy and the green transition",
    "Interview with Frankfurter Allgemeine Zeitung",
]
WICHTIG_DE = [
    "EZB senkt Leitzins erneut",
    "US-Notenbank senkt Zinsen um 0,25 Prozentpunkte",
    "DAX bricht ein – Anleger in Panik",
    "Trump kündigt Strafzölle auf EU-Autos an",
    "Kurssturz an der Wall Street: Dow verliert 1.500 Punkte",
    "Israel greift Atomanlagen im Iran an",
    "Eilmeldung: Putschversuch in der Türkei",
    "Handelskrieg: China verhängt Gegenzölle",
]
UNWICHTIG_DE = [
    "Wie Sie Ihre Steuererklärung richtig machen",
    "Das war der Tag an der Börse",
    "Rheinmetall-Aktie legt zu",
    "Inflation in Deutschland sinkt auf 2,1 Prozent",
    "Krieg in der Ukraine: Russland greift Energieanlagen an",
    "DAX schließt leicht im Plus",
    "Bundesliga: Bayern gewinnt Topspiel",
]


class Bewertung(unittest.TestCase):
    def pruefe(self, titel_liste, sprache, soll_push):
        for titel in titel_liste:
            punkte, treffer = na.bewerten(titel, sprache)
            with self.subTest(titel=titel, punkte=punkte, treffer=treffer):
                self.assertEqual(punkte >= na.SCHWELLE, soll_push)

    def test_wichtig_englisch(self):
        self.pruefe(WICHTIG_EN, "en", True)

    def test_unwichtig_englisch(self):
        self.pruefe(UNWICHTIG_EN, "en", False)

    def test_wichtig_deutsch(self):
        self.pruefe(WICHTIG_DE, "de", True)

    def test_unwichtig_deutsch(self):
        self.pruefe(UNWICHTIG_DE, "de", False)

    def test_wortgrenzen_und_sternchen(self):
        self.assertNotIn("war", na.bewerten("Analysts warn about Warner Bros", "en")[1])
        self.assertIn("tariff", na.bewerten("New tariffs announced", "en")[1])
        self.assertIn("zölle", na.bewerten("Neue Strafzölle", "de")[1])
        self.assertIn("aktie", na.bewerten("Aktienmarkt im Minus", "de")[1])
        self.assertEqual(na.bewerten("Stocks rise 1.5%", "en")[1], ["stocks"])  # kleine Prozentzahl zählt nicht
        self.assertIn("≥10 %", na.bewerten("Shares jump 12 percent", "en")[1])

    def test_prioritaet(self):
        self.assertEqual([na.prioritaet(p) for p in (6, 8, 12)], [3, 4, 5])


RSS = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel><title>Test</title>{}</channel></rss>"""
ATOM = """<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom"><title>Test</title>{}</feed>"""


def rss_item(titel, minuten, link, teaser="", mit_datum=True):
    zeit = dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=minuten)
    datum = f"<pubDate>{email.utils.format_datetime(zeit)}</pubDate>" if mit_datum else ""
    return (f"<item><title><![CDATA[{titel}]]></title><link>{link}</link><guid>{link}</guid>"
            f"<description><![CDATA[{teaser}]]></description>{datum}</item>")


class FeedsLesen(unittest.TestCase):
    def test_rss(self):
        xml = RSS.format(rss_item("Fed &amp; markets", 5, "https://x.test/a", "<p>Erster <b>Absatz</b></p>"))
        (m,) = na.meldungen_lesen(("\n  " + xml).encode())
        self.assertEqual(m["titel"], "Fed & markets")
        self.assertEqual(m["link"], "https://x.test/a")
        self.assertEqual(m["teaser"], "Erster Absatz")
        self.assertAlmostEqual(na.alter_min(m, dt.datetime.now().timestamp()), 5, delta=0.1)

    def test_atom(self):
        eintrag = ("<entry><title>Monetary policy decisions</title><id>tag:ecb,1</id>"
                   '<link rel="self" href="https://x.test/self"/><link href="https://x.test/artikel"/>'
                   "<updated>2026-12-18T13:15:00Z</updated><summary>Rates unchanged</summary></entry>")
        (m,) = na.meldungen_lesen(ATOM.format(eintrag).encode())
        self.assertEqual(m["link"], "https://x.test/artikel")
        self.assertEqual(m["zeit"], dt.datetime(2026, 12, 18, 13, 15, tzinfo=dt.timezone.utc))
        self.assertEqual(m["teaser"], "Rates unchanged")

    def test_datumsformate(self):
        self.assertEqual(na.zeit_lesen("Fri, 18 Dec 2026 14:15:00 +0100"),
                         dt.datetime(2026, 12, 18, 13, 15, tzinfo=dt.timezone.utc))
        self.assertEqual(na.zeit_lesen("Fri, 18 Dec 2026 13:15:00 GMT"),
                         dt.datetime(2026, 12, 18, 13, 15, tzinfo=dt.timezone.utc))
        self.assertEqual(na.zeit_lesen("2026-12-18T08:15:00-05:00"),
                         dt.datetime(2026, 12, 18, 13, 15, tzinfo=dt.timezone.utc))
        self.assertIsNone(na.zeit_lesen("gestern"))

    def test_aehnlich(self):
        self.assertTrue(na.aehnlich("Fed cuts interest rates by a quarter point",
                                    "Federal Reserve cuts interest rates by quarter point, signals more cuts"))
        self.assertFalse(na.aehnlich("Stocks tumble after hot CPI report", "Oil jumps as Iran tensions rise"))


class Server(BaseHTTPRequestHandler):
    """Spielt Nachrichten-Feeds und den ntfy-Server nach."""
    feeds, pushs, push_kaputt = {}, [], False

    def do_GET(self):
        if self.path not in Server.feeds:
            return self.send_error(500)
        daten = Server.feeds[self.path].encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/rss+xml")
        self.send_header("Content-Length", str(len(daten)))
        self.end_headers()
        self.wfile.write(daten)

    def do_POST(self):
        nachricht = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if Server.push_kaputt:
            return self.send_error(503)
        Server.pushs.append(nachricht)
        self.send_response(200)
        self.send_header("Content-Length", "2")
        self.end_headers()
        self.wfile.write(b"{}")

    def log_message(self, *args):
        pass


class EndeZuEnde(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Server)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.basis = f"http://127.0.0.1:{cls.server.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        b = self.basis
        self.alt = (na.FEEDS, na.NTFY_SERVER, na.NTFY_TOPIC, na.STATE_FILE)
        na.FEEDS = [("Quelle A", b + "/a.xml", 0, "en"), ("Quelle B", b + "/b.xml", 0, "en"),
                    ("Kaputt", b + "/kaputt", 0, "en"), ("Quelle D", b + "/d.xml", 0, "de")]
        na.NTFY_SERVER, na.NTFY_TOPIC = b, "test-thema"
        na.STATE_FILE = Path(self.tmp.name) / "state.json"
        Server.pushs.clear()
        Server.push_kaputt = False
        na.gemeldete_fehler.clear()
        Server.feeds = {
            "/a.xml": RSS.format("".join([
                rss_item(WICHTIG_EN[0], 2, "https://a.test/fed", "Die Fed senkt."),        # 8 Punkte
                rss_item(WICHTIG_EN[4], 5, "https://a.test/zoll"),                          # 8
                rss_item(WICHTIG_EN[11], 1, "https://a.test/circuit"),                      # 8
                rss_item(WICHTIG_EN[17], 10, "https://a.test/btc"),                         # 7
                rss_item(UNWICHTIG_EN[0], 3, "https://a.test/iphone"),                      # unwichtig
                rss_item(WICHTIG_EN[12], 180, "https://a.test/alt"),                        # zu alt
                rss_item(WICHTIG_EN[7], 0, "https://a.test/ohne-datum", mit_datum=False),  # ohne Datum
            ])),
            "/b.xml": RSS.format(rss_item(
                "Federal Reserve cuts interest rates by quarter point, signals more cuts", 1, "https://b.test/fed")),
            "/d.xml": RSS.format(rss_item(WICHTIG_DE[0], 4, "https://d.test/ezb")),
        }

    def tearDown(self):
        na.FEEDS, na.NTFY_SERVER, na.NTFY_TOPIC, na.STATE_FILE = self.alt
        self.tmp.cleanup()

    def lauf(self):
        """Ein Lauf wie mit --once: Zustand laden, prüfen, speichern."""
        z = na.zustand_laden()
        with contextlib.redirect_stdout(io.StringIO()) as ausgabe:
            n = na.pruefen(z)
        na.zustand_speichern(z)
        return n, ausgabe.getvalue()

    def test_ablauf(self):
        n, ausgabe = self.lauf()
        self.assertEqual(n, 3)  # höchstens MAX_PRO_LAUF auf einmal
        self.assertIn("! Kaputt antwortet nicht (HTTP 500", ausgabe)  # der Rest läuft weiter
        self.assertIn("aus 3/4 Quellen", ausgabe)
        links = [p["click"] for p in Server.pushs]
        self.assertEqual(links, ["https://a.test/fed", "https://a.test/zoll", "https://a.test/circuit"])
        erster = Server.pushs[0]
        self.assertEqual(erster["topic"], "test-thema")
        self.assertEqual(erster["title"], WICHTIG_EN[0])
        self.assertEqual(erster["priority"], 4)
        self.assertEqual(erster["tags"], ["warning"])
        self.assertTrue(erster["message"].startswith("Quelle A · vor 2 Min. · 8 Pkt. (fed,"))
        self.assertIn("Die Fed senkt.", erster["message"])

        n, ausgabe = self.lauf()  # Rest kommt jetzt, die doppelte Fed-Meldung aus Quelle B nicht
        self.assertEqual(n, 2)
        self.assertNotIn("Kaputt", ausgabe)  # derselbe Fehler steht nicht jede Minute im Fenster
        self.assertEqual([p["click"] for p in Server.pushs[3:]], ["https://a.test/btc", "https://d.test/ezb"])

        n, _ = self.lauf()  # nichts Neues mehr
        self.assertEqual(n, 0)

        neu = rss_item("Breaking: Russia declares war on Moldova", 0, "https://a.test/neu", mit_datum=False)
        Server.feeds["/a.xml"] = Server.feeds["/a.xml"].replace("</channel>", neu + "</channel>")
        n, _ = self.lauf()  # ohne Datum zählt nur beim allerersten Lauf nicht
        self.assertEqual(n, 1)
        self.assertEqual(Server.pushs[-1]["priority"], 5)  # 3 + 3 + 6 = 12 Punkte → dringend
        self.assertNotIn("ohne-datum", " ".join(p["click"] for p in Server.pushs))
        self.assertNotIn("alt", " ".join(p["click"].rsplit("/", 1)[-1] for p in Server.pushs))

    def test_push_fehler_wird_nachgeholt(self):
        Server.push_kaputt = True
        n, ausgabe = self.lauf()
        self.assertEqual(n, 0)
        self.assertIn("Push fehlgeschlagen", ausgabe)
        Server.push_kaputt = False
        n, _ = self.lauf()
        self.assertEqual(n, 3)

    def test_uebersicht(self):
        alt = rss_item("Stocks edge higher", 700 * 1440, "https://b.test/uralt")
        Server.feeds["/b.xml"] = RSS.format(alt)
        with contextlib.redirect_stdout(io.StringIO()) as ausgabe:
            na.uebersicht(na.alle_meldungen(), 15)
        zeilen = ausgabe.getvalue().splitlines()
        self.assertRegex(zeilen[0], r"^OK +Quelle A +7 Meldungen, neueste vor 1 Min\.$")
        self.assertRegex(zeilen[1], r"^ALT +Quelle B +1 Meldungen, neueste vor 700 Tagen$")  # antwortet, aber tot
        self.assertRegex(zeilen[2], r"^FEHLER +Kaputt +HTTP 500 ")
        self.assertRegex(zeilen[3], r"^OK +Quelle D ")
        self.assertIn(f"PUSH   8 Pkt.  Quelle A, vor 2 Min.: {WICHTIG_EN[0]}", zeilen)
        self.assertNotIn("Stocks edge higher", ausgabe.getvalue())  # älter als 24 Stunden
        self.assertEqual(Server.pushs, [])  # schickt nichts
        self.assertFalse(na.STATE_FILE.exists())  # merkt sich nichts

    def test_start_nachricht(self):
        na.start_push()
        (nachricht,) = Server.pushs
        self.assertEqual(nachricht["topic"], "test-thema")
        self.assertEqual(nachricht["title"], "✅ Börsen-Alarm ist verbunden")
        self.assertNotIn("click", nachricht)


if __name__ == "__main__":
    unittest.main()
