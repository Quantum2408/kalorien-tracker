"""Erzeugt eine fertige Home-Assistant-Dashboard-Konfiguration für alle Nutzer."""

import json
import os

from .ha import EXTRA_SENSORS, SENSOR_SUFFIX, entity_base
from .nutrition import compute_targets


def panel_path() -> str | None:
    # Im Add-on-Container ist HOSTNAME z. B. "a1b2c3d4-kalorien" -> Panel "/a1b2c3d4_kalorien"
    host = os.environ.get("HOSTNAME", "")
    if "-" in host and host.endswith("kalorien"):
        return "/" + host.replace("-", "_", 1)
    return None


def _yaml(obj, indent=0) -> str:
    pad = "  " * indent
    if isinstance(obj, dict):
        out = []
        for k, v in obj.items():
            if isinstance(v, (dict, list)) and v:
                out.append(f"{pad}{k}:\n{_yaml(v, indent + 1)}")
            else:
                out.append(f"{pad}{k}: {_scalar(v)}")
        return "\n".join(out)
    if isinstance(obj, list):
        out = []
        for v in obj:
            if isinstance(v, dict):
                inner = _yaml(v, indent + 1).lstrip()
                out.append(f"{pad}- {inner}")
            else:
                out.append(f"{pad}- {_scalar(v)}")
        return "\n".join(out)
    return pad + _scalar(obj)


def _scalar(v) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return str(v)
    if isinstance(v, (dict, list)):
        return "{}" if isinstance(v, dict) else "[]"
    return json.dumps(str(v), ensure_ascii=False)


def _person_section(user: dict) -> dict:
    base = entity_base(user)
    kcal = compute_targets(user["profile"])["targets"]["kcal"]
    who = user["display"] or user["name"]
    return {
        "type": "grid",
        "cards": [
            {"type": "heading", "heading": who, "icon": "mdi:account"},
            {
                "type": "gauge", "entity": f"{base}_heute", "name": "Kalorien heute",
                "min": 0, "max": kcal,
                "severity": {"green": 0, "yellow": round(kcal * 0.9), "red": round(kcal * 1.05)},
                "grid_options": {"columns": "full"},
            },
            {"type": "tile", "entity": f"{base}_rest", "name": "Übrig"},
            *[{"type": "tile", "entity": f"{base}_{SENSOR_SUFFIX[k]}", "name": label}
              for k, label, _icon in EXTRA_SENSORS],
            {
                "type": "statistics-graph", "title": "Kalorien pro Tag (30 Tage)",
                "entities": [f"{base}_heute"], "stat_types": ["max"], "period": "day",
                "days_to_show": 30, "chart_type": "bar", "hide_legend": True,
                "grid_options": {"columns": "full"},
            },
            {
                "type": "statistics-graph", "title": "Eiweiß pro Tag (30 Tage)",
                "entities": [f"{base}_eiweiss"], "stat_types": ["max"], "period": "day",
                "days_to_show": 30, "chart_type": "bar", "hide_legend": True,
                "grid_options": {"columns": "full"},
            },
        ],
    }


def build(users: list[dict]) -> str:
    sections = []
    panel = panel_path()
    if panel:
        sections.append({
            "type": "grid",
            "cards": [
                {"type": "heading", "heading": "Erfassen", "icon": "mdi:camera"},
                {"type": "button", "name": "Essen erfassen", "icon": "mdi:food-apple",
                 "tap_action": {"action": "navigate", "navigation_path": panel},
                 "grid_options": {"columns": "full"}},
            ],
        })
    sections += [_person_section(u) for u in users]
    config = {
        "title": "Ernährung",
        "views": [{
            "title": "Ernährung", "path": "ernaehrung", "icon": "mdi:food-apple",
            "type": "sections", "max_columns": 4, "sections": sections,
        }],
    }
    return "# Kalorien-Tracker – Dashboard (automatisch erzeugt)\n" + _yaml(config) + "\n"
