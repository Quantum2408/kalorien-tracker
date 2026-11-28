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


def _load_layout():
    # gleiches Layout wie der Dashboard-Code in der App (kalorien/app/dashboard_layout.py)
    import importlib.util
    path = Path(__file__).resolve().parent.parent / "kalorien" / "app" / "dashboard_layout.py"
    spec = importlib.util.spec_from_file_location("dashboard_layout", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


layout = _load_layout()


def load_token(token_file: str | None) -> str:
    tok = os.environ.get("HA_TOKEN", "").strip()
    if tok:
        return tok
    f = Path(token_file or Path.home() / ".ha_token").expanduser()
    if f.exists():
        return f.read_text(encoding="utf-8-sig").strip()
    sys.exit(f"Kein Token gefunden. HA_TOKEN setzen oder Datei {f} anlegen.")


def get_states(url: str, token: str) -> list[dict]:
    req = urllib.request.Request(f"{url}/api/states", headers={"Authorization": f"Bearer {token}"})
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read())


def find_people(states: list[dict]) -> list[dict]:
    """Personen anhand der Sensoren sensor.kalorien_<name>_heute finden."""
    by_id = {s["entity_id"]: s for s in states}
    attr = lambda eid, key: (by_id.get(eid) or {}).get("attributes", {}).get(key)  # noqa: E731
    people = []
    for s in states:
        m = re.fullmatch(r"sensor\.kalorien_(.+)_heute", s["entity_id"])
        if not m or m.group(1).endswith("_sport"):  # sensor.kalorien_x_sport_heute ist kein Personen-Sensor
            continue
        base = f"sensor.kalorien_{m.group(1)}"
        a = s.get("attributes", {})
        who = re.search(r"\((.+)\)\s*$", a.get("friendly_name", ""))
        people.append({
            "base": base,
            "name": who.group(1) if who else m.group(1),
            # Ziel ohne Sport (ältere Add-on-Versionen kennen nur "ziel")
            "kcal_goal": int(a.get("ziel_ohne_sport") or a.get("ziel") or 2000),
            "vb_goal": attr(f"{base}_volleyball_woche", "ziel"),
            "kraft_goal": attr(f"{base}_kraft_woche", "ziel"),
        })
    return sorted(people, key=lambda p: p["name"].lower())


def build_config(people: list[dict], panel: str | None) -> dict:
    return layout.view(f"/{panel}" if panel else None, [
        layout.person_sections(p["base"], p["name"], p["kcal_goal"], p["vb_goal"], p["kraft_goal"]) for p in people])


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
    skip = {n.lower() for n in args.ohne}
    if skip:
        print("Ausgelassen:", ", ".join(p["name"] for p in people if p["name"].lower() in skip) or "-")
        people = [p for p in people if p["name"].lower() not in skip]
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
    ap.add_argument("--ohne", action="append", default=[], metavar="NAME",
                    help="Person nicht ins Dashboard aufnehmen (mehrfach möglich), z. B. --ohne Claude")
    asyncio.run(run(ap.parse_args()))


if __name__ == "__main__":
    main()
