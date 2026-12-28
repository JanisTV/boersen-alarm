# 📈🔔 Börsen-Alarm

Schickt dir eine Push-Nachricht aufs Handy, sobald eine **marktbewegende Nachricht**
erscheint: Zinsentscheide, Inflationsdaten, Zölle, Kriege, Kursstürze, Pleiten.

**So funktioniert's:** Das Skript liest jede Minute 9 kostenlose Nachrichten-Feeds
(Fed, EZB, MarketWatch, CNBC, WSJ, BBC, tagesschau), gibt jeder Schlagzeile Punkte
für wichtige Stichwörter und schickt alles ab 6 Punkten über die App **ntfy** aufs Handy.
Tippen auf den Push öffnet den Artikel. Keine API-Keys, kein Konto, kostenlos.

> *„Fed cuts interest rates by a quarter point"* → fed 2 + cuts interest rates 4 +
> interest rate 2 = **8 Punkte → Push**

🚨 ab 12 Punkten (dringend) · ⚠️ ab 8 · 📰 ab 6. Dieselbe Story aus mehreren Quellen
kommt nur einmal, und nie mehr als 3 Pushs auf einmal.

## Auf dem eigenen Computer

1. **ntfy-App installieren** (kostenlos, Android und iPhone) und Mitteilungen erlauben.
2. In der App auf **+** tippen und ein Thema mit einem langen, zufälligen Namen abonnieren,
   z. B. `boerse-7k2m9x4q`. Wer den Namen kennt, kann mitlesen. Denselben Namen oben in
   `boersen_alarm.py` bei `NTFY_TOPIC` zwischen die Anführungszeichen schreiben.
3. **Starten:** Terminal öffnen, `python3` und ein Leerzeichen tippen (Windows: `py` und ein
   Leerzeichen), die Datei mit der Maus ins Fenster ziehen, Enter drücken.

Das Handy bekommt sofort „✅ Börsen-Alarm ist verbunden". Im Fenster steht, welche Quellen
antworten (`OK`, `FEHLER`, oder `ALT` für Quellen, die nichts Neues mehr liefern). Danach prüft
das Skript jede Minute, solange das Fenster offen und der Computer wach ist.

Nötig ist nur Python 3.9 oder neuer. Die Dateiendung ist egal: Auch eine als `.txt`
gespeicherte Kopie startet.

## Rund um die Uhr mit GitHub Actions

1. **Settings → Secrets and variables → Actions → New repository secret:** Name `NTFY_TOPIC`,
   Wert = dein Thema. Nie direkt in den Code schreiben, sonst kann es jeder lesen.
2. **Actions → Börsen-Alarm → Run workflow:** Das Handy bekommt eine Test-Nachricht, und im
   Protokoll steht, welche Quellen antworten. Danach läuft der Alarm alle 5 Minuten von selbst.

Gut zu wissen:
- GitHub startet geplante Läufe oft ein paar Minuten später oder lässt einzelne aus.
- Nach 60 Tagen ohne Änderung am Repository schaltet GitHub den Zeitplan ab. Unter
  **Actions → Börsen-Alarm → Enable workflow** geht er weiter.
- Kostenlos ist das in öffentlichen Repositorys. In privaten zählt das Freikontingent, dann
  in `.github/workflows/boersen-alarm.yml` seltener prüfen, z. B. `*/30 * * * *`.

## Anpassen (oben in `boersen_alarm.py`)

| Einstellung | Bedeutung |
|---|---|
| `SCHWELLE = 6` | höher = seltener, aber wichtiger |
| `FEEDS` | Quellen mit Bonuspunkten (Meldungen der Fed zur Geldpolitik pushen immer) |
| `STICHWORTE` | Wörter und Punkte, getrennt für englische und deutsche Quellen |
| `MAX_PRO_LAUF = 3` | Schutz vor einer Push-Flut |

Mit `--dry` am Ende zeigt das Skript nur Quellen und Top-Schlagzeilen und sendet nichts,
ideal zum Feinjustieren. Mit `--test` schickt es nur die Test-Nachricht. `python3 -m unittest`
prüft das Skript ohne Internet.

## Grenzen

- Stichwortfilter statt KI: übersieht manches und meldet manchmal Unwichtiges.
- RSS-Feeds sind schnell, aber kein Profi-Terminal: je nach Quelle einige Minuten Verzögerung.
- Keine Anlageberatung. Eine Schlagzeile ist ein Hinweis, kein Handelssignal.
