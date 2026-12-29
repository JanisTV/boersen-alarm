#!/usr/bin/env python3
"""Börsen-Alarm – Push aufs Handy, sobald eine marktbewegende Nachricht erscheint.

    python3 boersen_alarm.py          läuft dauerhaft und prüft alle 2 Minuten
    python3 boersen_alarm.py --once   prüft einmal (für Cron oder GitHub Actions)
    python3 boersen_alarm.py --dry    zeigt die aktuellen Top-Schlagzeilen mit Punkten, schickt nichts
    python3 boersen_alarm.py --test   schickt eine Test-Nachricht aufs Handy

Die Pushs kommen über ntfy (kostenlose App für Android und iPhone, kein Konto):
App installieren und das Thema abonnieren, das unten bei NTFY_TOPIC steht.
Nur Python 3.9+, keine Zusatzpakete, keine API-Keys. Die Dateiendung ist egal:
Auch als boersen_alarm.txt gespeichert startet das Skript.
"""
import argparse
import datetime as dt
import email.utils
import gzip
import hashlib
import html
import itertools
import json
import os
import re
import secrets
import sys
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

# ═══════════════════════════════ Einstellungen ═══════════════════════════════

NTFY_TOPIC = os.environ.get("NTFY_TOPIC") or ""  # dein geheimes ntfy-Thema, z. B. "boerse-7k2m9x4q"
NTFY_SERVER = os.environ.get("NTFY_SERVER", "https://ntfy.sh")
STATE_FILE = Path(os.environ.get("STATE_FILE") or Path(__file__).with_name("state.json"))

SCHWELLE = 6        # ab so vielen Punkten kommt ein Push (höher = seltener, aber wichtiger)
MAX_PRO_LAUF = 3    # höchstens so viele Pushs auf einmal, der Rest kommt beim nächsten Lauf
MAX_ALTER_MIN = 90  # ältere Meldungen werden ignoriert
INTERVALL_SEK = 120  # Dauerbetrieb: Pause zwischen zwei Prüfungen (tagesschau erlaubt 60 Abrufe pro Stunde)

# Läuft ein Großthema länger, kommt es gebündelt: zwei Pushs sofort, danach frühestens nach
# 60 Minuten, dann nach 120, 180 … Deutlich Wichtigeres (+3 Punkte) kommt trotzdem sofort.
THEMA_PAUSE_MIN = 60
THEMEN = {  # Wortanfänge, | heißt oder
    "Kuba": "cuba|kuba|havan", "Iran": "iran|hormu|tehran|teheran",
    "Nahost": "israel|gaza|hamas|hezbollah|hisbollah|leban|liban|houthi|huthi",
    "Ukraine": "ukrain|russia|russisch|russland|kyiv|kiew|putin|zelensk|selensk",
    "China": "china|chines|taiwan|beijing|peking", "Zölle": "tariff|zoll|zöll|strafz",
    "Fed": "fed\\b|fomc|federal reserve|warsh|us-notenbank", "EZB": "ecb\\b|ezb\\b|lagarde",
}

# Quelle, Feed-Adresse, Bonuspunkte, Sprache der Stichwörter
FEEDS = [
    ("Fed", "https://www.federalreserve.gov/feeds/press_monetary.xml", 6, "en"),  # nur Geldpolitik: immer Push
    ("EZB", "https://www.ecb.europa.eu/rss/press.html", 0, "en"),  # auch Reden und Interviews, daher ohne Bonus
    ("MarketWatch", "https://feeds.marketwatch.com/marketwatch/bulletins", 0, "en"),
    ("CNBC", "https://www.cnbc.com/id/100003114/device/rss/rss.html", 0, "en"),
    ("WSJ", "https://feeds.content.dowjones.io/public/rss/RSSMarketsMain", 0, "en"),
    ("BBC Welt", "https://feeds.bbci.co.uk/news/world/rss.xml", 0, "en"),
    ("BBC Wirtschaft", "https://feeds.bbci.co.uk/news/business/rss.xml", 0, "en"),
    ("tagesschau", "https://www.tagesschau.de/index~rss2.xml", 0, "de"),
    ("tagesschau Wirtschaft", "https://www.tagesschau.de/wirtschaft/index~rss2.xml", 0, "de"),
    # Eilmeldungen, von Redaktionen ausgewählt (SZ: etwa eine am Tag). Bei 5 Punkten genügt ein kleines Stichwort
    ("SZ Eilmeldung", "https://rss.sueddeutsche.de/rss/Eilmeldungen", 5, "de"),
    ("SPIEGEL Eilmeldung", "https://www.spiegel.de/schlagzeilen/eilmeldungen/index.rss", 5, "de"),  # oft leer
    ("tagesschau Eilmeldung", "https://www.tagesschau.de/api2u/homepage/", 6, "de"),  # nur Markiertes: immer Push
]

# Zum Vergleich: Melden mehrere Redaktionen binnen 3 Stunden dasselbe Neue, ist es wichtig, auch ohne
# Stichwort. Jede zählt einen Punkt (ab 3 Redaktionen). Allein lösen diese Feeds keinen Push aus.
VERGLEICH = [
    ("Guardian", "https://www.theguardian.com/world/rss"),
    ("Al Jazeera", "https://www.aljazeera.com/xml/rss/all.xml"),
    ("New York Times", "https://rss.nytimes.com/services/xml/rss/nyt/World.xml"),
    ("NPR", "https://feeds.npr.org/1001/rss.xml"),
    ("CBS", "https://www.cbsnews.com/latest/rss/world"),
    ("ABC", "https://abcnews.go.com/abcnews/internationalheadlines"),
    ("Sky News", "https://feeds.skynews.com/feeds/rss/world.xml"),
    ("France 24", "https://www.france24.com/en/rss"),
    ("Deutsche Welle", "https://rss.dw.com/rdf/rss-en-top"),
    ("Euronews", "https://www.euronews.com/rss"),
    ("WSJ Welt", "https://feeds.content.dowjones.io/public/rss/RSSWorldNews"),
    ("CNBC Welt", "https://www.cnbc.com/id/100727362/device/rss/rss.html"),
]
VERGLEICH_MIN = 180  # so viele Minuten haben die Redaktionen Zeit

