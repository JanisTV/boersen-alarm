import json, re, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
import boersen_alarm as na
def hole(u):
    r = urllib.request.Request(u, headers={"User-Agent": na.UA, "Accept": "*/*"})
    with urllib.request.urlopen(r, timeout=15) as a: return a.read()
F = [(q, u) for q, u, *_ in na.FEEDS] + [
 ("BBC Start", "https://feeds.bbci.co.uk/news/rss.xml"), ("Guardian", "https://www.theguardian.com/world/rss"), ("Guardian Int", "https://www.theguardian.com/international/rss"),
 ("Al Jazeera", "https://www.aljazeera.com/xml/rss/all.xml"), ("NPR", "https://feeds.npr.org/1001/rss.xml"), ("NPR Welt", "https://feeds.npr.org/1004/rss.xml"),
 ("WSJ Welt", "https://feeds.content.dowjones.io/public/rss/RSSWorldNews"), ("CNBC Welt", "https://www.cnbc.com/id/100727362/device/rss/rss.html"),
 ("NYT Start", "https://rss.nytimes.com/services/xml/rss/nyt/HomePage.xml"), ("NYT Welt", "https://rss.nytimes.com/services/xml/rss/nyt/World.xml"),
 ("France24", "https://www.france24.com/en/rss"), ("DW", "https://rss.dw.com/rdf/rss-en-top"), ("Sky", "https://feeds.skynews.com/feeds/rss/world.xml"),
 ("Sky Start", "https://feeds.skynews.com/feeds/rss/home.xml"), ("CBS", "https://www.cbsnews.com/latest/rss/world"), ("ABC", "https://abcnews.go.com/abcnews/internationalheadlines"),
 ("Independent", "https://www.independent.co.uk/news/world/rss"), ("Euronews", "https://www.euronews.com/rss"), ("Yahoo Fin", "https://finance.yahoo.com/news/rssindex"),
 ("n-tv", "https://www.n-tv.de/rss"), ("SZ Top", "https://rss.sueddeutsche.de/rss/Topthemen"), ("SZ Eil", "https://rss.sueddeutsche.de/rss/Eilmeldungen"),
 ("DLF", "https://www.deutschlandfunk.de/nachrichten-100.rss"), ("Spiegel", "https://www.spiegel.de/schlagzeilen/index.rss"), ("Zeit", "https://newsfeed.zeit.de/index"),
 ("FAZ", "https://www.faz.net/rss/aktuell/"), ("ORF", "https://rss.orf.at/news.xml"), ("Welt", "https://www.welt.de/feeds/latest.rss")]
jetzt = time.time()
def eins(f):
    try: return f[0], [(None if (a := na.alter_min(m, jetzt)) is None else round(a), m["titel"][:200]) for m in na.meldungen_lesen(hole(f[1]))], ""
    except Exception as e: return f[0], [], repr(e)[:90]
print("ZEIT", round(jetzt))
with ThreadPoolExecutor(12) as p:
    for q, l, f in p.map(eins, F):
        a = sorted(x[0] for x in l if x[0] is not None)
        print(f"F|{q}|{len(l)}|{a[0] if a else ''}|{a[len(a)//2] if a else ''}|{a[-1] if a else ''}|{f}")
        for x in l: print("J " + json.dumps([q, *x], ensure_ascii=False))
x = hole("https://www.spiegel.de/schlagzeilen/eilmeldungen/index.rss").decode("utf-8", "replace"); print("SPIEGELEIL", " ".join(x.split())[:900])
