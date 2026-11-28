"""Sport: Arten, kcal-Formel und Wochenstand.

Formel: zusätzliche kcal = (MET_eff - 1) * Gewicht_kg * Stunden.
"- 1" zieht den Ruheumsatz ab, der schon im Grundbedarf des Tagesziels steckt.
MET_eff = MET der Art (gilt für RPE 5) * (0.6 + 0.08 * RPE)  ->  RPE 1: x0.68, RPE 5: x1.0, RPE 10: x1.4
MET-Werte angelehnt an das Compendium of Physical Activities (2024).
"""

import datetime as dt

DEFAULT_WEIGHT = 75.0

# key: (Name, MET bei RPE 5, Gruppe für Wochenziele)
KINDS = {
    "vb_hobby": ("Volleyball – Hobbytraining", 4.0, "volleyball"),
    "vb_leistung": ("Volleyball – Leistungstraining", 6.0, "volleyball"),
    # Ganze Zeit in der Halle inkl. Einspielen, Satzpausen und Bank -> etwas unter Leistungstraining
    "vb_spiel": ("Volleyball – Spiel/Turnier", 4.5, "volleyball"),
    "kraft": ("Krafttraining (Gym)", 5.0, "kraft"),
    "athletik": ("Athletik / Sprung", 7.0, "kraft"),
    "frei": ("Sonstiges", None, "sonstiges"),
}


def rpe_factor(rpe: int) -> float:
    return 0.6 + 0.08 * max(1, min(10, int(rpe)))


def weight_of(profile: dict) -> float:
    try:
        w = float(profile.get("weight_kg") or 0)
    except (TypeError, ValueError):
        w = 0
    return w if 30 <= w <= 300 else DEFAULT_WEIGHT


def kcal(met: float, minutes: float, rpe: int, weight: float) -> int:
    met_eff = met * rpe_factor(rpe)
    return max(0, round((met_eff - 1) * weight * minutes / 60))


def week_bounds(day: str) -> tuple[str, str]:
    d = dt.date.fromisoformat(day)
    start = d - dt.timedelta(days=d.weekday())
    return start.isoformat(), (start + dt.timedelta(days=6)).isoformat()


def week_stats(workouts: list[dict], profile: dict) -> dict:
    vb_min = sum(w["minutes"] for w in workouts if KINDS.get(w["kind"], ("", 0, ""))[2] == "volleyball")
    kraft = [w for w in workouts if KINDS.get(w["kind"], ("", 0, ""))[2] == "kraft"]
    return {
        "volleyball_h": round(vb_min / 60, 1),
        "volleyball_goal_h": profile.get("week_volleyball_h") or None,
        "kraft_units": len(kraft),
        "kraft_minutes": round(sum(w["minutes"] for w in kraft)),
        "kraft_goal": profile.get("week_kraft") or None,
        "kcal": round(sum(w["kcal"] for w in workouts)),
        "minutes": round(sum(w["minutes"] for w in workouts)),
    }
