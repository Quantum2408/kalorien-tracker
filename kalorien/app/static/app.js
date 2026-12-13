"use strict";

const NUTR = [
  ["kcal", "Kalorien", "kcal"], ["protein", "Eiweiß", "g"], ["carbs", "Kohlenhydrate", "g"],
  ["fat", "Fett", "g"], ["fiber", "Ballaststoffe", "g"], ["sugar", "Zucker", "g"],
];
const MEALS = { fruehstueck: "Frühstück", mittag: "Mittagessen", abend: "Abendessen", snack: "Snacks" };
const MEAL_ICON = { fruehstueck: "☕", mittag: "🍝", abend: "🍲", snack: "🍎" };
const PREPS = { selbst: "Selbst gekocht", fertig: "Fertigware", restaurant: "Restaurant" };
const PLATES = { "": "egal", "20": "klein ~20 cm", "26": "normal ~26 cm", "30": "groß ~30 cm" };
const ACT = { sitzend: "Alltag ohne Sport (empfohlen)", leicht: "Leicht aktiv (1–3× Sport/Woche)", mittel: "Mittel (3–5× Sport/Woche)", aktiv: "Aktiv (täglich Sport / körperl. Arbeit)", sehr_aktiv: "Sehr aktiv (Leistungssport)" };
const GOALS = { abnehmen: "Abnehmen", halten: "Gewicht halten", zunehmen: "Zunehmen / Muskelaufbau" };

const $ = (s, el = document) => el.querySelector(s);
const view = $("#view");
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const r0 = (n) => Math.round(n || 0);
const r1 = (n) => Math.round((n || 0) * 10) / 10;

async function api(path, opts = {}) {
  const r = await fetch("api/" + path, opts);
  if (!r.ok) {
    let msg = `${r.status} ${r.statusText}`;
    try { msg = (await r.json()).detail || msg; } catch (_) { /* leer */ }
    if (typeof msg !== "string") msg = "Eingabe ungültig";
    throw new Error(msg);
  }
  return (r.headers.get("content-type") || "").includes("json") ? r.json() : r;
}
const send = (path, body, method = "POST") =>
  api(path, { method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });

function toast(msg, err = false) {
  const t = $("#toast");
  t.textContent = msg; t.className = "toast" + (err ? " err" : ""); t.hidden = false;
  clearTimeout(toast.h); toast.h = setTimeout(() => (t.hidden = true), err ? 5000 : 2500);
}

