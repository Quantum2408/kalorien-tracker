"""Berechnung der Tagesziele aus dem Profil (Mifflin-St-Jeor)."""

ACTIVITY = {
    "sitzend": 1.2,      # Büro, kaum Bewegung
    "leicht": 1.375,     # 1–3x Sport/Woche
    "mittel": 1.55,      # 3–5x Sport/Woche
    "aktiv": 1.725,      # 6–7x Sport/Woche oder körperliche Arbeit
    "sehr_aktiv": 1.9,   # Leistungssport
}
GOAL_DELTA = {"abnehmen": -500, "halten": 0, "zunehmen": 300}

DEFAULT_TARGETS = {"kcal": 2000, "protein": 90, "carbs": 250, "fat": 67, "fiber": 30, "sugar": 50}


def compute_targets(profile: dict) -> dict:
    try:
        sex = profile.get("sex", "w")
        age = float(profile["age"])
        height = float(profile["height_cm"])
        weight = float(profile["weight_kg"])
    except (KeyError, TypeError, ValueError):
        targets = dict(DEFAULT_TARGETS)
    else:
        bmr = 10 * weight + 6.25 * height - 5 * age + (5 if sex == "m" else -161)
        tdee = bmr * ACTIVITY.get(profile.get("activity", "leicht"), 1.375)
        goal = profile.get("goal", "halten")
        kcal = max(1200, tdee + GOAL_DELTA.get(goal, 0))
        protein = weight * (1.8 if goal == "abnehmen" else 1.6)
        fat = kcal * 0.30 / 9
        carbs = max(0, (kcal - protein * 4 - fat * 9) / 4)
        targets = {
            "kcal": kcal, "protein": protein, "carbs": carbs, "fat": fat,
            "fiber": 30, "sugar": min(50, kcal * 0.10 / 4),
        }
    targets = {k: round(v) for k, v in targets.items()}
    computed = dict(targets)
    for k, v in (profile.get("overrides") or {}).items():
        if k in targets and v not in (None, ""):
            try:
                targets[k] = round(float(v))
            except ValueError:
                pass
    return {"targets": targets, "computed": computed}
