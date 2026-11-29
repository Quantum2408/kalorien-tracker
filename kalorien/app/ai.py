"""Schätzung von Mengen und Nährwerten über die Google Gemini API."""

import base64
import os
import json
import logging
import re

import httpx

from .config import OPTIONS

log = logging.getLogger("kalorien.ai")
API = os.environ.get("GEMINI_API_BASE", "https://generativelanguage.googleapis.com/v1beta")
NUTRIENTS = ["kcal", "protein", "carbs", "fat", "fiber", "sugar"]

_resolved_model: str | None = None


class AIError(Exception):
    pass


SYSTEM = """Du bist ein erfahrener Ernährungsberater und schätzt Mahlzeiten für eine Kalorien-App.
Aufgabe: Erkenne die Bestandteile der Mahlzeit, schätze für jeden Bestandteil die verzehrfertige Menge
in Gramm (bzw. ml bei Getränken) und die Nährwerte FÜR GENAU DIESE MENGE.

Regeln:
- Die Beschreibung des Nutzers hat Vorrang vor dem Bild. Nutze das Bild vor allem für die Mengen.
- Nutze Teller, Besteck, Hände und Verpackungen im Bild als Größenmaßstab. Ist eine Tellergröße
  angegeben, nutze sie als Referenz.
- Zubereitung:
  * "selbst gekocht": übliche Haushaltsmengen an Öl/Butter beim Braten berücksichtigen.
  * "fertigware": typische Werte entsprechender Produkte aus deutschen Supermärkten.
  * "restaurant": eher großzügige Portionen und mehr Fett/Öl/Sahne als zu Hause.
- Versteckte Kalorien (Bratfett, Dressing, Soßen, Butter auf Brot) als eigene Bestandteile aufführen,
  wenn sie wahrscheinlich sind.
- Lieber realistisch als zu niedrig schätzen. Keine Spannen, sondern einen besten Schätzwert.
- Werte: kcal, protein, carbs (Kohlenhydrate), fat, fiber (Ballaststoffe), sugar (Zucker), alle in g außer kcal.
- Namen kurz und auf Deutsch, z. B. "Spaghetti (gekocht)", "Tomatensoße", "Parmesan".
- "dish" ist ein kurzer Name für die ganze Mahlzeit.
- Wenn kein Essen erkennbar ist: items leer lassen und in "note" erklären.
- "note": höchstens ein kurzer Satz, z. B. was unsicher ist. Sonst leer.
"""

SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "dish": {"type": "STRING"},
        "confidence": {"type": "STRING", "enum": ["niedrig", "mittel", "hoch"]},
        "note": {"type": "STRING"},
        "items": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "name": {"type": "STRING"},
                    "grams": {"type": "NUMBER"},
                    **{n: {"type": "NUMBER"} for n in NUTRIENTS},
                },
                "required": ["name", "grams", *NUTRIENTS],
            },
        },
    },
    "required": ["dish", "items", "confidence"],
}

PREP_LABEL = {"selbst": "selbst gekocht", "fertig": "fertigware", "restaurant": "restaurant"}


def _num(v):
    try:
        return max(0.0, round(float(v), 1))
    except (TypeError, ValueError):
        return 0.0


def _clean(data: dict) -> dict:
    items = []
    for it in data.get("items") or []:
        name = str(it.get("name") or "").strip()[:80]
        if not name:
            continue
        item = {"name": name, "grams": _num(it.get("grams"))}
        item.update({n: _num(it.get(n)) for n in NUTRIENTS})
        items.append(item)
    return {
        "dish": str(data.get("dish") or "").strip()[:80] or (items[0]["name"] if items else "Mahlzeit"),
        "confidence": data.get("confidence") if data.get("confidence") in ("niedrig", "mittel", "hoch") else "mittel",
        "note": str(data.get("note") or "").strip()[:300],
        "items": items,
    }


