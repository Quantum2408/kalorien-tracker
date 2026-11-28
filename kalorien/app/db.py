import json
import sqlite3
import threading
import time

from .config import DB_PATH

NUTRIENTS = ["kcal", "protein", "carbs", "fat", "fiber", "sugar"]

_lock = threading.Lock()
_conn = sqlite3.connect(DB_PATH, check_same_thread=False)
_conn.row_factory = sqlite3.Row

_cols = ", ".join(f"{n} REAL NOT NULL DEFAULT 0" for n in NUTRIENTS)
_conn.executescript(
    f"""
CREATE TABLE IF NOT EXISTS users (
  id TEXT PRIMARY KEY, name TEXT, display TEXT,
  profile TEXT NOT NULL DEFAULT '{{}}', created REAL
);
CREATE TABLE IF NOT EXISTS photos (
  id TEXT PRIMARY KEY, user_id TEXT NOT NULL, created REAL
);
CREATE TABLE IF NOT EXISTS entries (
  id INTEGER PRIMARY KEY AUTOINCREMENT, user_id TEXT NOT NULL, day TEXT NOT NULL,
  meal TEXT, title TEXT, description TEXT, prep TEXT, items TEXT NOT NULL DEFAULT '[]',
  {_cols}, photo_id TEXT, created REAL
);
CREATE INDEX IF NOT EXISTS idx_entries_user_day ON entries(user_id, day);
CREATE TABLE IF NOT EXISTS favorites (
  id INTEGER PRIMARY KEY AUTOINCREMENT, user_id TEXT NOT NULL, title TEXT,
  meal TEXT, items TEXT NOT NULL DEFAULT '[]', {_cols}, created REAL
);
CREATE TABLE IF NOT EXISTS workouts (
  id INTEGER PRIMARY KEY AUTOINCREMENT, user_id TEXT NOT NULL, day TEXT NOT NULL, time TEXT,
  kind TEXT NOT NULL, title TEXT, minutes REAL NOT NULL, rpe INTEGER NOT NULL,
  met REAL NOT NULL, kcal REAL NOT NULL DEFAULT 0, note TEXT, created REAL
);
CREATE INDEX IF NOT EXISTS idx_workouts_user_day ON workouts(user_id, day);
CREATE TABLE IF NOT EXISTS workout_templates (
  id INTEGER PRIMARY KEY AUTOINCREMENT, user_id TEXT NOT NULL, title TEXT, kind TEXT NOT NULL,
  minutes REAL NOT NULL, rpe INTEGER NOT NULL, met REAL NOT NULL, note TEXT, created REAL
);
"""
)
_conn.commit()


def q(sql, args=(), one=False):
    with _lock:
        cur = _conn.execute(sql, args)
        rows = cur.fetchall()
        _conn.commit()
    rows = [dict(r) for r in rows]
    return (rows[0] if rows else None) if one else rows


def execute(sql, args=()):
    with _lock:
        cur = _conn.execute(sql, args)
        _conn.commit()
        return cur.lastrowid


def totals(items):
    return {n: round(sum(float(i.get(n) or 0) for i in items), 1) for n in NUTRIENTS}


# ---------- Users ----------
def upsert_user(uid, name, display):
    u = q("SELECT * FROM users WHERE id=?", (uid,), one=True)
    if not u:
        execute(
            "INSERT INTO users(id,name,display,profile,created) VALUES(?,?,?,?,?)",
            (uid, name, display, "{}", time.time()),
        )
    elif u["name"] != name or u["display"] != display:
        execute("UPDATE users SET name=?, display=? WHERE id=?", (name, display, uid))
    return get_user(uid)


def get_user(uid):
    u = q("SELECT * FROM users WHERE id=?", (uid,), one=True)
    if u:
        u["profile"] = json.loads(u["profile"] or "{}")
    return u


def all_users():
    return [get_user(r["id"]) for r in q("SELECT id FROM users")]


def save_profile(uid, profile):
    execute("UPDATE users SET profile=? WHERE id=?", (json.dumps(profile), uid))


# ---------- Entries ----------
def _decode(row):
    if row:
        row["items"] = json.loads(row["items"] or "[]")
    return row


def add_entry(uid, day, meal, title, description, prep, items, photo_id):
    t = totals(items)
    return execute(
        f"INSERT INTO entries(user_id,day,meal,title,description,prep,items,{','.join(NUTRIENTS)},photo_id,created)"
        f" VALUES(?,?,?,?,?,?,?,{','.join('?' * len(NUTRIENTS))},?,?)",
        (uid, day, meal, title, description, prep, json.dumps(items), *[t[n] for n in NUTRIENTS],
         photo_id, time.time()),
    )


def update_entry(uid, eid, day, meal, title, items):
    t = totals(items)
    execute(
        f"UPDATE entries SET day=?, meal=?, title=?, items=?, {', '.join(n + '=?' for n in NUTRIENTS)}"
        " WHERE id=? AND user_id=?",
        (day, meal, title, json.dumps(items), *[t[n] for n in NUTRIENTS], eid, uid),
    )


def get_entry(uid, eid):
    return _decode(q("SELECT * FROM entries WHERE id=? AND user_id=?", (eid, uid), one=True))


def entries_for_day(uid, day):
    return [_decode(r) for r in q(
        "SELECT * FROM entries WHERE user_id=? AND day=? ORDER BY created", (uid, day))]


