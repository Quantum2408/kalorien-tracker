"""Aufbau des HA-Dashboards "Ernährung" (drei Reiter: Heute, Sport, Verlauf).

Nur HA-Bordmittel (Markdown mit Vorlagen, Gauge, Tile, Statistik-Grafik, Badges). "card_mod" sorgt für
farbige Hintergründe, falls card-mod (HACS) installiert ist – sonst wird es einfach ignoriert.
Ohne Abhängigkeiten, damit auch tools/ha_dashboard.py (läuft auf dem PC) es per Dateipfad laden kann.
"""

FULL = {"columns": "full"}

# Jinja-Helfer für die Markdown-Karten. __B__ wird durch den Sensor-Präfix ersetzt, z. B. sensor.kalorien_pepe
# Balken: <b> = erreicht (grün), <i> = offen (grau), <u> = drüber (rot) – Farben kommen aus BAR_CSS
_MACROS = """{%- macro bar(v, z, w=12, warn=false) -%}
{%- set n = [((v / z * w) if z else 0) | round(0, 'floor') | int, w] | min -%}
{%- if warn and z and v > z * 1.05 -%}<u>{{ '━' * w }}</u>
{%- else -%}<b>{{ '━' * n }}</b><i>{{ '━' * (w - n) }}</i>{%- endif -%}
{%- endmacro -%}
{%- macro num(x) -%}{{ '{:,}'.format(x | int) | replace(',', '.') }}{%- endmacro -%}
{%- set B = '__B__' -%}
"""

_HERO = _MACROS + """
{%- set g = states(B ~ '_heute') | int(0) -%}
{%- set z = state_attr(B ~ '_heute', 'ziel') | int(0) -%}
{%- set s = states(B ~ '_sport_heute') | int(0) -%}
{%- set p = ((g / z * 100) | round(0) | int) if z else 0 -%}
{%- set h = now().hour -%}
## {{ 'Gute Nacht' if h < 5 else ('Guten Morgen' if h < 11 else ('Hallo' if h < 18 else 'Guten Abend')) }}, __WHO__ 👋

# {{ num(g) }} kcal
von **{{ num(z) }} kcal** Tagesziel{% if s %} · davon 🏐 **+{{ num(s) }}** durch Sport{% endif %}

{{ bar(g, z, 16, true) }} &nbsp;**{{ p }} %**

{% if g == 0 -%}
<ha-alert alert-type="info">Heute noch nichts eingetragen.</ha-alert>
{%- elif g <= z -%}
<ha-alert alert-type="success">Noch {{ num(z - g) }} kcal frei für heute.</ha-alert>
{%- else -%}
<ha-alert alert-type="warning">{{ num(g - z) }} kcal über dem Ziel.</ha-alert>
{%- endif %}
"""

_NUTRIENTS = _MACROS + """
| Nährwert | | Heute / Ziel |
|:--|:--|--:|
{%- for key, icon, label, warn in [('eiweiss', '🥩', 'Eiweiß', false), ('kohlenhydrate', '🍞', 'Kohlenh.', false),
    ('fett', '🧈', 'Fett', false), ('ballaststoffe', '🥦', 'Ballastst.', false), ('zucker', '🍬', 'Zucker', true)] %}
{%- set v = states(B ~ '_' ~ key) | float(0) %}{% set z = state_attr(B ~ '_' ~ key, 'ziel') | float(0) %}
| {{ icon }} {{ label }} | {{ bar(v, z, 10, warn) }} | **{{ v | int }}** / {{ z | int }} g |
{%- endfor %}
"""

