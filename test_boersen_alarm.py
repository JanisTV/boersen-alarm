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
    # Kurze Schlagzeilen, wie sie bei Großereignissen kommen
    "Israel launches strikes on Iran",
    "US and Israel launch strikes on Iran",
    "US strikes three Iranian nuclear sites",
    "US launches strikes on Venezuela",
    "US launches strikes on Cuba",
    "US attacks Cuba",
    "Hamas launches surprise attack on Israel",
    "Iran closes Strait of Hormuz",
    "China begins blockade of Taiwan",
    "North Korea conducts nuclear test",
    "Russia and Ukraine agree to ceasefire",
    "Israel and Hamas agree to Gaza ceasefire deal",
    "S&P 500 posts worst day since 2020",
    "Dow drops 1,000 points as AI fears hit tech",
    "Nasdaq enters bear market",
    "Moody's strips U.S. of triple-A credit rating",
    "US credit rating downgraded by Moody's",
    "U.S. payrolls rose by 22,000 in August, less than expected",
    "Consumer prices rise at annual rate of 2.9% in August",
    "Fed's preferred inflation gauge rose to 2.9% in July",
    "U.S. economy shrank 0.3% in the first quarter",
    "Credit Suisse shares plunge to record low",
    "Trump fires Fed Governor Lisa Cook",
    "Massive earthquake hits Japan, tsunami warning issued",
    "Trump injured in shooting at Pennsylvania rally",
    "US bans AI chip exports to China",
    "US launches military operation in Cuba",
    "Explosions heard in Havana",
    "US forces capture Cuban president",
    "Trump orders strikes on Cuba",
    # Echte Titel aus den Feeds und von CNBC
    "Israel and Iran exchange missile attacks and airstrikes, as millions on high alert",
    "'Tehran will burn:' Israel and Iran strike at each other in new wave of attacks",
    "Nuclear diplomacy stuck, Israel says strikes southwestern Iran military targets",
    "Oil tumbles for a second day, loses 6% as Iran-Israel ceasefire eases supply concerns",
    "Dow nosedives 1,600 points, S&P 500 and Nasdaq drop the most since 2020 after Trump's tariff onslaught",
    "Dow slides more than 300 points as Trump tariffs rattle stocks for a third day: Live updates",
    "Dow tumbles more than 300 points Tuesday as tariff-induced sell-off resumes: Live updates",
    "Tariffs: Trump pauses tariffs for most countries, hits China harder",
    "Trump tariffs fallout: China retaliates, Vietnam talks, U.S. markets melt down",
    "Moody's downgrades United States credit rating, citing growth in government debt",
    "U.S. loses its last perfect credit rating following Moody's downgrade",
    "30-year Treasury yield tops 5% briefly after Moody's downgrades U.S. credit rating",
    "U.S. conducts strikes on multiple Iranian targets after Hormuz Strait ship attacks, Centcom says",
    "U.S. disputes Iran's claim that five oil tankers hit mines and caught fire in the Strait of Hormuz",
    "U.S. says it targeted Iran forces after deaths of two American troops",
    "U.S. strikes Iran as Tehran retaliates, raising risk of wider war",
    "Iran claims U.S. vessel strikes, oil tankers in Hormuz in retaliation",
    "Oil rises after report of US strike on Iran's Qeshm Island",
    "U.S. targets military assets in latest round of strikes against Iran",
    "Jobs report November 2026: Payrolls drop 6,000, unemployment 4%",
    "CPI inflation report November 2026:",
    "Dow tumbles more than 260 points after strong jobs report reignites rate hike fears: Live updates",
    "U.S.-Iran ceasefire relief rally lifts global assets as oil plunges below $100",
    "Iran, Oman say Strait of Hormuz talks in final stages, as Trump again teases a deal being close",
    "Oil prices fall about 5% as Iran deal is set to open Hormuz Strait",
    "Asian tech stocks surge as U.S.-Iran cease fire ease Hormuz disruption worries",
    "U.S. oil price plunges below $84 as Iran declares Strait of Hormuz open, easing supply fears",
    "U.S. crude oil posts biggest one-day drop since 2020 on U.S.-Iran ceasefire agreement",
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
    # Echte Titel aus den Feeds und von CNBC
    "What Moody’s downgrade of U.S. credit rating means for your money",
    "These banks are solid and cheap. But here's why investors should be cautious",
    "UBS says it has completed the takeover of stricken rival Credit Suisse",
    "Silicon Valley Bank's demise began with a downgrade threat",
    "Here are the five key takeaways from the Fed rate decision and Warsh's press conference",
    "Fed raises rates: What it means for your credit cards, mortgages, car loans and savings",
    "CCTV Weekly Script 11/12/26",
    "The Fed comes out more hawkish — plus, we're making 2 price target hikes",
    "Senate Democrat calls Hegseth to testify before Congress on Iran war",
    "War and political upheaval: Defining geopolitical moments of 2026",
    "What the Supreme Court ruling against Trump tariffs means for your money",
    "Supreme Court Trump tariff decision impact: What to expect as fight for billions in refunds begins",
    "Congress contemplates its role on tariffs after Supreme Court decision",
    "How the Israel-Iran standoff took a turn and what's next after a pivotal 24 hours",
    "New inflation data is set for release Wednesday. How to trade it",
    "The jobs report doubled expectations. Why the stock market doesn't like it",
    "S&P 500 rebounds Monday following three straight weeks of losses as oil prices cool a bit: Live updates",
    "Stock market news for Dec. 7, 2026",
    "Oil prices fall on surplus concerns, even as Saudi Arabia cuts output",
    "What you should be worrying about instead of a stock-market-wide crash",
    "Lawmakers recoil from potential war with Cuba, as Trump intensifies threats",
    "Iran's nuclear activities are 'stronger than before,' atomic energy chief says",
    "Gold Falls Amid Expectations for More Rate Hikes",
    "Zelensky hails strike on Russia using only Ukrainian ballistic and cruise missiles",
    "One session in, and Wall Street is already anxious about its ‘Santa Claus rally’",
    "Two women killed by intercepted Houthi missile debris in Riyadh, officials say",
    "The woman who went from bankruptcy to helping others with money woes",
    "Funeral held for Hezbollah commander killed in Israeli strike",
    "Historic Paris BHV department store closes after 170 years",
    "Fed set to cut rates, but forecast for rest of 2025 is key to markets with politics clouding the picture",
    "Fed meeting recap: Fed Chair Powell calls quarter-point trim a 'risk management cut'",
    "Here are five key takeaways from the Fed's big interest rate decision",
    "Fed rate cut: Here’s what it means for your mortgage rate, credit cards, savings accounts and more",
    "Traders see a chance the Fed cuts by a half point",
    "CNBC Daily Open: Fed's quarter-point cut brings little cheer to U.S. markets",
    "The Fed's interest rate cut doesn't upended broad market themes, Jim Cramer says",
    "Fed's Waller, a candidate for chair, sees potential for half-point cut if labor market weakens further",
    "U.S.-Iran deal explained: What we know — and what remains unresolved",
    "CNBC Daily Open: Markets love a ceasefire — but can it last?",
    "U.S. Navy warship spotted off Cuba as fears of a strike grow",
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
    # Kurze Schlagzeilen, wie sie bei Großereignissen kommen
    "Israel greift Iran an",
    "USA greifen Iran an",
    "USA greifen Kuba an",
    "DAX stürzt ab",
    "Waffenruhe zwischen Russland und der Ukraine vereinbart",
    "Moody's stuft Kreditwürdigkeit der USA herab",
    "Schweres Erdbeben in Japan - Tsunami-Warnung",
    "Iran sperrt Straße von Hormus",
    "US-Inflation steigt überraschend auf 3,5 Prozent",
    "Fed lässt Leitzins unverändert",
    "US-Militär greift Ziele in Kuba an",
    "USA starten Militäroperation in Kuba",
    "USA bombardieren Atomanlagen im Iran",
    "Iran greift Israel an",
    "Fed hebt Zinsen an",
    "EZB erhöht Leitzins auf 2,25 Prozent",
    "Supreme Court kippt Trumps Zölle",
    "EU und USA einigen sich im Zollstreit",
    "Dax im freien Fall",
    "Dax verliert mehr als 1.000 Punkte",
    "Kurse an den Börsen stürzen weltweit ab",
    "Trump feuert Fed-Gouverneurin Cook",
    "US-Militär hat Ziele in Kuba angegriffen - Militärische Anlagen getroffen",
    "US-Militär greift Ziele in Havanna auf Kuba an",
]
UNWICHTIG_DE = [
    "Wie Sie Ihre Steuererklärung richtig machen",
    "Das war der Tag an der Börse",
    "Rheinmetall-Aktie legt zu",
    "Inflation in Deutschland sinkt auf 2,1 Prozent",
    "Krieg in der Ukraine: Russland greift Energieanlagen an",
    "DAX schließt leicht im Plus",
    "Bundesliga: Bayern gewinnt Topspiel",
    # Echte Titel der tagesschau und typische Fallen
    "FAQ: Kommt es zu einer Eskalation zwischen den USA und Kuba?",
    "Erneut Tote bei russischen Angriffen in der Ukraine",
    "Felix Dserschinski: Die Rückkehr eines Symbols des \"Roten Terrors\"",
    "Trump will Gesetz zur Kontrolle von KI-Chip-Exporten nicht unterzeichnen",
    "Darts-WM: Schindler mit historischem Neundarter ins Achtelfinale",
    "Flugzeug stürzt in Indien ab",
    "Zoll beschlagnahmt zwei Tonnen Kokain",
    "Was der Zinsentscheid für Sparer bedeutet",
    "DAX knackt erstmals 25.000 Punkte",
    "DAX schließt bei 24.500 Punkten",
    "Goldpreis auf Rekordhoch",
    "Gescheiterte Invasion der kubanischen Schweinebucht vor mehr als 65 Jahren",
    "Was der US-Angriff auf Kuba für die Finanzmärkte bedeutet",
    "Zur Lage in Kuba nach US-Angriff auf Ziele in Havanna",
    "Anja Kohl, HR, zur Reaktion der Finanzmärkte auf die US-Angriff in Kuba",
    "Iris Sayram, ARD Berlin, zur Reaktionen in Berlin auf den US-Angriff auf Kuba",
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
        self.assertIn("strike…iran", na.bewerten("US strikes on Iran", "en")[1])  # * in der Mitte
        self.assertNotIn("strike…iran", na.bewerten("Iran calls for general strike", "en")[1])
        self.assertIn("≥1.000 Punkte", na.bewerten("Dow falls 1,153.18 points", "en")[1])
        self.assertNotIn("≥1.000 Punkte", na.bewerten("DAX knackt 25.000 Punkte", "de")[1])  # Stand, keine Bewegung
        self.assertEqual(na.bewerten("How to trade the Fed", "en"), (-1, ["fed"]))  # Minuspunkte nicht im Push

    def test_prioritaet(self):
        self.assertEqual([na.prioritaet(p) for p in (6, 8, 12)], [3, 4, 5])

    def test_themen(self):
        self.assertEqual(na.themen("Trump verkündet Waffenruhe zwischen Israel und Iran"), {"Nahost", "Iran"})
        self.assertEqual(na.themen("Fed raises rates"), {"Fed"})
        self.assertEqual(na.themen("Federal judge blocks merger"), set())
        self.assertEqual(na.themen("Dow drops 1,000 points as AI fears hit tech"), set())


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

    def test_geaenderte_schlagzeile(self):
        def marktbericht(titel):  # tagesschau ändert die Schlagzeile, die Adresse bleibt gleich
            Server.feeds = {"/a.xml": RSS.format(""), "/b.xml": RSS.format(""),
                            "/d.xml": RSS.format(rss_item(titel, 1, "https://d.test/marktbericht"))}
            Server.pushs.clear()
            self.lauf()
            return [p["title"] for p in Server.pushs]

        ruhig, sturz = "Marktbericht: DAX kaum verändert", "Marktbericht: DAX bricht um fünf Prozent ein"
        self.assertEqual(marktbericht(ruhig), [])
        self.assertEqual(marktbericht(sturz), [sturz])
        self.assertEqual(marktbericht(sturz), [])
        self.assertEqual(marktbericht("Marktbericht: Fed senkt überraschend den Leitzins"), [])  # ein Push je Artikel

    def test_grossthema_wird_gebuendelt(self):
        def feed(*titel):
            Server.feeds = {"/a.xml": RSS.format("".join(
                rss_item(t, 1, "https://a.test/" + str(abs(hash(t)))) for t in titel)), "/b.xml": RSS.format(""),
                "/d.xml": RSS.format("")}
            Server.pushs.clear()
            self.lauf()
            return [p["title"] for p in Server.pushs]

        def zeit_vergeht(minuten):
            z = na.zustand_laden()
            z["gepusht"] = [[zeit - minuten * 60, titel] for zeit, titel in z["gepusht"]]
            na.zustand_speichern(z)

        angriff, oel = "Trump’s Military Attack on Cuba", "Oil Rises After U.S. Strike on Cuba"
        dollar, zins = "Stocks Slip, Dollar Strengthens After U.S. Strikes Cuba", "Bank of Japan raises rates by surprise"
        # Zwei Pushs zu Kuba, der dritte wartet, ein anderes Thema kommt trotzdem durch
        self.assertEqual(feed(angriff, oel, dollar, zins), [dollar, angriff, zins])
        heimat = "Trump says Cuba posed ‘direct threat to our homeland’ after U.S. attacks island"
        self.assertEqual(feed(heimat), [])  # noch keine Stunde vergangen
        schlimmer = "Dow plunges 1,500 points after U.S. strikes Cuba, Russia declares war"
        self.assertEqual(feed(schlimmer), [schlimmer])  # viel wichtiger: sofort
        zeit_vergeht(61)
        truppen = "U.S. launches second wave of strikes on Cuba"
        self.assertEqual(feed(truppen), [])  # nach drei Pushs sind es zwei Stunden
        zeit_vergeht(60)
        marine = "U.S. forces capture Cuban port after strikes on Havana"
        self.assertEqual(feed(marine), [marine])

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
