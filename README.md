# 📈🔔 Börsen-Alarm

Schickt dir eine Push-Nachricht aufs Handy, sobald eine **marktbewegende Nachricht**
erscheint: Zinsentscheide, Inflationsdaten, Zölle, Kriege, Kursstürze, Pleiten.

**So funktioniert's:** Das Skript liest jede Minute (auf GitHub alle 5 Minuten) 9 kostenlose Nachrichten-Feeds
(Fed, EZB, MarketWatch, CNBC, WSJ, BBC, tagesschau), gibt jeder Schlagzeile Punkte
für wichtige Stichwörter und schickt alles ab 6 Punkten über die App **ntfy** aufs Handy.
Tippen auf den Push öffnet den Artikel. Keine API-Keys, kein Konto, kostenlos.

> *„Fed cuts interest rates by a quarter point"* → fed 2 + cuts interest rates 4 +
> interest rate 2 = **8 Punkte → Push**

🚨 ab 12 Punkten (dringend) · ⚠️ ab 8 · 📰 ab 6. Dieselbe Story aus mehreren Quellen
kommt nur einmal, und nie mehr als 3 Pushs auf einmal. Läuft ein Großthema länger, kommen zwei
Pushs sofort und weitere in wachsenden Abständen (nach 1, 2, 3 … Stunden).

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
2. **Actions → Börsen-Alarm → Run workflow**, Häkchen bei *Test-Nachricht* setzen und starten.
   Mit dem zweiten Häkchen stehen im Protokoll alle Quellen und Schlagzeilen mit Punkten.
3. **Wecker einrichten:** Ein kleines, kostenloses Skript bei Google startet den Alarm alle
   5 Minuten. Der eingebaute Zeitplan von GitHub taugt dafür nicht: Hier startete er 12 Stunden
   lang kein einziges Mal.
   - [Schlüssel erstellen](https://github.com/settings/personal-access-tokens/new), nur für dieses
     Repository und nur mit dem Recht *Actions: Read and write*.
     GitHub stellt neue Rechte zuerst auf *Read-only*, dann meldet der Wecker Fehler 403.
     Ändern geht auch später: [Schlüssel öffnen](https://github.com/settings/personal-access-tokens),
     *Edit*, *Actions* auf *Read and write*, *Update*. Der Schlüssel bleibt derselbe.
   - Auf [script.google.com](https://script.google.com) ein neues Projekt anlegen, den Inhalt von
     `wecker.gs` einfügen, dort den Schlüssel eintragen, `start` ausführen und den Zugriff erlauben.

Gut zu wissen:
- Klappt ein Start nicht, schickt Google eine E-Mail. Einzelne Aussetzer sind harmlos, der nächste
  Start holt alles nach, was höchstens 90 Minuten alt ist.
- Ist der Schlüssel abgelaufen, meldet der Wecker Fehler 401. Dann einen neuen erstellen, im
  Google-Skript eintragen und speichern.
- Kostenlos ist das in öffentlichen Repositorys. In privaten zählt das Freikontingent, dann in
  `wecker.gs` seltener wecken, z. B. `everyMinutes(30)`, und `start` noch einmal ausführen.

## Anpassen (oben in `boersen_alarm.py`)

| Einstellung | Bedeutung |
|---|---|
| `SCHWELLE = 6` | höher = seltener, aber wichtiger |
| `FEEDS` | Quellen mit Bonuspunkten (Meldungen der Fed zur Geldpolitik pushen immer) |
| `STICHWORTE` | Wörter und Punkte, getrennt für englische und deutsche Quellen |
| `MAX_PRO_LAUF = 3` | Schutz vor einer Push-Flut |
| `THEMA_PAUSE_MIN = 60` | so lange ruht ein Großthema nach zwei Pushs, danach immer länger |

Mit `--dry` am Ende zeigt das Skript nur Quellen und Top-Schlagzeilen und sendet nichts,
ideal zum Feinjustieren. Mit `--test` schickt es nur die Test-Nachricht. `python3 -m unittest`
prüft das Skript ohne Internet.

## Grenzen

- Stichwortfilter statt KI: übersieht manches und meldet manchmal Unwichtiges.
- RSS-Feeds sind schnell, aber kein Profi-Terminal: je nach Quelle einige Minuten Verzögerung.
- Keine Anlageberatung. Eine Schlagzeile ist ein Hinweis, kein Handelssignal.
