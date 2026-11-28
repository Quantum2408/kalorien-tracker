"""Aufbau des HA-Dashboards pro Person.

Ohne Abhängigkeiten, damit auch tools/ha_dashboard.py (läuft auf dem PC) es per Dateipfad laden kann.
"""

FULL = {"columns": "full"}
NUTRIENT_TILES = [("eiweiss", "Eiweiß"), ("kohlenhydrate", "Kohlenhydrate"), ("fett", "Fett"),
                  ("ballaststoffe", "Ballaststoffe"), ("zucker", "Zucker")]


def _graph(title: str, entities: list, period="day", days=30, chart="bar", legend=False) -> dict:
    return {"type": "statistics-graph", "title": title, "entities": entities, "stat_types": ["max"],
            "period": period, "days_to_show": days, "chart_type": chart, "hide_legend": not legend,
            "grid_options": FULL}


def person_sections(base: str, who: str, kcal: int, vb_goal=None, kraft_goal=None) -> list[dict]:
    """Drei Abschnitte pro Person: Heute (Essen + Bilanz), Sport, Verlauf.

    base = Sensor-Präfix, z. B. "sensor.kalorien_anna"; kcal = Tagesziel ohne Sport.
    """
    heute = {"type": "grid", "cards": [
        {"type": "heading", "heading": who, "icon": "mdi:account"},
        {"type": "gauge", "entity": f"{base}_heute", "name": "Gegessen heute", "min": 0, "max": kcal,
         "severity": {"green": 0, "yellow": round(kcal * 0.9), "red": round(kcal * 1.05)}, "grid_options": FULL},
        {"type": "tile", "entity": f"{base}_rest", "name": "Übrig (inkl. Sport)"},
        {"type": "tile", "entity": f"{base}_bilanz", "name": "Bilanz"},
        {"type": "tile", "entity": f"{base}_verbrauch", "name": "Verbrauch"},
        {"type": "tile", "entity": f"{base}_sport_heute", "name": "Sport"},
        *[{"type": "tile", "entity": f"{base}_{suf}", "name": label} for suf, label in NUTRIENT_TILES],
    ]}
    sport = {"type": "grid", "cards": [
        {"type": "heading", "heading": "Sport", "icon": "mdi:volleyball"},
        {"type": "gauge", "entity": f"{base}_volleyball_woche", "name": "Volleyball Woche",
         "min": 0, "max": vb_goal or 10},
        {"type": "gauge", "entity": f"{base}_kraft_woche", "name": "Kraft/Athletik Woche",
         "min": 0, "max": kraft_goal or 4},
        {"type": "tile", "entity": f"{base}_sport_minuten", "name": "Training heute"},
        {"type": "tile", "entity": f"{base}_sport_heute", "name": "Sport-kcal heute"},
        _graph("Trainingsminuten pro Tag (30 Tage)", [f"{base}_sport_minuten"]),
        _graph("Volleyball-Stunden pro Woche (12 Wochen)", [f"{base}_volleyball_woche"], period="week", days=84),
        _graph("Kraft/Athletik-Einheiten pro Woche (12 Wochen)", [f"{base}_kraft_woche"], period="week", days=84),
    ]}
    verlauf = {"type": "grid", "cards": [
        {"type": "heading", "heading": "Bilanz-Verlauf", "icon": "mdi:chart-line"},
        _graph("Gegessen vs. Verbrauch (30 Tage)",
               [{"entity": f"{base}_heute", "name": "Gegessen"}, {"entity": f"{base}_verbrauch", "name": "Verbrauch"}],
               chart="line", legend=True),
        _graph("Sport-kcal pro Tag (30 Tage)", [f"{base}_sport_heute"]),
        _graph("Eiweiß pro Tag (30 Tage)", [f"{base}_eiweiss"]),
    ]}
    return [heute, sport, verlauf]


def view(panel: str | None, people: list[list[dict]]) -> dict:
    """Komplette Dashboard-Konfiguration. people = Liste der person_sections()-Ergebnisse."""
    sections = []
    if panel:
        sections.append({"type": "grid", "cards": [
            {"type": "heading", "heading": "Erfassen", "icon": "mdi:camera"},
            {"type": "button", "name": "Essen / Sport erfassen", "icon": "mdi:food-apple",
             "tap_action": {"action": "navigate", "navigation_path": panel}, "grid_options": FULL},
        ]})
    for p in people:
        sections += p
    return {"title": "Ernährung", "views": [{
        "title": "Ernährung", "path": "ernaehrung", "icon": "mdi:food-apple",
        "type": "sections", "max_columns": 4, "sections": sections,
    }]}
