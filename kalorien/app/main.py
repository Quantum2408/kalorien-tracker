import asyncio
import contextlib
import csv
import datetime as dt
import io
import json
import logging
import uuid
from pathlib import Path

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import ai, dashboard, db, ha, sport
from .config import DEV, INGRESS_IP, PHOTO_DIR
from .nutrition import ACTIVITY, compute_targets

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("kalorien")
STATIC = Path(__file__).parent / "static"
MEALS = ["fruehstueck", "mittag", "abend", "snack"]


async def _sensor_loop():
    while True:
        await ha.push_all()
        # spätestens kurz nach Mitternacht neu melden, damit die Tageswerte sauber auf 0 springen
        await asyncio.sleep(min(600, ha.seconds_to_midnight() + 5))


def _cleanup_photos():
    for pid in db.orphan_photos():
        (PHOTO_DIR / f"{pid}.jpg").unlink(missing_ok=True)
        db.delete_photo_row(pid)


@contextlib.asynccontextmanager
async def lifespan(_app):
    global _loop
    _loop = asyncio.get_running_loop()
    await ha.load_timezone()
    _cleanup_photos()
    task = asyncio.create_task(_sensor_loop())
    yield
    task.cancel()


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


# ---------- Benutzer aus Home Assistant ----------
def _hdr(request: Request, name: str) -> str | None:
    # HTTP-Header kommen als Latin-1 an; HA schickt UTF-8 (z. B. Umlaute in Namen)
    v = request.headers.get(name)
    if v:
        try:
            v = v.encode("latin-1").decode("utf-8")
        except (UnicodeEncodeError, UnicodeDecodeError):
            pass
    return v


def current_user(request: Request) -> dict:
    if DEV:
        uid = _hdr(request, "X-Remote-User-Id") or "dev"
        name = _hdr(request, "X-Remote-User-Name") or "test"
        return db.upsert_user(uid, name, _hdr(request, "X-Remote-User-Display-Name") or "Test")
    if not request.client or request.client.host != INGRESS_IP:
        raise HTTPException(403, "Nur über Home Assistant erreichbar")
    uid = _hdr(request, "X-Remote-User-Id")
    if not uid:
        raise HTTPException(401, "Kein Home-Assistant-Benutzer erkannt")
    name = _hdr(request, "X-Remote-User-Name") or uid
    display = _hdr(request, "X-Remote-User-Display-Name") or name
    return db.upsert_user(uid, name, display)


_loop: asyncio.AbstractEventLoop | None = None


def _refresh_sensors(user):
    # Endpunkte laufen im Threadpool -> Sensor-Update an die Event-Loop übergeben
    if _loop:
        asyncio.run_coroutine_threadsafe(ha.push_user(db.get_user(user["id"])), _loop)


def _check_day(day: str) -> str:
    try:
        return dt.date.fromisoformat(day).isoformat()
    except ValueError:
        raise HTTPException(400, "Ungültiges Datum")


def _targets(user: dict, day: str) -> dict:
    return compute_targets(user["profile"], db.sport_totals(user["id"], day)["kcal"])


# ---------- Modelle ----------
class Item(BaseModel):
    name: str = Field(max_length=80)
    grams: float = Field(ge=0, le=10000)
    kcal: float = Field(ge=0, le=20000)
    protein: float = Field(0, ge=0, le=2000)
    carbs: float = Field(0, ge=0, le=2000)
    fat: float = Field(0, ge=0, le=2000)
    fiber: float = Field(0, ge=0, le=2000)
    sugar: float = Field(0, ge=0, le=2000)


class EntryIn(BaseModel):
    day: str
    meal: str = "snack"
    title: str = Field("Mahlzeit", max_length=80)
    description: str = Field("", max_length=500)
    prep: str = ""
    items: list[Item] = Field(min_length=1, max_length=40)
    photo_id: str | None = None


class FavoriteIn(BaseModel):
    title: str = Field(max_length=80)
    meal: str = "snack"
    items: list[Item] = Field(min_length=1, max_length=40)


class FavoriteUse(BaseModel):
    day: str
    meal: str | None = None


class Profile(BaseModel):
    sex: str = "w"
    age: float | None = None
    height_cm: float | None = None
    weight_kg: float | None = None
    activity: str = "leicht"
    goal: str = "halten"
    overrides: dict[str, float | None] = {}
    week_volleyball_h: float | None = Field(None, ge=0, le=60)
    week_kraft: int | None = Field(None, ge=0, le=21)


class WorkoutIn(BaseModel):
    day: str
    time: str = Field("", max_length=5)
    kind: str
    minutes: float = Field(gt=0, le=1440)
    rpe: int = Field(5, ge=1, le=10)
    note: str = Field("", max_length=300)
    description: str = Field("", max_length=200)  # nur bei "frei": was wurde gemacht
    met: float | None = Field(None, ge=1, le=25)  # bei "frei" aus Vorlage/vorheriger Schätzung


