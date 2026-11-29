# Kalorien-Tracker (Home-Assistant-Add-on)

Foto vom Essen machen, kurz sagen, was es ist, und die KI (Google Gemini) schätzt Mengen,
Kalorien, Eiweiß, Kohlenhydrate, Fett, Ballaststoffe und Zucker. Lieber schnell und ungefähr
als genau und nervig.

- Jedes Familienmitglied meldet sich mit dem eigenen Home-Assistant-Benutzer an, ein extra Login entfällt.
- Tagesziel wird aus Alter, Größe, Gewicht, Aktivität und Ziel berechnet (oder selbst eingetragen).
- Schätzung anpassen: Portion größer/kleiner, Gramm pro Bestandteil, Korrektur per Text („es waren 3 Eier“).
- Favoriten für Dinge, die man oft isst, mit einem Tipp eintragen.
- Verlauf über 7/14/30/90 Tage, Export als CSV/JSON.
- Sensoren in Home Assistant pro Person (siehe unten).
- Daten und Fotos liegen nur auf deinem Home Assistant und sind in HA-Backups enthalten.
  An Google geht nur das Foto und der Text der jeweiligen Schätzung.

## Installation

### 1. Gemini-API-Key holen (kostenlos)
1. <https://aistudio.google.com/apikey> öffnen und mit einem Google-Konto anmelden.
2. **API-Schlüssel erstellen** und den Key kopieren. Ein Zahlungsmittel ist nicht nötig.

> Hinweis: Im kostenlosen Tarif darf Google die gesendeten Fotos/Texte zur Verbesserung seiner
> Dienste verwenden. Die aktuellen Gratis-Limits stehen in AI Studio unter „Rate limits“.

### 2. Add-on in Home Assistant installieren
1. **Einstellungen → Add-ons → Add-on-Store** (in neueren HA-Versionen heißt das evtl. „Apps“).
2. Oben rechts **⋮ → Repositories** und diese URL hinzufügen:
   `https://github.com/Quantum2408/kalorien-tracker`
3. Seite neu laden, **Kalorien-Tracker** auswählen und **Installieren** klicken.
   Das Add-on wird dabei auf deinem HA gebaut und das dauert ein paar Minuten.
4. Tab **Konfiguration**: bei `gemini_api_key` den Key einfügen und **Speichern** klicken.
5. Tab **Info**: **Starten** klicken und **In Seitenleiste anzeigen** einschalten.

### 3. Familie einrichten
- Jede Person braucht einen eigenen HA-Benutzer (**Einstellungen → Personen → Person hinzufügen**,
  „Anmelden erlauben“ aktivieren). Adminrechte sind **nicht** nötig.
- Auf dem Handy die Home-Assistant-App öffnen (wie gewohnt über WireGuard) und in der
  Seitenleiste **Kalorien** antippen.
- Beim ersten Mal unter **Profil** Alter, Größe, Gewicht usw. eintragen.

## Sensoren in Home Assistant

Pro Person (`<name>` = HA-Benutzername):

| Sensor | Inhalt |
|---|---|
| `sensor.kalorien_<name>_heute` | kcal heute, Attribute: Eiweiß, Kohlenhydrate, Fett, … und Ziel |
| `sensor.kalorien_<name>_rest` | übrige kcal bis zum Tagesziel |
| `sensor.kalorien_<name>_eiweiss` | Eiweiß heute in g (ebenso `_kohlenhydrate`, `_fett`, `_ballaststoffe`, `_zucker`) |

Die Sensoren werden bei jeder Änderung und alle 10 Minuten aktualisiert. Abschalten lassen sie sich
über die Option `sensors: false`.

### Fertiges Dashboard
In der App unter **Profil → Home Assistant → Dashboard-Code anzeigen** gibt es den fertigen Code
für alle Familienmitglieder, die die App schon einmal geöffnet haben. Er enthält eine Kalorien-Anzeige,
alle Nährwerte und Tagesbalken über 30 Tage.

1. In HA **Einstellungen → Dashboards → Dashboard hinzufügen → Neues Dashboard von Grund auf**,
   Name z. B. „Ernährung“.
2. Das Dashboard öffnen, **✏ (Bearbeiten) → ⋮ → Raw-Konfigurationseditor** wählen.
3. Den gesamten Inhalt durch den kopierten Code ersetzen und **Speichern**.

Wenn später jemand Neues dazukommt oder sich ein Tagesziel ändert, den Code einfach neu kopieren.

## Optionen

| Option | Bedeutung |
|---|---|
| `gemini_api_key` | dein API-Key aus AI Studio |
| `gemini_model` | Standard `gemini-flash-latest`. Gibt es das Modell nicht, wird automatisch das neueste Flash-Modell gewählt. |
| `gemini_fallback_model` | Standard `gemini-flash-lite-latest`. Wird automatisch genutzt, wenn das Hauptmodell überlastet ist oder nicht innerhalb von 20 s antwortet. |
| `sensors` | HA-Sensoren an/aus |

## Updates
Wenn es eine neue Version gibt, zeigt Home Assistant das Update wie bei jedem anderen Add-on an.

## Technik
FastAPI + SQLite, Oberfläche in reinem HTML/JS. Läuft über HA-Ingress und ist daher nur über
Home Assistant erreichbar. Die Daten liegen in `/data` des Add-ons.
