"""Selbsttest für boersen_alarm.py, läuft ohne Internet:  python3 -m unittest -v"""
import contextlib
import datetime as dt
import email.utils
import io
import json
import os
import re
import tempfile
import threading
import types
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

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
    "Kleinflugzeug stürzt in Bayern ab",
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

# Je Zeile eine Schlagzeile: große Ereignisse der letzten Jahre, dazu echte Fehlalarme aus dem Betrieb
WICHTIG_EN += """
Russian cruise missile lands in Finland
Poland shoots down Russian drones in its airspace
NATO invokes Article 4 after Russian drone incursion
Russian jets violate Estonian airspace, NATO says
Radiation leak reported at Zaporizhzhia nuclear plant
Military seizes power in Pakistan coup
Saudi crown prince assassinated
President Xi Jinping dies at 73
Putin dead, Kremlin confirms
Global IT outage grounds flights, hits banks
Cyberattack shuts down U.S. payment system
Massive blackout hits Texas power grid
NYSE halts trading after technical failure
FDIC seizes First Republic Bank
Bank of America halts withdrawals
France loses AA credit rating as deficit swells
Yen plunges to 40-year low against dollar
Turkey's lira crashes to record low
Bitcoin crashes below $50,000
Russia cuts off gas supplies to Europe
Saudi oil facilities hit by drone attack
Nord Stream-style blast hits Baltic pipeline
China bans rare earth exports to U.S.
Panama Canal closed after ship collision
Government shutdown begins as Senate vote fails
Supreme Court strikes down Trump tariffs
Japan's prime minister resigns
WHO declares global health emergency over new virus
Magnitude 8.1 earthquake strikes off Japan, tsunami warning issued
Nvidia shares plunge 15% after earnings miss
Volkswagen files for bankruptcy
Apple CEO Tim Cook steps down
U.S. economy shrinks 1.2% in first quarter
U.S. employers cut 120,000 jobs in February
Fed cuts key rate to a record low
Silicon Valley Bank collapses in biggest failure since 2008
UBS agrees to buy Credit Suisse in emergency rescue deal
Britain votes to leave the EU
Swiss National Bank scraps euro cap, franc soars
China devalues yuan in surprise move
Russia launches full-scale invasion of Ukraine
Queen Elizabeth II dies at 96
WHO declares coronavirus outbreak a pandemic
Stock market plunges 10% in worst day since 1987
Oil prices turn negative for first time in history
Giant container ship blocks Suez Canal
Colonial Pipeline shut down by ransomware attack
S&P downgrades U.S. credit rating from AAA
Greece defaults on IMF payment
Trump announces sweeping 'reciprocal' tariffs
Trump pauses tariffs for 90 days, stocks soar
DeepSeek sparks $1 trillion tech rout
CrowdStrike update causes global tech outage
Assad regime falls as rebels take Damascus
South Korea's president declares martial law
Explosions damage Nord Stream gas pipelines
Israel strikes Iranian nuclear sites
Explosion at Fukushima nuclear plant after earthquake
Malaysia Airlines plane shot down over Ukraine
Paris attacks: more than 120 killed
Bank of Japan raises rates for first time in 17 years
US government shuts down after Congress fails to pass funding
US job growth stalls; unemployment rate jumps to 4.3%
US inflation hits 40-year high of 9.1%
OPEC+ announces surprise oil output cuts
Trump wins presidential election
Trump injured in shooting at rally
""".strip().splitlines()
WICHTIG_DE += """
Russischer Marschflugkörper in Finnland: Putin spricht von "technischer Störung"
Polen schießt russische Drohnen ab
Russland verletzt NATO-Luftraum über Estland
Rakete schlägt in Polen ein - NATO berät
Nordkorea testet Atombombe
Explosion im Atomkraftwerk Saporischschja
Militärputsch in Ägypten
Attentat auf Bundeskanzler Merz
Putin ist tot
Weltweiter IT-Ausfall legt Banken und Flughäfen lahm
Hackerangriff legt Börse Frankfurt lahm
Stromausfall in ganz Spanien und Portugal
Deutsche Bank braucht Staatshilfe
Bitcoin bricht um 20 Prozent ein
Russland stoppt Gaslieferungen nach Europa
China stoppt Export von Seltenen Erden
Suezkanal nach Schiffsunfall blockiert
Ampel-Aus: Bundesregierung zerbricht
Oberstes US-Gericht kippt Trumps Zölle
Französische Regierung stürzt über Misstrauensvotum
WHO ruft Gesundheitsnotstand aus
Schweres Erdbeben erschüttert Istanbul
Nvidia-Aktie stürzt nach Zahlen ab
Deutsche Wirtschaft rutscht in die Rezession
Inflation im Euroraum springt auf 4 Prozent
Queen Elizabeth II. ist tot
Anschlag auf Weihnachtsmarkt in Magdeburg
Ampelkoalition ist am Ende
Trump gewinnt US-Präsidentschaftswahl
Trump verhängt 30 Prozent Zoll auf EU-Importe
EZB erhöht Leitzins überraschend stark
Explosionen an Nord-Stream-Pipelines
Assad-Regime gestürzt
Hamas greift Israel an
DAX stürzt um mehr als zehn Prozent ab
Ölpreis fällt erstmals unter null Dollar
USA verlieren Top-Rating bei Moody's
Iran feuert Raketen auf Israel
WHO erklärt Corona-Ausbruch zur Pandemie
Südkoreas Präsident ruft Kriegsrecht aus
""".strip().splitlines()
UNWICHTIG_EN += """
Dow flat, Nasdaq and S&P 500 down in final hour
Dow, S&P 500 and Nasdaq close higher as traders return from holiday
S&P 500 and Nasdaq edge lower in quiet trading
Stocks mixed as Wall Street, Nasdaq await Fed minutes
U.S. strikes on Cuba disrupted flights. What travel insurance may cover
NATO allies pledge more drones for Ukraine to fight Russia
Finland to buy new missiles amid Russia threat
Poland orders 400 Patriot missiles
Russian drones hit Kyiv overnight, killing three
Beloved actor dies at 91
Former prime minister of Norway dies at 88
Power outage affects 300 homes in Ohio
Small earthquake rattles Los Angeles
Coach steps down after losing season
How to protect yourself from bank fraud
Why gold is a good hedge against inflation
Bitcoin ticks up 1%
Nvidia shares rise 2% ahead of earnings
Putin says he is ready to talk to Trump
Cuban drone pictures shared by US 'underwhelming' - analyst
Zelensky hails strike on Russia using only Ukrainian ballistic and cruise missiles
Dow flat, Nasdaq and S&P 500 down in final hour after U.S. strikes Cuba — live
U.S. strikes on Cuba disrupted flights. What travel insurance may cover
Oil Futures Fall as Market Shrugs Off U.S. Strike on Cuba
Dollar Strengthens After U.S. Attack on Cuba
Trump says the Fed is America’s biggest enemy. Why he can’t stop rate hikes.
What Happens If (When) Israel Bombs Iran
75,000 Palestinians killed in Israel’s genocidal war on Gaza
Photos: See the aftermath and reaction to U.S. strikes on Cuba
World rings in the new year with fireworks
How a tragic crash bonded an outback cop and an Italian dog named Grinch McFly
The Iran war tested crypto. Here's how Dubai and bitcoin fared
""".strip().splitlines()
UNWICHTIG_DE += """
Wall Street: Dow Jones und Nasdaq wenig verändert
Marktbericht: DAX und MDAX kaum bewegt, Nasdaq im Plus
Polen bestellt Drohnen in den USA
Russische Drohnen treffen Wohnhaus in Kiew
NATO-Generalsekretär trifft Selenskyj: Mehr Raketen für die Ukraine
Drohnen über dem Flughafen München gesichtet
Zwei Tote bei Unfall auf der A7
Autor stirbt mit 87 Jahren
Stromausfall in Berliner Stadtteil behoben
Hackerkongress in Hamburg eröffnet
Putin gratuliert neuem Präsidenten
Slowakischer Regierungschef Fico trifft Putin in Moskau
Bitcoin legt leicht zu
Reaktionen in den USA nach Angriff auf Kuba
US-Angriff auf Kuba: Sicherheitsexperte Lange zu Trumps Plänen
Angriffe der USA: Was Trump von Kuba verlangt
Kubas Präsident schließt nach US-Angriffen Gespräche unter Zwang aus
Weltkriegsbombe in Frankfurt entschärft
""".strip().splitlines()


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
        self.assertEqual(na.bewerten("How to trade the Fed", "en")[1], ["fed"])  # Minuspunkte nicht im Push

    def test_viele_tote(self):
        self.assertGreaterEqual(na.bewerten("Philippines estimates at least 10,000 died from super typhoon", "en")[0], na.SCHWELLE)
        for titel, soll in [
            ("At least 120 killed in Paris attacks", 5), ("Quake kills 1,200 in Turkey", 6), ("Bus crash leaves 34 dead", 2),
            ("Hunderte Tote nach Erdbeben", 5), ("Mehr als 1.500 Menschen getötet", 6), ("Dozens killed in raid", 2),
            ("Man, 63, killed in crash", 0), ("63-year-old killed", 0), ("35-Jähriger getötet", 0),  # Alter
            ("2011 dead: Year in review", 0), ("7.1-magnitude quake kills 12", 1), ("$100 million dead asset", 0),
            ("75,000 killed in Gaza war", 0), ("5,500 civilians killed this year, UN says", 0),  # Bilanz
        ]:
            with self.subTest(titel=titel):
                self.assertEqual(na.viele_tote(titel), soll)

    def test_eilmeldung_braucht_nur_ein_stichwort(self):
        # Echte SZ-Eilmeldungen aus dem Dezember 2026
        for titel, push in [
            ("UN-Sicherheitsrat setzt Sondersitzung zu Kuba an", True), ("EZB schraubt Leitzinsen erneut hoch", True),
            ("EU-Kommission verhängt Milliardenstrafe gegen Tiktok", True), ("VW-Beschäftigte beschließen Streiks", True),
            ("Haushalt gescheitert – Regierung tritt zurück", True), ("Selenskij bietet Amtsverzicht bei Kriegsende an", True),
            ("Clint Eastwood gestorben", False), ("Mutter und vierjährige Tochter wieder in Syrien", False),
            ("Gauck wirbt für anderen Umgang mit AfD und kritisiert Merz", False),
            ("Scheuer wegen Falschaussage zu Bewährungsstrafe verurteilt", False),
        ]:
            with self.subTest(titel=titel):
                self.assertEqual(na.bewerten(titel, "de", 4)[0] >= na.SCHWELLE, push)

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