_WEEK = _MACROS + """
{%- set vb = states(B ~ '_volleyball_woche') | float(0) -%}
{%- set vz = state_attr(B ~ '_volleyball_woche', 'ziel') | float(0) -%}
{%- set kr = states(B ~ '_kraft_woche') | int(0) -%}
{%- set kz = state_attr(B ~ '_kraft_woche', 'ziel') | int(0) -%}
{%- set kc = states(B ~ '_sport_woche') | int(0) -%}
{%- set km = state_attr(B ~ '_sport_woche', 'minuten') | int(0) -%}
### 🏐 Volleyball
**{{ '%g' | format(vb | round(1)) }} h**{% if vz %} von {{ '%g' | format(vz | round(1)) }} h &nbsp;{{ bar(vb, vz) }}{{ ' ✅' if vb >= vz else '' }}{% endif %}

### 🏋️ Kraft / Athletik
**{{ kr }} Einheiten**{% if kz %} von {{ kz }} &nbsp;{{ bar(kr, kz) }}{{ ' ✅' if kr >= kz else '' }}{% endif %}

### 🔥 Gesamt
{{ km }} min Training · **{{ num(kc) }} kcal** extra verbrannt
{%- if not vz and not kz %}

<ha-alert alert-type="info">Wochenziele kannst du in der App unter „Profil“ setzen.</ha-alert>
{%- endif %}
"""

_REVIEW = _MACROS + """
{%- set S = B ~ '_schnitt_7t' -%}
{%- set n = state_attr(S, 'tage_erfasst') | int(0) -%}
{%- if n == 0 -%}
<ha-alert alert-type="info">Der Rückblick füllt sich, sobald ein ganzer Tag erfasst ist.</ha-alert>
{%- else -%}
{%- set bil = state_attr(S, 'bilanz') | int(0) -%}
{%- set summe = state_attr(S, 'bilanz_summe') | int(0) -%}
| | |
|:--|--:|
| 🍽️ Ø gegessen | **{{ num(states(S)) }} kcal** |
| ⚖️ Ø Bilanz pro Tag | **{{ '%+d' | format(bil) }} kcal** |
| 🎯 Im Ziel | **{{ state_attr(S, 'tage_im_ziel') }}** von {{ n }} Tagen |
| 🥩 Ø Eiweiß | **{{ state_attr(S, 'eiweiss') }} g** |
| 🏐 Training | **{{ state_attr(S, 'trainingstage') }}** Tage · {{ state_attr(S, 'sport_minuten') }} min |

{% if summe < -300 -%}
📉 Rechnerisch etwa **{{ (-summe / 7.7) | round(0) | int }} g** Körperfett weniger.
{%- elif summe > 300 -%}
📈 Rechnerisch etwa **{{ (summe / 7.7) | round(0) | int }} g** Überschuss angesetzt.
{%- else -%}
⚖️ Ziemlich genau ausgeglichen.
{%- endif %}
{%- endif %}
"""


# Innen-Styling der Markdown-Karten (card-mod): Balken einfärben, Tabellen ohne Rahmen
BAR_CSS = """
b, i, u { font-size: 1.35em; letter-spacing: -1px; font-style: normal; font-weight: 900;
          text-decoration: none; line-height: 1; }
b { color: #43a047; } i { color: rgba(127,127,127,.38); } u { color: #e53935; }
table { width: 100%; border-collapse: collapse; }
thead { display: none; }
td, th { border: none !important; padding: 5px 2px !important; }
td:last-child { text-align: right; white-space: nowrap; }
tr + tr td { border-top: 1px solid rgba(127,127,127,.15) !important; }
h1 { margin: 4px 0 0; font-size: 2.4em; }
h2 { margin: 0 0 6px; }
h3 { margin: 14px 0 4px; }
"""


def _md(template: str, base: str, who: str = "", style: str | None = None) -> dict:
    card = {"type": "markdown", "content": template.replace("__B__", base).replace("__WHO__", who)}
    card["card_mod"] = {"style": {"ha-markdown$": BAR_CSS, ".": "ha-card { " + (style or "") + " }"}}
    return card


_HERO_STYLE = ("background: linear-gradient(135deg, rgba(76,175,80,.22), rgba(255,152,0,.14));"
               " border: none; border-radius: 20px;")
_SPORT_STYLE = ("background: linear-gradient(135deg, rgba(255,152,0,.22), rgba(244,67,54,.10));"
                " border: none; border-radius: 20px;")