def delete_entry(uid, eid):
    execute("DELETE FROM entries WHERE id=? AND user_id=?", (eid, uid))


def day_totals(uid, day):
    r = q(f"SELECT {', '.join(f'COALESCE(SUM({n}),0) AS {n}' for n in NUTRIENTS)} "
          "FROM entries WHERE user_id=? AND day=?", (uid, day), one=True)
    return {n: round(r[n], 1) for n in NUTRIENTS}


def history(uid, start, end):
    rows = q(f"SELECT day, COUNT(*) AS count, {', '.join(f'SUM({n}) AS {n}' for n in NUTRIENTS)} "
             "FROM entries WHERE user_id=? AND day BETWEEN ? AND ? GROUP BY day ORDER BY day",
             (uid, start, end))
    for r in rows:
        for n in NUTRIENTS:
            r[n] = round(r[n] or 0, 1)
    return rows


def all_entries(uid):
    return [_decode(r) for r in q(
        "SELECT * FROM entries WHERE user_id=? ORDER BY day, created", (uid,))]


# ---------- Favorites ----------
def add_favorite(uid, title, meal, items):
    t = totals(items)
    return execute(
        f"INSERT INTO favorites(user_id,title,meal,items,{','.join(NUTRIENTS)},created)"
        f" VALUES(?,?,?,?,{','.join('?' * len(NUTRIENTS))},?)",
        (uid, title, meal, json.dumps(items), *[t[n] for n in NUTRIENTS], time.time()),
    )


def favorites(uid):
    return [_decode(r) for r in q(
        "SELECT * FROM favorites WHERE user_id=? ORDER BY title COLLATE NOCASE", (uid,))]


def get_favorite(uid, fid):
    return _decode(q("SELECT * FROM favorites WHERE id=? AND user_id=?", (fid, uid), one=True))


def delete_favorite(uid, fid):
    execute("DELETE FROM favorites WHERE id=? AND user_id=?", (fid, uid))


# ---------- Sport ----------
_W_COLS = "day, time, kind, title, minutes, rpe, met, kcal, note"


def add_workout(uid, w: dict):
    return execute(
        f"INSERT INTO workouts(user_id, {_W_COLS}, created) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
        (uid, w["day"], w["time"], w["kind"], w["title"], w["minutes"], w["rpe"], w["met"], w["kcal"],
         w["note"], time.time()),
    )


def update_workout(uid, wid, w: dict):
    execute(
        "UPDATE workouts SET day=?, time=?, kind=?, title=?, minutes=?, rpe=?, met=?, kcal=?, note=?"
        " WHERE id=? AND user_id=?",
        (w["day"], w["time"], w["kind"], w["title"], w["minutes"], w["rpe"], w["met"], w["kcal"], w["note"],
         wid, uid),
    )


def get_workout(uid, wid):
    return q("SELECT * FROM workouts WHERE id=? AND user_id=?", (wid, uid), one=True)


def workouts_between(uid, start, end):
    return q("SELECT * FROM workouts WHERE user_id=? AND day BETWEEN ? AND ? ORDER BY day, time, created",
             (uid, start, end))


def delete_workout(uid, wid):
    execute("DELETE FROM workouts WHERE id=? AND user_id=?", (wid, uid))


def sport_totals(uid, day):
    r = q("SELECT COALESCE(SUM(kcal),0) AS kcal, COALESCE(SUM(minutes),0) AS minutes, COUNT(*) AS count "
          "FROM workouts WHERE user_id=? AND day=?", (uid, day), one=True)
    return {"kcal": round(r["kcal"]), "minutes": round(r["minutes"]), "count": r["count"]}


def sport_history(uid, start, end):
    rows = q("SELECT day, SUM(kcal) AS kcal, SUM(minutes) AS minutes FROM workouts "
             "WHERE user_id=? AND day BETWEEN ? AND ? GROUP BY day", (uid, start, end))
    return {r["day"]: {"kcal": round(r["kcal"] or 0), "minutes": round(r["minutes"] or 0)} for r in rows}


def add_template(uid, t: dict):
    return execute(
        "INSERT INTO workout_templates(user_id,title,kind,minutes,rpe,met,note,created) VALUES(?,?,?,?,?,?,?,?)",
        (uid, t["title"], t["kind"], t["minutes"], t["rpe"], t["met"], t["note"], time.time()),
    )


def templates(uid):
    return q("SELECT * FROM workout_templates WHERE user_id=? ORDER BY title COLLATE NOCASE", (uid,))


def get_template(uid, tid):
    return q("SELECT * FROM workout_templates WHERE id=? AND user_id=?", (tid, uid), one=True)


def delete_template(uid, tid):
    execute("DELETE FROM workout_templates WHERE id=? AND user_id=?", (tid, uid))


# ---------- Photos ----------
def add_photo(pid, uid):
    execute("INSERT INTO photos(id,user_id,created) VALUES(?,?,?)", (pid, uid, time.time()))


def photo_owner(pid):
    r = q("SELECT user_id FROM photos WHERE id=?", (pid,), one=True)
    return r["user_id"] if r else None


def orphan_photos(older_than_s=86400):
    return [r["id"] for r in q(
        "SELECT id FROM photos WHERE created < ? AND id NOT IN "
        "(SELECT photo_id FROM entries WHERE photo_id IS NOT NULL)",
        (time.time() - older_than_s,))]


def delete_photo_row(pid):
    execute("DELETE FROM photos WHERE id=?", (pid,))
