import collections, json, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
import boersen_alarm as na
def hole(u):
    r = urllib.request.Request(u, headers={"User-Agent": na.UA, "Accept": "*/*"})
    with urllib.request.urlopen(r, timeout=15) as a: return a.read()
F = {"https://rss.sueddeutsche.de/rss/Eilmeldungen": 15, "https://www.n-tv.de/rss": 50, "https://rss.sueddeutsche.de/rss/Topthemen": 15,
     "https://www.deutschlandfunk.de/nachrichten-100.rss": 40, "https://feeds.bbci.co.uk/news/rss.xml": 34,
     "https://www.theguardian.com/world/rss": 25, "https://www.aljazeera.com/xml/rss/all.xml": 25, "https://feeds.npr.org/1001/rss.xml": 12,
     "https://feeds.a.dj.com/rss/RSSWorldNews.xml": 3, "https://feeds.content.dowjones.io/public/rss/RSSWorldNews": 25,
     "https://www.cnbc.com/id/100727362/device/rss/rss.html": 30, "https://www.cnbc.com/id/10000664/device/rss/rss.html": 5}
def eins(u):
    try: return u, list(na.meldungen_lesen(hole(u))), ""
    except Exception as e: return u, [], repr(e)[:150]
jetzt = time.time()
with ThreadPoolExecutor(8) as p:
    for u, l, f in p.map(eins, F):
        print(f"\n## {u}: {len(l)} {f}")
        for m in l[:F[u]]:
            a = na.alter_min(m, jetzt); print(f"Q|{u.split('/')[2]}|{'' if a is None else round(a)}|{m['titel'][:150]}")
d = json.loads(hole("https://www.tagesschau.de/api2u/homepage/"))["news"]
print("\n## Startseite", collections.Counter(str(x.get("breakingNews")) for x in d))
for x in d: print(f"S|{x.get('date')}|{x.get('breakingNews')}|{x.get('ressort')}|{x.get('topline')}|{x.get('title')}|{x.get('shareURL')}")
