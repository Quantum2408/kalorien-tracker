"""Tageswerte als Sensoren an Home Assistant melden."""

import datetime as dt
import logging
import re
from zoneinfo import ZoneInfo

import httpx

from . import db, sport
from .config import HA_API, OPTIONS, SUPERVISOR_TOKEN
from .nutrition import compute_targets

log = logging.getLogger("kalorien.ha")
TZ = ZoneInfo("Europe/Berlin")


def enabled():
    return bool(SUPERVISOR_TOKEN) and OPTIONS.get("sensors", True)


def _headers():
    return {"Authorization": f"Bearer {SUPERVISOR_TOKEN}"}


async def load_timezone():
    global TZ
    if not SUPERVISOR_TOKEN:
        return
    try:
        async with httpx.AsyncClient(timeout=10) as c:
            r = await c.get(f"{HA_API}/config", headers=_headers())
            TZ = ZoneInfo(r.json()["time_zone"])
    except Exception as e:  # noqa: BLE001
        log.warning("Zeitzone konnte nicht gelesen werden: %s", e)


def today():
    return dt.datetime.now(TZ).date().isoformat()


def seconds_to_midnight() -> float:
    now = dt.datetime.now(TZ)
    nxt = dt.datetime.combine(now.date() + dt.timedelta(days=1), dt.time(), tzinfo=TZ)
    return max(1.0, (nxt - now).total_seconds())


SENSOR_SUFFIX = {"protein": "eiweiss", "carbs": "kohlenhydrate", "fat": "fett",
                 "fiber": "ballaststoffe", "sugar": "zucker"}
EXTRA_SENSORS = [
    ("protein", "Eiweiß", "mdi:food-steak"),
    ("carbs", "Kohlenhydrate", "mdi:bread-slice"),
    ("fat", "Fett", "mdi:oil"),
    ("fiber", "Ballaststoffe", "mdi:leaf"),
    ("sugar", "Zucker", "mdi:cube-outline"),
]


def entity_base(user: dict) -> str:
    return f"sensor.kalorien_{slug(user['name'] or user['id'])}"


def slug(name: str) -> str:
    s = name.lower()
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        s = s.replace(a, b)
    return re.sub(r"[^a-z0-9]+", "_", s).strip("_") or "user"


async def push_user(user: dict):
    if not enabled():
        return
    day = today()
    t = db.day_totals(user["id"], day)
    sp = db.sport_totals(user["id"], day)
    calc = compute_targets(user["profile"], sp["kcal"])
    targets = calc["targets"]
    who = user["display"] or user["name"]
    base = entity_base(user)
    ws, we = sport.week_bounds(day)
    week = sport.week_stats(db.workouts_between(user["id"], ws, we), user["profile"])
    states = {
        f"{base}_heute": (round(t["kcal"]), {
            "unit_of_measurement": "kcal", "friendly_name": f"Kalorien heute ({who})",
            "icon": "mdi:food-apple", "state_class": "measurement", "datum": day,
            "ziel": targets["kcal"], "ziel_ohne_sport": calc["base_kcal"], **{k: t[k] for k in t if k != "kcal"},
        }),
        f"{base}_rest": (round(targets["kcal"] - t["kcal"]), {
            "unit_of_measurement": "kcal", "friendly_name": f"Kalorien übrig ({who})",
            "icon": "mdi:scale-balance", "state_class": "measurement",
        }),
        # Sport und Bilanz
        f"{base}_sport_heute": (sp["kcal"], {
            "unit_of_measurement": "kcal", "friendly_name": f"Sport-Kalorien heute ({who})",
            "icon": "mdi:volleyball", "state_class": "measurement", "minuten": sp["minutes"],
            "einheiten": sp["count"],
        }),
        f"{base}_sport_minuten": (sp["minutes"], {
            "unit_of_measurement": "min", "friendly_name": f"Trainingsminuten heute ({who})",
            "icon": "mdi:timer-outline", "state_class": "measurement",
        }),
        f"{base}_verbrauch": (calc["verbrauch"], {
            "unit_of_measurement": "kcal", "friendly_name": f"Verbrauch heute ({who})",
            "icon": "mdi:fire", "state_class": "measurement",
            "grundbedarf": calc["tdee"], "sport": sp["kcal"],
        }),
        f"{base}_bilanz": (round(t["kcal"] - calc["verbrauch"]), {
            "unit_of_measurement": "kcal", "friendly_name": f"Bilanz heute ({who})",
            "icon": "mdi:plus-minus-variant", "state_class": "measurement",
        }),
        f"{base}_volleyball_woche": (week["volleyball_h"], {
            "unit_of_measurement": "h", "friendly_name": f"Volleyball diese Woche ({who})",
            "icon": "mdi:volleyball", "state_class": "measurement", "ziel": week["volleyball_goal_h"],
            "woche_ab": ws,
        }),
        f"{base}_kraft_woche": (week["kraft_units"], {
            "unit_of_measurement": "Einheiten", "friendly_name": f"Kraft/Athletik diese Woche ({who})",
            "icon": "mdi:dumbbell", "state_class": "measurement", "ziel": week["kraft_goal"],
            "minuten": week["kraft_minutes"], "woche_ab": ws,
        }),
    }
    for key, label, icon in EXTRA_SENSORS:
        states[f"{base}_{SENSOR_SUFFIX[key]}"] = (round(t[key]), {
            "unit_of_measurement": "g", "friendly_name": f"{label} heute ({who})",
            "icon": icon, "state_class": "measurement", "ziel": targets[key],
        })
    try:
        async with httpx.AsyncClient(timeout=10) as c:
            for entity, (state, attrs) in states.items():
                await c.post(f"{HA_API}/states/{entity}", headers=_headers(),
                             json={"state": state, "attributes": attrs})
    except Exception as e:  # noqa: BLE001
        log.warning("Sensor-Update fehlgeschlagen: %s", e)


async def push_all():
    for u in db.all_users():
        await push_user(u)
