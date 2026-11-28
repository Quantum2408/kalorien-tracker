"""Erzeugt eine fertige Home-Assistant-Dashboard-Konfiguration für alle Nutzer."""

import json
import os

from .dashboard_layout import person_sections, view
from .ha import entity_base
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


def _person(user: dict) -> list[dict]:
    p = user["profile"]
    return person_sections(entity_base(user), user["display"] or user["name"],
                           compute_targets(p)["targets"]["kcal"], p.get("week_volleyball_h"), p.get("week_kraft"))


def build(users: list[dict]) -> str:
    config = view(panel_path(), [_person(u) for u in users])
    return "# Kalorien-Tracker – Dashboard (automatisch erzeugt)\n" + _yaml(config) + "\n"