def _graph(title: str, entities: list, period="day", days=30, chart="bar", legend=False) -> dict:
    return {"type": "statistics-graph", "title": title, "entities": entities, "stat_types": ["max"],
            "period": period, "days_to_show": days, "chart_type": chart, "hide_legend": not legend,
            "grid_options": FULL}


def _badge(entity: str, name: str, icon: str, color: str) -> dict:
    return {"type": "entity", "entity": entity, "name": name, "icon": icon, "color": color,
            "show_name": True, "show_icon": True, "show_state": True}


def _goal_gauge(entity: str, name: str, goal, fallback: float) -> dict:
    # Skala bis 150 % des Ziels, ab dem Ziel grün – so sieht man auch, wenn man drüber ist
    g = float(goal or fallback)
    return {"type": "gauge", "entity": entity, "name": name, "min": 0, "max": round(g * 1.5, 1), "needle": True,
            "segments": [{"from": 0, "color": "#f4a261"}, {"from": round(g * 0.5, 1), "color": "#e9c46a"},
                         {"from": g, "color": "#43a047"}]}


def _heute(p: dict) -> list[dict]:
    b = p["base"]
    return [
        {"type": "grid", "column_span": 2, "cards": [
            _md(_HERO, b, p["name"], _HERO_STYLE),
        ]},
        {"type": "grid", "cards": [
            {"type": "heading", "heading": "Tagesziel", "icon": "mdi:target"},
            {"type": "gauge", "entity": f"{b}_ziel_prozent", "name": "erreicht", "min": 0, "max": 130,
             "needle": True, "grid_options": FULL,
             "segments": [{"from": 0, "color": "#90caf9"}, {"from": 70, "color": "#43a047"},
                          {"from": 100, "color": "#fbc02d"}, {"from": 110, "color": "#e53935"}]},
            {"type": "tile", "entity": f"{b}_verbrauch", "name": "Verbrauch", "color": "deep-orange",
             "vertical": True},
            {"type": "tile", "entity": f"{b}_bilanz", "name": "Bilanz", "color": "teal", "vertical": True},
        ]},
        {"type": "grid", "cards": [
            {"type": "heading", "heading": "Nährwerte", "icon": "mdi:food-variant"},
            _md(_NUTRIENTS, b),
        ]},
        {"type": "grid", "cards": [
            {"type": "heading", "heading": "Letzte 7 Tage", "icon": "mdi:calendar-week"},
            _md(_REVIEW, b),
        ]},
    ]


def _sport(p: dict) -> list[dict]:
    b = p["base"]
    return [
        {"type": "grid", "column_span": 2, "cards": [
            {"type": "heading", "heading": f"Diese Woche · {p['name']}", "icon": "mdi:volleyball"},
            _md(_WEEK, b, p["name"], _SPORT_STYLE),
        ]},
        {"type": "grid", "cards": [
            {"type": "heading", "heading": "Wochenziele", "icon": "mdi:flag-checkered"},
            _goal_gauge(f"{b}_volleyball_woche", "Volleyball", p.get("vb_goal"), 6),
            _goal_gauge(f"{b}_kraft_woche", "Kraft / Athletik", p.get("kraft_goal"), 2),
            {"type": "tile", "entity": f"{b}_sport_minuten", "name": "Training heute", "color": "orange",
             "vertical": True},
            {"type": "tile", "entity": f"{b}_sport_heute", "name": "Sport-kcal heute", "color": "red",
             "vertical": True},
        ]},
        {"type": "grid", "column_span": 3, "cards": [
            {"type": "heading", "heading": "Trainingsverlauf", "icon": "mdi:chart-bar"},
            _graph("Trainingsminuten pro Tag (30 Tage)", [{"entity": f"{b}_sport_minuten", "name": "Minuten"}]),
            _graph("Volleyball-Stunden pro Woche", [{"entity": f"{b}_volleyball_woche", "name": "Stunden"}],
                   period="week", days=84),
            _graph("Sport-kcal pro Woche", [{"entity": f"{b}_sport_woche", "name": "kcal"}],
                   period="week", days=84),
        ]},
    ]


