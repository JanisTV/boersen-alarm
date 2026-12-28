// Weckt den Börsen-Alarm auf GitHub alle 5 Minuten, weil der Zeitplan von GitHub
// bei neuen Projekten oft stundenlang aussetzt. Läuft kostenlos auf script.google.com.
// Den echten Schlüssel nur dort eintragen, nie hier im öffentlichen Projekt.
const SCHLUESSEL = "HIER_DEN_SCHLUESSEL_EINFUEGEN";
const ADRESSE = "https://api.github.com/repos/JanisTV/boersen-alarm/actions/workflows/boersen-alarm.yml/dispatches";

function start() {
  wecken();  // meldet sofort einen Fehler, wenn der Schlüssel nicht stimmt
  ScriptApp.getProjectTriggers().forEach((t) => ScriptApp.deleteTrigger(t));
  ScriptApp.newTrigger("wecken").timeBased().everyMinutes(5).create();
  console.log("Geschafft! GitHub wird ab jetzt alle 5 Minuten geweckt.");
}

function wecken() {
  UrlFetchApp.fetch(ADRESSE, {
    method: "post",
    contentType: "application/json",
    headers: { Authorization: "Bearer " + SCHLUESSEL.trim(), Accept: "application/vnd.github+json" },
    payload: JSON.stringify({ ref: "main" }),
  });
}