# Stichwörter → Punkte, nur die Überschrift zählt. Groß/klein egal, ganze Wörter.
# * = beliebige Endung (tariff* → tariffs), beliebiger Anfang (*zölle → Strafzölle) oder
# beliebiger Text dazwischen (strike*iran* → strikes on Iran). Minuspunkte bremsen Ratgeber,
# Vorschauen und ruhige Börsentage. Dazu kommen NAMEN und MELDUNGSMUSTER weiter unten.
STICHWORTE = {
    "en": {
        # Notenbanken & Zinsen
        "fed": 2, "federal reserve": 2, "fomc": 4, "warsh": 2, "powell": 2, "ecb": 2, "lagarde": 2,
        "bank of japan": 2, "bank of england": 2, "central bank*": 2, "monetary policy": 3,
        "monetary policy decisions": 5, "monetary policy statement": 3,  # EZB-Entscheid, EZB-Pressekonferenz
        "rate cut*": 4, "rate hike*": 4, "cuts rates": 4, "cuts interest rates": 4,
        "raises rates": 4, "raises interest rates": 4, "hikes rates": 4, "lifts rates": 4,
        "cut rates": 3, "raise rates": 3, "holds rates": 3, "rates unchanged": 3, "rates steady": 3,
        "slash* rates": 4, "slash* interest rates": 4, "interest rate*": 2, "basis point*": 2,
        "devalu*": 5, "currency peg": 4, "scraps*cap": 4, "abandons*peg": 4, "capital controls": 5,
        # Konjunkturdaten
        "inflation": 2, "us inflation": 4, "inflation gauge": 2, "cpi": 4, "consumer price*": 6,
        "jobs report": 4, "payrolls": 6, "us*,000 jobs": 6, "unemployment": 2, "gdp": 2, "us gdp": 4,
        "us economy shr*nk*": 6, "job growth": 3, "us job growth": 2, "jobless rate": 3, "recession": 3, "into recession": 3, "than expected": 2,
        # Krieg, Terror, Katastrophen
        "war": 3, "declares war": 1, "invasion": 6, "invade*": 6, "missile*": 3,
        "airstrike*": 3, "air strike*": 3, "strike*": 2, "attack*": 2, "surprise attack*": 3, "terror*": 3, "act of war": 3,
        "bombing*": 2, "suicide bomb*": 1, "gunmen": 1, "hostage*": 3, "chemical attack*": 4,
        "chemical weapon*": 3, "shot down": 3, "shoots down": 3, "annexes": 6, "annexation": 3,
        "mobilization": 4, "mobilisation": 4, "no-fly zone": 4, "mutiny": 4, "uprising": 3, "rebellion": 3, "rebels": 1,
        "nuclear": 3, "nuclear test*": 3, "radiation": 3, "meltdown": 3, "coup": 5, "military coup": 2,
        "seize* power": 4, "seize* control": 4, "ambassador*killed": 6, "junta": 3, "military council": 3, "banks*stay shut": 3, "banks*stay closed": 3, "martial law": 6, "assassinat*": 3, "assassinated": 3, "assassination attempt": 3,
        "combat operation*": 3, "military operation*": 3, "blockade*": 3, "pandemic": 3,
        "earthquake": 3, "powerful earthquake": 3, "major earthquake": 3, "massive earthquake": 3,
        "tsunami*": 3, "typhoon*": 2, "huge blast*": 4, "blast* rock*": 4, "blast*kill*": 2, "explosion*": 2, "explosions heard": 4, "terror attack*": 2, "hurricane*": 2, "category 5": 3, "makes landfall": 2,
        "emergency": 3, "health emergency": 3, "declare*emergency": 1, "declare*pandemic": 3,
        "new virus": 3, "human-to-human": 4,
        "nato": 2, "article 4": 3, "article 5": 4, "airspace": 2, "clos* airspace": 3, "airspace closed": 3, "incursion*": 2, "drone*": 1,
        "launch* strikes on": 2, "troops enter": 4, "troops cross": 4, "troops*border": 2, "exchange fire": 3,
        "india*pakistan*": 3, "pakistan*india*": 3, "north korea*": 2, "over japan": 2, "iran": 2, "israel": 1, "taiwan": 2, "cuba*": 1, "venezuela": 1,
        "china": 1, "severs*ties": 3, "cuts*diplomatic ties": 3,
        "hormuz": 3, "us strikes": 3, "us launches": 3, "us attacks": 3, "us bombs": 4, "us forces": 3,
        "captur*": 2, "strike*iran*": 3, "attack*iran*": 3, "bomb*iran*": 4, "target*iran*": 4,
        "iran strikes": 3, "iran attacks": 3, "iran launches": 3, "strike*cuba*": 3,
        "attack*cuba*": 3, "attack*taiwan*": 3, "close*hormuz": 3, "block*hormuz": 3,
        "reopen*hormuz": 3, "hormuz*reopen*": 3,
        "ceasefire": 3, "agree*ceasefire": 3, "announce*ceasefire": 3, "ceasefire agreed": 3,
        "peace deal": 3, "agree*peace deal": 3, "sign*peace deal": 3, "deal reached": 3, "reach* deal": 3,
        "reach*agreement": 3,
        # Politik & Handel
        "tariff*": 4, "trade war": 4, "sanction*": 3, "embargo*": 3, "export ban*": 3,
        "trade deal": 3, "us*trade deal": 3, "trade truce": 4, "chip export*": 4, "chip curb*": 3, "export control*": 3, "us bans": 3,
        "rare earth*": 3, "bans*export*": 3, "halt*export*": 3, "supreme court*strike* down": 2,
        "supreme court*block*": 2, "supreme court rules": 2,
        "trump": 2, "trump fires": 3, "trump shot": 4, "trump injured": 4, "trump hospitali*": 4,
        "resign*": 2, "government collapse*": 4, "impeach*": 3, "wins*election": 4, "wins*presidency": 4,
        "elected president": 3, "votes to leave": 6, "referendum": 1, "us government shut*": 5, "shutdown": 2, "shutdown begins": 4, "shutdown ends": 4, "debt ceiling": 3, "default*": 2,
        "us default*": 4, "defaults on": 4,
        # Rohstoffe
        "opec*": 3, "oil": 1, "oil price*": 1, "crude": 2, "gold": 1, "output cut*": 2,
        "output hike*": 2, "oil facilit*": 3, "above $100": 3, "$100 a barrel": 4, "oil*jump*": 2,
        "oil*spike*": 2, "oil*soar*": 2, "oil*rise*": 1, "gas suppl*": 2, "cut* off*gas": 4, "halt* gas*": 4,
        "pipeline*": 1, "pipeline*shut*": 2, "blast*pipeline*": 5, "explosion*pipeline*": 3, "sabotage*": 3,
        "suez canal": 3, "panama canal": 3, "canal*clos*": 3, "canal*block*": 3, "block*canal": 3,
        "force majeure": 3, "below zero": 4, "turn* negative": 3,
        # Kursstürze, Pleiten, Rekorde
        "crash*": 4, "plunge*": 4, "plummet*": 4, "tumble*": 3, "slump*": 2, "sink*": 1,
        "selloff": 3, "sell-off": 3, "rout": 3, "tech rout": 2, "market rout": 2, "bond rout": 2, "panic": 3, "circuit breaker*": 6,
        "trading halt*": 4, "worst day": 4, "worst session": 4, "worst week": 3, "bear market": 4,
        "into correction": 4, "correction territory": 4, "bank run": 6, "bank failure*": 4, "collapse*": 3,
        "bankrupt*": 3, "files for bankruptcy": 1, "liquidat*": 3, "chapter 11": 2, "bailout": 3, "rescue deal": 2, "financial crisis": 3,
        "fdic": 3, "fdic seizes": 3, "regulators*seize*bank*": 6, "regulators*close*bank*": 6,
        "halt* withdrawals": 6, "freez* withdrawals": 6, "record low": 2, "*-year low against": 3,
        "wipe*trillion": 5, "wipe*billion": 3, "$*trillion": 1, "biggest drop": 3, "biggest fall": 3,
        "biggest one-day": 3, "fines*billion": 3, "antitrust": 1, "loses $*billion*value": 4, "ceo*steps down": 3,
        "ceo*resign*": 2, "ceo*ousted": 4, "steps down": 1,
        "credit rating": 3, "us*credit rating": 3, "loses*rating": 3, "triple-a": 2, "downgrad*": 2,
        "record high": 2, "all-time high": 2, "soar*": 2, "surge*": 2, "skyrocket*": 3,
        # Ausfälle & Hackerangriffe
        "outage*": 2, "global*outage*": 4, "worldwide*outage*": 4, "blackout*": 3, "power grid": 2,
        "massive blackout": 1, "cyberattack*": 3, "cyber attack*": 1, "ransomware": 3, "shut* down": 1, "payment system*": 2,
        "halts trading": 5, "trading halted": 5, "trading suspended": 5,
        # Eil-Signale
        "breaking": 3, "unexpected*": 2, "surprise*": 2, "historic": 2, "unprecedented": 2, "first time in history": 3,
        "first time ever": 2, "worst since": 2,
        # Ratgeber, Vorschau, Meinung
        "how to": -3, "what to": -3, "what you": -3, "what it means": -3, "here's": -2, "here are": -2,
        "explained": -2, "your": -3, "why": -2, "potential": -1, "week ahead": -3, "preview": -3,
        "opinion": -3, "daily open": -3, "cramer": -3, "years ago": -4, "anniversary": -4, "*?": -3,
        "what*may": -4, "travel insurance": -3, "flat": -3, "mixed": -3, "edge* lower": -3,
        "edge* higher": -3, "little changed": -3, "shrug* off": -5, "little impact": -5, "await*": -2,
        "trial": -3, "sentenced": -3, "jailed": -3, "convicted": -3, "files released": -3, "war powers": -3,
        "world war*": -4, "wwii": -4, "ww2": -4, "nazi*": -3, "film": -3, "movie": -3, "museum": -2, "book": -2, "photo*": -3, "pictures": -3,
        "images": -2, "takeaways": -4, "the papers": -4, "analyst*": -2, "experts say": -2, "reacts": -2, "react": -2, "charged": -2,
        "charges": -2,
        "world cup": -6, "olympi*": -6, "super bowl": -6, "oscar*": -6,
        "golden globe*": -6, "eurovision": -6, "new year*": -5, "firework*": -5, "celebrat*": -3,
    },
    "de": {
        # Notenbanken & Zinsen
        "ezb": 2, "fed": 2, "*notenbank*": 2, "*zentralbank*": 2, "lagarde": 2, "warsh": 2,
        "powell": 2, "leitzins*": 4, "*zinssenkung*": 4, "*zinserhöhung*": 4, "zinsentscheid*": 4,
        "*zinswende*": 4, "senkt die zinsen": 4, "senkt zinsen": 4, "erhöht die zinsen": 4,
        "erhöht zinsen": 4, "hebt*zinsen*an": 4, "zinsschritt*": 4, "zinsen": 1, "geldpolitik": 2, "mindestkurs*": 4, "abwertung*": 2, "kapitalverkehrskontroll*": 5,
        # Konjunkturdaten
        "inflation*": 2, "us-inflation*": 4, "us-arbeitsmarkt*": 4, "verbraucherpreis*": 3,
        "arbeitslos*": 2, "bip": 2, "wirtschaftsleistung": 2, "rezession": 3, "in*rezession": 3,
        "inflation*euroraum*": 2, "inflation*springt*": 2,
        # Krieg, Terror, Katastrophen
        "*krieg*": 3, "invasion": 6, "einmarsch": 6, "rakete*": 3, "*angriff*": 2,
        "luftangriff*": 2, "*anschlag": 3, "*anschläge": 3, "anschlag auf": 3, "terror*": 3, "atom*": 3,
        "atomtest*": 3, "testet*atom*": 3, "explosion*": 2, "explosion*atom*": 2, "reaktorunfall": 6,
        "kernschmelze": 6, "radioaktiv*": 3, "*putsch*": 4, "militärputsch*": 2, "putschversuch*": 2,
        "kriegsrecht": 5, "geisel*": 3, "giftgas*": 4, "chemiewaffen*": 3, "aufstand": 3, "rebellen": 1, "meuterei": 4,
        "*mobilmachung": 5, "annektiert": 6, "annexion*": 3, "abgeschossen": 3, "flugverbotszone": 4, "attentat*": 4, "attentat auf": 2, "*pandemie": 3, "erkl*pandemie": 3, "neues virus": 3, "ausnahmezustand": 3, "gesundheitsnotstand*": 6,
        "gesundheitsnotlage*": 6, "erdbeben": 3, "schwere* erdbeben": 3, "tsunami*": 3,
        "hurrikan*": 2, "kategorie 5": 3, "beziehungen ab": 3, "marschflugkörper*": 3, "drohne*": 1,
        "*luftraum*": 2, "indien*pakistan*": 3, "pakistan*indien*": 3, "greift*ziele*an": 3,
        "nordkorea*": 2, "eskal*": 3, "nato": 2, "iran": 2, "israel": 1, "taiwan": 2, "kuba": 2, "venezuela": 1,
        "china": 1, "hormus": 3, "usa greifen": 4, "us-angriff*": 2, "us-militär*": 2,
        "greif*iran*": 4, "greif*kuba*": 4, "greif*taiwan*": 4, "iran greift": 3, "bombardier*": 2,
        "usa bombardier*": 3, "angriff*iran*": 3, "angriff*kuba*": 3, "angegriffen": 2,
        "iran*angegriffen": 3, "kuba*angegriffen": 3, "militäreinsatz*": 2,
        "militäroperation*": 3, "start*militär*": 3, "sperr*hormus": 3, "blockade*hormus": 3,
        "blockier*hormus": 3, "öffn*hormus": 3, "hormus*offen": 3,
        "waffenruhe": 3, "waffenstillstand": 3, "einig*waffen*": 3, "verkünde*waffen*": 3,
        "waffenruhe*vereinbart": 3, "friedensabkommen": 3, "unterzeichn*friedensabkommen": 3,
        # Politik & Handel
        "*zölle": 4, "*zoll": 3, "trump*": 2, "sanktion*": 3, "handelskrieg": 4, "embargo*": 3,
        "zollstreit": 3, "einig*zoll*": 3, "exportverbot*": 3, "exportkontroll*": 3, "exportbeschränk*": 3, "chip-export*": 3, "seltene* erden": 3, "stopp*export*": 3,
        "export*stopp*": 3, "feuert": 2, "entlässt": 2, "shutdown": 2, "shutdown*beginnt": 4,
        "staatspleite": 4, "regierungskrise": 3, "*regierung stürzt": 4, "*regierung*gestürzt": 6,
        "*regierung zerbricht": 6, "*koalition zerbricht": 6, "*koalition*platzt": 6,
        "misstrauensvotum": 3, "vertrauensfrage": 4, "koalitionsbruch": 5, "*koalition*am ende": 6, "neuwahl*": 2,
        "rücktritt*": 2, "tritt*zurück": 2, "gewinnt*wahl*": 4, "wahlsieg*": 4, "stimm*für*austritt": 5, "brexit": 2,
        "*streik": 2, "*streiks": 2, "milliardenstrafe*": 3,
        # Rohstoffe
        "opec*": 3, "*ölpreis*": 3, "*gaspreis*": 2, "*goldpreis*": 2, "über 100 dollar": 3,
        "schießt*hoch": 3, "gaslieferung*": 3, "stopp*gaslieferung*": 3, "pipeline*": 1,
        "explosion*pipeline*": 3, "sabotage*": 3, "suezkanal": 3, "suez-kanal": 3, "panamakanal": 3,
        "panama-kanal": 3, "unter null": 3, "*kanal*blockiert": 3, "*kanal*gesperrt": 3,
        # Kursstürze, Pleiten, Rekorde
        "*crash*": 4, "*kurssturz*": 4, "*absturz*": 3, "*einbruch*": 2, "bricht*ein": 4,
        "brechen*ein": 4, "stürzt*ab": 4, "stürzen*ab": 4, "freien fall": 4, "freier fall": 4,
        "talfahrt": 4, "ausverkauf": 3, "panik*": 3, "*pleite*": 3, "insolvenz*": 3, "zahlungsunfähig*": 4, "verstaatlich*": 4, "milliardenübernahme": 4, "rettungspaket*": 3,
        "bankenkrise": 4, "finanzkrise": 3, "kreditwürdigkeit": 4, "bonität": 4, "moody*": 2,
        "*rating": 2, "usa*rating": 4, "fitch": 2, "stuft*herab": 2, "*rekordhoch*": 2, "*allzeithoch*": 2, "staatshilfe*": 4,
        "milliarden*vernichtet": 4,
        # Ausfälle & Hackerangriffe
        "*it-ausfall*": 3, "*it-störung*": 3, "weltweit*ausfall*": 3, "weltweit*störung*": 3,
        "stromausfall*": 3, "stromausfall in ganz*": 3, "blackout*": 3, "hackerangriff*": 1,
        "cyberangriff*": 1, "leg*lahm": 2, "handel*ausgesetzt": 5,
        "anleihe*": 1,
        # Eil-Signale
        "eilmeldung": 3, "überraschend*": 2, "historisch*": 2, "beispiellos*": 2, "notfall*": 2,
        # Ratgeber, Vorschau, Meinung
        "faq": -3, "was sie": -3, "wie sie": -3, "was*bedeutet": -4, "kommentar": -3, "analyse": -2,
        "podcast": -3, "*rückblick*": -3, "vor*jahren": -4, "zur lage": -3, "*expert*": -6, "*?": -3,
        "*, zu *": -4, "*, zur *": -4, "*, zum *": -4,  # Videos: "Anja Kohl, HR, zur Reaktion …"
        "kaum verändert": -3, "wenig verändert": -3, "kaum bewegt": -3, "prozess": -3, "verurteilt": -3,
        "*weltkrieg*": -4, "nazi*": -3, "reaktion*": -4, "bilder": -3, "fotos": -3, "überblick*": -3, "film*": -2,
    },
}