class TemplateIn(BaseModel):
    kind: str
    minutes: float = Field(gt=0, le=1440)
    rpe: int = Field(5, ge=1, le=10)
    note: str = Field("", max_length=300)
    title: str = Field("", max_length=80)
    met: float | None = Field(None, ge=1, le=25)


class TemplateUse(BaseModel):
    day: str
    time: str = Field("", max_length=5)


# ---------- API ----------
@app.get("/api/me")
def me(user=Depends(current_user)):
    return {"id": user["id"], "name": user["display"] or user["name"], "profile": user["profile"],
            **compute_targets(user["profile"]), "activities": list(ACTIVITY), "today": ha.today()}


@app.put("/api/me/profile")
def save_profile(p: Profile, user=Depends(current_user)):
    profile = p.model_dump()
    profile["overrides"] = {k: v for k, v in profile["overrides"].items() if v is not None}
    db.save_profile(user["id"], profile)
    _refresh_sensors(user)
    return {"profile": profile, **compute_targets(profile)}


@app.put("/api/me/activity")
def set_activity(body: dict, user=Depends(current_user)):
    # Schnellumstellung aus dem Sport-Reiter (z. B. auf "sitzend" = Alltag ohne Sport)
    if body.get("activity") not in ACTIVITY:
        raise HTTPException(400, "Unbekannte Aktivität")
    profile = {**user["profile"], "activity": body["activity"]}
    db.save_profile(user["id"], profile)
    _refresh_sensors(user)
    return {"profile": profile}


@app.post("/api/analyze")
async def analyze(
    user=Depends(current_user),
    photo: UploadFile | None = File(None),
    photo_id: str = Form(""),
    description: str = Form(""),
    prep: str = Form(""),
    plate: str = Form(""),
    correction: str = Form(""),
    previous: str = Form(""),
):
    image, pid = None, None
    if photo is not None and photo.filename:
        image = await photo.read()
        if len(image) > 8 * 1024 * 1024:
            raise HTTPException(413, "Foto ist zu groß")
        if not image.startswith(b"\xff\xd8"):
            raise HTTPException(400, "Bitte ein JPEG-Foto senden")
        pid = uuid.uuid4().hex
        (PHOTO_DIR / f"{pid}.jpg").write_bytes(image)
        db.add_photo(pid, user["id"])
    elif photo_id:
        if db.photo_owner(photo_id) != user["id"]:
            raise HTTPException(404, "Foto nicht gefunden")
        pid = photo_id
        image = (PHOTO_DIR / f"{pid}.jpg").read_bytes()

    description = description.strip()[:500]
    if not image and not description:
        raise HTTPException(400, "Bitte ein Foto machen oder das Essen beschreiben")
    try:
        result = await ai.analyze(image, "image/jpeg", description, prep, plate.strip()[:10],
                                  correction.strip()[:500], previous[:4000])
    except ai.AIError as e:
        raise HTTPException(502, str(e))
    return {**result, "photo_id": pid}


@app.get("/api/ai-check")
async def ai_check(user=Depends(current_user)):
    try:
        return await ai.check()
    except ai.AIError as e:
        raise HTTPException(502, str(e))


@app.get("/api/day")
def day(date: str, user=Depends(current_user)):
    d = _check_day(date)
    return {"date": d, "entries": db.entries_for_day(user["id"], d),
            "totals": db.day_totals(user["id"], d), "sport": db.sport_totals(user["id"], d), **_targets(user, d)}


@app.post("/api/entries")
def add_entry(e: EntryIn, user=Depends(current_user)):
    if e.photo_id and db.photo_owner(e.photo_id) != user["id"]:
        e.photo_id = None
    eid = db.add_entry(user["id"], _check_day(e.day), e.meal if e.meal in MEALS else "snack",
                       e.title.strip() or "Mahlzeit", e.description, e.prep,
                       [i.model_dump() for i in e.items], e.photo_id)
    _refresh_sensors(user)
    return db.get_entry(user["id"], eid)


@app.put("/api/entries/{eid}")
def update_entry(eid: int, e: EntryIn, user=Depends(current_user)):
    if not db.get_entry(user["id"], eid):
        raise HTTPException(404, "Eintrag nicht gefunden")
    db.update_entry(user["id"], eid, _check_day(e.day), e.meal if e.meal in MEALS else "snack",
                    e.title.strip() or "Mahlzeit", [i.model_dump() for i in e.items])
    _refresh_sensors(user)
    return db.get_entry(user["id"], eid)


@app.delete("/api/entries/{eid}")
def delete_entry(eid: int, user=Depends(current_user)):
    db.delete_entry(user["id"], eid)
    _refresh_sensors(user)
    return {"ok": True}


