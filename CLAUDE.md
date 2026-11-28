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
- Das Add-on ist installiert (Stand v0.1.0/0.2.0); ob v0.2.0 schon aktualisiert wurde, beim Nutzer nachfragen.

## Aufbau
- `repository.yaml` – HA-Add-on-Repository (Repo muss öffentlich bleiben, sonst kann HA es nicht laden).
- `kalorien/config.yaml` – Add-on-Manifest. **Bei jeder Änderung `version` erhöhen** (sonst kein Update in HA)
  und den Cache-Parameter `?v=` in `kalorien/app/static/index.html` mitziehen.
- `kalorien/app/main.py` – FastAPI. Läuft hinter HA-Ingress (Port 8099); akzeptiert nur Anfragen von
  `172.30.32.2` (darum uvicorn im Dockerfile mit `--no-proxy-headers`, sonst steht dort die Client-IP aus
  `X-Forwarded-For` und alles endet mit 403). Nutzer = HA-Benutzer aus den Headern `X-Remote-User-*` (UTF-8 aus Latin-1 zurückdekodieren).
- `kalorien/app/db.py` – SQLite in `/data/kalorien.db`, Fotos in `/data/photos`.
- `kalorien/app/ai.py` – Gemini-REST-Aufruf mit JSON-Schema; Fallback auf neuestes `gemini-X-flash`, falls das
  Modell 404 liefert.
- `kalorien/app/ha.py` – pusht Sensoren über `http://supervisor/core/api/states` (pro Person
  `sensor.kalorien_<username>_heute|_rest|_eiweiss|_kohlenhydrate|_fett|_ballaststoffe|_zucker`).
- `kalorien/app/dashboard.py` – erzeugt Dashboard-YAML (in der App unter Profil → Dashboard-Code).
- `kalorien/app/static/` – Oberfläche in reinem HTML/CSS/JS, ohne Build-Schritt. Nur relative URLs (`api/...`),
  wegen Ingress. **Keine `alert/confirm/prompt`** (funktionieren in der HA-App nicht zuverlässig), eigenes
  `sheet()`/`ask()` verwenden.
- `tools/ha_dashboard.py` – legt das Dashboard „Ernährung“ direkt über die HA-WebSocket-API an.

## Lokal testen (ohne HA)
```bash
cd kalorien && pip install -r requirements.txt
KALORIEN_DEV=1 DATA_DIR=/tmp/kal GEMINI_API_KEY=... python -m uvicorn app.main:app --port 8099
```
`KALORIEN_DEV=1` schaltet die Ingress-Prüfung ab (Testnutzer „dev“). Ohne echten Key kann
`GEMINI_API_BASE` auf einen Mock-Server zeigen.

## Offene Aufgabe: Dashboard in HA anlegen
Der Nutzer will, dass Claude das Dashboard direkt in HA einrichtet. Ablauf auf einem Rechner im Heimnetz:
1. Nutzer erstellt in HA **Profil → Sicherheit → Langzeit-Zugriffstoken** und speichert ihn in `~/.ha_token`
   (bzw. `%USERPROFILE%\.ha_token` unter Windows). **Token/Passwörter nie im Chat erfragen oder ausgeben.**
2. `pip install websockets`
3. Erst `python tools/ha_dashboard.py --url http://192.168.178.109:8123 --dry-run`, dann ohne `--dry-run`.
4. Ergebnis im Browser prüfen (falls Claude in Chrome verfügbar). Wenn der Panel-Pfad des Add-ons von
   `<hash>_kalorien` abweicht, `panel_path()` in `kalorien/app/dashboard.py` entsprechend korrigieren.

## Noch nicht im echten Betrieb verifiziert
- Echte Gemini-Antwort (Modellname `gemini-flash-latest` + Fallback).
- Kamera-Aufruf über `<input capture>` in der HA-Android-App.
- Panel-Pfad für den Knopf „Essen erfassen“.

## Ideen für später
- **Sportteil** (vom Nutzer gewünscht): Aktivitäten erfassen, verbrauchte kcal erhöhen das Tagesziel; eigener
  Tab + Sensoren + Sektion im Dashboard.
- Barcode-Scan für Fertigware über Open Food Facts.
- Gewichtsverlauf; abendliche HA-Erinnerung, wenn noch nichts eingetragen ist.