# Börsen und Großkonzerne verstärken nur: Egal wie viele vorkommen, es zählt der höchste Wert.
# Sonst hätte "Dow, S&P 500 und Nasdaq kaum verändert" schon genug Punkte für einen Push.
NAMEN = {
    "stocks": 1, "stock market": 2, "wall street": 2, "dow": 2, "s&p 500": 2, "nasdaq": 2, "nyse": 2,
    "nikkei": 2, "dax": 2, "*börse*": 2, "*aktie*": 1, "treasury yields": 2, "bitcoin": 2, "earnings": 1,
    "guidance": 1, "nvidia*": 2, "apple*": 2, "microsoft*": 2, "tesla*": 2, "amazon": 2, "alphabet": 2,
    "google": 2, "meta": 1, "boeing": 2, "airbus": 2, "volkswagen": 2, "vw": 2, "toyota": 2, "jpmorgan": 2, "goldman sachs": 1,
    "bank of america": 2, "citigroup": 2, "deutsche bank": 2, "commerzbank": 2, "ubs": 2, "hsbc": 2,
}

# ═══════════════════════════════ Programm ═══════════════════════════════

# Python von python.org findet auf dem Mac sonst keine Zertifikate (CERTIFICATE_VERIFY_FAILED)
if sys.platform == "darwin" and os.path.exists("/etc/ssl/cert.pem"):
    os.environ.setdefault("SSL_CERT_FILE", "/etc/ssl/cert.pem")

UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
PROZENT = re.compile(r"(\d+(?:[.,]\d+)?)\s?(?:%|percent|prozent)", re.IGNORECASE)

# ─── Muster für Meldungen, die einzelne Wörter nicht gut beschreiben (beide Sprachen) ───
_LAND = (r"(?:nato|poland|polish|finland|finnish|estonian?|latvian?|lithuanian?|romanian?|moldovan?|baltic|polen|"
         r"polnisch\w*|finnland|finnisch\w*|estland|estnisch\w*|lettland|litauen|rumänien|moldau|baltikum)\b")
_WAFFE = (r"(?:missiles?|drones?|rockets?|jets?|warplanes?|airspace|\w*raketen?|\w*raketeneinschlag|"
          r"marschflugkörpern?|\w*drohnen?|kampfjets?|\w*luftraum\w*)\b")
_VORFALL = (r"(?:\bshoots? down|\bshot down|\bdowned|\bviolat|\bincursion|\bbreach|\w*verletz|abgeschossen|eingedrungen|"
            r"einschlag|krisensitzung|\bschie(?:ß|ss)t\b.*\bab\b|\bschlägt\b.*\bein\b|\bstürzt\b.*\bab\b|"
            r"\b(?:hits?|strikes?|struck|enters?|entered|over|(?:lands?|landed|crash\w*|falls?|fell) in|trifft|über) " + _LAND + ")")
# Staaten und Gruppen, deren Kriege Börsen bewegen (ohne laufende Fronten wie Gaza und Libanon)
_STAAT = (r"\b(?:usa?|america|russian?|china|chinese|iran(?:ian)?|israeli?|taiwan|japan|india|pakistan|turkey|poland|"
          r"(?:north|south) korean?|saudi arabia|venezuela|cuba|mexico|nato|hamas|hezbollah|russland|indien|türkei|polen|"
          r"nordkorea|südkorea|saudi-arabien|kuba|mexiko|hisbollah)\b")
_CHEF = (r"\b(?:putin|xi jinping|xi|trump|vance|zelensky|selenskyj|selenskij|khamenei|chamenei|netanyahu|eisenkot|modi|"
         r"macron|merz|starmer|erdo[gğ]an|kim jong[- ]un|díaz-canel|warsh|lagarde|musk|buffett|jensen huang)")
_AMT = (r"(?<!vice )(?<!former )(?<!ex-)(?<!frühere )(?<!früherer )(?<!ehemalige )(?<!ehemaliger )"
        r"\b(?:president|prime minister|(?:supreme|korean|iranian|chinese|russian|cuban) leader|king|queen|emperor|"
        r"crown prince|pope|präsident(?:in)?|premierminister(?:in)?|regierungschef(?:in)?|(?:bundes)?kanzler(?:in)?|"
        r"könig(?:in)?|kaiser|kronprinz|papst)\b")
_VIELLEICHT = (r"(?:if|when|whether|would|could|may|might|plans?|planning|wants?|threat\w*|fears?|accus\w*|den(?:y|ies)|"
               r"wenn|falls|könnte\w*|würde\w*|plant|droht|drohung\w*|wirft)")
_TOT = (r"(?:,? (?:is |has |was |been |found |ist |wurde )*(?:dead(?! (?:wrong|set|serious))|dies|died|passes away|"
        r"killed(?! (?:the|a|off|his) )|assassinated|shot(?! (?:back|down))|tot|stirbt|gestorben|verstorben|getötet|"
        r"ermordet|erschossen|angeschossen))\b")