FED = "Fed cuts interest rates by a quarter point [9]"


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
        self.alt = (na.FEEDS, na.VERGLEICH, na.NTFY_SERVER, na.NTFY_TOPIC, na.STATE_FILE)
        na.VERGLEICH = []
        na.FEEDS = [("Quelle A", b + "/a.xml", 0, "en"), ("Quelle B", b + "/b.xml", 0, "en"),
                    ("Kaputt", b + "/kaputt", 0, "en"), ("Quelle D", b + "/d.xml", 0, "de")]
        na.NTFY_SERVER, na.NTFY_TOPIC = b, "test-thema"
        na.STATE_FILE = Path(self.tmp.name) / "state.json"
        Server.pushs.clear()
        Server.push_kaputt = False
        na.gemeldete_fehler.clear()
        # Punkte stehen hier im Titel ("… [8]"), damit der Ablauf nicht an der Stichwortliste hängt
        def bewerten(titel, sprache, bonus=0, echt=na.bewerten):
            fest = re.search(r"\[(\d+)\]$", titel)
            return (int(fest[1]) + bonus, ["test"]) if fest else echt(titel, sprache, bonus)
        stellvertreter = mock.patch.object(na, "bewerten", bewerten)
        stellvertreter.start()
        self.addCleanup(stellvertreter.stop)
        Server.feeds = {
            "/a.xml": RSS.format("".join([
                rss_item(FED, 2, "https://a.test/fed", "Die Fed senkt."),
                rss_item("Trump announces new tariffs on Europe [8]", 5, "https://a.test/zoll"),
                rss_item("Circuit breakers halt trading in New York [7]", 1, "https://a.test/circuit"),
                rss_item("Bitcoin crashes below $50,000 [6]", 10, "https://a.test/btc"),
                rss_item("New phone in more colors [5]", 3, "https://a.test/telefon"),
                rss_item("Oil facilities hit [9]", 180, "https://a.test/alt"),
                rss_item("Banks closed [9]", 0, "https://a.test/ohne-datum", mit_datum=False),
            ])),
            "/b.xml": RSS.format(rss_item(
                "Federal Reserve cuts interest rates by quarter point, signals more [9]", 1, "https://b.test/fed")),
            "/d.xml": RSS.format(rss_item("EZB senkt den Leitzins [6]", 4, "https://d.test/ezb")),
        }

    def tearDown(self):
        na.FEEDS, na.VERGLEICH, na.NTFY_SERVER, na.NTFY_TOPIC, na.STATE_FILE = self.alt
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
        self.assertEqual(erster["title"], FED)
        self.assertEqual(erster["priority"], 4)
        self.assertEqual(erster["tags"], ["warning"])
        self.assertEqual(erster["message"], "Die Fed senkt.\n\nThema Zinsen: Höhere Zinsen belasten meist Aktien und Gold, "
                         "niedrigere helfen ihnen.\n\nKönnte bewegen: Aktien (vor allem Tech), Gold, Dollar und Euro, Anleihen\n"
                         "Quelle: Quelle A, vor 2 Min.")

        n, ausgabe = self.lauf()  # Rest kommt jetzt, die doppelte Fed-Meldung aus Quelle B nicht
        self.assertEqual(n, 2)
        self.assertNotIn("Kaputt", ausgabe)  # derselbe Fehler steht nicht jede Minute im Fenster
        self.assertEqual([p["click"] for p in Server.pushs[3:]], ["https://a.test/btc", "https://d.test/ezb"])

        n, _ = self.lauf()  # nichts Neues mehr
        self.assertEqual(n, 0)

        neu = rss_item("Breaking: Russia declares war on Moldova [12]", 0, "https://a.test/neu", mit_datum=False)
        Server.feeds["/a.xml"] = Server.feeds["/a.xml"].replace("</channel>", neu + "</channel>")
        n, _ = self.lauf()  # ohne Datum zählt nur beim allerersten Lauf nicht
        self.assertEqual(n, 1)
        self.assertEqual(Server.pushs[-1]["priority"], 5)  # ab 12 Punkten dringend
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

        ruhig, sturz = "Marktbericht: DAX kaum verändert [2]", "Marktbericht: DAX bricht um fünf Prozent ein [8]"
        self.assertEqual(marktbericht(ruhig), [])
        self.assertEqual(marktbericht(sturz), [sturz])
        self.assertEqual(marktbericht(sturz), [])
        self.assertEqual(marktbericht("Marktbericht: Fed senkt überraschend den Leitzins [9]"), [])  # ein Push je Artikel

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

        angriff, oel = "Military attack on Cuba [8]", "Oil rises after strike on Cuba [7]"
        dollar, zins = "Stocks slip after U.S. strikes Cuba [9]", "Bank of Japan raises rates by surprise [6]"
        # Zwei Pushs zu Kuba, der dritte wartet, ein anderes Thema kommt trotzdem durch
        self.assertEqual(feed(angriff, oel, dollar, zins), [dollar, angriff, zins])
        heimat = "Trump says Cuba posed direct threat to homeland [8]"
        self.assertEqual(feed(heimat), [])  # noch keine Stunde vergangen
        schlimmer = "Dow plunges 1,500 points, Russia declares war over Cuba [13]"
        self.assertEqual(feed(schlimmer), [schlimmer])  # viel wichtiger: sofort
        zeit_vergeht(61)
        truppen = "Second wave of strikes on Cuba [9]"
        self.assertEqual(feed(truppen), [])  # nach drei Pushs sind es zwei Stunden
        zeit_vergeht(60)
        marine = "U.S. forces capture Cuban port near Havana [9]"
        self.assertEqual(feed(marine), [marine])

    def test_viele_redaktionen_ohne_stichwort(self):
        # Null Punkte für die Stichwörter, aber sechs Redaktionen melden dasselbe: Das ist wichtig
        titel = {"BBC Welt": "Giant ship wedged across Egypt's Suez Canal", "Guardian": "Container ship runs aground in Suez Canal",
                 "Al Jazeera": "Huge vessel stuck in Suez Canal after losing power", "New York Times": "Suez Canal Traffic Jam as Ship Turns Sideways",
                 "NPR": "Stranded ship brings Suez Canal to a halt", "Sky News": "Suez Canal: Ship gets stuck"}
        haupt = [("BBC Welt", self.basis + "/bbc", 0, "en")]
        na.FEEDS, na.VERGLEICH = haupt, [(q, f"{self.basis}/{i}") for i, q in enumerate(titel) if i]
        def feeds(anzahl, alter=20):
            Server.feeds = {("/bbc" if i == 0 else f"/{i}"): RSS.format(rss_item(t + " [0]", alter + i, f"https://{i}.test/suez") if i < anzahl else "")
                            for i, t in enumerate(titel.values())}
        feeds(3)
        self.assertEqual(self.lauf()[0], 0)  # drei Redaktionen allein reichen nicht
        feeds(6)
        self.assertEqual(self.lauf()[0], 1)
        self.assertTrue(Server.pushs[0]["message"].endswith("6 Redaktionen berichten"))
        self.assertEqual(self.lauf()[0], 0)  # dieselbe Geschichte nur einmal

        Server.feeds["/1"] = RSS.format(rss_item("Suez ship owner says sorry [9]", 1, "https://1.test/neu"))
        self.assertEqual(self.lauf()[0], 0)  # Vergleichsquellen allein lösen nichts aus
        na.STATE_FILE = Path(self.tmp.name) / "neu.json"
        feeds(6)
        Server.feeds["/5"] = RSS.format(rss_item("Ship traffic in Suez Canal grows [0]", 300, "https://5.test/alt"))
        self.assertEqual(self.lauf()[0], 0)  # seit Stunden Thema: keine neue Geschichte

    def ki_an(self, *antwort, fehler=None, stop="end_turn"):
        """Stellvertreter für das Paket anthropic: merkt sich die Fragen und antwortet, was der Test vorgibt."""
        fragen = []
        def create(**kw):
            fragen.append(kw)
            if fehler:
                raise fehler
            bloecke = [types.SimpleNamespace(type="thinking", thinking=""),
                       types.SimpleNamespace(type="text", text=json.dumps({"meldungen": list(antwort)}))]
            return types.SimpleNamespace(stop_reason=stop, content=bloecke)
        paket = types.SimpleNamespace(Anthropic=lambda **kw: types.SimpleNamespace(messages=types.SimpleNamespace(create=create)))
        for stellvertreter in (mock.patch.dict("sys.modules", anthropic=paket), mock.patch.object(na, "KI_SCHLUESSEL", "geheim")):
            stellvertreter.start()
            self.addCleanup(stellvertreter.stop)
        return fragen

    @staticmethod
    def ki_push(nr, einfluss="hoch", titel="US-Notenbank Fed senkt die Zinsen"):
        return {"nr": nr, "titel": titel, "passiert": "Geld leihen wird billiger.", "bewegt": ["Aktien ↑", "Dollar ↓"], "einfluss": einfluss}

    def test_ki_waehlt_aus_und_erklaert(self):
        leer = {"titel": "", "passiert": "", "bewegt": []}
        fragen = self.ki_an(self.ki_push(1), {"nr": 2, "einfluss": "gering", **leer}, {"nr": 3, "einfluss": "bekannt", **leer}, self.ki_push(99))
        n, ausgabe = self.lauf()
        self.assertEqual(n, 1)
        push = Server.pushs[0]
        self.assertEqual(push["title"], "US-Notenbank Fed senkt die Zinsen")
        self.assertEqual(push["message"], "Geld leihen wird billiger.\n\nKönnte bewegen: Aktien ↑ · Dollar ↓\n"
                         "Einfluss: hoch\nQuelle: Quelle A, vor 2 Min.")
        self.assertEqual((push["click"], push["priority"]), ("https://a.test/fed", 4))
        self.assertIn(f"PUSH KI, hoch · Quelle A: {FED}", ausgabe)
        self.assertIn(" KI, gering · Quelle A: Trump announces new tariffs on Europe [8]", ausgabe)  # im Protokoll steht, warum etwas nicht kam
        self.assertIn(" KI, ohne Urteil · Quelle D: EZB senkt den Leitzins [6]", ausgabe)
        frage = fragen[0]["messages"][0]["content"]
        self.assertIn(f"Letzte Pushs:\n(keine)\n\nNeue Schlagzeilen:\n1. [Quelle A] {FED} – Die Fed senkt.\n2. ", frage)
        self.assertIn("New phone in more colors", frage)  # auch, was kaum Punkte hat
        self.assertNotIn("Oil facilities hit", frage)     # aber nichts Altes

        self.assertEqual(self.lauf()[0], 0)
        self.assertEqual(len(fragen), 1)  # nichts Neues: keine Frage, keine Kosten
        neu = rss_item("Oil spikes [0]", 1, "https://a.test/oel")
        Server.feeds["/a.xml"] = Server.feeds["/a.xml"].replace("</channel>", neu + "</channel>")
        self.lauf()
        frage = fragen[1]["messages"][0]["content"]
        self.assertIn(f"Letzte Pushs:\n- US-Notenbank Fed senkt die Zinsen ({FED})\n\n", frage)
        self.assertTrue(frage.endswith("Neue Schlagzeilen:\n1. [Quelle A] Oil spikes [0]"))

    def test_ki_faellt_aus(self):
        kaputt = Exception("credit balance is too low")
        kaputt.status_code = 402
        self.ki_an(fehler=kaputt)
        n, ausgabe = self.lauf()
        self.assertEqual(n, 3)  # dann gelten die festen Regeln
        self.assertIn("! KI antwortet nicht (Exception: credit balance is too low)", ausgabe)
        self.assertEqual([p["title"] for p in Server.pushs[:2]], ["Börsen-Alarm: Die KI ist ausgefallen", FED])
        Server.feeds["/b.xml"] = RSS.format(rss_item("Nvidia shares plunge [9]", 1, "https://b.test/nvidia"))
        self.lauf()
        self.assertEqual(sum("ausgefallen" in p["title"] for p in Server.pushs), 1)  # nur eine Warnung

    def test_ki_antwortet_unvollstaendig(self):
        self.ki_an(self.ki_push(1), stop="max_tokens")
        self.assertEqual(self.lauf()[0], 3)
        self.assertNotIn("ausgefallen", " ".join(p["title"] for p in Server.pushs))  # vorübergehend: keine Warnung

    def test_ki_und_grossthemen(self):
        """Zu einem laufenden Thema kommt Mittleres gebündelt, Wichtiges sofort."""
        jetzt = dt.datetime.now().timestamp()
        def lauf(einfluss):
            na.STATE_FILE.write_text(json.dumps({"gesehen": {"x": jetzt}, "gepusht": [[jetzt - 900, "Fed eins"], [jetzt - 600, "Fed zwei"]]}))
            self.ki_an(self.ki_push(1, einfluss))
            return self.lauf()[0]
        self.assertEqual([lauf("mittel"), lauf("hoch"), lauf("extrem")], [0, 1, 1])
        self.assertEqual([p["priority"] for p in Server.pushs], [4, 5])

    def test_ki_sieht_auch_was_nur_andere_melden(self):
        na.FEEDS = []
        na.VERGLEICH = [(q, f"{self.basis}/{i}") for i, q in enumerate(("Guardian", "NPR", "CBS"))]
        Server.feeds = {f"/{i}": RSS.format(rss_item(t, 5, f"https://{i}.test/x")) for i, t in enumerate(
            ("Volcano erupts in Iceland", "Iceland volcano grounds flights", "Flights halted as Iceland volcano erupts"))}
        fragen = self.ki_an()
        self.lauf()
        self.assertEqual(fragen[0]["messages"][0]["content"].count("Iceland"), 1)  # eine Geschichte, eine Zeile
        self.lauf()
        self.assertEqual(len(fragen), 1)

    def test_nur_was_die_boerse_bewegt(self):
        """Ohne KI: echte Pushs vom 29. bis 31. Dezember 2026. Der Empfänger fand vieles davon unnötig."""
        for titel in ("Pope Leo XIV gets a Chow Chow puppy named Max, breaking Vatican tradition", "Tour bus cliff crash kills 23 tourists in eastern Turkey",
                      "Ukrainian pilot among four killed in plane crash near Nigerian airport", "Lawine verschüttet Dorf in Kaschmir - mindestens 28 Tote",
                      "Leverkusen: Ermittlungen gegen 56-jährigen Hausbewohner wegen Explosion in Leverkusen eingeleitet"):
            self.assertIsNone(na.wirkung(titel), titel)
        for titel, thema in (("Fed officials see more rate hikes ahead, with some open to bigger moves, minutes show", "Zinsen"),
                             ("Minutes of the Federal Open Market Committee, December 8-9, 2026", "Zinsen"),
                             ("Asian Stocks Fall, Oil Gains as Trump Weighs Iran Strikes", "Öl und Gas"),
                             ("Trump kündigt neue Strafzölle auf Autos an", "Zölle und Handel"), ("Russland greift Polen an", "Krieg und Krisen"),
                             ("Nvidia shares plunge after chip delay", "Großkonzerne"), ("Silicon Valley Bank collapses", "Banken und Schulden"),
                             ("DAX bricht um 10 Prozent ein", "Börse"), ("WHO declares coronavirus a pandemic", "Störung der Wirtschaft")):
            self.assertEqual((na.wirkung(titel) or [None])[0], thema, titel)
        Server.feeds = {p: RSS.format("") for p in Server.feeds}
        Server.feeds["/a.xml"] = RSS.format(rss_item("Tour bus cliff crash kills 23 tourists [15]", 1, "https://a.test/bus"))
        self.assertEqual(self.lauf()[0], 0)  # viele Punkte allein reichen nicht

    def test_zwei_sprachen_eine_geschichte(self):
        self.assertTrue(na.aehnlich("Russischer Marschflugkörper in Finnland: Putin spricht von \"technischer Störung\"",
                                    "Putin admits Russian cruise missile entered Finnish airspace"))
        self.assertTrue(na.aehnlich("Fed senkt überraschend den Leitzins", "Fed cuts rates in surprise move"))
        self.assertFalse(na.aehnlich("Trump could hike tariffs on Canadian vehicles", "Trump says Cuba posed a direct threat"))

    def test_tagesschau_eilmeldung(self):
        jetzt = dt.datetime.now(dt.timezone.utc).isoformat(timespec="milliseconds")
        eil = {"title": "Kanzler Merz zurückgetreten", "breakingNews": True, "externalId": "abc", "date": jetzt,
               "shareURL": "https://t.test/merz", "firstSentence": "Der <b>Kanzler</b> geht."}
        startseite = {"news": [eil, {**eil, "title": "Wetter", "externalId": "w", "breakingNews": False}, {"type": "video"}]}
        # Derselbe Artikel steht mit anderer Schlagzeile auch im normalen Feed: trotzdem nur ein Push
        rss = rss_item("Regierung: Kanzler Merz tritt zurück [7]", 1, "https://t.test/merz").replace("<guid>https://t.test/merz<", "<guid>abc<")
        Server.feeds = {"/eil": json.dumps(startseite), "/d.xml": RSS.format(rss)}
        na.FEEDS = [("tagesschau", self.basis + "/d.xml", 0, "de"), ("tagesschau Eilmeldung", self.basis + "/eil", 6, "de")]
        n, _ = self.lauf()
        self.assertEqual(n, 1)
        self.assertEqual(self.lauf()[0], 0)
        Server.feeds["/d.xml"], na.STATE_FILE = RSS.format(""), Path(self.tmp.name) / "neu.json"
        self.assertEqual(self.lauf()[0], 1)
        self.assertEqual((Server.pushs[-1]["title"], Server.pushs[-1]["click"]), ("Kanzler Merz zurückgetreten", "https://t.test/merz"))
        self.assertIn("Der Kanzler geht.", Server.pushs[-1]["message"])

        Server.feeds["/eil"] = json.dumps({"news": []})  # meistens gibt es gerade keine: kein Fehler
        with contextlib.redirect_stdout(io.StringIO()) as ausgabe:
            na.uebersicht(na.alle_meldungen(), 5)
        self.assertRegex(ausgabe.getvalue(), r"(?m)^OK +tagesschau Eilmeldung +0 Meldungen$")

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
        self.assertIn(f"PUSH   9 Pkt.  Quelle A, vor 2 Min.: {FED}", zeilen)
        self.assertNotIn("Stocks edge higher", ausgabe.getvalue())  # älter als 24 Stunden
        self.assertEqual(Server.pushs, [])  # schickt nichts
        self.assertFalse(na.STATE_FILE.exists())  # merkt sich nichts

    def test_start_nachricht(self):
        na.start_push()
        (nachricht,) = Server.pushs
        self.assertEqual(nachricht["topic"], "test-thema")
        self.assertEqual(nachricht["title"], "✅ Börsen-Alarm ist verbunden")
        self.assertNotIn("click", nachricht)
        self.assertIn("ohne KI", nachricht["message"])
        self.assertIn("nur ein Beispiel", nachricht["message"])
        self.ki_an(self.ki_push(1))
        na.start_push()
        self.assertTrue(Server.pushs[1]["message"].startswith("Die KI ist an. "))
        self.assertIn("US-Notenbank Fed senkt die Zinsen\n\nGeld leihen wird billiger.", Server.pushs[1]["message"])
        self.ki_an(fehler=Exception("invalid x-api-key"))
        na.start_push()
        self.assertIn("Die KI antwortet nicht, es gelten die festen Regeln. Fehler: invalid x-api-key", Server.pushs[2]["message"])


if __name__ == "__main__":
    unittest.main()