function localDay(d = new Date()) {
  const z = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${z(d.getMonth() + 1)}-${z(d.getDate())}`;
}
function shiftDay(day, n) { const d = new Date(day + "T12:00:00"); d.setDate(d.getDate() + n); return localDay(d); }
function prettyDay(day) {
  const t = localDay();
  if (day === t) return "Heute";
  if (day === shiftDay(t, -1)) return "Gestern";
  return new Date(day + "T12:00:00").toLocaleDateString("de-DE", { weekday: "short", day: "numeric", month: "short" });
}
function mealNow() { return mealAt(new Date()); }
function mealAt(d) {
  const h = d.getHours() + d.getMinutes() / 60;
  if (h < 10.5) return "fruehstueck";
  if (h < 14.5) return "mittag";
  if (h < 17.5) return "snack";
  return "abend";
}
const sumItems = (items) => Object.fromEntries(NUTR.map(([k]) => [k, items.reduce((s, i) => s + (+i[k] || 0), 0)]));

const state = { me: null, day: localDay(), tab: "today", draft: null, favs: [] };

// ---------------- Navigation ----------------
document.querySelectorAll("#tabs button").forEach((b) =>
  b.addEventListener("click", () => go(b.dataset.tab)));

function go(tab) {
  state.tab = tab;
  document.querySelectorAll("#tabs button").forEach((b) => b.classList.toggle("active", b.dataset.tab === tab));
  window.scrollTo(0, 0);
  ({ today: renderToday, add: renderAdd, sport: renderSport, history: renderHistory, profile: renderProfile })[tab]();
}

// ---------------- Heute ----------------
function ring(value, goal) {
  const pct = goal ? Math.min(value / goal, 1) : 0;
  const R = 52, C = 2 * Math.PI * R;
  const over = value > goal;
  return `<div class="ring"><svg width="118" height="118" viewBox="0 0 118 118">
    <circle cx="59" cy="59" r="${R}" fill="none" stroke="var(--line)" stroke-width="10"/>
    <circle cx="59" cy="59" r="${R}" fill="none" stroke="var(${over ? "--warn" : "--kcal"})" stroke-width="10"
      stroke-linecap="round" stroke-dasharray="${C}" stroke-dashoffset="${C * (1 - pct)}"/></svg>
    <div class="inner"><div class="big ${over ? "over" : ""}">${r0(Math.abs(goal - value))}</div>
    <div class="small muted">${over ? "kcal zu viel" : "kcal übrig"}</div></div></div>`;
}
function bar(key, label, value, goal, unit) {
  const pct = goal ? Math.min(100, (value / goal) * 100) : 0;
  const warnOver = key === "sugar" && value > goal;
  return `<div class="bar"><div class="lbl"><span>${label}</span>
    <span class="${warnOver ? "over" : "muted"}">${r0(value)} / ${goal} ${unit}</span></div>
    <div class="track"><div class="fill" style="width:${pct}%;background:var(--${warnOver ? "warn" : key})"></div></div></div>`;
}

async function renderToday() {
  view.innerHTML = `<div class="spinner"></div>`;
  let d;
  try { d = await api("day?date=" + state.day); } catch (e) { view.innerHTML = `<div class="card">${esc(e.message)}</div>`; return; }
  if (state.tab !== "today") return;
  const t = d.totals, g = d.targets;
  const groups = {};
  d.entries.forEach((e) => (groups[e.meal] ||= []).push(e));

  view.innerHTML = `
    <div class="daynav">
      <button class="iconbtn" id="prev" aria-label="Vorheriger Tag">‹</button>
      <div class="d">${prettyDay(state.day)}</div>
      <button class="iconbtn" id="next" aria-label="Nächster Tag" ${state.day >= localDay() ? "disabled" : ""}>›</button>
    </div>
    <div class="card">
      <div class="hero">${ring(t.kcal, g.kcal)}
        <div class="bars">
          <div class="small muted"><b style="color:var(--text);font-size:16px">${r0(t.kcal)}</b> von ${g.kcal} kcal
            ${d.sport_kcal ? `<span class="sportplus" id="toSport">inkl. +${d.sport_kcal} Sport</span>` : ""}</div>
          ${bar("protein", "Eiweiß", t.protein, g.protein, "g")}
          ${bar("carbs", "Kohlenhydrate", t.carbs, g.carbs, "g")}
          ${bar("fat", "Fett", t.fat, g.fat, "g")}
        </div></div>
      <div class="bars" style="margin-top:12px;grid-template-columns:1fr 1fr;gap:12px">
        ${bar("fiber", "Ballaststoffe", t.fiber, g.fiber, "g")}
        ${bar("sugar", "Zucker", t.sugar, g.sugar, "g")}
      </div>
    </div>
    ${d.entries.length ? "" : `<div class="card center muted">Noch nichts eingetragen.<br><br>
      <button class="btn primary" id="first">+ Mahlzeit erfassen</button></div>`}
    ${Object.keys(MEALS).filter((m) => groups[m]).map((m) => `
      <div class="card">
        <div class="mealhead"><span>${MEALS[m]}</span><span class="muted">${r0(sumItems(groups[m]).kcal)} kcal</span></div>
        ${groups[m].map((e) => `
          <div class="entry" data-id="${e.id}">
            ${e.photo_id ? `<img class="thumb" src="api/photos/${e.photo_id}" alt="" loading="lazy">` : `<div class="thumb">${MEAL_ICON[m]}</div>`}
            <div class="grow" data-act="edit">
              <div class="t">${esc(e.title)}</div>
              <div class="small muted">${r0(e.protein)} g E · ${r0(e.carbs)} g KH · ${r0(e.fat)} g F</div>
            </div>
            <div class="k">${r0(e.kcal)}</div>
            <button class="iconbtn" data-act="menu" aria-label="Optionen">⋮</button>
          </div>`).join("")}
      </div>`).join("")}`;

  $("#prev").onclick = () => { state.day = shiftDay(state.day, -1); renderToday(); };
  $("#next").onclick = () => { state.day = shiftDay(state.day, 1); renderToday(); };
  $("#first")?.addEventListener("click", () => go("add"));
  $("#toSport")?.addEventListener("click", () => go("sport"));
  view.querySelectorAll(".entry").forEach((row) => {
    const e = d.entries.find((x) => x.id == row.dataset.id);
    row.querySelector('[data-act="edit"]').onclick = () => openEditor(e);
    row.querySelector('[data-act="menu"]').onclick = () => entryMenu(e);
  });
}

function sheet(title, actions) {
  // eigenes Auswahlmenü (Browser-Dialoge gehen in der HA-App nicht zuverlässig)
  return new Promise((resolve) => {
    const bg = document.createElement("div");
    bg.className = "sheet-bg";
    bg.innerHTML = `<div class="sheet" role="dialog"><div class="sheet-title">${esc(title)}</div>
      ${actions.map((a, i) => `<button class="sheet-btn ${a.danger ? "danger" : ""}" data-i="${i}">${a.label}</button>`).join("")}
      <button class="sheet-btn cancel" data-i="-1">Abbrechen</button></div>`;
    const close = (v) => { bg.remove(); resolve(v); };
    bg.addEventListener("click", (ev) => {
      if (ev.target === bg) return close(null);
      const b = ev.target.closest("[data-i]");
      if (b) close(+b.dataset.i < 0 ? null : actions[+b.dataset.i].value);
    });
    document.body.appendChild(bg);
  });
}
const ask = async (msg, yes = "Ja", danger = false) => (await sheet(msg, [{ label: yes, value: true, danger }])) === true;

async function entryMenu(e) {
  const choice = await sheet(`${e.title} · ${r0(e.kcal)} kcal`, [
    { label: "✎ Bearbeiten", value: "edit" },
    { label: "⭐ Als Favorit speichern", value: "fav" },
    { label: "↻ Heute nochmal essen", value: "again" },
    { label: "🗑 Löschen", value: "del", danger: true },
  ]);
  try {
    if (choice === "edit") openEditor(e);
    if (choice === "fav") {
      const f = await send("favorites", { title: e.title, meal: e.meal, items: e.items });
      state.favs.push(f); toast("⭐ Als Favorit gespeichert");
    }
    if (choice === "again") {
      await send("entries", { day: localDay(), meal: mealNow(), title: e.title, items: e.items, photo_id: e.photo_id });
      toast("Eingetragen"); state.day = localDay(); renderToday();
    }
    if (choice === "del" && await ask("Eintrag wirklich löschen?", "Löschen", true)) {
      await api("entries/" + e.id, { method: "DELETE" }); toast("Gelöscht"); renderToday();
    }
  } catch (x) { toast(x.message, true); }
}

function openEditor(e) {
  state.draft = {
    editId: e.id, photoId: e.photo_id, preview: e.photo_id ? "api/photos/" + e.photo_id : null,
    description: e.description || "", prep: e.prep || "", plate: "", meal: e.meal, day: e.day,
    result: { dish: e.title, items: e.items.map((i) => ({ ...i, base: { ...i } })), confidence: null, note: "" },
  };
  go("add");
}

// ---------------- Erfassen ----------------
function newDraft() {
  return { photo: null, preview: null, photoId: null, description: "", prep: "selbst", plate: "",
           meal: mealNow(), day: state.day, result: null, busy: false };
}

async function resizeImage(file, max = 1280) {
  const url = URL.createObjectURL(file);
  try {
    const img = await new Promise((res, rej) => { const i = new Image(); i.onload = () => res(i); i.onerror = rej; i.src = url; });
    const s = Math.min(1, max / Math.max(img.width, img.height));
    const c = document.createElement("canvas");
    c.width = Math.round(img.width * s); c.height = Math.round(img.height * s);
    c.getContext("2d").drawImage(img, 0, 0, c.width, c.height);
    return await new Promise((res) => c.toBlob(res, "image/jpeg", 0.82));
  } finally { URL.revokeObjectURL(url); }
}

// Aufnahmezeit aus den EXIF-Daten eines JPEG lesen (DateTimeOriginal, sonst DateTime)
async function exifDate(file) {
  try {
    const v = new DataView(await file.slice(0, 256 * 1024).arrayBuffer());
    if (v.getUint16(0) !== 0xffd8) return null;
    let off = 2;
    while (off + 4 < v.byteLength) {
      const marker = v.getUint16(off), len = v.getUint16(off + 2);
      if (marker === 0xffe1 && v.getUint32(off + 4) === 0x45786966) { // "Exif"
        const t = off + 10, le = v.getUint16(t) === 0x4949;
        const u16 = (o) => v.getUint16(t + o, le), u32 = (o) => v.getUint32(t + o, le);
        const readIfd = (o) => {
          const tags = {}, n = u16(o);
          for (let i = 0; i < n; i++) { const e = o + 2 + i * 12; tags[u16(e)] = e; }
          return tags;
        };
        const str = (e) => {
          const cnt = u32(e + 4), pos = cnt > 4 ? u32(e + 8) : e + 8;
          let r = ""; for (let i = 0; i < cnt - 1; i++) r += String.fromCharCode(v.getUint8(t + pos + i));
          return r;
        };
        const ifd0 = readIfd(u32(4));
        let raw = null;
        if (ifd0[0x8769]) { const ex = readIfd(u32(ifd0[0x8769] + 8)); if (ex[0x9003]) raw = str(ex[0x9003]); }
        if (!raw && ifd0[0x0132]) raw = str(ifd0[0x0132]);
        const m = raw && raw.match(/^(\d{4}):(\d{2}):(\d{2}) (\d{2}):(\d{2})/);
        return m ? new Date(+m[1], +m[2] - 1, +m[3], +m[4], +m[5]) : null;
      }
      if ((marker & 0xff00) !== 0xff00 || marker === 0xffda) break;
      off += 2 + len;
    }
  } catch (_) { /* keine EXIF-Daten */ }
  return null;
}

async function photoTime(file) {
  const now = Date.now();
  const ok = (d) => d && !isNaN(d) && d.getTime() <= now + 5 * 60e3 && d.getTime() > now - 60 * 86400e3;
  const ex = await exifDate(file);
  if (ok(ex)) return ex;
  const lm = file.lastModified ? new Date(file.lastModified) : null;
  return ok(lm) ? lm : null;
}

for (const id of ["camInput", "galInput"]) {
  $("#" + id).addEventListener("change", async (ev) => {
    const f = ev.target.files[0]; ev.target.value = "";
    if (!f) return;
    try {
      const [blob, taken] = await Promise.all([resizeImage(f), id === "galInput" ? photoTime(f) : null]);
      const dr = state.draft ||= newDraft();
      if (dr.preview?.startsWith("blob:")) URL.revokeObjectURL(dr.preview);
      Object.assign(dr, { photo: blob, preview: URL.createObjectURL(blob), photoId: null, result: null, takenAt: null });
      // Älteres Foto aus der Galerie: Tag und Mahlzeit nach Aufnahmezeit setzen
      if (taken && Date.now() - taken.getTime() > 45 * 60e3) {
        Object.assign(dr, { day: localDay(taken), meal: mealAt(taken), takenAt: taken });
      }
      renderAdd();
    } catch (_) { toast("Foto konnte nicht gelesen werden", true); }
  });
}

function takenLabel(d) {
  return `${prettyDay(localDay(d))}, ${d.toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit" })} Uhr`;
}

async function renderAdd() {
  const dr = state.draft ||= newDraft();
  if (!state.favs.length && !renderAdd.loaded) {
    renderAdd.loaded = true;
    api("favorites").then((f) => { state.favs = f; if (state.tab === "add" && !state.draft?.result) renderAdd(); }).catch(() => {});
  }
  const chips = (obj, cur, name) => Object.entries(obj).map(([k, v]) =>
    `<button class="chip ${cur === k ? "on" : ""}" data-${name}="${k}">${v}</button>`).join("");

  view.innerHTML = `
    ${dr.editId ? `<div class="row spread" style="margin:4px 0 10px"><b>Eintrag bearbeiten</b>
       <button class="btn small" id="cancelEdit">Abbrechen</button></div>` : ""}
    ${!dr.editId && state.favs.length && !dr.result ? `<h2>Schnell eintragen</h2>
      <div class="chips" style="margin-bottom:6px">${state.favs.map((f) =>
        `<button class="chip" data-fav="${f.id}">⭐ ${esc(f.title)} <span class="muted">${r0(f.kcal)}</span></button>`).join("")}</div>` : ""}

    ${dr.editId ? "" : `
    <h2>Foto</h2>
    ${dr.preview ? `<div class="photo-drop" id="shoot">
        <img src="${dr.preview}" alt="Foto der Mahlzeit"><button class="photo-x" id="rmPhoto" aria-label="Foto entfernen">×</button>
      </div>
      ${dr.takenAt ? `<div class="taken">🕒 Aufgenommen: ${takenLabel(dr.takenAt)}<br>→ wird eingetragen als <b>${MEALS[dr.meal]} (${prettyDay(dr.day)})</b>, unten änderbar</div>` : ""}`
    : `<div class="photo-pick">
        <button class="pick" id="shoot"><span class="big">📷</span><b>Kamera</b><span class="small muted">jetzt fotografieren</span></button>
        <button class="pick" id="gallery"><span class="big">🖼️</span><b>Aus Galerie</b><span class="small muted">älteres Foto wählen</span></button>
      </div>
      <p class="small muted center" style="margin:6px 0 0">Foto ist optional – eine Beschreibung reicht auch.</p>`}

    <label class="f" for="desc">Was ist das? <span class="small">(je genauer, desto besser)</span></label>
    <textarea id="desc" placeholder="z. B. Nudeln mit Tomatensoße und Parmesan">${esc(dr.description)}</textarea>

    <label class="f">Zubereitung</label>
    <div class="chips">${chips(PREPS, dr.prep, "prep")}</div>
    ${dr.preview ? `<label class="f">Tellergröße</label><div class="chips">${chips(PLATES, dr.plate, "plate")}</div>` : ""}

    <div style="margin-top:16px">
      <button class="btn primary block" id="analyze" ${dr.busy ? "disabled" : ""}>${dr.result ? "↻ Neu schätzen" : "✨ Schätzen"}</button>
    </div>
    ${dr.busy ? `<div class="spinner"></div><p class="center muted small">KI schaut sich das an …</p>` : ""}
    ${!dr.result && !dr.busy ? `<div class="center" style="margin-top:8px"><button class="btn ghost small" id="manual">Ohne KI selbst eintragen</button></div>` : ""}
    `}
    <div id="result"></div>`;

  view.querySelectorAll("[data-prep]").forEach((b) => (b.onclick = () => { dr.prep = b.dataset.prep; renderAdd(); }));
  view.querySelectorAll("[data-plate]").forEach((b) => (b.onclick = () => { dr.plate = b.dataset.plate; renderAdd(); }));
  view.querySelectorAll("[data-fav]").forEach((b) => (b.onclick = () => useFav(+b.dataset.fav)));
  $("#desc")?.addEventListener("input", (e) => (dr.description = e.target.value));
  $("#shoot")?.addEventListener("click", (e) => { if (e.target.id !== "rmPhoto") $(dr.preview ? "#galInput" : "#camInput").click(); });
  $("#gallery")?.addEventListener("click", () => $("#galInput").click());
  $("#rmPhoto")?.addEventListener("click", () => {
    if (dr.takenAt) Object.assign(dr, { day: state.day, meal: mealNow() });
    Object.assign(dr, { photo: null, preview: null, photoId: null, takenAt: null }); renderAdd();
  });
  $("#analyze")?.addEventListener("click", () => analyze());
  $("#manual")?.addEventListener("click", () => {
    dr.result = { dish: dr.description || "", items: [], confidence: null, note: "" };
    addManualItem(); renderAdd();
  });
  $("#cancelEdit")?.addEventListener("click", () => { state.draft = null; go("today"); });
  if (dr.result) renderResult();
}

async function useFav(id) {
  const f = state.favs.find((x) => x.id === id);
  if (!f || !(await ask(`„${f.title}“ (${r0(f.kcal)} kcal) für ${prettyDay(state.day)} eintragen?`, "Eintragen"))) return;
  try {
    await send(`favorites/${id}/use`, { day: state.day, meal: mealNow() });
    toast("Eingetragen"); go("today");
  } catch (e) { toast(e.message, true); }
}

async function analyze(correction = "") {
  const dr = state.draft;
  if (!dr.photo && !dr.photoId && !dr.description.trim()) { toast("Bitte Foto machen oder kurz beschreiben", true); return; }
  dr.busy = true; renderAdd();
  const fd = new FormData();
  if (dr.photo && !dr.photoId) fd.append("photo", dr.photo, "essen.jpg");
  if (dr.photoId) fd.append("photo_id", dr.photoId);
  fd.append("description", dr.description);
  fd.append("prep", dr.prep);
  fd.append("plate", dr.plate);
  if (correction) {
    fd.append("correction", correction);
    if (dr.result) fd.append("previous", JSON.stringify(dr.result.items.map(({ base, ...i }) => i)));
  }
  try {
    const res = await api("analyze", { method: "POST", body: fd });
    dr.photoId = res.photo_id;
    res.items.forEach((i) => (i.base = { ...i }));
    dr.result = res;
    if (!res.items.length) toast(res.note || "Kein Essen erkannt", true);
  } catch (e) { toast(e.message, true); }
  dr.busy = false;
  if (state.tab === "add") renderAdd();
}

function scaleItem(it, grams) {
  grams = Math.max(0, Math.round(grams));
  const b = it.base;
  const f = b.grams > 0 ? grams / b.grams : 0;
  NUTR.forEach(([k]) => (it[k] = r1(b[k] * f)));
  it.grams = grams;
}

function addManualItem() {
  const it = { name: "", grams: 100, kcal: 0, protein: 0, carbs: 0, fat: 0, fiber: 0, sugar: 0, manual: true };
  it.base = { ...it };
  state.draft.result.items.push(it);
}

function renderResult() {
  const dr = state.draft, res = dr.result, box = $("#result");
  const tot = sumItems(res.items);
  box.innerHTML = `
    <h2>Ergebnis</h2>
    <div class="card">
      <div class="row spread" style="margin-bottom:6px">
        <input type="text" id="dish" value="${esc(res.dish)}" placeholder="Name der Mahlzeit" style="font-weight:700">
      </div>
      ${res.confidence ? `<span class="badge ${res.confidence}">Sicherheit: ${res.confidence}</span>` : ""}
      ${res.note ? `<div class="note">${esc(res.note)}</div>` : ""}
      <div class="tot" style="margin:14px 0 6px">
        <div><div class="v">${r0(tot.kcal)}</div><div class="n">kcal</div></div>
        <div><div class="v">${r0(tot.protein)} g</div><div class="n">Eiweiß</div></div>
        <div><div class="v">${r0(tot.carbs)} g</div><div class="n">Kohlenh.</div></div>
        <div><div class="v">${r0(tot.fat)} g</div><div class="n">Fett</div></div>
        <div><div class="v">${r0(tot.fiber)} g</div><div class="n">Ballastst.</div></div>
        <div><div class="v">${r0(tot.sugar)} g</div><div class="n">Zucker</div></div>
      </div>
      <div class="row" style="justify-content:center;margin:10px 0 4px">
        <span class="small muted">Ganze Portion:</span>
        <button class="btn small" data-all="0.8">kleiner</button>
        <button class="btn small" data-all="1.25">größer</button>
      </div>
    </div>

    <div class="card">
      ${res.items.map((it, idx) => `
        <div class="item" data-idx="${idx}">
          <div class="row">
            <input class="name grow" type="text" value="${esc(it.name)}" placeholder="Bezeichnung" data-f="name">
            <div class="stepper">
              <button data-step="-1" aria-label="weniger">−</button>
              <input type="number" inputmode="numeric" value="${r0(it.grams)}" data-f="grams" aria-label="Gramm">
              <button data-step="1" aria-label="mehr">+</button>
            </div>
            <button class="iconbtn" data-rm aria-label="Entfernen">×</button>
          </div>
          ${it.manual ? `<div class="fgrid small">${NUTR.map(([k, l, u]) => `
              <div><label class="f">${l} (${u})</label><input type="number" inputmode="decimal" value="${it[k] || ""}" data-n="${k}"></div>`).join("")}</div>`
            : `<div class="macros">${r0(it.kcal)} kcal · ${r1(it.protein)} g E · ${r1(it.carbs)} g KH · ${r1(it.fat)} g F</div>`}
        </div>`).join("")}
      <button class="btn small" id="addItem" style="margin-top:8px">+ Bestandteil</button>
    </div>

    ${dr.editId ? "" : `
    <div class="card">
      <label class="f" for="corr" style="margin-top:0">Stimmt was nicht? Sag es der KI:</label>
      <div class="row"><input type="text" id="corr" class="grow" placeholder="z. B. es waren 3 Eier, ohne Butter">
        <button class="btn" id="sendCorr">↻</button></div>
    </div>`}

    <div class="card">
      <label class="f" style="margin-top:0">Mahlzeit</label>
      <div class="chips">${Object.entries(MEALS).map(([k, v]) => `<button class="chip ${dr.meal === k ? "on" : ""}" data-meal="${k}">${v}</button>`).join("")}</div>
      <label class="f" for="day">Tag</label>
      <input type="date" id="day" value="${dr.day}" max="${localDay()}" style="width:100%;border:1px solid var(--line);background:var(--card);border-radius:12px;padding:10px">
    </div>
    <button class="btn primary block" id="save">${dr.editId ? "Änderungen speichern" : "✓ Eintragen"}</button>
    <div class="row" style="justify-content:center;margin-top:10px">
      <button class="btn ghost small" id="saveFav">⭐ Auch als Favorit merken</button>
      ${dr.editId ? `` : `<button class="btn ghost small" id="discard">Verwerfen</button>`}
    </div>`;

  $("#dish").oninput = (e) => (res.dish = e.target.value);
  box.querySelectorAll("[data-all]").forEach((b) => (b.onclick = () => {
    res.items.forEach((it) => (it.manual ? scaleManual(it, it.grams * +b.dataset.all) : scaleItem(it, it.grams * +b.dataset.all)));
    renderResult();
  }));
  box.querySelectorAll(".item").forEach((row) => {
    const it = res.items[+row.dataset.idx];
    const gIn = row.querySelector('[data-f="grams"]');
    row.querySelector('[data-f="name"]').oninput = (e) => (it.name = e.target.value);
    gIn.onchange = () => { (it.manual ? scaleManual : scaleItem)(it, +gIn.value || 0); renderResult(); };
    row.querySelectorAll("[data-step]").forEach((b) => (b.onclick = () => {
      const step = it.grams >= 100 ? 25 : 10;
      (it.manual ? scaleManual : scaleItem)(it, Math.max(0, it.grams + step * +b.dataset.step));
      renderResult();
    }));
    row.querySelector("[data-rm]").onclick = () => { res.items.splice(+row.dataset.idx, 1); renderResult(); };
    row.querySelectorAll("[data-n]").forEach((inp) => (inp.onchange = () => {
      it[inp.dataset.n] = Math.max(0, +inp.value || 0); it.base = { ...it, base: undefined }; renderResult();
    }));
  });
  $("#addItem").onclick = () => { addManualItem(); renderResult(); };
  box.querySelectorAll("[data-meal]").forEach((b) => (b.onclick = () => { dr.meal = b.dataset.meal; renderResult(); }));
  $("#day").onchange = (e) => (dr.day = e.target.value || localDay());
  $("#sendCorr")?.addEventListener("click", () => {
    const c = $("#corr").value.trim();
    if (c) analyze(c); else toast("Bitte kurz beschreiben, was nicht stimmt", true);
  });
  $("#save").onclick = saveDraft;
  $("#saveFav").onclick = async () => {
    const items = cleanItems();
    if (!items) return;
    try {
      const f = await send("favorites", { title: res.dish || "Favorit", meal: dr.meal, items });
      state.favs.push(f); toast("⭐ Favorit gespeichert");
    } catch (e) { toast(e.message, true); }
  };
  $("#discard")?.addEventListener("click", async () => { if (await ask("Schätzung verwerfen?", "Verwerfen", true)) { state.draft = null; renderAdd(); } });
}

function scaleManual(it, grams) {
  // manuelle Bestandteile: Werte proportional mitskalieren
  it.base = it.base && it.base.grams ? it.base : { ...it, grams: it.grams || 100 };
  scaleItem(it, grams);
}

function cleanItems() {
  const items = state.draft.result.items
    .filter((i) => i.name.trim() || i.kcal > 0)
    .map((i) => ({ name: (i.name.trim() || "Sonstiges").slice(0, 80), grams: r1(i.grams),
      ...Object.fromEntries(NUTR.map(([k]) => [k, r1(i[k])])) }));
  if (!items.length) { toast("Mindestens ein Bestandteil nötig", true); return null; }
  return items;
}

async function saveDraft() {
  const dr = state.draft, items = cleanItems();
  if (!items) return;
  const body = { day: dr.day, meal: dr.meal, title: dr.result.dish || items[0].name, description: dr.description,
                 prep: dr.prep, items, photo_id: dr.photoId };
  $("#save").disabled = true;
  try {
    if (dr.editId) await send("entries/" + dr.editId, body, "PUT");
    else await send("entries", body);
    toast(dr.editId ? "Gespeichert" : "✓ Eingetragen");
    state.day = dr.day;
    if (dr.preview?.startsWith("blob:")) URL.revokeObjectURL(dr.preview);
    state.draft = null;
    go("today");
  } catch (e) { toast(e.message, true); $("#save").disabled = false; }
}

// ---------------- Sport ----------------
const KIND_ICON = { vb_hobby: "🏐", vb_leistung: "🏐", vb_spiel: "🏆", kraft: "🏋", athletik: "⚡", frei: "🏃" };
const KIND_SHORT = { vb_hobby: "Hobbytraining", vb_leistung: "Leistungstraining", vb_spiel: "Spiel/Turnier",
                     kraft: "Kraft (Gym)", athletik: "Athletik/Sprung", frei: "Sonstiges" };
// Schnellwahl Dauer: ein Tipp, kein Rechnen
const DURATIONS = [[30, "½ Std"], [60, "1 Std"], [90, "1½ Std"], [120, "2 Std"], [150, "2½ Std"], [180, "3 Std"]];
const fmtHours = (m) => { const h = Math.floor(m / 60), r = m % 60; return `${h} Std${r ? ` ${r} min` : ""}`; };
const RPE_TXT = ["", "sehr leicht", "sehr leicht", "leicht", "leicht", "mittel", "mittel", "hart", "hart", "sehr hart", "maximal"];

function nowTime() { const d = new Date(); return `${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`; }
function newWorkout() {
  const last = newWorkout.lastKind || "vb_leistung";
  return { kind: last, minutes: last.startsWith("vb") ? 120 : 60, rpe: 6, day: state.day,
           time: state.day === localDay() ? nowTime() : "18:00", note: "", description: "", met: null };
}
// gleiche Formel wie im Backend (sport.py): (MET * (0.6 + 0.08*RPE) - 1) * kg * h
const sportKcal = (met, min, rpe, kg) => Math.max(0, Math.round((met * (0.6 + 0.08 * rpe) - 1) * kg * min / 60));

function progress(label, value, goal, unit, color = "--accent") {
  if (!goal) return `<div class="bar"><div class="lbl"><span>${label}</span><span class="muted">${value} ${unit}</span></div></div>`;
  const pct = Math.min(100, (value / goal) * 100);
  return `<div class="bar"><div class="lbl"><span>${label}</span>
    <span class="${value >= goal ? "ok" : "muted"}">${value} / ${goal} ${unit}${value >= goal ? " ✓" : ""}</span></div>
    <div class="track"><div class="fill" style="width:${pct}%;background:var(${color})"></div></div></div>`;
}

async function renderSport() {
  // lädt die Daten des Tages; Eingaben im Formular zeichnen danach nur mit drawSport() neu (kein Springen)
  if (!state.workout) state.workout = newWorkout();
  if (!state.workout.editId) state.workout.day = state.day;
  view.innerHTML = `<div class="spinner"></div>`;
  let s;
  try { s = await api("sport?date=" + state.day); } catch (e) { view.innerHTML = `<div class="card">${esc(e.message)}</div>`; return; }
  if (state.tab !== "sport") return;
  state.sport = s;
  drawSport();
}

function drawSport() {
  const s = state.sport, w = state.workout;
  const wk = s.week;
  const kindChips = Object.keys(s.kinds).map((k) =>
    `<button class="chip ${w.kind === k ? "on" : ""}" data-kind="${k}">${KIND_ICON[k]} ${KIND_SHORT[k]}</button>`).join("");
  const met = w.kind === "frei" ? w.met : s.kinds[w.kind].met;
  const preview = met ? sportKcal(met, w.minutes, w.rpe, s.weight) : null;

  view.innerHTML = `
    <div class="daynav">
      <button class="iconbtn" id="prev" aria-label="Vorheriger Tag">‹</button>
      <div class="d">${prettyDay(state.day)}</div>
      <button class="iconbtn" id="next" aria-label="Nächster Tag" ${state.day >= localDay() ? "disabled" : ""}>›</button>
    </div>
    ${s.activity !== "sitzend" ? `<div class="card hint">
      <b>Tipp:</b> In deinem Profil ist die Aktivität „${esc(ACT[s.activity] || s.activity)}“ eingestellt. Damit steckt Sport
      schon pauschal im Tagesziel und würde doppelt zählen.
      <div style="margin-top:10px"><button class="btn small primary" id="fixAct">Auf „Alltag ohne Sport“ umstellen</button></div></div>` : ""}
    ${!s.weight_set ? `<div class="card hint">Ohne Gewicht im Profil rechne ich mit ${s.weight} kg. Trag dein Gewicht unter „Profil“ ein, dann wird's genauer.</div>` : ""}

    <div class="card">
      <div class="row spread"><h3 style="margin:0">Training</h3>
        <div class="sportsum"><b>${s.totals.kcal}</b> kcal · ${s.totals.minutes} min</div></div>
      ${s.workouts.length ? s.workouts.map((x) => `
        <div class="entry" data-wid="${x.id}">
          <div class="thumb">${KIND_ICON[x.kind] || "🏃"}</div>
          <div class="grow" data-act="edit">
            <div class="t">${esc(x.kind === "frei" ? x.title : KIND_SHORT[x.kind] || x.title)}</div>
            <div class="small muted">${x.time ? x.time + " · " : ""}${x.minutes} min · RPE ${x.rpe}${x.note ? " · " + esc(x.note) : ""}</div>
          </div>
          <div class="k">${r0(x.kcal)}</div>
          <button class="iconbtn" data-act="menu" aria-label="Optionen">⋮</button>
        </div>`).join("") : `<p class="small muted" style="margin:8px 0 0">Noch keine Einheit an diesem Tag.</p>`}
    </div>

    <div class="card">
      <h3>Diese Woche <span class="small muted">(${prettyDay(wk.start)} – ${prettyDay(wk.end)})</span></h3>
      <div class="bars">
        ${progress("🏐 Volleyball", wk.volleyball_h, wk.volleyball_goal_h, "h")}
        ${progress("🏋 Kraft / Athletik", wk.kraft_units, wk.kraft_goal, "Einheiten", "--fat")}
      </div>
      <p class="small muted" style="margin:10px 0 0">${wk.minutes} min Training · ${wk.kcal} kcal extra verbrannt
        ${!wk.volleyball_goal_h && !wk.kraft_goal ? " · Wochenziele kannst du unter „Profil“ setzen." : ""}</p>
    </div>

    ${s.templates.length && !w.editId ? `<h2>Schnell eintragen</h2>
      <div class="chips" style="margin-bottom:6px">${s.templates.map((t) =>
        `<button class="chip" data-tpl="${t.id}">${KIND_ICON[t.kind] || "🏃"} ${esc(t.title)}</button>`).join("")}</div>` : ""}

    <h2>${w.editId ? "Einheit bearbeiten" : "Einheit eintragen"}</h2>
    <div class="card">
      <label class="f" style="margin-top:0">Art</label>
      <div class="chips">${kindChips}</div>
      ${w.kind === "frei" ? `<label class="f" for="wdesc">Was hast du gemacht?</label>
        <input type="text" id="wdesc" value="${esc(w.description)}" placeholder="z. B. Joggen, Radfahren, Beachvolleyball">` : ""}

      <label class="f">Dauer <span class="small">${w.kind === "vb_spiel" ? "(ganze Zeit in der Halle inkl. Einspielen und Pausen)" : ""}</span></label>
      <div class="durchips">${DURATIONS.map(([m, l]) =>
        `<button class="chip ${w.minutes === m ? "on" : ""}" data-setmin="${m}">${l}</button>`).join("")}</div>
      <div class="row" style="margin-top:8px">
        <div class="stepper">
          <button data-min="-15" aria-label="15 Minuten weniger">−</button>
          <input type="number" inputmode="numeric" id="wmin" value="${w.minutes}" aria-label="Minuten">
          <button data-min="15" aria-label="15 Minuten mehr">+</button>
        </div>
        <span class="muted">min${w.minutes >= 60 ? ` = ${fmtHours(w.minutes)}` : ""}</span>
      </div>

      <label class="f">Anstrengung (RPE): <b style="color:var(--text)">${w.rpe} – ${RPE_TXT[w.rpe]}</b></label>
      <div class="rpe">${Array.from({ length: 10 }, (_, i) => i + 1).map((n) =>
        `<button class="${w.rpe === n ? "on" : ""}" data-rpe="${n}" style="--h:${n}">${n}</button>`).join("")}</div>

      <div class="fgrid">
        <div><label class="f" for="wday">Tag</label><input type="date" id="wday" value="${w.day}" max="${localDay()}"></div>
        <div><label class="f" for="wtime">Uhrzeit</label><input type="time" id="wtime" value="${w.time}"></div>
      </div>
      <label class="f" for="wnote">Notiz <span class="small">(optional)</span></label>
      <input type="text" id="wnote" value="${esc(w.note)}" placeholder="z. B. viel Sprungtraining, Block">

      <div class="kcalpreview">${preview !== null ? `≈ <b>${preview}</b> kcal zusätzlich verbrannt`
        : `kcal schätzt die KI beim Eintragen`}</div>
    </div>
    <button class="btn primary block" id="wsave">${w.editId ? "Änderungen speichern" : "✓ Eintragen"}</button>
    <div class="row" style="justify-content:center;margin-top:10px">
      <button class="btn ghost small" id="wtpl">⭐ Als Vorlage merken</button>
      ${w.editId ? `<button class="btn ghost small" id="wcancel">Abbrechen</button>` : ""}
    </div>
    <p class="small muted center" style="margin-top:14px">Berechnung: Gewicht ${s.weight} kg × Dauer × Belastung der Sportart,
      angepasst über RPE. Gezählt wird nur, was du <i>zusätzlich</i> zum Grundbedarf verbrennst.</p>`;

  const rerender = () => drawSport();
  $("#prev").onclick = () => { state.day = shiftDay(state.day, -1); renderSport(); };
  $("#next").onclick = () => { state.day = shiftDay(state.day, 1); renderSport(); };
  $("#fixAct")?.addEventListener("click", async () => {
    try { await send("me/activity", { activity: "sitzend" }, "PUT"); toast("Umgestellt – Sport wird jetzt extra gezählt"); renderSport(); }
    catch (e) { toast(e.message, true); }
  });
  view.querySelectorAll("[data-kind]").forEach((b) => (b.onclick = () => {
    if (w.kind !== b.dataset.kind) { w.kind = b.dataset.kind; w.met = null; }
    rerender();
  }));
  view.querySelectorAll("[data-min]").forEach((b) => (b.onclick = () => { w.minutes = Math.max(5, w.minutes + +b.dataset.min); rerender(); }));
  view.querySelectorAll("[data-setmin]").forEach((b) => (b.onclick = () => { w.minutes = +b.dataset.setmin; rerender(); }));
  view.querySelectorAll("[data-rpe]").forEach((b) => (b.onclick = () => { w.rpe = +b.dataset.rpe; rerender(); }));
  $("#wmin").onchange = (e) => { w.minutes = Math.max(1, Math.round(+e.target.value || 0)); rerender(); };
  $("#wday").onchange = (e) => {
    w.day = e.target.value || localDay();
    if (!w.editId) { state.day = w.day; renderSport(); }  // Ansicht springt mit auf den gewählten Tag
  };
  $("#wtime").onchange = (e) => (w.time = e.target.value);
  $("#wnote").oninput = (e) => (w.note = e.target.value);
  $("#wdesc")?.addEventListener("input", (e) => { w.description = e.target.value; w.met = null; });
  $("#wsave").onclick = saveWorkout;
  $("#wtpl").onclick = saveTemplate;
  $("#wcancel")?.addEventListener("click", () => { state.workout = null; renderSport(); });
  view.querySelectorAll("[data-tpl]").forEach((b) => (b.onclick = () => useTemplate(+b.dataset.tpl)));
  view.querySelectorAll("[data-wid]").forEach((row) => {
    const x = s.workouts.find((y) => y.id == row.dataset.wid);
    row.querySelector('[data-act="edit"]').onclick = () => editWorkout(x);
    row.querySelector('[data-act="menu"]').onclick = () => workoutMenu(x);
  });
}

function workoutBody() {
  const w = state.workout;
  return { day: w.day, time: w.time || "", kind: w.kind, minutes: w.minutes, rpe: w.rpe, note: w.note,
           description: w.kind === "frei" ? w.description.trim() : "", met: w.kind === "frei" ? w.met : null };
}

async function saveWorkout() {
  const w = state.workout;
  if (w.kind === "frei" && !w.description.trim()) { toast("Bitte kurz beschreiben, was du gemacht hast", true); return; }
  const btn = $("#wsave"); btn.disabled = true;
  if (w.kind === "frei" && !w.met) btn.textContent = "KI schätzt …";
  try {
    const res = w.editId ? await send("workouts/" + w.editId, workoutBody(), "PUT") : await send("workouts", workoutBody());
    toast(`✓ ${r0(res.kcal)} kcal${res.info ? " – " + res.info : ""}`);
    newWorkout.lastKind = w.kind;
    state.day = w.day; state.workout = null;
    renderSport();
  } catch (e) { toast(e.message, true); btn.disabled = false; btn.textContent = w.editId ? "Änderungen speichern" : "✓ Eintragen"; }
}

async function saveTemplate(x = null) {
  const src = x && x.id ? { kind: x.kind, minutes: x.minutes, rpe: x.rpe, note: x.note || "", met: x.met,
                            title: x.kind === "frei" ? x.title : "" } : { ...workoutBody(), title: "" };
  if (src.kind === "frei" && !src.met) { toast("„Sonstiges“ bitte erst eintragen, dann über ⋮ als Vorlage merken", true); return; }
  const name = (src.kind === "frei" ? src.title : KIND_SHORT[src.kind]) + ` ${src.minutes} min`;
  try {
    await send("workout-templates", { kind: src.kind, minutes: src.minutes, rpe: src.rpe, note: src.note, met: src.met,
                                      title: `${name} · RPE ${src.rpe}` });
    toast("⭐ Vorlage gespeichert"); renderSport();
  } catch (e) { toast(e.message, true); }
}

async function useTemplate(id) {
  const t = state.sport.templates.find((x) => x.id === id);
  if (!t) return;
  const kcal = sportKcal(t.met, t.minutes, t.rpe, state.sport.weight);
  const choice = await sheet(`${t.title} · ≈ ${kcal} kcal`, [
    { label: `✓ Für ${prettyDay(state.day)} eintragen`, value: "use" },
    { label: "🗑 Vorlage löschen", value: "del", danger: true },
  ]);
  try {
    if (choice === "use") {
      await send(`workout-templates/${id}/use`, { day: state.day, time: state.day === localDay() ? nowTime() : "" });
      toast("✓ Eingetragen"); renderSport();
    }
    if (choice === "del" && await ask("Vorlage löschen?", "Löschen", true)) {
      await api("workout-templates/" + id, { method: "DELETE" }); renderSport();
    }
  } catch (e) { toast(e.message, true); }
}

function editWorkout(x) {
  state.workout = { editId: x.id, kind: x.kind, minutes: x.minutes, rpe: x.rpe, day: x.day, time: x.time || "",
                    note: x.note || "", description: x.kind === "frei" ? x.title : "", met: x.kind === "frei" ? x.met : null };
  drawSport();
  $("#wsave")?.scrollIntoView({ block: "center" });
}

async function workoutMenu(x) {
  const name = x.kind === "frei" ? x.title : KIND_SHORT[x.kind];
  const choice = await sheet(`${name} · ${r0(x.kcal)} kcal`, [
    { label: "✎ Bearbeiten", value: "edit" },
    { label: "⭐ Als Vorlage merken", value: "tpl" },
    { label: "🗑 Löschen", value: "del", danger: true },
  ]);
  try {
    if (choice === "edit") editWorkout(x);
    if (choice === "tpl") await saveTemplate(x);
    if (choice === "del" && await ask("Einheit wirklich löschen?", "Löschen", true)) {
      await api("workouts/" + x.id, { method: "DELETE" }); toast("Gelöscht"); renderSport();
    }
  } catch (e) { toast(e.message, true); }
}

// ---------------- Verlauf ----------------
async function renderHistory(days = renderHistory.days || 14) {
  renderHistory.days = days;
  view.innerHTML = `<div class="spinner"></div>`;
  let h;
  try { h = await api(`history?days=${days}&end=${localDay()}`); } catch (e) { view.innerHTML = `<div class="card">${esc(e.message)}</div>`; return; }
  if (state.tab !== "history") return;
  const byDay = Object.fromEntries(h.days.map((d) => [d.day, d]));
  const list = [];
  for (let i = days - 1; i >= 0; i--) {
    const k = shiftDay(h.end, -i);
    const sp = h.sport[k] || { kcal: 0, minutes: 0 };
    // Tagesziel an Sporttagen = Grundziel + Sport
    list.push({ ...(byDay[k] || { day: k, kcal: 0, count: 0 }), sport: sp.kcal, sportMin: sp.minutes, goal: h.base_kcal + sp.kcal });
  }
  const logged = list.filter((d) => d.count);
  const avg = (k) => (logged.length ? logged.reduce((s, d) => s + d[k], 0) / logged.length : 0);
  const g = h.targets;
  const maxV = Math.max(g.kcal * 1.3, ...list.map((d) => Math.max(d.kcal, d.goal)));
  const onTarget = logged.filter((d) => d.kcal <= d.goal * 1.05).length;
  const sportDays = list.filter((d) => d.sportMin);
  const maxS = Math.max(300, ...list.map((d) => d.sport));

  view.innerHTML = `
    <div class="chips" style="margin:4px 0 12px">
      ${[7, 14, 30, 90].map((n) => `<button class="chip ${n === days ? "on" : ""}" data-days="${n}">${n} Tage</button>`).join("")}
    </div>
    <div class="card">
      <h3>Kalorien pro Tag</h3>
      <div class="chart">
        <div class="goal" style="bottom:${(h.base_kcal / maxV) * 152}px" title="Ziel"></div>
        ${list.map((d) => `<div class="colwrap">
            ${d.sport ? `<div class="sportgoal" style="bottom:${(d.goal / maxV) * 152}px"></div>` : ""}
            <div class="col ${!d.count ? "empty" : d.kcal > d.goal * 1.05 ? "over" : ""}"
            style="height:${Math.max(2, (d.kcal / maxV) * 152)}px" title="${prettyDay(d.day)}: ${r0(d.kcal)} von ${d.goal} kcal"></div></div>`).join("")}
      </div>
      <div class="axis"><span>${prettyDay(list[0].day)}</span><span>- - Ziel ${h.base_kcal}${sportDays.length ? " · <b style='color:var(--sport)'>—</b> mit Sport" : ""}</span><span>${prettyDay(list.at(-1).day)}</span></div>
    </div>
    <div class="card">
      <h3>Sport pro Tag</h3>
      ${sportDays.length ? `<div class="chart small">
        ${list.map((d) => `<div class="col sport ${!d.sport ? "empty" : ""}" style="height:${Math.max(2, (d.sport / maxS) * 92)}px"
            title="${prettyDay(d.day)}: ${d.sport} kcal, ${d.sportMin} min"></div>`).join("")}
      </div>
      <div class="axis"><span>${prettyDay(list[0].day)}</span><span>${prettyDay(list.at(-1).day)}</span></div>
      <p class="small muted" style="margin-bottom:0">${sportDays.length} Trainingstage · ${sportDays.reduce((a, d) => a + d.sportMin, 0)} min ·
        ${sportDays.reduce((a, d) => a + d.sport, 0)} kcal extra verbrannt</p>`
      : `<p class="small muted" style="margin:0">In diesem Zeitraum noch kein Sport eingetragen.</p>`}
    </div>
    <div class="card">
      <h3>Durchschnitt <span class="small muted">(an ${logged.length} Tagen mit Einträgen)</span></h3>
      <div class="stats">
        ${NUTR.map(([k, l, u]) => `<div class="stat"><div class="v">${r0(avg(k))} <span class="small muted">${u}</span></div>
          <div class="n">${l} · Ziel ${g[k]}</div></div>`).join("")}
      </div>
      <p class="small muted" style="margin-bottom:0">Im Kalorienziel: <b>${onTarget}</b> von ${logged.length} Tagen</p>
    </div>
    <div class="card">
      <h3>Daten exportieren</h3>
      <p class="small muted" style="margin-top:0">Alle deine Einträge, z. B. für Excel oder um sie mit Claude auszuwerten.</p>
      <div class="row"><a class="btn" href="api/export?format=csv" download>CSV</a>
      <a class="btn" href="api/export?format=json" download>JSON</a></div>
    </div>`;
  view.querySelectorAll("[data-days]").forEach((b) => (b.onclick = () => renderHistory(+b.dataset.days)));
}

// ---------------- Profil ----------------
async function renderProfile() {
  view.innerHTML = `<div class="spinner"></div>`;
  let me, favs;
  try { [me, favs] = await Promise.all([api("me"), api("favorites")]); } catch (e) { view.innerHTML = `<div class="card">${esc(e.message)}</div>`; return; }
  if (state.tab !== "profile") return;
  state.me = me; state.favs = favs;
  const p = me.profile || {};
  const ov = p.overrides || {};
  const opt = (obj, cur) => Object.entries(obj).map(([k, v]) => `<option value="${k}" ${cur === k ? "selected" : ""}>${v}</option>`).join("");

  view.innerHTML = `
    <div class="card">
      <h3>Über dich</h3>
      <p class="small muted" style="margin-top:0">Daraus wird dein Tagesbedarf berechnet.</p>
      <div class="fgrid">
        <div><label class="f">Geschlecht</label><select id="sex">${opt({ w: "weiblich", m: "männlich" }, p.sex || "w")}</select></div>
        <div><label class="f">Alter</label><input type="number" inputmode="numeric" id="age" value="${p.age ?? ""}"></div>
        <div><label class="f">Größe (cm)</label><input type="number" inputmode="numeric" id="height_cm" value="${p.height_cm ?? ""}"></div>
        <div><label class="f">Gewicht (kg)</label><input type="number" inputmode="decimal" id="weight_kg" value="${p.weight_kg ?? ""}"></div>
      </div>
      <label class="f">Aktivität</label><select id="activity">${opt(ACT, p.activity || "leicht")}</select>
      <label class="f">Ziel</label><select id="goal">${opt(GOALS, p.goal || "halten")}</select>
    </div>
    <div class="card">
      <h3>Wochenziele Sport</h3>
      <p class="small muted" style="margin-top:0">Leer lassen = kein Ziel. Fortschritt siehst du im Reiter „Sport“ und im HA-Dashboard.</p>
      <div class="fgrid">
        <div><label class="f">🏐 Volleyball (Std./Woche)</label><input type="number" inputmode="decimal" step="0.5" id="week_volleyball_h" value="${p.week_volleyball_h ?? ""}"></div>
        <div><label class="f">🏋 Kraft/Athletik (Einheiten)</label><input type="number" inputmode="numeric" id="week_kraft" value="${p.week_kraft ?? ""}"></div>
      </div>
    </div>
    <div class="card">
      <h3>Tagesziele</h3>
      <p class="small muted" style="margin-top:0">Leer lassen = automatisch berechnet. Eigene Werte überschreiben die Berechnung.</p>
      <div class="fgrid">${NUTR.map(([k, l, u]) => `<div><label class="f">${l} (${u})</label>
        <input type="number" inputmode="numeric" data-ov="${k}" value="${ov[k] ?? ""}" placeholder="${me.computed[k]}"></div>`).join("")}</div>
    </div>
    <button class="btn primary block" id="saveProfile">Speichern</button>

    <h2>Favoriten</h2>
    <div class="card">${favs.length ? favs.map((f) => `<div class="fav"><div><div><b>${esc(f.title)}</b></div>
        <div class="small muted">${r0(f.kcal)} kcal · ${r0(f.protein)} g Eiweiß</div></div>
        <button class="iconbtn" data-delfav="${f.id}" aria-label="Favorit löschen">🗑</button></div>`).join("")
      : `<p class="muted small" style="margin:0">Noch keine Favoriten. Beim Eintragen auf „⭐ Als Favorit merken“ tippen.</p>`}</div>
    <h2>Home Assistant</h2>
    <div class="card">
      <h3>Dashboard</h3>
      <p class="small muted" style="margin-top:0">Fertiger Dashboard-Code mit den Werten aller Familienmitglieder,
        die die App schon einmal geöffnet haben. In HA: Einstellungen → Dashboards → Dashboard hinzufügen →
        öffnen → ✏ Bearbeiten → ⋮ → Raw-Konfigurationseditor → alles ersetzen → Speichern.</p>
      <button class="btn" id="dashBtn">Dashboard-Code anzeigen</button>
      <div id="dashBox" hidden>
        <textarea id="dashCode" readonly rows="10" style="font:12px/1.35 ui-monospace,monospace;margin-top:10px;white-space:pre"></textarea>
        <button class="btn primary" id="dashCopy" style="margin-top:8px">Kopieren</button>
      </div>
    </div>
    <div class="card">
      <h3>KI-Verbindung</h3>
      <p class="small muted" style="margin-top:0">Prüft, ob der Gemini-Key funktioniert.</p>
      <button class="btn" id="aiCheck">Verbindung testen</button>
      <div id="aiCheckRes" class="small" style="margin-top:8px"></div>
    </div>
    <p class="center small muted">Angemeldet als ${esc(me.name)}</p>`;

  $("#saveProfile").onclick = async () => {
    const num = (id) => { const v = $("#" + id).value; return v === "" ? null : +v; };
    const overrides = {};
    view.querySelectorAll("[data-ov]").forEach((i) => { if (i.value !== "") overrides[i.dataset.ov] = +i.value; });
    try {
      await send("me/profile", { sex: $("#sex").value, age: num("age"), height_cm: num("height_cm"),
        weight_kg: num("weight_kg"), activity: $("#activity").value, goal: $("#goal").value, overrides,
        week_volleyball_h: num("week_volleyball_h"), week_kraft: num("week_kraft") === null ? null : Math.round(num("week_kraft")) }, "PUT");
      toast("Gespeichert"); renderProfile();
    } catch (e) { toast(e.message, true); }
  };
  $("#aiCheck").onclick = async () => {
    const out = $("#aiCheckRes"); out.textContent = "Teste …"; out.style.color = "";
    try {
      const r = await api("ai-check");
      out.textContent = `✓ Funktioniert (Modell: ${r.model})`; out.style.color = "var(--accent)";
    } catch (e) { out.textContent = "✗ " + e.message; out.style.color = "var(--warn)"; }
  };
  $("#dashBtn").onclick = async () => {
    try {
      const txt = await (await api("ha-dashboard")).text();
      $("#dashCode").value = txt; $("#dashBox").hidden = false; $("#dashBtn").hidden = true;
    } catch (e) { toast(e.message, true); }
  };
  $("#dashCopy").onclick = async () => {
    const ta = $("#dashCode");
    try { await navigator.clipboard.writeText(ta.value); toast("Kopiert"); return; } catch (_) { /* Fallback */ }
    ta.focus(); ta.select();
    try { document.execCommand("copy"); toast("Kopiert"); } catch (_) { toast("Bitte Text markieren und kopieren", true); }
  };
  view.querySelectorAll("[data-delfav]").forEach((b) => (b.onclick = async () => {
    if (!(await ask("Favorit löschen?", "Löschen", true))) return;
    await api("favorites/" + b.dataset.delfav, { method: "DELETE" });
    renderProfile();
  }));
}

// ---------------- Start ----------------
(async () => {
  try {
    state.me = await api("me");
    $("#who").textContent = state.me.name;
    if (!state.me.profile?.weight_kg) { toast("Tipp: Unter „Profil“ dein Tagesziel einrichten"); }
  } catch (e) { toast(e.message, true); }
  go("today");
})();
