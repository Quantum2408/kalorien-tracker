#!/usr/bin/env python3
"""Legt in Home Assistant das Dashboard "Ernährung" für den Kalorien-Tracker an (oder aktualisiert es).

Läuft auf einem Rechner im Heimnetz (oder mit WireGuard). Benötigt Python 3.10+ und:
    pip install websockets

Zugang: Langzeit-Zugriffstoken aus HA (Profil -> Sicherheit -> Langzeit-Zugriffstoken).
Den Token NIE in einen Chat kopieren, sondern:
    - als Umgebungsvariable HA_TOKEN setzen, oder
    - in eine Datei schreiben (Standard: ~/.ha_token) und mit --token-file angeben.

Beispiele:
    python tools/ha_dashboard.py --url http://192.168.178.109:8123 --dry-run
    python tools/ha_dashboard.py --url http://192.168.178.109:8123
"""

import argparse
import asyncio
import json
import os
import re
import sys
import urllib.request
from pathlib import Path

DASHBOARD_PATH = "kalorien-dashboard"  # HA verlangt einen Bindestrich im Pfad
NUTRIENTS = [  # (Sensor-Suffix, Anzeigename)
    ("eiweiss", "Eiweiß"),
    ("kohlenhydrate", "Kohlenhydrate"),
    ("fett", "Fett"),
    ("ballaststoffe", "Ballaststoffe"),
    ("zucker", "Zucker"),
]


def load_token(token_file: str | None) -> str:
    tok = os.environ.get("HA_TOKEN", "").strip()
    if tok:
        return tok
    f = Path(token_file or Path.home() / ".ha_token").expanduser()
    if f.exists():
        return f.read_text().strip()
    sys.exit(f"Kein Token gefunden. HA_TOKEN setzen oder Datei {f} anlegen.")


def get_states(url: str, token: str) -> list[dict]:
    req = urllib.request.Request(f"{url}/api/states", headers={"Authorization": f"Bearer {token}"})
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read())


def find_people(states: list[dict]) -> list[dict]:
    """Personen anhand der Sensoren sensor.kalorien_<name>_heute finden."""
    people = []
    for s in states:
        m = re.fullmatch(r"sensor\.kalorien_(.+)_heute", s["entity_id"])
        if not m:
            continue
        friendly = s.get("attributes", {}).get("friendly_name", "")
        who = re.search(r"\((.+)\)\s*$", friendly)
        people.append({
            "base": f"sensor.kalorien_{m.group(1)}",
            "name": who.group(1) if who else m.group(1),
            "kcal_goal": int(s.get("attributes", {}).get("ziel") or 2000),
        })
    return sorted(people, key=lambda p: p["name"].lower())


def person_section(p: dict) -> dict:
    base, goal = p["base"], p["kcal_goal"]
    return {
        "type": "grid",
        "cards": [
            {"type": "heading", "heading": p["name"], "icon": "mdi:account"},
            {"type": "gauge", "entity": f"{base}_heute", "name": "Kalorien heute", "min": 0, "max": goal,
             "severity": {"green": 0, "yellow": round(goal * 0.9), "red": round(goal * 1.05)},
             "grid_options": {"columns": "full"}},
            {"type": "tile", "entity": f"{base}_rest", "name": "Übrig"},
            *[{"type": "tile", "entity": f"{base}_{suf}", "name": label} for suf, label in NUTRIENTS],
            {"type": "statistics-graph", "title": "Kalorien pro Tag (30 Tage)", "entities": [f"{base}_heute"],
             "stat_types": ["max"], "period": "day", "days_to_show": 30, "chart_type": "bar",
             "hide_legend": True, "grid_options": {"columns": "full"}},
            {"type": "statistics-graph", "title": "Eiweiß pro Tag (30 Tage)", "entities": [f"{base}_eiweiss"],
             "stat_types": ["max"], "period": "day", "days_to_show": 30, "chart_type": "bar",
             "hide_legend": True, "grid_options": {"columns": "full"}},
        ],
    }


def build_config(people: list[dict], panel: str | None) -> dict:
    sections = []
    if panel:
        sections.append({"type": "grid", "cards": [
            {"type": "heading", "heading": "Erfassen", "icon": "mdi:camera"},
            {"type": "button", "name": "Essen erfassen", "icon": "mdi:food-apple",
             "tap_action": {"action": "navigate", "navigation_path": f"/{panel}"},
             "grid_options": {"columns": "full"}},
        ]})
    sections += [person_section(p) for p in people]
    return {"title": "Ernährung", "views": [{
        "title": "Ernährung", "path": "ernaehrung", "icon": "mdi:food-apple",
        "type": "sections", "max_columns": 4, "sections": sections,
    }]}


class HAWebSocket:
    def __init__(self, ws):
        self.ws, self.n = ws, 0

    async def call(self, msg_type: str, **data):
        self.n += 1
        await self.ws.send(json.dumps({"id": self.n, "type": msg_type, **data}))
        while True:
            msg = json.loads(await self.ws.recv())
            if msg.get("id") == self.n:
                if not msg.get("success", False):
                    raise RuntimeError(f"{msg_type} fehlgeschlagen: {msg.get('error')}")
                return msg.get("result")


async def run(args):
    try:
        import websockets
    except ImportError:
        sys.exit("Bitte zuerst installieren:  pip install websockets")

    url = args.url.rstrip("/")
    token = load_token(args.token_file)
    people = find_people(get_states(url, token))
    if not people:
        sys.exit("Keine Sensoren sensor.kalorien_*_heute gefunden. Läuft das Add-on und hat jemand die App geöffnet?")
    print("Gefundene Personen:", ", ".join(p["name"] for p in people))

    ws_url = re.sub(r"^http", "ws", url) + "/api/websocket"
    async with websockets.connect(ws_url, max_size=None) as raw:
        assert json.loads(await raw.recv())["type"] == "auth_required"
        await raw.send(json.dumps({"type": "auth", "access_token": token}))
        if json.loads(await raw.recv())["type"] != "auth_ok":
            sys.exit("Anmeldung an HA fehlgeschlagen (Token prüfen).")
        ha = HAWebSocket(raw)

        panels = await ha.call("get_panels")
        panel = next((k for k in panels if k.endswith("_kalorien") or k == "kalorien"), None)
        print("App-Panel:", panel or "nicht gefunden (Knopf 'Essen erfassen' wird weggelassen)")

        config = build_config(people, panel)
        if args.dry_run:
            print(json.dumps(config, ensure_ascii=False, indent=2))
            return

        dashboards = await ha.call("lovelace/dashboards/list")
        if not any(d.get("url_path") == DASHBOARD_PATH for d in dashboards):
            await ha.call("lovelace/dashboards/create", url_path=DASHBOARD_PATH, title="Ernährung",
                          icon="mdi:food-apple", show_in_sidebar=True, require_admin=False, mode="storage")
            print("Dashboard angelegt.")
        await ha.call("lovelace/config/save", url_path=DASHBOARD_PATH, config=config)
        print(f"Fertig: {url}/{DASHBOARD_PATH}/ernaehrung")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--url", required=True, help="HA-Adresse, z. B. http://192.168.178.109:8123")
    ap.add_argument("--token-file", help="Datei mit dem Langzeit-Token (Standard: ~/.ha_token)")
    ap.add_argument("--dry-run", action="store_true", help="Nur anzeigen, nichts in HA ändern")
    asyncio.run(run(ap.parse_args()))


if __name__ == "__main__":
    main()