_FLUGZEUG = r"\b(?:planes?|jets?|jetliner|airliner|boeing|airbus|flight \w*\d+|\w*flugzeugs?|maschine)\b"
MELDUNGSMUSTER = [(name, punkte, re.compile(muster, re.IGNORECASE)) for name, punkte, muster in (
    # Nur Bewegungen wie "1,153.18 points", keine Stände wie "25.000 Punkte"
    ("≥1.000 Punkte", 4, r"(?<![\d.,])[1-4][.,]\d{3}(?:[.,]\d+)?[ -](?:points?|punkte)(?!\w)"),
    ("starkes Beben", 3, r"\b(?:(?:magnitude|stärke)[ -][789]|m ?[789][.,]\d|[789][.,]\d[ -]magnitude)"),
    # Land + Waffe, dazu ein Vorfall oder "russische Drohne" (dann ohne Ukraine-Bezug), Reihenfolge egal
    ("NATO-Vorfall", 5, rf"^(?=.*\b{_LAND})(?=.*\b{_WAFFE})(?:(?=.*{_VORFALL})|"
                        rf"(?!.*ukrain)(?=.*\b(?:russian|russische[rnsm]?) (?:\w+ )?{_WAFFE}))"),
    # "Russland greift Polen an", aber nicht "nach Angriff" und nicht der tägliche Krieg in der Ukraine
    ("Angriff auf Staat", 6, rf"^(?!.*(?:ukrain|\?|\b{_VIELLEICHT}\b)).*(?<!after )(?<!amid )(?<!since )(?<!before )(?<!if )(?<!on )(?<!of )"
                             rf"{_STAAT} (?:forces |military |army )?(?:attacks(?! on)|attacked|invades?|bombs|bombed|strikes(?! on)|"
                             r"launch\w* (?:\w+ ){0,3}(?:attacks?|strikes|invasion|offensive|war)|greif(?:t|en)(?=.* an\b)|"
                             rf"überf(?:ä|a)ll\w*|bombardier\w*|beschieß\w*|marschiert|declares war on|erklärt).*{_STAAT}(?!.*\bzur?\b)"),
    ("Umsturz", 6, r"\bregime (?:falls|collapses|fällt|kollabiert)\b|\b(?:president|prime minister|government|regime|dictator|präsident|regierung|regime|machthaber|diktator)\b"
                   r".*\b(?:overthrown|toppled|flees|fled|gestürzt|geflohen|flieht|flüchtet|abgesetzt)\b|"
                   r"\b(?:topples|ousts|overthrows)\b.*\b(?:president|government|regime)\b|"
                   r"\b(?:rebels?|army|military|soldiers|troops|rebellen|armee|militär|soldaten)\b.*"
                   r"\b(?:seizes?|takes?|captures?|enters?|storms?|übern\w+|erober\w+|stürm\w+|besetz\w+)\b.*"
                   r"\b(?:capital|palace|power|control of|parliament|macht|hauptstadt|palast|parlament)\b"),
    ("Regierung stürzt", 4, r"^(?!.*\b(?:not|won't|refus\w+|vow\w*|calls?|urge\w*|demand\w*|should|pressure|nicht|forder\w*|lehnt)\b)"
                            r".*\b(?:(?:prime minister|pm|chancellor|premier|premierminister(?:in)?|regierungschef(?:in)?|(?:bundes)?kanzler(?:in)?)\b.*"
                            r"\b(?:resigns?|to resign|quits|steps down|tritt.* zurück|zurückgetreten)|"
                            r"(?:government|cabinet|regierung|kabinett)(?: \w+){0,2} (?:resigns|quits|collapses|falls|tritt.* zurück|zurückgetreten))\b"),
    ("Zentralbank ändert Zins", 3, r"\b(?:fed|federal reserve|ecb|bank of (?:japan|england)|central bank|ezb|\w*notenbank|\w*nationalbank|zentralbank)\b"
                                r"(?: \w+){0,2}? (?:cuts|slashes|raises|hikes|lifts|lowers|senkt|erhöht|hebt|schraubt|halbiert)\b.*\b(?:rates?|zero|\w*zins(?:en|satz|sätze)?)\b"),
    ("Tod oder Sturz", 6, _CHEF + rf"(?:{_TOT}|,? (?:is |has |ist |wurde )*(?:hospitali[sz]ed|resigns|steps down|gestürzt|tritt zurück)\b)"),
    ("Staatschef gestorben", 6, _AMT + r"(?: (?:of|von) \w+(?: \w+)?)?(?-i:(?: [A-ZÄÖÜ][\w.’'-]*){0,4})(?:, \d+,?)?" + _TOT),
    ("Präsident an Bord", 4, r"\b(?:president|prime minister|präsident\w*|regierungschef)\b.*\b(?:on board|aboard|an bord)\b|"
                             r"\bcarrying\b.*\b(?:president|prime minister)\b"),
    ("Flugzeugabsturz", 3, rf"{_FLUGZEUG}.*\b(?:crash|shot down|downed|abgestürzt|abgeschossen|stürzt)|\bcrash.*{_FLUGZEUG}|flugzeugabst(?:u|ü)rz"),
    ("Kleinflugzeug", -5, r"\b(?:small|light|private|vintage|sightseeing|training) (?:plane|jet|aircraft)|kleinflugzeug|sportflugzeug|segelflug"),
    ("Metropole oder Flughafen", 4, r"^(?=.*\b(?:paris|london|berlin|brussels|brüssel|new york|manhattan|washington|white house|"
                                    r"weiße[sn] haus|capitol|kapitol|pentagon|madrid|rome?|vienna|wien|munich|münchen|hamburg|frankfurt|tokyo|tokio|moscow|moskau|istanbul|beijing|peking|"
                                    r"sydney|airport|\w*flughafen|stock exchange|parliament|parlament|bundestag)\b)"
                                    r"(?=.*\b(?:attack\w*|explosions?|blasts?|shooting|gunm[ae]n|bomb(?:s|ing|ings)?|"
                                    r"\w*anschl[aä]g\w*|explosion\w*|schüsse|schießerei|amokfahrt)\b)"),
    ("Bank in Not", 3, r"\b(?:banks?|lender|brokerage|crypto exchange|hedge fund|insurer|\w*bank|kryptobörse|hedgefonds|versicherer)\b.*"
                       r"\b(?:collapses?d?|fails|failed|bankrupt\w*|insolven\w*|rescued?|bailout|nationali[sz]ed|withdrawals|"
                       r"stays? shut|stays? closed|pleite|verstaatlicht|gerettet)\b"),
    ("Milliardenübernahme", 4, r"^(?!.*(?:buyback|buy back|rückkauf))(?=.*\b(?:buys?|acquires?|takeover|merger?|deal|übernimmt|\w*übernahme|kauft|fusion)\b)"
                               r"(?=.*(?:[$€]\s?[2-9]\d(?:\.\d+)?|[$€]\s?\d{3}|\b[2-9]\d|\b\d{3})(?:[ -]?bn\b|[ -]?billion|[ -]milliarden))"),
    ("Folgebericht", -3, r"(?<!dead )(?<!killed )(?<!injured )(?<!wounded )(?<!tote )(?<!toten )(?<!verletzte )\b(?:after|following|amid|despite|"
                         r"shrug\w* off|react\w* to|nach|wegen|trotz|angesichts) (?:\S+ ){0,4}?(?:attack\w*|strikes?|airstrikes?|\w*-?angriff\w*|"
                         r"\w*-?militärschl\w+)"),
    # Ratgeber und Hintergrund beginnen oft mit einem Fragewort, auch hinter einem Doppelpunkt
    ("Hintergrund", -4, r"(?:^|[:.!?–—] )(?-i:How|Why|What|When|Where|Who|Which|Inside|Meet|Was|Wie|Warum|Wieso|Weshalb|Wer|Wo|Wann|Welche[rnsm]?|So) "),
)]
# "at least 120 killed", "Hunderte Tote": je mehr Tote, desto mehr Punkte. Kein Alter, kein Jahr, kein Prozentwert
_ZAHL = r"(?<![\d.,$€])(?<!, )(\d{1,3}(?:[.,]\d{3})+|\d+)(?![.,]?\d|%|,|-?year|-?jähr| million| billion| million| prozent)|\b(dozens|scores|dutzende|hundreds|hunderte|thousands|tausende)\b"
TOTE = re.compile(rf"(?:{_ZAHL})\+?(?:\W+\w+){{0,3}}?\W+(?:dead|killed|dies?|died|deaths|toten?|todesopfer|getötet|sterben|umgekommen)\b|"
                  rf"\b(?:kill(?:s|ed|ing)?|death toll|tötet|töten|todesopfer)\b\D{{0,25}}?(?:{_ZAHL})", re.IGNORECASE)
BILANZ = re.compile(r"\b(?:war|krieg|since|seit|(?:this|last|each|every|per|a) year|study|studie|(?:new|un) report|report says|"
                    r"so far|in \d+ (?:days|weeks|months|years)|dieses jahr|pro jahr|jährlich|bisher|insgesamt)\b", re.IGNORECASE)
