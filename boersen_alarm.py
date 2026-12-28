#!/usr/bin/env python3
"""Börsen-Alarm – Push aufs Handy, sobald eine marktbewegende Nachricht erscheint.

    python3 boersen_alarm.py          läuft dauerhaft und prüft jede Minute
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
INTERVALL_SEK = 60  # Dauerbetrieb: Pause zwischen zwei Prüfungen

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
]

# Stichwörter → Punkte, nur die Überschrift zählt. Groß/klein egal, ganze Wörter.
# * = beliebige Endung (tariff* → tariffs), beliebiger Anfang (*zölle → Strafzölle) oder
# beliebiger Text dazwischen (strike*iran* → strikes on Iran). Minuspunkte bremsen Ratgeber
# und Vorschauen. Eine Prozentzahl ab 10 % gibt +2, ab 1.000 Punkten Kursbewegung +4.
STICHWORTE = {
    "en": {
        # Notenbanken & Zinsen
        "fed": 2, "federal reserve": 2, "fomc": 4, "warsh": 2, "powell": 2, "ecb": 2, "lagarde": 2,
        "bank of japan": 2, "bank of england": 2, "central bank*": 2, "monetary policy": 3,
        "monetary policy decisions": 5, "monetary policy statement": 3,  # EZB-Entscheid, EZB-Pressekonferenz
        "rate cut*": 4, "rate hike*": 4, "cuts rates": 4, "cuts interest rates": 4,
        "raises rates": 4, "raises interest rates": 4, "hikes rates": 4, "lifts rates": 4,
        "cut rates": 3, "raise rates": 3, "holds rates": 3, "rates unchanged": 3, "rates steady": 3,
        "interest rate*": 2, "basis point*": 2, "emergency": 3, "health emergency": 3,
        # Konjunkturdaten
        "inflation": 2, "us inflation": 4, "inflation gauge": 2, "cpi": 4, "consumer price*": 6,
        "jobs report": 4, "payrolls": 6, "us*,000 jobs": 6, "unemployment": 2, "gdp": 2, "us gdp": 4,
        "us economy shr*nk*": 6, "recession": 3, "than expected": 2,
        # Krieg, Terror, Katastrophen
        "war": 3, "declares war": 6, "invasion": 6, "invade*": 6, "missile*": 3,
        "airstrike*": 3, "strike*": 2, "attack*": 2, "surprise attack*": 3, "terror*": 3,
        "nuclear": 3, "nuclear test*": 3, "coup": 5, "martial law": 6, "assassinat*": 4,
        "combat operation*": 3, "military operation*": 3, "blockade*": 3, "pandemic": 3,
        "earthquake": 3, "tsunami*": 3, "explosion*": 2, "explosions heard": 4, "nato": 2,
        "article 5": 4, "iran": 2, "israel": 1, "taiwan": 2, "cuba*": 1, "venezuela": 1, "china": 1,
        "hormuz": 3, "us strikes": 3, "us launches": 3, "us attacks": 3, "us bombs": 4, "us forces": 3,
        "captur*": 2, "strike*iran*": 3, "attack*iran*": 3, "bomb*iran*": 4, "target*iran*": 4,
        "iran strikes": 3, "iran attacks": 3, "iran launches": 3, "strike*cuba*": 3,
        "attack*cuba*": 3, "attack*taiwan*": 3, "close*hormuz": 3, "block*hormuz": 3,
        "reopen*hormuz": 3, "hormuz*reopen*": 3,
        "ceasefire": 3, "agree*ceasefire": 3, "announce*ceasefire": 3, "ceasefire agreed": 3,
        "peace deal": 3, "agree*peace deal": 3, "sign*peace deal": 3,
        # Politik & Handel
        "tariff*": 4, "trade war": 4, "sanction*": 3, "embargo*": 3, "export ban*": 3,
        "trade deal": 3, "us*trade deal": 3, "trade truce": 4, "chip export*": 3, "us bans": 3,
        "trump": 2, "trump fires": 3, "trump shot": 4, "trump injured": 4, "trump hospitali*": 4,
        "trump dies": 6, "resign*": 2, "impeach*": 3, "shutdown": 2, "debt ceiling": 3, "default*": 2,
        "us default*": 4,
        # Rohstoffe
        "opec*": 3, "oil": 1, "oil price*": 1, "crude": 2, "gold": 1, "output cut*": 2,
        "output hike*": 2, "oil facilit*": 3, "above $100": 3, "$100 a barrel": 4,
        # Kursstürze, Pleiten, Rekorde
        "crash*": 4, "plunge*": 4, "plummet*": 4, "tumble*": 3, "slump*": 2, "sink*": 1,
        "selloff": 3, "sell-off": 3, "rout": 3, "panic": 3, "circuit breaker*": 6,
        "trading halt*": 4, "worst day": 4, "worst session": 4, "worst week": 3, "bear market": 4,
        "into correction": 4, "correction territory": 4, "bank run": 6, "bank failure*": 4, "collapse*": 3,
        "bankrupt*": 3, "chapter 11": 3, "bailout": 3, "financial crisis": 3, "record low": 2,
        "credit rating": 3, "us*credit rating": 3, "triple-a": 2, "downgrad*": 2,
        "record high": 2, "all-time high": 2, "soar*": 2, "surge*": 2, "skyrocket*": 3,
        # Märkte & Schwergewichte (verstärken nur)
        "stocks": 1, "stock market": 2, "wall street": 2, "dow": 2, "s&p 500": 2, "nasdaq": 2,
        "nyse": 2, "nikkei": 2, "treasury yields": 2, "bitcoin": 1, "nvidia": 1, "apple": 1,
        "microsoft": 1, "tesla": 1, "amazon": 1, "alphabet": 1, "meta": 1, "earnings": 1, "guidance": 1,
        # Eil-Signale
        "breaking": 3, "unexpected*": 2, "surprise*": 2, "historic": 2, "unprecedented": 2,
        # Ratgeber, Vorschau, Meinung
        "how to": -3, "what to": -3, "what you": -3, "what it means": -3, "here's": -2, "here are": -2,
        "explained": -2, "your": -3, "why": -2, "potential": -1, "week ahead": -3, "preview": -3,
        "opinion": -3, "daily open": -3, "cramer": -3, "years ago": -4,
        "anniversary": -4, "*?": -3,
    },
    "de": {
        # Notenbanken & Zinsen
        "ezb": 2, "fed": 2, "*notenbank*": 2, "*zentralbank*": 2, "lagarde": 2, "warsh": 2,
        "powell": 2, "leitzins*": 4, "*zinssenkung*": 4, "*zinserhöhung*": 4, "zinsentscheid*": 4,
        "*zinswende*": 4, "senkt die zinsen": 4, "senkt zinsen": 4, "erhöht die zinsen": 4,
        "erhöht zinsen": 4, "hebt*zinsen*an": 4, "zinsschritt*": 4, "zinsen": 1, "geldpolitik": 2,
        # Konjunkturdaten
        "inflation*": 2, "us-inflation*": 4, "us-arbeitsmarkt*": 4, "verbraucherpreis*": 3,
        "arbeitslos*": 2, "bip": 2, "wirtschaftsleistung": 2, "rezession": 3,
        # Krieg, Terror, Katastrophen
        "*krieg*": 3, "invasion": 6, "einmarsch": 6, "rakete*": 3, "*angriff*": 2,
        "luftangriff*": 2, "anschlag": 3, "anschläge": 3, "terror*": 3, "atom*": 3,
        "putsch*": 4, "kriegsrecht": 5, "attentat*": 4, "pandemie": 3, "erdbeben": 3, "tsunami*": 3,
        "eskal*": 3, "nato": 2, "iran": 2, "israel": 1, "taiwan": 2, "kuba": 2, "venezuela": 1,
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
        "zollstreit": 3, "einig*zoll*": 3, "exportverbot*": 3, "feuert": 2, "entlässt": 2,
        "shutdown": 2, "staatspleite": 4, "regierungskrise": 3,
        "misstrauensvotum": 3, "neuwahl*": 2, "rücktritt*": 2,
        # Rohstoffe
        "opec*": 3, "*ölpreis*": 3, "*gaspreis*": 2, "*goldpreis*": 2, "über 100 dollar": 3,
        # Kursstürze, Pleiten, Rekorde
        "*crash*": 4, "*kurssturz*": 4, "*absturz*": 3, "*einbruch*": 2, "bricht*ein": 4,
        "brechen*ein": 4, "stürzt*ab": 4, "stürzen*ab": 4, "freien fall": 4, "freier fall": 4,
        "talfahrt": 4, "ausverkauf": 3, "panik*": 3, "*pleite*": 3, "insolvenz*": 3, "rettungspaket*": 3,
        "bankenkrise": 4, "finanzkrise": 3, "kreditwürdigkeit": 4, "bonität": 4, "moody*": 2,
        "fitch": 2, "stuft*herab": 2, "*rekordhoch*": 2, "*allzeithoch*": 2,
        # Märkte (verstärken nur)
        "dax": 2, "dow": 2, "nasdaq": 2, "s&p 500": 2, "nikkei": 2, "wall street": 2, "*börse*": 2,
        "*aktie*": 1, "anleihe*": 1, "bitcoin": 1,
        # Eil-Signale
        "eilmeldung": 3, "überraschend*": 2, "historisch*": 2, "beispiellos*": 2, "notfall*": 2,
        # Ratgeber, Vorschau, Meinung
        "faq": -3, "was sie": -3, "wie sie": -3, "was*bedeutet": -4, "kommentar": -3, "analyse": -2,
        "podcast": -3, "*rückblick*": -3, "vor*jahren": -4, "zur lage": -3, "*expert*": -3, "*?": -3,
        "*, zu *": -4, "*, zur *": -4, "*, zum *": -4,  # Videos: "Anja Kohl, HR, zur Reaktion …"
    },
}

# ═══════════════════════════════ Programm ═══════════════════════════════

# Python von python.org findet auf dem Mac sonst keine Zertifikate (CERTIFICATE_VERIFY_FAILED)
if sys.platform == "darwin" and os.path.exists("/etc/ssl/cert.pem"):
    os.environ.setdefault("SSL_CERT_FILE", "/etc/ssl/cert.pem")

UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
PROZENT = re.compile(r"(\d+(?:[.,]\d+)?)\s?(?:%|percent|prozent)", re.IGNORECASE)
# Nur Bewegungen wie "1,153.18 points", keine Stände wie "25.000 Punkte"
KURSPUNKTE = re.compile(r"(?<![\d.,])[1-4][.,]\d{3}(?:[.,]\d+)?[ -](?:points?|punkte)(?!\w)", re.IGNORECASE)
TAG = re.compile(r"<[^>]+>")
STOPPWOERTER = set(
    "the and for with from that this after over says said amid into than what will have been are was "
    "its not but der die das und mit von für auf nach über ist wie bei aus ein eine den dem des zum zur "
    "sich auch noch".split()
)


def _muster(wort):
    links = "" if wort.startswith("*") else r"(?<!\w)"
    rechts = "" if wort.endswith("*") else r"(?!\w)"
    kern = ".*".join(re.escape(teil) for teil in wort.strip("*").split("*"))
    return re.compile(links + kern + rechts, re.IGNORECASE)


MUSTER = {sprache: [(w.strip("*").replace("*", "…"), p, _muster(w)) for w, p in liste.items()]
          for sprache, liste in STICHWORTE.items()}


def bewerten(titel, sprache, bonus=0):
    """Punkte und gefundene Stichwörter für eine Überschrift."""
    titel = titel.replace("U.S.", "US").replace("United States", "US").replace("’", "'")
    punkte, treffer = bonus, []
    for wort, wert, muster in MUSTER[sprache]:
        if muster.search(titel):
            punkte += wert
            if wert > 0:
                treffer.append(wort)
    if any(float(z.replace(",", ".")) >= 10 for z in PROZENT.findall(titel)):
        punkte += 2
        treffer.append("≥10 %")
    if KURSPUNKTE.search(titel):
        punkte += 4
        treffer.append("≥1.000 Punkte")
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


def feed_holen(feed):
    quelle, url, bonus, sprache = feed
    liste = []
    for m in meldungen_lesen(abrufen(url)):
        m["quelle"] = quelle
        m["punkte"], m["treffer"] = bewerten(m["titel"], sprache, bonus)
        liste.append(m)
    return liste


def alle_meldungen():
    """Holt alle Feeds gleichzeitig: [(Quelle, Meldungen, Fehlertext), ...].

    Eine kaputte Quelle stört die anderen nicht.
    """
    with ThreadPoolExecutor(max_workers=8) as pool:
        auftraege = [(feed[0], pool.submit(feed_holen, feed)) for feed in FEEDS]
    ergebnis = []
    for quelle, auftrag in auftraege:
        fehler = auftrag.exception()
        ergebnis.append((quelle, [] if fehler else auftrag.result(), str(fehler) if fehler else ""))
    return ergebnis


def alter_min(m, jetzt):
    return (jetzt - m["zeit"].timestamp()) / 60 if m["zeit"] else None


# ─── Doppelte Meldungen erkennen ───

def _woerter(text):
    return {w for w in re.findall(r"\w{3,}", text.lower()) if w not in STOPPWOERTER}


def aehnlich(a, b):
    """Gleiche Story aus zwei Quellen? (mindestens 3 und 60 % gemeinsame Wörter)"""
    wa, wb = _woerter(a), _woerter(b)
    gemeinsam = len(wa & wb)
    return gemeinsam >= 3 and gemeinsam >= 0.6 * min(len(wa), len(wb))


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
        if m["id"] in gesehen or m["fassung"] in gesehen:
            continue  # Artikel schon gepusht oder genau diese Schlagzeile schon geprüft
        gesehen[m["fassung"]] = jetzt
        alter = alter_min(m, jetzt)
        if (alter is None and erster_lauf) or (alter is not None and alter > MAX_ALTER_MIN):
            continue  # zu alt (oder ohne Datum beim allerersten Lauf)
        if m["punkte"] >= SCHWELLE:
            kandidaten.append(m)

    gesendet = gebuendelt = 0
    for m in sorted(kandidaten, key=lambda m: -m["punkte"]):
        if any(aehnlich(m["titel"], titel) for zeit, titel in gepusht if jetzt - zeit < 3 * 3600):
            continue  # dieselbe Story kam schon aus einer anderen Quelle
        if pausiert(m, gepusht, jetzt):
            gebuendelt += 1
            continue
        if gesendet >= MAX_PRO_LAUF:
            del gesehen[m["fassung"]]  # nicht verlieren: beim nächsten Lauf
            continue
        try:
            push(m, jetzt)
        except Exception as e:
            log(f"! Push fehlgeschlagen ({e}), nächster Versuch beim nächsten Lauf")
            del gesehen[m["fassung"]]
            continue
        gesehen[m["id"]] = jetzt  # Liveblogs ändern dauernd die Schlagzeile: ein Push pro Artikel
        gepusht.append([jetzt, m["titel"]])
        gesendet += 1
        log(f"PUSH {m['punkte']:g} Pkt. · {m['quelle']}: {m['titel']}")

    zustand["gesehen"] = {k: v for k, v in gesehen.items() if jetzt - v < 3 * 86400}
    zustand["gepusht"] = [p for p in gepusht if jetzt - p[0] < 86400]
    ok = sum(not fehler for _, _, fehler in ergebnis)
    log(f"{len(meldungen)} Meldungen aus {ok}/{len(ergebnis)} Quellen geprüft, {gesendet} Push"
        + (f", {gebuendelt} weitere zu laufenden Themen zurückgehalten" if gebuendelt else ""))
    return gesendet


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
        # Tote Feeds antworten oft weiter, liefern aber nichts Neues mehr
        status = "FEHLER" if fehler or not liste else "ALT" if alter and min(alter) > 60 * 1440 else "OK"
        print(f"{status:<7} {quelle:<22} {text}")
    print(f"\nWichtigste Schlagzeilen der letzten 24 Stunden "
          f"(Push ab {SCHWELLE} Punkten und höchstens {MAX_ALTER_MIN} Min. alt):")
    aktuell = [m for _, liste, _ in ergebnis for m in liste if (alter_min(m, jetzt) or 0) <= 1440]
    for m in sorted(aktuell, key=lambda m: -m["punkte"])[:anzahl]:
        alter = alter_min(m, jetzt)
        frisch = alter is None or alter <= MAX_ALTER_MIN
        marke = "PUSH" if m["punkte"] >= SCHWELLE and frisch else ""
        wann = "ohne Zeitangabe" if alter is None else f"vor {dauer(alter)}"
        print(f"{marke:<4} {m['punkte']:>3g} Pkt.  {m['quelle']}, {wann}: {m['titel'][:110]}")
    print()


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