def _raise_for(r: httpx.Response):
    """Fehlerantwort von Google in eine verständliche Meldung übersetzen."""
    try:
        err = r.json().get("error", {})
        msg, status = str(err.get("message", "")), str(err.get("status", ""))
    except ValueError:
        msg, status = r.text[:200], ""
    log.error("Gemini-Fehler %s %s: %s", r.status_code, status, msg[:500])
    if r.status_code == 429:
        raise AIError("Das kostenlose Gemini-Limit ist gerade erreicht. Bitte später nochmal versuchen.")
    if "API key" in msg or status in ("UNAUTHENTICATED", "PERMISSION_DENIED") or r.status_code in (401, 403):
        raise AIError(f"Google lehnt den API-Key ab ({msg[:120] or status}). Bitte in AI Studio "
                      "(aistudio.google.com/apikey) einen neuen Key erstellen und in den Add-on-Optionen eintragen.")
    if "location is not supported" in msg.lower():
        raise AIError("Gemini ist von hier aus nicht verfügbar (Region wird nicht unterstützt).")
    raise AIError(f"Die KI hat einen Fehler gemeldet ({r.status_code}): {msg[:160]}")


async def _pick_model(client: httpx.AsyncClient, key: str) -> str:
    """Falls das eingestellte Modell nicht existiert: neuestes stabiles Flash-Modell suchen."""
    r = await client.get(f"{API}/models", params={"pageSize": 1000}, headers={"x-goog-api-key": key})
    if r.status_code >= 400:
        _raise_for(r)
    best, best_v = None, -1.0
    for m in r.json().get("models", []):
        name = m.get("name", "").removeprefix("models/")
        if "generateContent" not in m.get("supportedGenerationMethods", []):
            continue
        if not re.fullmatch(r"gemini-[\d.]+-flash", name):
            continue
        v = float(re.search(r"[\d.]+", name).group().rstrip(".") or 0)
        if v > best_v:
            best, best_v = name, v
    if not best:
        raise AIError("Kein passendes Gemini-Modell gefunden. Bitte Modell in den Add-on-Optionen setzen.")
    log.info("Verwende Gemini-Modell %s", best)
    return best


async def analyze(image: bytes | None, mime: str, description: str, prep: str,
                  plate: str, correction: str, previous: str) -> dict:
    key = _key()
    lines = []
    if description:
        lines.append(f"Beschreibung des Nutzers: {description}")
    if prep in PREP_LABEL:
        lines.append(f"Zubereitung: {PREP_LABEL[prep]}")
    if plate:
        lines.append(f"Tellerdurchmesser: ca. {plate} cm")
    if previous and correction:
        lines.append(f"Deine vorherige Schätzung war: {previous}")
    if correction:
        lines.append(f"Korrektur des Nutzers (unbedingt berücksichtigen): {correction}")
    if not image:
        lines.append("Es gibt kein Foto, schätze nur anhand der Beschreibung eine typische Portion.")

    parts = []
    if image:
        parts.append({"inline_data": {"mime_type": mime, "data": base64.b64encode(image).decode()}})
    parts.append({"text": "\n".join(lines) or "Schätze diese Mahlzeit."})

    return _clean(await _generate(key, SYSTEM, parts, SCHEMA))


def _key() -> str:
    key = OPTIONS.get("gemini_api_key", "").strip()
    if not key:
        raise AIError("Kein Gemini-API-Key hinterlegt. Bitte in den Add-on-Optionen eintragen.")
    return key


TRANSIENT = {429, 500, 502, 503, 504}  # überlastet / Limit -> nächstes Modell probieren
PRIMARY_TIMEOUT = 20    # Sekunden; das große Modell hängt bei Überlast gern minutenlang
FALLBACK_TIMEOUT = 60
_last_model: str | None = None


def _parse(r: httpx.Response) -> dict:
    try:
        data = r.json()
        cand = data["candidates"][0]
        text = "".join(p.get("text", "") for p in cand["content"]["parts"] if not p.get("thought"))
        result = json.loads(text)
        if not isinstance(result, dict):
            raise ValueError("keine JSON-Objekt-Antwort")
        return result
    except (KeyError, IndexError, TypeError, ValueError):
        log.error("Unerwartete Gemini-Antwort: %s", r.text[:800])
        raise AIError("Die KI-Antwort konnte nicht gelesen werden. Bitte nochmal versuchen.")


