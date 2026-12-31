# 📈🔔 Börsen-Alarm

Schickt dir eine Push-Nachricht aufs Handy, sobald etwas passiert, das **die Börse bewegen kann**:
Zinsentscheide, Zölle, Kriege, Ölpreis-Sprünge, Kursstürze, Pleiten. In jeder Meldung steht kurz,
worum es geht und was es beeinflussen könnte. Tippen öffnet den Artikel.

Das Skript liest auf GitHub alle 5 Minuten (auf dem eigenen Computer alle 2) kostenlose
Nachrichten-Feeds und schickt das Wichtige über die App **ntfy**. Es kann auf zwei Arten auswählen:

| | Feste Regeln | Mit KI |
|---|---|---|
| Auswahl | Stichwörter und Punkte | Claude liest jede neue Schlagzeile und stuft sie ein |
| Text | Schlagzeile und Kurztext der Quelle (oft Englisch), dazu ein fester Satz zum Thema | auf Deutsch erklärt: was passiert ist und was es bewegen könnte |
| Kosten | keine | etwa 1,50 $ im Monat |

Im Test mit 32 echten Meldungen aus zwei Tagen blieben mit den festen Regeln 11 übrig, mit der KI 4.

So sieht eine Meldung mit KI aus:

> ⚠️ **Fed-Protokoll: Weitere Zinserhöhungen möglich**
> Die US-Notenbank Fed hat das Protokoll ihrer Dezember-Sitzung veröffentlicht. Darin sehen mehrere
> Mitglieder weitere Zinserhöhungen kommen, einige wären auch für größere Schritte offen.
>
> Könnte bewegen: US-Dollar ↑ · Aktien, besonders Wachstumswerte ↓ · Anleihenkurse ↓
> Einfluss: hoch
> Quelle: Fed, vor 3 Min.

## Feste Regeln

Ein Push kommt, wenn die Schlagzeile zu einem **Börsenthema** passt (Zinsen, Öl und Gas, Zölle,
Konjunktur, Banken, Krieg und Krisen, Großkonzerne …) **und** mindestens 6 Punkte hat. Punkte gibt es für
- **Stichwörter** in Schlagzeilen von Fed, EZB, MarketWatch, CNBC, WSJ, BBC und tagesschau
- **Eilmeldungen**, die SZ, SPIEGEL und tagesschau von Hand auswählen (5 oder 6 Punkte extra)
- **Viele Redaktionen auf einmal:** Berichten mindestens 3 von gut 15 Redaktionen binnen 3 Stunden über
  dasselbe Neue, zählt jede einen Punkt. So fällt auch auf, was kein Stichwort trifft.

> *„Fed cuts interest rates by a quarter point"* → fed 2 + cuts interest rates 4 +
> interest rate 2 + Muster „Zentralbank ändert Zins" 3 = **11 Punkte, Thema Zinsen → Push**

🚨 ab 12 Punkten (dringend) · ⚠️ ab 8 · 📰 ab 6. Dieselbe Story aus mehreren Quellen
kommt nur einmal, und nie mehr als 3 Pushs auf einmal. Läuft ein Großthema länger, kommen zwei
Pushs sofort und weitere in wachsenden Abständen (nach 1, 2, 3 … Stunden).

## Mit KI

Sobald in den GitHub-Secrets ein Schlüssel namens `ANTHROPIC_API_KEY` liegt, wählt Claude aus und erklärt:

1. In der [Claude Console](https://platform.claude.com) anmelden. Guthaben gibt es auf zwei Wegen:
   Das Max-Abo enthält jeden Monat welches ([so holst du es ab](https://platform.claude.com/docs/en/about-claude/api-credits-for-subscribers)).
   Sonst unter [Billing](https://platform.claude.com/spending/billing) mindestens 5 $ kaufen und
   *Auto-reload* ausgeschaltet lassen, dann kann es nie mehr kosten.
2. Unter [API keys](https://platform.claude.com/keys/api-keys) einen Schlüssel erstellen und kopieren.
3. Im Repository unter **Settings → Secrets and variables → Actions → New repository secret** speichern:
   Name `ANTHROPIC_API_KEY`, Wert = der Schlüssel. Nie in den Code oder in einen Chat schreiben.
4. **Actions → Börsen-Alarm → Run workflow** mit Häkchen bei *Test-Nachricht* starten. Auf dem Handy steht
   dann, ob die KI läuft.

Antwortet die KI nicht, gelten automatisch die festen Regeln. Ist das Guthaben leer oder der Schlüssel
ungültig, kommt dazu eine Nachricht aufs Handy. An Claude gehen nur Schlagzeilen und Kurztexte.
Welche Meldung wie eingestuft wurde, steht im Protokoll jedes Laufs. Zurück zu den festen Regeln: das
Secret löschen.

## Auf dem eigenen Computer

1. **ntfy-App installieren** (kostenlos, Android und iPhone) und Mitteilungen erlauben.
2. In der App auf **+** tippen und ein Thema mit einem langen, zufälligen Namen abonnieren,
   z. B. `boerse-7k2m9x4q`. Wer den Namen kennt, kann mitlesen. Denselben Namen oben in
   `boersen_alarm.py` bei `NTFY_TOPIC` zwischen die Anführungszeichen schreiben.
3. **Starten:** Terminal öffnen, `python3` und ein Leerzeichen tippen (Windows: `py` und ein
   Leerzeichen), die Datei mit der Maus ins Fenster ziehen, Enter drücken.

Das Handy bekommt sofort „✅ Börsen-Alarm ist verbunden". Im Fenster steht, welche Quellen
antworten (`OK`, `FEHLER`, oder `ALT` für Quellen, die nichts Neues mehr liefern). Danach prüft
das Skript alle 2 Minuten, solange das Fenster offen und der Computer wach ist.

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
| `KI_ANWEISUNG` | mit KI: was wichtig ist und wie erklärt wird, in normalem Deutsch |
| `KI_MODELL` | mit KI: welches Claude-Modell antwortet |
| `SCHWELLE = 6` | höher = seltener, aber wichtiger |
| `WIRKUNG` | Börsenthemen mit den Texten „Könnte bewegen“, ohne passendes Thema kommt kein Push |
| `FEEDS` | Quellen mit Bonuspunkten (Meldungen der Fed zur Geldpolitik kommen fast immer durch) |
| `VERGLEICH` | weitere Redaktionen, die nur zum Vergleich mitlesen |
| `STICHWORTE` | Wörter und Punkte, getrennt für englische und deutsche Quellen |
| `NAMEN` | Börsen und Konzerne, davon zählt nur der höchste Wert |
| `MELDUNGSMUSTER` | Muster für Fälle, die einzelne Wörter nicht treffen, z. B. „Staat greift Staat an" |
| `MAX_PRO_LAUF = 3` | Schutz vor einer Push-Flut |
| `THEMA_PAUSE_MIN = 60` | so lange ruht ein Großthema nach zwei Pushs, danach immer länger |

Mit `--dry` am Ende zeigt das Skript nur Quellen und Top-Schlagzeilen und sendet nichts,
ideal zum Feinjustieren. Mit `--test` schickt es nur die Test-Nachricht. `python3 -m unittest`
prüft das Skript ohne Internet.

## Grenzen

- Auch mit KI geht mal etwas daneben: Sie kennt nur Schlagzeile und Kurztext, nicht den ganzen Artikel. In einem
  Test mit 80 erfundenen Schlagzeilen lag sie immer richtig, im Alltag wird das nicht so bleiben.
- Feste Regeln übersehen mehr: Bei 50 Großereignissen von 2008 bis 2016 trafen Stichwörter allein auf Anhieb nur 14.
- „Könnte bewegen“ ist eine Einschätzung, keine Vorhersage.
- RSS-Feeds sind schnell, aber kein Profi-Terminal: je nach Quelle einige Minuten Verzögerung.
- Keine Anlageberatung. Eine Schlagzeile ist ein Hinweis, kein Handelssignal.