TOTE_WORT = {"do": 30, "sc": 30, "du": 30, "hu": 200, "th": 2000, "ta": 2000}
TAG = re.compile(r"<[^>]+>")
FUELLWOERTER = set("""
    about after again against ahead all also amid among and any are around back because been before behind being between big both but
    calls can come comes could country crisis day days dead death deaths despite did dies does down during early end even every ex-president
    face faces fears first five for former four from full further get gets give global going good government group had has have head heads help
    her here high his home hour hours how inside into its join just keep key kill killed killing kills know last late latest leader leaders
    leading least left less life like live long look low made major make makes man many may meet men might million billion minister month months
    more most move much must near need needs new news next night not now number numbers off official officials old one only open other our
    out over own part people photos plan plans police president prime put report reported reports reveals right run said says say second see
    seek seeks set she should show shows since six some state states still stop take takes talks team tell tells than that the their them then
    there these they thing things this those thousands three through time times today told top trump trumps two under united until update updates
    used very video want wants warn warns was watch way week weeks well were what when where which while who whole why will with without woman
    women work world would year years yet you your america american americans nation nations national international explained analysis opinion
    hundreds scores dozens december january monday tuesday wednesday thursday friday saturday sunday christmas
    aber alle alles als auch auf aus bei bis das dass dem den der des die dies diese dieser doch donald durch ein eine einem einen einer erst
    für gegen hat haben ihr ihre immer ist jahr jahre jahren kann kein keine können mehr mit muss nach neue neuen neuer nicht noch nur oder ohne
    präsident regierung schon sein seine seit sich sie sind soll sollen spricht tag tage tote über und unter usa vom von vor war warum was weiter
    welt wegen wenn wer werden wie wieder will wird wurde zum zur zwei zwischen
""".split())
# Wortanfänge, die dasselbe meinen. So ist eine Geschichte in beiden Sprachen dieselbe.
GLEICH = re.compile("|".join(f"(?P<{name}>{anfaenge})" for name, anfaenge in {
    "angriff": "attack|strik|airstrik|bomb|raid|angriff|angegriff|angreif|greif|us-angriff|us-milit|militärschl|luftschl|anschl",
    "rakete": "missil|rocket|raket|marschflug", "beben": "quake|earthq|erdbeb|beben", "explosion": "explo|blast",
    "absturz": "crash|absturz|abstürz|abgestürz", "drohne": "dron|drohn", "sturm": "storm|sturm|hurric|hurrik|typhoon|taifun|cyclon|zyklon",
    "zoll": "tariff|zoll|zöll|strafz", "zins": "rates?$|zins|leitz", "senkung": "cuts?$|slash|lowers|senk", "erhoehung": "raise|hike|lifts|erhöh|hebt|anheb",
    "fed": "fed$|federalres|fomc|us-notenb", "ezb": "ecb$|ezb$", "waffenruhe": "ceasef|truce|waffenr|waffens|feuerpau",
    "wahl": "elect(?!r)|wahl", "ruecktritt": "resign|rücktr|zurückget|tritt$", "luftraum": "airspac|luftr", "export": "export", "bank": "bank",
    "kuba": "cuba|kuba|havan", "russland": "russ|moscow|moskau|kreml", "ukraine": "ukrain|kyiv|kiev|kiew", "china": "chin|beijing|peking",
    "finnland": "finn|finland|helsink", "polen": "poland|polish|pole|poln|warsaw|warschau", "iran": "iran|tehran|teheran",
    "israel": "israel", "tuerkei": "turk|türk|ankara", "frankreich": "france$|french|frankr|franz", "deutschland": "german|deutsch|berlin",
    "grossbritannien": "brit|uk$|london|großbr", "indien": "india(?!na)|indien|indisch", "japan": "japan|tokyo|tokio", "nordkorea": "northkor|nordkor",
    "suedkorea": "southkor|südkor|seoul", "aegypten": "egypt|ägypt|cairo|kairo", "syrien": "syria|syrien|syrisch|damasc|damask",
    "irak": "iraq|irak|baghd|bagdad", "libanon": "leban|liban|beirut", "mexiko": "mexic|mexik", "brasilien": "brazil|brasil",
    "spanien": "spain|spanish|spani", "italien": "ital", "griechenland": "greece|greek|griech", "ungarn": "hungar|ungar",
}.items()))
ZWEITEILIG = re.compile(r"\b(hong|new|north|south|saudi|sri|white|supreme|middle|wall|security|los|san|puerto|air|federal) "
                        r"(kong|york|mexico|zealand|jersey|orleans|korean?|arabia|lanka|house|court|east|street|council|angeles|francisco|rico|force|reserve)\b")


def _muster(wort):
    links = "" if wort.startswith("*") else r"(?<!\w)"
    rechts = "" if wort.endswith("*") else r"(?!\w)"
    kern = ".*".join(re.escape(teil) for teil in wort.strip("*").split("*"))
    return re.compile(links + kern + rechts, re.IGNORECASE)


def _liste(woerter):
    return [(w.strip("*").replace("*", "…"), p, _muster(w)) for w, p in woerter.items()]


MUSTER = {sprache: _liste(woerter) + MELDUNGSMUSTER for sprache, woerter in STICHWORTE.items()}
NAMEN_MUSTER = _liste(NAMEN)


def viele_tote(titel):
    """Punkte für die Zahl der Toten in einer Überschrift."""
    if BILANZ.search(titel):
        return 0
    zahlen = [0]
    for fund in TOTE.finditer(titel):
        for text in filter(None, fund.groups()):
            zahl = TOTE_WORT.get(text[:2].lower()) or int(re.sub(r"[.,]", "", text))
            if not 1900 <= zahl <= 2100 or not text.isdigit():  # sonst ist es eine Jahreszahl
                zahlen.append(zahl)
    return next((p for grenze, p in ((1000, 6), (100, 5), (50, 3), (20, 2), (10, 1)) if max(zahlen) >= grenze), 0)


def bewerten(titel, sprache, bonus=0):
    """Punkte und gefundene Stichwörter für eine Überschrift."""
    titel = titel[:300].replace("U.S.", "US").replace("United States", "US").replace("’", "'")
    punkte, treffer = bonus, []
    for wort, wert, muster in MUSTER[sprache]:
        if muster.search(titel):
            punkte += wert
            if wert > 0:
                treffer.append(wort)
    if any(float(z.replace(",", ".")) >= 10 for z in PROZENT.findall(titel)):
        punkte += 2
        treffer.append("≥10 %")
    tote = viele_tote(titel)
    if tote:
        punkte += tote
        treffer.append("viele Tote")
    namen = [(wert, wort) for wort, wert, muster in NAMEN_MUSTER if muster.search(titel)]
    if namen:
        wert, wort = max(namen, key=lambda n: n[0])
        punkte += wert
        treffer.append(wort)
    return punkte, treffer


def log(text):
    print(time.strftime("%H:%M:%S"), text, flush=True)


# ─── Feeds lesen ───

def oeffnen(anfrage):
    try:
        return urllib.request.urlopen(anfrage, timeout=15)
    except urllib.error.HTTPError as e:
        e.close()  # Verbindung nicht offen lassen
        raise OSError(f"HTTP {e.code} {e.reason}") from None


def abrufen(url):
    anfrage = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Encoding": "gzip"})
    with oeffnen(anfrage) as antwort:
        daten = antwort.read()
        if antwort.headers.get("Content-Encoding") == "gzip":
            daten = gzip.decompress(daten)
    return daten


def _name(el):
    return el.tag.rsplit("}", 1)[-1]  # Namespace weg: {http://www.w3.org/2005/Atom}entry → entry


def _feld(el, *namen):
    for kind in el:
        if _name(kind) in namen and kind.text and kind.text.strip():
            return kind.text.strip()
    return ""


def _link(el):
    for kind in el:
        if _name(kind) == "link":
            if kind.get("href") and kind.get("rel", "alternate") == "alternate":  # Atom
                return kind.get("href")
            if kind.text and kind.text.strip():  # RSS
                return kind.text.strip()
    return ""


def sauber(text):
    return " ".join(html.unescape(TAG.sub(" ", html.unescape(text or ""))).split())


def zeit_lesen(text):
    if not text:
        return None
    try:
        zeit = email.utils.parsedate_to_datetime(text)  # RSS: "Sun, 20 Dec 2026 14:05:00 +0100"
    except (TypeError, ValueError, IndexError):
        try:
            zeit = dt.datetime.fromisoformat(text.replace("Z", "+00:00"))  # Atom: "2026-12-20T13:05:00Z"
        except ValueError:
            return None
    return zeit if zeit.tzinfo else zeit.replace(tzinfo=dt.timezone.utc)


def _kurz(text):
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:16]


def meldungen_lesen(xml):
    """Alle Einträge eines RSS- oder Atom-Feeds."""
    for el in ET.fromstring(xml.lstrip()).iter():
        if _name(el) not in ("item", "entry"):
            continue
        titel = sauber(_feld(el, "title"))
        if not titel:
            continue
        link = _link(el)
        kennung = _feld(el, "guid", "id") or link or titel
        yield {
            "id": _kurz(kennung),
            "fassung": _kurz(kennung + "\n" + titel),  # neu, sobald sich die Schlagzeile ändert
            "titel": titel,
            "link": link,
            "teaser": sauber(_feld(el, "description", "summary"))[:220],
            "zeit": zeit_lesen(_feld(el, "pubDate", "published", "updated", "date")),
        }