@app.get("/api/history")
def history(days: int = 30, end: str | None = None, user=Depends(current_user)):
    days = max(1, min(days, 366))
    end_d = dt.date.fromisoformat(_check_day(end)) if end else dt.date.fromisoformat(ha.today())
    start_d = end_d - dt.timedelta(days=days - 1)
    s, e = start_d.isoformat(), end_d.isoformat()
    # "sport" pro Tag: verbrannte kcal und Minuten; das Tagesziel ist an solchen Tagen base_kcal + sport.kcal
    return {"start": s, "end": e, "days": db.history(user["id"], s, e),
            "sport": db.sport_history(user["id"], s, e), **compute_targets(user["profile"])}


# ---------- Sport ----------
def _kind(kind: str) -> tuple:
    if kind not in sport.KINDS:
        raise HTTPException(400, "Unbekannte Sportart")
    return sport.KINDS[kind]


def _clock(t: str) -> str:
    try:
        return dt.time.fromisoformat(t).strftime("%H:%M") if t else ""
    except ValueError:
        raise HTTPException(400, "Ungültige Uhrzeit")


async def _workout_values(w: WorkoutIn, user: dict) -> dict:
    name, met, _group = _kind(w.kind)
    title, info = name, ""
    if w.kind == "frei":
        desc = w.description.strip()
        if w.met:
            met, title = w.met, desc or name
        else:
            if not desc:
                raise HTTPException(400, "Bitte kurz beschreiben, was du gemacht hast")
            try:
                est = await ai.estimate_met(desc)
            except ai.AIError as e:
                raise HTTPException(502, str(e))
            met, title, info = est["met"], est["title"], est["note"]
    return {"day": _check_day(w.day), "time": _clock(w.time), "kind": w.kind, "title": title[:80],
            "minutes": round(w.minutes), "rpe": w.rpe, "met": met, "note": w.note.strip(),
            "kcal": sport.kcal(met, w.minutes, w.rpe, sport.weight_of(user["profile"])), "info": info}


@app.get("/api/sport")
def sport_day(date: str, user=Depends(current_user)):
    d = _check_day(date)
    ws, we = sport.week_bounds(d)
    week = db.workouts_between(user["id"], ws, we)
    p = user["profile"]
    return {
        "date": d, "workouts": [w for w in week if w["day"] == d], "totals": db.sport_totals(user["id"], d),
        "week": {"start": ws, "end": we, **sport.week_stats(week, p)},
        "templates": db.templates(user["id"]),
        "kinds": {k: {"name": v[0], "met": v[1], "group": v[2]} for k, v in sport.KINDS.items()},
        "weight": sport.weight_of(p), "weight_set": bool(p.get("weight_kg")),
        "activity": p.get("activity", "leicht"),
    }


@app.post("/api/workouts")
async def add_workout(w: WorkoutIn, user=Depends(current_user)):
    v = await _workout_values(w, user)
    wid = db.add_workout(user["id"], v)
    _refresh_sensors(user)
    return {**db.get_workout(user["id"], wid), "info": v["info"]}


@app.put("/api/workouts/{wid}")
async def update_workout(wid: int, w: WorkoutIn, user=Depends(current_user)):
    old = db.get_workout(user["id"], wid)
    if not old:
        raise HTTPException(404, "Einheit nicht gefunden")
    if w.kind == "frei" and not w.met and old["kind"] == "frei" and w.description.strip() == old["title"]:
        w.met = old["met"]  # Beschreibung unverändert -> nicht neu schätzen
    v = await _workout_values(w, user)
    db.update_workout(user["id"], wid, v)
    _refresh_sensors(user)
    return db.get_workout(user["id"], wid)


@app.delete("/api/workouts/{wid}")
def delete_workout(wid: int, user=Depends(current_user)):
    db.delete_workout(user["id"], wid)
    _refresh_sensors(user)
    return {"ok": True}


@app.post("/api/workout-templates")
def add_template(t: TemplateIn, user=Depends(current_user)):
    name, met, _group = _kind(t.kind)
    if t.kind == "frei":
        if not t.met:
            raise HTTPException(400, "Sonstiges bitte erst eintragen, dann als Vorlage merken")
        met = t.met
    title = t.title.strip() or f"{name} {round(t.minutes)} min"
    tid = db.add_template(user["id"], {"title": title[:80], "kind": t.kind, "minutes": round(t.minutes),
                                       "rpe": t.rpe, "met": met, "note": t.note.strip()})
    return db.get_template(user["id"], tid)


