import collections, json, re, urllib.request
import boersen_alarm as na
def hole(u):
    r = urllib.request.Request(u, headers={"User-Agent": na.UA, "Accept": "*/*"})
    with urllib.request.urlopen(r, timeout=15) as a: return a.read()
for u in ("https://www.tagesschau.de/api2u/homepage/", "https://www.tagesschau.de/api2u/news/"):
    try:
        d = json.loads(hole(u)); n = d.get("news", []) + d.get("regional", [])
        print(f"\n## {u}: {len(n)} Einträge, Schlüssel oben: {sorted(d)[:12]}")
        print("Typen:", collections.Counter(x.get("type") for x in n), "Markierung:", collections.Counter(str(x.get("breakingNews")) for x in n))
        print("Felder:", sorted(n[0])[:40] if n else "-")
        for x in n:
            if x.get("breakingNews"): print("EIL ", x.get("date"), x.get("type"), "|", x.get("topline"), "|", x.get("title"), "|", bool(x.get("detailsweb") or x.get("shareURL")))
        for x in n[:6]: print("    ", x.get("date"), x.get("type"), x.get("breakingNews"), "|", (x.get("title") or "")[:60])
    except Exception as e: print("FEHLER", u, repr(e)[:150])
for u in ("https://www.spiegel.de/schlagzeilen/eilmeldungen/index.rss", "https://rss.sueddeutsche.de/rss/Eilmeldungen",
          "https://newsfeed.zeit.de/eilmeldung/index", "https://www.n-tv.de/rss", "https://www.welt.de/feeds/topnews.rss",
          "https://feeds.bbci.co.uk/news/rss.xml", "https://rss.sueddeutsche.de/rss/Topthemen"):
    try:
        l = list(na.meldungen_lesen(hole(u))); import time
        alter = [na.alter_min(m, time.time()) for m in l]
        print(f"\n## {u}: {len(l)} Einträge, neueste vor {min([a for a in alter if a is not None], default=-1):.0f} Min.")
        for m, a in list(zip(l, alter))[:5]: print("    ", None if a is None else round(a / 60, 1), "Std. |", m["titel"][:80])
    except Exception as e: print("\nFEHLER", u, repr(e)[:150])