def eilmeldungen_lesen(daten):
    """Startseite der tagesschau-App: nur was die Redaktion gerade als Eilmeldung markiert."""
    for n in json.loads(daten)["news"]:
        titel = sauber(n.get("title"))
        if n.get("breakingNews") is True and titel:
            kennung = n.get("externalId") or n.get("shareURL") or titel  # dieselbe Kennung wie im RSS-Feed
            yield {"id": _kurz(kennung), "fassung": _kurz(kennung + "\nEil\n" + titel), "titel": titel,
                   "link": n.get("shareURL") or "", "teaser": sauber(n.get("firstSentence"))[:220],
                   "zeit": zeit_lesen(n.get("date"))}


def feed_holen(feed):
    quelle, url, bonus, sprache = feed if len(feed) == 4 else (*feed, 0, "en")
    liste = []
    daten = abrufen(url)
    for m in eilmeldungen_lesen(daten) if daten.lstrip()[:1] == b"{" else meldungen_lesen(daten):
        m["quelle"], m["vergleich"] = quelle, len(feed) == 2
        m["punkte"], m["treffer"] = bewerten(m["titel"], sprache, bonus)
        liste.append(m)
    return liste


def alle_meldungen():
    """Holt alle Feeds gleichzeitig: [(Quelle, Meldungen, Fehlertext), ...].

    Eine kaputte Quelle stört die anderen nicht.
    """
    with ThreadPoolExecutor(max_workers=12) as pool:
        auftraege = [(feed[0], pool.submit(feed_holen, feed)) for feed in FEEDS + VERGLEICH]
    ergebnis = []
    for quelle, auftrag in auftraege:
        fehler = auftrag.exception()
        ergebnis.append((quelle, [] if fehler else auftrag.result(), str(fehler) if fehler else ""))
    return ergebnis


def alter_min(m, jetzt):
    return (jetzt - m["zeit"].timestamp()) / 60 if m["zeit"] else None


# ─── Doppelte Meldungen erkennen ───

def _woerter(text):
    """Die bedeutsamen Wörter einer Überschrift in einheitlicher Form: Cuban, Kubas und Havana → kuba"""
    text = ZWEITEILIG.sub(r"\1\2", text.lower().replace("’", "'").replace("u.s.", ""))
    ergebnis = set()
    for wort in re.findall(r"[^\W\d_][\w'-]{2,}", text):
        wort = re.sub(r"'s?$", "", wort)
        if wort not in FUELLWOERTER:
            gleich = GLEICH.match(wort)
            ergebnis.add(gleich.lastgroup if gleich else re.sub(r"(?:ings?|e[dnrs]?|n?s)$", "", wort)[:7] if len(wort) > 4 else wort)
    return ergebnis


def aehnlich(a, b):
    """Gleiche Story aus zwei Quellen? (mindestens 3 und die Hälfte der bedeutsamen Wörter)"""
    wa, wb = _woerter(a), _woerter(b)
    gemeinsam = len(wa & wb)
    return gemeinsam >= 3 and gemeinsam >= 0.5 * min(len(wa), len(wb))


def geschichten(meldungen, jetzt):
    """Neue Geschichten, über die gerade mehrere Redaktionen berichten: [{Redaktion: Meldung}, ...], größte zuerst.

    Eine Geschichte sind zwei bedeutsame Wörter, die in den letzten 3 Stunden bei mindestens
    3 Redaktionen gemeinsam in einer Überschrift stehen und davor bei keiner.
    """
    paare, davor = {}, []
    for m in meldungen:
        alter = alter_min(m, jetzt)
        if alter is None or alter > 2 * 1440:
            continue
        woerter = _woerter(m["titel"])
        if alter > VERGLEICH_MIN:
            davor.append(woerter)
            continue
        redaktion = m["quelle"].split()[0]  # "BBC Welt" und "BBC Wirtschaft" sind eine
        for paar in itertools.combinations(sorted(woerter), 2):
            bisher = paare.setdefault(paar, {}).get(redaktion)
            if not bisher or m["punkte"] > bisher["punkte"]:
                paare[paar][redaktion] = m
    neu = [r for paar, r in paare.items() if len(r) >= 3 and not any(w.issuperset(paar) for w in davor)]
    return sorted(neu, key=len, reverse=True)


THEMEN_MUSTER = {name: re.compile(rf"(?<!\w)(?:{anfaenge})", re.IGNORECASE) for name, anfaenge in THEMEN.items()}


def themen(titel):
    return {name for name, muster in THEMEN_MUSTER.items() if muster.search(titel)}


def pausiert(m, gepusht, jetzt):
    """Gab es zu allen Großthemen dieser Meldung gerade erst genug Pushs?"""
    meine = themen(m["titel"])
    for thema in meine:
        frueher = [(zeit, titel) for zeit, titel in gepusht if thema in themen(titel)]
        if len(frueher) < 2 or jetzt - frueher[-1][0] >= (len(frueher) - 1) * THEMA_PAUSE_MIN * 60:
            return False
        if m["punkte"] >= 3 + max(bewerten(titel, sprache)[0] for _, titel in frueher for sprache in STICHWORTE):
            return False  # deutlich wichtiger als alles bisher
    return bool(meine)


# ─── Push über ntfy ───

def prioritaet(punkte):
    return 5 if punkte >= SCHWELLE + 6 else 4 if punkte >= SCHWELLE + 2 else 3


EMOJI = {5: "rotating_light", 4: "warning", 3: "newspaper"}


def push_senden(titel, text, link, prio):
    nachricht = {"topic": NTFY_TOPIC, "title": titel[:200], "message": text,
                 "priority": prio, "tags": [EMOJI[prio]]}
    if link:
        nachricht["click"] = link  # Tippen auf den Push öffnet den Artikel
    anfrage = urllib.request.Request(NTFY_SERVER.rstrip("/") + "/", data=json.dumps(nachricht).encode("utf-8"),
                                     headers={"Content-Type": "application/json"})
    oeffnen(anfrage).close()


def push(m, jetzt):
    alter = alter_min(m, jetzt)
    punkte = f"{m['punkte']:g}".replace(".", ",")
    kopf = m["quelle"] + (f" · vor {max(1, round(alter))} Min." if alter is not None else "")
    kopf += f" · {punkte} Pkt. ({', '.join(m['treffer'][:4])})"
    push_senden(m["titel"], kopf + ("\n" + m["teaser"] if m["teaser"] else ""), m["link"], prioritaet(m["punkte"]))


def start_push():
    push_senden("✅ Börsen-Alarm ist verbunden", "Ab jetzt kommen hier wichtige Meldungen an. "
                "Tippen auf eine Meldung öffnet den Artikel.", "", 3)


# ─── Gedächtnis: welche Meldungen schon gesehen bzw. gepusht wurden ───

def zustand_laden():
    try:
        z = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        return {"gesehen": dict(z["gesehen"]), "gepusht": list(z["gepusht"])}
    except FileNotFoundError:
        pass
    except (ValueError, KeyError, TypeError, OSError) as e:
        log(f"! {STATE_FILE.name} unlesbar ({e}), fange neu an")
    return {"gesehen": {}, "gepusht": []}


def zustand_speichern(z):
    tmp = STATE_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(z, ensure_ascii=False), encoding="utf-8")
    tmp.replace(STATE_FILE)


# ─── Ablauf ───

gemeldete_fehler = {}  # Quelle → letzter Fehler, damit nicht jede Minute dasselbe im Fenster steht


