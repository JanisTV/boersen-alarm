import json, re, urllib.request
import boersen_alarm as na
def hole(u):
    r = urllib.request.Request(u, headers={"User-Agent": na.UA, "Accept": "*/*"})
    with urllib.request.urlopen(r, timeout=15) as a: return a.read()
for u in ("https://www.tagesschau.de/index~rss2.xml", "https://rss.sueddeutsche.de/rss/Eilmeldungen"):
    x = hole(u).decode("utf-8", "replace"); print("\n##", u, len(x))
    for it in re.findall(r"<item.*?</item>", x, re.S)[:3]: print("ROH", " ".join(it.split())[:900])
    print("KOPF", " ".join(re.sub(r"<item.*", "", x, flags=re.S).split())[:900])
d = json.loads(hole("https://www.tagesschau.de/api2u/homepage/"))["news"]
rss = {m["link"] for m in na.meldungen_lesen(hole("https://www.tagesschau.de/index~rss2.xml"))}
for x in d: print("LINK", x.get("shareURL") in rss, x.get("shareURL"), "| detailsweb", x.get("detailsweb"), "|", x.get("externalId"), x.get("sophoraId"), (x.get("firstSentence") or "")[:80])