async def _generate(key: str, system: str, parts: list, schema: dict) -> dict:
    """Erst das eingestellte Modell, bei Überlast/Zeitüberschreitung automatisch das Ausweichmodell."""
    global _resolved_model, _last_model
    body = {
        "systemInstruction": {"parts": [{"text": system}]},
        "contents": [{"role": "user", "parts": parts}],
        "generationConfig": {
            "temperature": 0.2,
            "responseMimeType": "application/json",
            "responseSchema": schema,
        },
    }
    headers = {"x-goog-api-key": key}
    primary = _resolved_model or (OPTIONS.get("gemini_model") or "").strip() or "gemini-flash-latest"
    fallback = (OPTIONS.get("gemini_fallback_model") or "").strip() or "gemini-flash-lite-latest"
    chain = [(primary, PRIMARY_TIMEOUT)]
    if fallback != primary:
        chain.append((fallback, FALLBACK_TIMEOUT))

    last_response: httpx.Response | None = None
    async with httpx.AsyncClient() as client:
        for i, (model, secs) in enumerate(chain):
            timeout = httpx.Timeout(secs, connect=15)
            try:
                r = await client.post(f"{API}/models/{model}:generateContent", json=body,
                                      headers=headers, timeout=timeout)
                if r.status_code == 404 and i == 0:
                    log.warning("Modell %s nicht gefunden, suche Alternative", model)
                    model = await _pick_model(client, key)
                    r = await client.post(f"{API}/models/{model}:generateContent", json=body,
                                          headers=headers, timeout=timeout)
            except httpx.ConnectError as e:
                log.error("Keine Verbindung zu Gemini: %r", e)
                raise AIError("Keine Verbindung zu Google. Hat Home Assistant Internet?")
            except httpx.TimeoutException:
                log.warning("Gemini-Modell %s: keine Antwort nach %s s", model, secs)
                continue
            except httpx.HTTPError as e:
                log.warning("Gemini-Modell %s: %r", model, e)
                continue

            if r.status_code in TRANSIENT:
                log.warning("Gemini-Modell %s: HTTP %s %s", model, r.status_code, r.text[:200])
                last_response = r
                continue
            if r.status_code >= 400:
                _raise_for(r)
            if i == 0:
                _resolved_model = model
            _last_model = model
            log.info("Gemini-Antwort mit Modell %s", model)
            return _parse(r)

    if last_response is not None and last_response.status_code == 429:
        _raise_for(last_response)
    raise AIError("Google ist gerade überlastet und hat nicht rechtzeitig geantwortet. "
                  "Bitte in ein paar Minuten nochmal versuchen.")


SPORT_SYSTEM = """Du schätzt für eine Kalorien-App den MET-Wert einer Sport- oder Bewegungsaktivität
(Compendium of Physical Activities). Gib den MET-Wert für eine MITTLERE Anstrengung dieser Aktivität an
(gefühlte Anstrengung 5 von 10); die App rechnet die Intensität selbst ein.
"title": kurzer deutscher Name der Aktivität, z. B. "Joggen", "Radfahren", "Schwimmen (Kraul)".
"note": höchstens ein kurzer Satz, sonst leer."""

SPORT_SCHEMA = {
    "type": "OBJECT",
    "properties": {"title": {"type": "STRING"}, "met": {"type": "NUMBER"}, "note": {"type": "STRING"}},
    "required": ["title", "met"],
}


async def estimate_met(description: str) -> dict:
    data = await _generate(_key(), SPORT_SYSTEM, [{"text": f"Aktivität: {description}"}], SPORT_SCHEMA)
    try:
        met = float(data.get("met"))
    except (TypeError, ValueError):
        raise AIError("Die KI konnte die Aktivität nicht einschätzen. Bitte genauer beschreiben.")
    return {"title": str(data.get("title") or description).strip()[:80],
            "met": round(max(1.5, min(met, 20.0)), 1), "note": str(data.get("note") or "").strip()[:200]}


async def check() -> dict:
    """Kleiner Verbindungstest (nur Text, kein Foto)."""
    schema = {"type": "OBJECT", "properties": {"ok": {"type": "BOOLEAN"}}, "required": ["ok"]}
    await _generate(_key(), "Antworte mit {\"ok\": true}.", [{"text": "Test"}], schema)
    return {"ok": True, "model": _last_model}
