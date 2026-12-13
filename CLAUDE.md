# Kalorien-Tracker – Projektkontext für Claude

Kommunikation mit dem Nutzer auf **Deutsch**. Der Nutzer programmiert nicht selbst, versteht Code teilweise
und lässt Claude bei der Umsetzung freie Hand. Erklärungen kurz und mit klaren Klick-Anleitungen.

## Was das ist
Home-Assistant-Add-on (in HA „App“ genannt) zum schnellen Kalorien-Tracking für eine Familie (max. ~5 Personen):
Foto + kurze Beschreibung + „selbst gekocht / Fertigware / Restaurant“ → Google Gemini schätzt Bestandteile,
Gramm und Nährwerte (kcal, Eiweiß, KH, Fett, Ballaststoffe, Zucker). Leitidee: lieber schnell und ungefähr.

## Umgebung des Nutzers
- Proxmox mit **HA OS**, HA im Heimnetz unter `http://192.168.178.109:8123`.
- Von unterwegs nur per **WireGuard**, also keine öffentliche URL. Handy: **Android** mit HA-Companion-App.
- KI: **Gemini-API, kostenloses Kontingent** (vom Nutzer so gewünscht). Key steht nur in den Add-on-Optionen.
- Add-on-Slug in HA: `f071afcb_kalorien` (Panel `/f071afcb_kalorien`). Dashboard „Ernährung“ liegt unter
  `/kalorien-dashboard/ernaehrung` und wird mit `tools/ha_dashboard.py` neu aufgebaut (Token in `%USERPROFILE%\.ha_token`).
- Nutzer spielt **semiprofessionell Volleyball** (Hobby- und Leistungstraining, Spiele) und macht Kraft/Athletik.

## Aufbau
- `repository.yaml` – HA-Add-on-Repository (Repo muss öffentlich bleiben, sonst kann HA es nicht laden).
- `kalorien/config.yaml` – Add-on-Manifest. **Bei jeder Änderung `version` erhöhen** (sonst kein Update in HA)
  und den Cache-Parameter `?v=` in `kalorien/app/static/index.html` mitziehen.
- `kalorien/app/main.py` – FastAPI. Läuft hinter HA-Ingress (Port 8099); akzeptiert nur Anfragen von
  `172.30.32.2` (darum uvicorn im Dockerfile mit `--no-proxy-headers`, sonst steht dort die Client-IP aus
  `X-Forwarded-For` und alles endet mit 403). Nutzer = HA-Benutzer aus den Headern `X-Remote-User-*` (UTF-8 aus Latin-1 zurückdekodieren).
- `kalorien/app/db.py` – SQLite in `/data/kalorien.db`, Fotos in `/data/photos`.
- `kalorien/app/ai.py` – Gemini-REST-Aufruf mit JSON-Schema. Reihenfolge: `gemini_model` (Standard
  `gemini-flash-latest`, max. 20 s) → bei 429/5xx/Zeitüberschreitung `gemini_fallback_model` (Standard
  `gemini-flash-lite-latest`, max. 60 s). Bei 404 wird das neueste `gemini-X-flash` gesucht.
  Hintergrund (29.11.2026 getestet): Im Gratis-Tarif sind die großen Flash-Modelle oft überlastet (503 „high demand“
  oder Hängen > 2 min), Flash-Lite antwortet in 1–5 s mit brauchbaren Werten. Der Key des Nutzers beginnt mit
  „AQ.“ und funktioniert. `gemini-2.5-flash` ist für neue Nutzer abgeschaltet (404).
- `kalorien/app/ha.py` – pusht Sensoren über `http://supervisor/core/api/states` (pro Person
  `sensor.kalorien_<username>_heute|_rest|_eiweiss|_kohlenhydrate|_fett|_ballaststoffe|_zucker`).
- `kalorien/app/sport.py` – Sportarten, MET-Werte und kcal-Formel: `(MET × (0.6 + 0.08·RPE) − 1) × kg × h`
  (nur Mehrverbrauch über Ruhe). „Sonstiges“ lässt Gemini den MET-Wert schätzen (`ai.estimate_met`).
  Sport-kcal erhöhen das Tagesziel (`compute_targets(profile, sport_kcal)`); dazu soll die Profil-Aktivität
  „sitzend“ (= „Alltag ohne Sport“) sein, sonst zählt Sport doppelt – der Sport-Reiter weist darauf hin.
  Wochenziele im Profil: `week_volleyball_h`, `week_kraft`. Die JS-Vorschau in `app.js` (`sportKcal`) nutzt dieselbe Formel.
- `kalorien/app/dashboard_layout.py` – Aufbau des HA-Dashboards pro Person, ohne Abhängigkeiten; genutzt von
  `dashboard.py` (Dashboard-Code in der App) und `tools/ha_dashboard.py`.
- `kalorien/app/dashboard.py` – erzeugt Dashboard-YAML (in der App unter Profil → Dashboard-Code).
- `kalorien/app/static/` – Oberfläche in reinem HTML/CSS/JS, ohne Build-Schritt. Nur relative URLs (`api/...`),
  wegen Ingress. **Keine `alert/confirm/prompt`** (funktionieren in der HA-App nicht zuverlässig), eigenes
  `sheet()`/`ask()` verwenden.
- `tools/ha_dashboard.py` – legt das Dashboard „Ernährung“ direkt über die HA-WebSocket-API an.
- Foto-Auswahl (Erfassen): Knöpfe „Kamera“ (`#camInput`, mit `capture`) und „Aus Galerie“ (`#galInput`). Bei
  Galerie-Fotos liest `photoTime()` in `app.js` die Aufnahmezeit (EXIF DateTimeOriginal, sonst `lastModified`); ist
  das Foto älter als 45 min, werden Tag und Mahlzeit danach gesetzt (für Fotos, die offline gemacht wurden).

## Lokal testen (ohne HA)
```bash
cd kalorien && pip install -r requirements.txt
KALORIEN_DEV=1 DATA_DIR=/tmp/kal GEMINI_API_KEY=... python -m uvicorn app.main:app --port 8099
```
`KALORIEN_DEV=1` schaltet die Ingress-Prüfung ab (Testnutzer „dev“). Ohne echten Key kann
`GEMINI_API_BASE` auf einen Mock-Server zeigen.

## Dashboard in HA neu aufbauen
Auf dem Windows-PC des Nutzers (Heimnetz): `python tools/ha_dashboard.py --url http://192.168.178.109:8123`
(vorher mit `--dry-run` prüfen; braucht `pip install websockets`). **Immer mit `--ohne Claude`**: Das HA-Konto
„Claude“ hat die App auch geöffnet, gehört aber nicht ins Dashboard (Stand 29.11.2026 nur der Nutzer „Pepe“). Personen werden über ihre Sensoren gefunden,
also erst nach dem ersten Öffnen der App. **Token/Passwörter nie im Chat erfragen oder ausgeben.**
Pushen nach GitHub geht über den Git Credential Manager (Browser-Anmeldung, im Terminal-Panel starten).

## Noch nicht im echten Betrieb verifiziert
- Kamera-Aufruf über `<input capture>` in der HA-Android-App.
- Darstellung der Statistik-Karten im HA-Dashboard (brauchen ein paar Tage Daten).

## Ideen für später
- Barcode-Scan für Fertigware über Open Food Facts.
- Gewichtsverlauf; abendliche HA-Erinnerung, wenn noch nichts eingetragen ist.
