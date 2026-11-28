# Kalorien-Tracker

1. Kostenlosen Gemini-API-Key unter https://aistudio.google.com/apikey erstellen.
2. Im Tab **Konfiguration** bei `gemini_api_key` eintragen und speichern.
3. Add-on starten und **In Seitenleiste anzeigen** aktivieren.
4. Jedes Familienmitglied nutzt seinen eigenen HA-Benutzer, Adminrechte sind nicht nötig.

Sensoren pro Person (`sensor.kalorien_<benutzername>_…`):
- Essen: `_heute`, `_rest`, `_eiweiss`, `_kohlenhydrate`, `_fett`, `_ballaststoffe`, `_zucker`
- Sport und Bilanz: `_sport_heute` (kcal), `_sport_minuten`, `_verbrauch`, `_bilanz`,
  `_volleyball_woche` (h), `_kraft_woche` (Einheiten), `_sport_woche`, `_ziel_prozent`, `_schnitt_7t` (Rückblick 7 Tage)

Sport: Im Reiter **Sport** Art, Dauer und Anstrengung (RPE 1–10) eintragen. Die zusätzlich verbrannten kcal
erhöhen das Tagesziel. Damit nichts doppelt zählt, im Profil die Aktivität „Alltag ohne Sport“ wählen.

Ausführliche Anleitung: https://github.com/Quantum2408/kalorien-tracker