def _verlauf(p: dict) -> list[dict]:
    b = p["base"]
    return [
        {"type": "grid", "column_span": 3, "cards": [
            {"type": "heading", "heading": f"Kalorien · {p['name']}", "icon": "mdi:chart-line"},
            _graph("Gegessen vs. Verbrauch (30 Tage)",
                   [{"entity": f"{b}_heute", "name": "Gegessen"}, {"entity": f"{b}_verbrauch", "name": "Verbrauch"}],
                   chart="line", legend=True),
            _graph("Tagesziel erreicht in % (30 Tage)", [{"entity": f"{b}_ziel_prozent", "name": "%"}]),
        ]},
        {"type": "grid", "column_span": 3, "cards": [
            {"type": "heading", "heading": "Nährwerte", "icon": "mdi:chart-bar-stacked"},
            _graph("Eiweiß, Kohlenhydrate, Fett pro Tag (14 Tage)",
                   [{"entity": f"{b}_eiweiss", "name": "Eiweiß"},
                    {"entity": f"{b}_kohlenhydrate", "name": "Kohlenhydrate"},
                    {"entity": f"{b}_fett", "name": "Fett"}], days=14, legend=True),
        ]},
    ]


def view(panel: str | None, people: list[dict]) -> dict:
    """Komplette Dashboard-Konfiguration.

    people: [{"base": "sensor.kalorien_pepe", "name": "Pepe", "vb_goal": 6, "kraft_goal": 2}, ...]
    """
    first = people[0]["base"] if people else None
    cta = []
    if panel and first:
        # Tile statt Button: nur eine Zeile hoch und zeigt gleich, wie viel heute noch übrig ist
        nav = {"action": "navigate", "navigation_path": panel}
        cta = [{"type": "grid", "column_span": 3, "cards": [
            {"type": "tile", "entity": f"{first}_rest", "name": "Essen oder Sport erfassen",
             "icon": "mdi:plus-circle", "color": "primary", "vertical": False,
             "tap_action": nav, "icon_tap_action": nav,
             "grid_options": {"columns": "full", "rows": 1},
             "card_mod": {"style": "ha-card { background: var(--primary-color); border-radius: 16px;"
                                   " --primary-text-color: var(--text-primary-color);"
                                   " --secondary-text-color: var(--text-primary-color);"
                                   " --tile-color: var(--text-primary-color); }"}},
        ]}]

    def badges(kind):
        if not first:
            return []
        b = first
        if kind == "heute":
            return [_badge(f"{b}_heute", "Gegessen", "mdi:silverware-fork-knife", "green"),
                    _badge(f"{b}_rest", "Übrig", "mdi:scale-balance", "blue"),
                    _badge(f"{b}_sport_heute", "Sport", "mdi:volleyball", "orange"),
                    _badge(f"{b}_bilanz", "Bilanz", "mdi:plus-minus-variant", "teal")]
        if kind == "sport":
            return [_badge(f"{b}_volleyball_woche", "Volleyball", "mdi:volleyball", "orange"),
                    _badge(f"{b}_kraft_woche", "Kraft", "mdi:dumbbell", "purple"),
                    _badge(f"{b}_sport_woche", "Woche", "mdi:fire", "red")]
        return [_badge(f"{b}_schnitt_7t", "Ø 7 Tage", "mdi:chart-bell-curve", "green")]

    def mk(title, path, icon, kind, fn, with_cta):
        sections = (cta if with_cta else [])
        for p in people:
            sections = sections + fn(p)
        return {"title": title, "path": path, "icon": icon, "type": "sections", "max_columns": 3,
                "badges": badges(kind), "sections": sections}

    return {"title": "Ernährung", "views": [
        mk("Heute", "ernaehrung", "mdi:food-apple", "heute", _heute, True),
        mk("Sport", "sport", "mdi:volleyball", "sport", _sport, True),
        mk("Verlauf", "verlauf", "mdi:chart-line", "verlauf", _verlauf, False),
    ]}