@app.post("/api/workout-templates/{tid}/use")
def use_template(tid: int, body: TemplateUse, user=Depends(current_user)):
    t = db.get_template(user["id"], tid)
    if not t:
        raise HTTPException(404, "Vorlage nicht gefunden")
    v = {"day": _check_day(body.day), "time": _clock(body.time), "kind": t["kind"],
         "title": t["title"] if t["kind"] == "frei" else sport.KINDS.get(t["kind"], (t["title"],))[0],
         "minutes": t["minutes"], "rpe": t["rpe"], "met": t["met"], "note": t["note"] or "",
         "kcal": sport.kcal(t["met"], t["minutes"], t["rpe"], sport.weight_of(user["profile"]))}
    wid = db.add_workout(user["id"], v)
    _refresh_sensors(user)
    return db.get_workout(user["id"], wid)


@app.delete("/api/workout-templates/{tid}")
def delete_template(tid: int, user=Depends(current_user)):
    db.delete_template(user["id"], tid)
    return {"ok": True}


@app.get("/api/favorites")
def favorites(user=Depends(current_user)):
    return db.favorites(user["id"])


@app.post("/api/favorites")
def add_favorite(f: FavoriteIn, user=Depends(current_user)):
    fid = db.add_favorite(user["id"], f.title.strip() or "Favorit",
                          f.meal if f.meal in MEALS else "snack", [i.model_dump() for i in f.items])
    return db.get_favorite(user["id"], fid)


@app.post("/api/favorites/{fid}/use")
def use_favorite(fid: int, body: FavoriteUse, user=Depends(current_user)):
    f = db.get_favorite(user["id"], fid)
    if not f:
        raise HTTPException(404, "Favorit nicht gefunden")
    meal = body.meal if body.meal in MEALS else f["meal"]
    eid = db.add_entry(user["id"], _check_day(body.day), meal, f["title"], "", "", f["items"], None)
    _refresh_sensors(user)
    return db.get_entry(user["id"], eid)


@app.delete("/api/favorites/{fid}")
def delete_favorite(fid: int, user=Depends(current_user)):
    db.delete_favorite(user["id"], fid)
    return {"ok": True}


@app.get("/api/photos/{pid}")
def photo(pid: str, user=Depends(current_user)):
    if db.photo_owner(pid) != user["id"]:
        raise HTTPException(404)
    f = PHOTO_DIR / f"{pid}.jpg"
    if not f.exists():
        raise HTTPException(404)
    return FileResponse(f, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=31536000"})


@app.get("/api/export")
def export(format: str = "csv", user=Depends(current_user)):
    entries = db.all_entries(user["id"])
    stamp = ha.today()
    if format == "json":
        data = json.dumps({"user": user["display"] or user["name"], "profile": user["profile"],
                           "targets": compute_targets(user["profile"])["targets"],
                           "entries": [{k: v for k, v in e.items() if k not in ("user_id", "photo_id")}
                                       for e in entries]}, ensure_ascii=False, indent=1)
        return Response(data, media_type="application/json", headers={
            "Content-Disposition": f'attachment; filename="kalorien-{stamp}.json"'})
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";")
    w.writerow(["datum", "mahlzeit", "titel", "zubereitung", "kcal", "eiweiss_g", "kohlenhydrate_g",
                "fett_g", "ballaststoffe_g", "zucker_g", "bestandteile"])
    for e in entries:
        parts = ", ".join(f"{i['name']} {round(i['grams'])}g" for i in e["items"])
        w.writerow([e["day"], e["meal"], e["title"], e["prep"], *[round(e[n], 1) for n in db.NUTRIENTS], parts])
    return Response("﻿" + buf.getvalue(), media_type="text/csv; charset=utf-8", headers={
        "Content-Disposition": f'attachment; filename="kalorien-{stamp}.csv"'})


@app.get("/api/ha-dashboard")
def ha_dashboard(user=Depends(current_user)):
    # Alle Nutzer, die die App schon einmal geöffnet haben; der aktuelle zuerst
    users = sorted(db.all_users(), key=lambda u: (u["id"] != user["id"], (u["display"] or u["name"] or "").lower()))
    return Response(dashboard.build(users), media_type="text/plain; charset=utf-8")


@app.exception_handler(Exception)
async def unexpected_error(request: Request, exc: Exception):
    # Unerwartete Fehler: ins Protokoll schreiben und dem Nutzer einen lesbaren Grund zeigen
    log.exception("Unerwarteter Fehler bei %s %s", request.method, request.url.path)
    return JSONResponse({"detail": f"Interner Fehler: {type(exc).__name__}: {str(exc)[:200]}"}, status_code=500)


@app.exception_handler(HTTPException)
async def http_error(_req, exc: HTTPException):
    return JSONResponse({"detail": exc.detail}, status_code=exc.status_code)


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html", headers={"Cache-Control": "no-cache"})


app.mount("/static", StaticFiles(directory=STATIC), name="static")