def pruefen(zustand, ergebnis=None):
    """Ein Durchlauf: Feeds lesen, neue wichtige Meldungen pushen. Gibt die Zahl der Pushs zurück."""
    ergebnis = ergebnis or alle_meldungen()
    jetzt = time.time()
    gesehen, gepusht = zustand["gesehen"], zustand["gepusht"]
    erster_lauf = not gesehen
    for quelle, _, fehler in ergebnis:
        if fehler and gemeldete_fehler.get(quelle) != fehler:
            log(f"! {quelle} antwortet nicht ({fehler}), die anderen laufen weiter")
        gemeldete_fehler[quelle] = fehler
    meldungen = [m for _, liste, _ in ergebnis for m in liste]

    kandidaten = []
    for m in meldungen:
        if m["vergleich"] or m["id"] in gesehen or m["fassung"] in gesehen:
            continue  # Artikel schon gepusht oder genau diese Schlagzeile schon geprüft
        gesehen[m["fassung"]] = jetzt
        alter = alter_min(m, jetzt)
        if (alter is None and erster_lauf) or (alter is not None and alter > MAX_ALTER_MIN):
            continue  # zu alt (oder ohne Datum beim allerersten Lauf)
        if m["punkte"] >= SCHWELLE:
            kandidaten.append(m)
    gemeldet = [_woerter(titel) for _, titel in gepusht]
    for redaktionen in geschichten(meldungen, jetzt):
        beste = max(redaktionen.values(), key=lambda m: m["punkte"])
        punkte = beste["punkte"] + len(redaktionen)
        schon_da = any(len(_woerter(m["titel"]) & g) >= 2 for m in redaktionen.values() for g in gemeldet)
        if punkte >= SCHWELLE and not schon_da:
            kandidaten.append({**beste, "punkte": punkte, "treffer": [f"{len(redaktionen)} Redaktionen"] + beste["treffer"]})
            gemeldet += [_woerter(m["titel"]) for m in redaktionen.values()]

    gesendet = gebuendelt = 0
    for m in sorted(kandidaten, key=lambda m: -m["punkte"]):
        if m["id"] in gesehen or any(aehnlich(m["titel"], titel) for zeit, titel in gepusht if jetzt - zeit < 3 * 3600):
            continue  # derselbe Artikel oder dieselbe Story kam schon aus einer anderen Quelle
        if pausiert(m, gepusht, jetzt):
            gebuendelt += 1
            continue
        if gesendet >= MAX_PRO_LAUF:
            gesehen.pop(m["fassung"], None)  # nicht verlieren: beim nächsten Lauf
            continue
        try:
            push(m, jetzt)
        except Exception as e:
            log(f"! Push fehlgeschlagen ({e}), nächster Versuch beim nächsten Lauf")
            gesehen.pop(m["fassung"], None)
            continue
        gesehen[m["id"]] = jetzt  # Liveblogs ändern dauernd die Schlagzeile: ein Push pro Artikel
        gepusht.append([jetzt, m["titel"]])
        gesendet += 1
        log(f"PUSH {m['punkte']:g} Pkt. · {m['quelle']}: {fuers_protokoll(m)}")

    zustand["gesehen"] = {k: v for k, v in gesehen.items() if jetzt - v < 3 * 86400}
    zustand["gepusht"] = [p for p in gepusht if jetzt - p[0] < 86400]
    ok = sum(not fehler for _, _, fehler in ergebnis)
    log(f"{len(meldungen)} Meldungen aus {ok}/{len(ergebnis)} Quellen geprüft, {gesendet} Push"
        + (f", {gebuendelt} weitere zu laufenden Themen zurückgehalten" if gebuendelt else ""))
    return gesendet


def fuers_protokoll(m):
    """Protokolle auf GitHub sind öffentlich. Inhalte aus der tagesschau-App sind nur zum privaten
    Gebrauch frei, deshalb steht dort statt der Schlagzeile nur der Link."""
    return m["link"] if m["quelle"] == "tagesschau Eilmeldung" else m["titel"]


def dauer(minuten):
    if minuten < 90:
        return f"{max(0, minuten):.0f} Min."
    return f"{minuten / 60:.0f} Std." if minuten < 48 * 60 else f"{minuten / 1440:.0f} Tagen"


def uebersicht(ergebnis, anzahl):
    """Zeigt, welche Quellen antworten, und die Schlagzeilen mit den meisten Punkten."""
    jetzt = time.time()
    for quelle, liste, fehler in ergebnis:
        alter = [alter_min(m, jetzt) for m in liste if m["zeit"]]
        text = fehler or f"{len(liste)} Meldungen" + (f", neueste vor {dauer(min(alter))}" if alter else "")
        leer = not liste and "Eilmeldung" not in quelle  # Eilmeldungen gibt es nicht immer
        # Tote Feeds antworten oft weiter, liefern aber nichts Neues mehr
        status = "FEHLER" if fehler or leer else "ALT" if alter and min(alter) > 60 * 1440 else "OK"
        print(f"{status:<7} {quelle:<22} {text}")
    print(f"\nWichtigste Schlagzeilen der letzten 24 Stunden "
          f"(Push ab {SCHWELLE} Punkten und höchstens {MAX_ALTER_MIN} Min. alt):")
    aktuell = [m for _, liste, _ in ergebnis for m in liste if (alter_min(m, jetzt) or 0) <= 1440 and not m["vergleich"]]
    for m in sorted(aktuell, key=lambda m: -m["punkte"])[:anzahl]:
        alter = alter_min(m, jetzt)
        frisch = alter is None or alter <= MAX_ALTER_MIN
        marke = "PUSH" if m["punkte"] >= SCHWELLE and frisch else ""
        wann = "ohne Zeitangabe" if alter is None else f"vor {dauer(alter)}"
        print(f"{marke:<4} {m['punkte']:>3g} Pkt.  {m['quelle']}, {wann}: {fuers_protokoll(m)[:110]}")
    print("\nDarüber berichten gerade mehrere Redaktionen (jede zählt einen Punkt dazu):")
    gezeigt = []
    for redaktionen in geschichten([m for _, liste, _ in ergebnis for m in liste], jetzt):
        titel = {m["titel"] for m in redaktionen.values()}
        if not any(titel & g for g in gezeigt):
            beste = max(redaktionen.values(), key=lambda m: m["punkte"])
            print(f"{len(redaktionen):>4} Redaktionen, {beste['punkte'] + len(redaktionen):g} Pkt.: {fuers_protokoll(beste)[:110]}")
        gezeigt.append(titel)
    print("" if gezeigt else "   gerade nichts\n")


def main():
    try:
        sys.stdout.reconfigure(errors="replace")
    except AttributeError:
        pass
    ap = argparse.ArgumentParser(description="Börsen-Alarm: Push aufs Handy bei marktbewegenden Nachrichten")
    ap.add_argument("--once", action="store_true", help="einmal prüfen und beenden (Cron, GitHub Actions)")
    ap.add_argument("--dry", nargs="?", type=int, const=25, metavar="ANZAHL",
                    help="nur anzeigen (so viele Schlagzeilen, sonst 25), nichts senden, nichts merken")
    ap.add_argument("--test", action="store_true", help="Test-Nachricht aufs Handy schicken")
    args = ap.parse_args()

    if args.dry:
        return uebersicht(alle_meldungen(), args.dry)
    if not NTFY_TOPIC:
        sys.exit("Oben im Skript fehlt dein Thema bei NTFY_TOPIC. "
                 f"Vorschlag für einen geheimen Namen: boerse-{secrets.token_hex(5)}")
    if args.test:
        start_push()
        return print("Test-Nachricht gesendet.")

    zustand = zustand_laden()
    if args.once:
        pruefen(zustand)
        return zustand_speichern(zustand)

    print(f"Börsen-Alarm\nDein Thema in der ntfy-App: {NTFY_TOPIC}\n")
    try:
        start_push()
        log("Start-Nachricht ist raus, dein Handy sollte sich jetzt melden\n")
    except Exception as e:
        log(f"! Start-Nachricht kam nicht raus: {e}\n")
    ergebnis = alle_meldungen()
    uebersicht(ergebnis, 8)
    log(f"Läuft und prüft alle {INTERVALL_SEK} Sekunden. Fenster offen lassen, Strg+C beendet.")
    while True:
        try:
            pruefen(zustand, ergebnis)
            zustand_speichern(zustand)
        except Exception as e:  # im Dauerbetrieb nie wegen einer Störung aufhören
            log(f"! Fehler: {e}")
        ergebnis = None
        time.sleep(INTERVALL_SEK)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nBeendet.")
