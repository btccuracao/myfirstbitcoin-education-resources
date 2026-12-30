/* Node Market - front end. Talks to server.py over a small JSON API. */
"use strict";
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const initials = n => String(n || "?").split(/\s+/).filter(Boolean).slice(0, 2).map(w => w[0].toUpperCase()).join("");
const fmtDate = d => { if (!d) return ""; const [y, m, dd] = d.slice(0, 10).split("-"); return `${dd}-${["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"][+m - 1]}-${y}`; };

/* 0.2: when an item runs. Times are local (datetime-local); 00:00 and 23:59 are shown as a date only. */
const FREQS = ["Once", "Weekly", "Monthly", "Quarterly", "Ongoing"];
const fmtDT = v => { if (!v) return ""; const t = v.slice(11, 16); return fmtDate(v) + (t && t !== "00:00" && t !== "23:59" ? " " + t : ""); };
function whenText(f, start, end) {
  const out = [];
  if (f && f !== "Once") out.push("↻ " + f);
  if (start && end) out.push(`${fmtDT(start)} → ${fmtDT(end)}`);
  else if (start) out.push("from " + fmtDT(start));
  else if (end) out.push("until " + fmtDT(end));
  return out;
}
function whenHTML(it) {
  const [a, b] = it.frequency && it.frequency !== "Once" ? [whenText(it.frequency).join(""), whenText("", it.start_at, it.end_at).join("")]
    : ["", whenText("", it.start_at, it.end_at).join("")];
  return (a ? `<span class="freq">${esc(a)}</span>` : "") + (b ? `<span class="period">${esc(b)}</span>` : "") || `<span class="muted">—</span>`;
}

const S = { me: null, admin: null, max: 5, items: [], market: [], leaders: [], reactions: [], tab: "mine", fresh: new Set(),
  filters: { type: "", status: "Open", freq: "", country: "", q: "" } };

async function api(path, opts = {}) {
  const r = await fetch(path, { method: opts.method || "GET", headers: opts.body ? { "Content-Type": "application/json" } : {},
    body: opts.body ? JSON.stringify(opts.body) : undefined, credentials: "same-origin" });
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.error || "Something went wrong.");
  return data;
}

function toast(msg, bad = false) {
  const t = $("#toast"); t.textContent = msg; t.className = bad ? "bad show" : "show";
  clearTimeout(toast.t); toast.t = setTimeout(() => t.className = bad ? "bad" : "", bad ? 4200 : 3200);
}
function sparks(el, color) {
  const r = el.getBoundingClientRect();
  for (let i = 0; i < 26; i++) {
    const s = document.createElement("span"); s.className = "spark"; s.textContent = i % 3 ? "✦" : "★";
    s.style.left = r.left + r.width / 2 + "px"; s.style.top = r.top + r.height / 2 + "px";
    const a = Math.random() * Math.PI * 2, d = 80 + Math.random() * 160;
    s.style.setProperty("--dx", Math.cos(a) * d + "px"); s.style.setProperty("--dy", Math.sin(a) * d + "px");
    if (color) s.style.color = color;
    document.body.appendChild(s); setTimeout(() => s.remove(), 1200);
  }
}

/* ------------------------------------------------------------ the night sky */
(function sky() {
  const c = $("#sky"), x = c.getContext("2d"); let W, H, stars = [], shoot = null;
  const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
  function size() {
    W = c.width = innerWidth * devicePixelRatio; H = c.height = innerHeight * devicePixelRatio;
    c.style.width = innerWidth + "px"; c.style.height = innerHeight + "px";
    stars = Array.from({ length: Math.round(innerWidth * innerHeight / 5200) }, () => ({
      x: Math.random() * W, y: Math.random() * H, r: (Math.random() * 1.3 + .3) * devicePixelRatio,
      p: Math.random() * 6.28, s: .5 + Math.random() * 1.5,
      k: Math.random() < .06 ? "world" : Math.random() < .5 ? "lav" : "white" }));
  }
  function frame(t) {
    x.clearRect(0, 0, W, H);
    for (const s of stars) {
      const a = .45 + .55 * Math.sin(s.p + t / 1000 * s.s);
      if (s.k === "world") {
        x.fillStyle = `rgba(255,214,10,${.5 + a * .5})`; x.beginPath(); x.arc(s.x, s.y, s.r * 1.6, 0, 6.28); x.fill();
        x.strokeStyle = `rgba(196,168,240,${a * .5})`; x.lineWidth = devicePixelRatio; x.beginPath(); x.arc(s.x, s.y, s.r * 4.5, 0, 6.28); x.stroke();
      } else {
        x.fillStyle = s.k === "lav" ? `rgba(217,204,255,${a})` : `rgba(255,255,255,${a * .9})`;
        x.beginPath(); x.arc(s.x, s.y, s.r, 0, 6.28); x.fill();
      }
    }
    if (!shoot && Math.random() < .004) shoot = { x: Math.random() * W * .7, y: Math.random() * H * .4, v: 14 * devicePixelRatio, l: 0 };
    if (shoot) {
      const g = x.createLinearGradient(shoot.x, shoot.y, shoot.x - 120 * devicePixelRatio, shoot.y - 50 * devicePixelRatio);
      g.addColorStop(0, "rgba(255,214,10,.9)"); g.addColorStop(1, "rgba(255,214,10,0)");
      x.strokeStyle = g; x.lineWidth = 2 * devicePixelRatio; x.beginPath(); x.moveTo(shoot.x, shoot.y);
      x.lineTo(shoot.x - 120 * devicePixelRatio, shoot.y - 50 * devicePixelRatio); x.stroke();
      shoot.x += shoot.v; shoot.y += shoot.v * .42; if (++shoot.l > 60) shoot = null;
    }
    if (!still) requestAnimationFrame(frame);
  }
  addEventListener("resize", size); size(); requestAnimationFrame(frame);
})();

/* ------------------------------------------------------------ the star (geometry in a 1000 x 930 box) */
const CX = 500, CY = 490, RO = 340, RI = 130;
const pt = (r, i, off = 0) => { const a = (-90 + i * 72 + off) * Math.PI / 180; return [CX + r * Math.cos(a), CY + r * Math.sin(a)]; };
const OUTER = [0, 1, 2, 3, 4].map(i => pt(RO, i));
const INNER = [0, 1, 2, 3, 4].map(i => pt(RI, i, 36));

function starHTML(type) {
  const isBid = type === "Bid";
  const poly = OUTER.flatMap((p, i) => [p, INNER[i]]).map(p => p.join(",")).join(" ");
  const arms = OUTER.map((p, i) => `<path class="arm" data-i="${i}" d="M${INNER[(i + 4) % 5].join(",")} L${p.join(",")} L${INNER[i].join(",")}" fill="none"/>`).join("");
  const worlds = OUTER.map((p, i) => `
    <div class="world" data-i="${i}" style="left:${p[0] / 10}%;top:${p[1] / 9.3}%">
      <span class="n">${i + 1}</span>
      <input maxlength="120" placeholder="Title ${i + 1}" aria-label="${type} ${i + 1} title">
      <textarea maxlength="1000" placeholder="Description…" aria-label="${type} ${i + 1} description"></textarea>
      <button type="button" class="whenbtn" tabindex="-1" title="How often, start and end (optional)">🗓 When?</button>
    </div>`).join("");
  return `
    <div class="starhead">
      <span class="tag ${isBid ? "bid" : "ask"}">${isBid ? "BID" : "ASK"}</span>
      <h3>${isBid ? "I offer to the community" : "I need from the community"}</h3>
      <div class="progress"><span class="pips">${"<i></i>".repeat(5)}</span><span class="ptext"></span></div>
    </div>
    <div class="star">
      <svg class="shape" viewBox="0 0 1000 930" preserveAspectRatio="none"><polygon class="outline" points="${poly}"/>${arms}</svg>
      <div class="core"><b>${isBid ? "BID" : "ASK"}</b><small class="coreName"></small></div>
      ${worlds}
    </div>
    <div class="submitrow">
      <button class="btn gold big submit">Submit ${isBid ? "Bid" : "Ask"} ✦</button>
      <button class="btn ghost clear">Clear</button>
      <span class="hint"><kbd>⌘</kbd>/<kbd>Ctrl</kbd> + <kbd>Enter</kbd> submits</span>
    </div>
    <div class="card"><div class="tablewrap"><table class="grid">
      <thead><tr><th>#</th><th>Title</th><th>Description</th><th>When</th><th>Who</th><th>Type</th><th>Input date</th><th>Status</th><th></th></tr></thead>
      <tbody class="rows"></tbody></table></div></div>`;
}

function setupStar(block, type) {
  block.innerHTML = starHTML(type);
  const star = $(".star", block);
  new ResizeObserver(() => star.style.setProperty("--circle", Math.min(210, star.clientWidth * .276) + "px")).observe(star);
  $$(".world", block).forEach(w => {
    const i = w.dataset.i, arm = $(`.arm[data-i="${i}"]`, block), inp = $("input", w), ta = $("textarea", w);
    w.addEventListener("focusin", () => arm.classList.add("on"));
    w.addEventListener("focusout", () => arm.classList.remove("on"));
    inp.addEventListener("keydown", e => { if (e.key === "Enter" && !(e.metaKey || e.ctrlKey)) { e.preventDefault(); ta.focus(); } });
    [inp, ta].forEach(el => el.addEventListener("input", () => updateProgress(block, type)));
    $(".whenbtn", w).addEventListener("click", () => openWhen(w));
  });
  block.addEventListener("keydown", e => { if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) { e.preventDefault(); submitStar(block, type); } });
  $(".submit", block).addEventListener("click", () => submitStar(block, type));
  $(".clear", block).addEventListener("click", () => { $$(".world", block).forEach(w => { if (!$("input", w).disabled) { $("input", w).value = ""; $("textarea", w).value = ""; setWhen(w, {}); } }); updateProgress(block, type); });
}

/* "🗓 When?" — one small panel, opened under the world it belongs to. The values live on the world (data-*). */
function setWhen(w, v) {
  w.dataset.freq = v.frequency || "Once"; w.dataset.start = v.start_at || ""; w.dataset.end = v.end_at || "";
  const t = whenText(w.dataset.freq, w.dataset.start, w.dataset.end);
  const b = $(".whenbtn", w); b.textContent = t.length ? t.join(" · ") : "🗓 When?"; b.classList.toggle("set", !!t.length);
}
const whenPop = document.createElement("div");
whenPop.className = "card whenpop hidden";
whenPop.innerHTML = `<div class="wh"><b>When?</b><small>optional</small></div>
  <div class="freqs">${FREQS.map(f => `<button type="button" data-f="${f}">${f === "Once" ? "Once" : "↻ " + f}</button>`).join("")}</div>
  <div class="two"><label class="field"><span>Start</span><input type="datetime-local" class="ws"></label>
  <label class="field"><span>End</span><input type="datetime-local" class="we"></label></div>
  <p class="note">After the end, the item shows as <b>Expired</b>, stops matching and frees its place.</p>
  <div class="err"></div>
  <div class="foot"><button type="button" class="btn sm ghost wclear">Clear</button><button type="button" class="btn sm gold wdone">Done</button></div>`;
document.body.appendChild(whenPop);
let whenWorld = null;
function openWhen(w) {
  whenWorld = w;
  $$(".freqs button", whenPop).forEach(b => b.classList.toggle("on", b.dataset.f === (w.dataset.freq || "Once")));
  $(".ws", whenPop).value = w.dataset.start || ""; $(".we", whenPop).value = w.dataset.end || ""; $(".err", whenPop).textContent = "";
  whenPop.classList.remove("hidden");
  const r = w.getBoundingClientRect(), pw = whenPop.offsetWidth;
  whenPop.style.left = Math.max(8, Math.min(innerWidth - pw - 8, r.left + r.width / 2 - pw / 2)) + scrollX + "px";
  whenPop.style.top = r.bottom + scrollY + 10 + "px";
}
function closeWhen(apply = true) {
  if (!whenWorld) return;
  const v = { frequency: ($(".freqs .on", whenPop) || {}).dataset?.f || "Once", start_at: $(".ws", whenPop).value, end_at: $(".we", whenPop).value };
  if (apply && v.start_at && v.end_at && v.end_at <= v.start_at) { $(".err", whenPop).textContent = "The end must come after the start."; return false; }
  if (apply) setWhen(whenWorld, v);
  const w = whenWorld; whenWorld = null; whenPop.classList.add("hidden");
  if (apply) $("textarea", w).focus({ preventScroll: true });
  return true;
}
whenPop.addEventListener("click", e => {
  const f = e.target.closest(".freqs button");
  if (f) $$(".freqs button", whenPop).forEach(b => b.classList.toggle("on", b === f));
  if (e.target.closest(".wdone")) closeWhen();
  if (e.target.closest(".wclear")) { setWhen(whenWorld, {}); closeWhen(false); }
});
document.addEventListener("mousedown", e => { if (whenWorld && !whenPop.contains(e.target) && !e.target.closest(".whenbtn")) closeWhen(); });

function openCount(type) { return S.items.filter(i => i.type === type && i.state === "Open").length; }

function updateProgress(block, type) {
  const left = Math.max(0, S.max - openCount(type));
  let filled = 0;
  $$(".world", block).forEach((w, k) => {
    const inp = $("input", w), ta = $("textarea", w), off = k >= left;
    inp.disabled = ta.disabled = $(".whenbtn", w).disabled = off;
    inp.placeholder = off ? "Place taken ✓" : `Title ${k + 1}`;
    ta.placeholder = off ? "Close or delete one below to free this place" : "Description…";
    if (off) { inp.value = ""; ta.value = ""; setWhen(w, {}); }
    w.style.opacity = off ? .45 : "";
    const f = !!inp.value.trim(); w.classList.toggle("filled", f); if (f) filled++;
  });
  $$(".pips i", block).forEach((p, k) => p.classList.toggle("on", k < S.max - left + filled));
  const noun = type === "Bid" ? "bids" : "asks";
  $(".ptext", block).textContent = `${S.max - left} open ${noun} saved · ${filled} new · ${Math.max(0, left - filled)} places left`;
  $(".submit", block).disabled = filled === 0;
}

async function submitStar(block, type) {
  const worlds = $$(".world", block);
  const entries = worlds.map(w => ({ title: $("input", w).value.trim(), description: $("textarea", w).value.trim(),
    frequency: w.dataset.freq || "Once", start_at: w.dataset.start || "", end_at: w.dataset.end || "" }));
  const bad = entries.findIndex(e => e.description && !e.title);
  if (bad >= 0) { toast(`World ${bad + 1} has a description but no title.`, true); $("input", worlds[bad]).focus(); return; }
  const fill = entries.filter(e => e.title);
  if (!fill.length) { toast("Fill in at least one title.", true); return; }
  try {
    const before = new Set(S.items.map(i => i.id));
    await api("/api/items", { method: "POST", body: { type, entries } });
    worlds.forEach(w => { if ($("input", w).value.trim()) { w.classList.remove("launch"); void w.offsetWidth; w.classList.add("launch"); } });
    sparks($(".submit", block), type === "Ask" ? "#D9CCFF" : "#FFD60A");
    setTimeout(() => worlds.forEach(w => w.classList.remove("launch")), 950);
    worlds.forEach(w => { $("input", w).value = ""; $("textarea", w).value = ""; setWhen(w, {}); });
    await loadMine();
    S.items.forEach(i => { if (!before.has(i.id)) S.fresh.add(i.id); });
    renderMine();
    toast(`${fill.length} ${type === "Bid" ? "bid" : "ask"}${fill.length > 1 ? "s" : ""} of ${S.me.name} launched into the Node Market galaxy ✦`);
    setTimeout(() => S.fresh.clear(), 2500);
    refreshCounts();
  } catch (e) { toast(e.message, true); }
}

/* ------------------------------------------------------------ my records under each star */
function rowHTML(it, n) {
  return `<tr data-id="${it.id}" class="${S.fresh.has(it.id) ? "newrow" : ""}">
    <td class="nowrap">${n}</td><td class="t">${esc(it.title)}</td><td class="d">${esc(it.description)}</td>
    <td class="when">${whenHTML(it)}</td>
    <td class="nowrap">${esc(it.who)}</td><td><span class="pill ${it.type}">${it.type.toUpperCase()}</span></td>
    <td class="nowrap">${fmtDate(it.input_date)}</td>
    <td><span class="pill ${it.state} toggle" title="${it.state === "Expired" ? "The end time has passed. Click to close it, or Edit the end to reopen it." : "Click to switch Open / Closed"}">${it.state}</span></td>
    <td><div class="actions"><button class="btn sm edit">Edit</button><button class="btn sm danger del">Delete</button></div></td></tr>`;
}

function renderMine() {
  for (const [sel, type] of [["#bidBlock", "Bid"], ["#askBlock", "Ask"]]) {
    const block = $(sel), rows = S.items.filter(i => i.type === type);
    $(".rows", block).innerHTML = rows.length ? rows.map((it, k) => rowHTML(it, k + 1)).join("")
      : `<tr><td colspan="9" class="empty">No ${type === "Bid" ? "bids" : "asks"} yet — fill in the star above.</td></tr>`;
    $(".coreName", block).textContent = S.me ? S.me.name : "";
    updateProgress(block, type);
  }
}

document.addEventListener("click", async e => {
  const tr = e.target.closest("tr[data-id]"); if (!tr || !tr.closest(".starblock")) return;
  const id = +tr.dataset.id, it = S.items.find(i => i.id === id); if (!it) return;
  try {
    if (e.target.classList.contains("toggle")) {
      await api(`/api/items/${id}`, { method: "PUT", body: { status: it.status === "Open" ? "Closed" : "Open" } });
      await loadMine(); renderMine(); refreshCounts();
    } else if (e.target.classList.contains("del")) {
      if (!e.target.classList.contains("armed")) {          // two clicks: no browser pop-up
        e.target.classList.add("armed"); e.target.textContent = "Sure?";
        setTimeout(() => { e.target.classList.remove("armed"); e.target.textContent = "Delete"; }, 3000); return;
      }
      tr.style.transition = "opacity .3s, transform .3s"; tr.style.opacity = 0; tr.style.transform = "translateX(30px)";
      await api(`/api/items/${id}`, { method: "DELETE" });
      setTimeout(async () => { await loadMine(); renderMine(); refreshCounts(); }, 300);
      toast("Deleted.");
    } else if (e.target.classList.contains("edit")) {
      tr.children[1].innerHTML = `<input class="in" maxlength="120" value="${esc(it.title)}">`;
      tr.children[2].innerHTML = `<textarea class="in" rows="3" maxlength="1000">${esc(it.description)}</textarea>`;
      tr.children[3].innerHTML = `<div class="whenedit"><select class="in wf">${FREQS.map(f => `<option${f === it.frequency ? " selected" : ""}>${f}</option>`).join("")}</select>
        <label>Start<input type="datetime-local" class="in ws" value="${esc(it.start_at)}"></label><label>End<input type="datetime-local" class="in we" value="${esc(it.end_at)}"></label></div>`;
      tr.children[8].innerHTML = `<div class="actions"><button class="btn sm gold save">Save</button><button class="btn sm cancel">Cancel</button></div>`;
      $("input", tr).focus();
    } else if (e.target.classList.contains("save")) {
      await api(`/api/items/${id}`, { method: "PUT", body: { title: $("td.t input", tr).value, description: $("textarea", tr).value,
        frequency: $(".wf", tr).value, start_at: $(".ws", tr).value, end_at: $(".we", tr).value } });
      S.fresh.add(id); await loadMine(); renderMine(); S.fresh.clear(); toast("Saved."); refreshCounts();
    } else if (e.target.classList.contains("cancel")) renderMine();
  } catch (err) { toast(err.message, true); }
});

/* ------------------------------------------------------------ market */
function countUp(el, to) {
  const from = +el.textContent || 0, t0 = performance.now();
  const step = t => { const k = Math.min(1, (t - t0) / 900); el.textContent = Math.round(from + (to - from) * (1 - Math.pow(1 - k, 3))); if (k < 1) requestAnimationFrame(step); };
  requestAnimationFrame(step);
}
async function loadMarket() {
  const [d] = await Promise.all([api("/api/market"), loadReactions()]); S.market = d.items;
  const open = S.market.filter(i => i.state === "Open");
  const countries = [...new Set(S.market.map(i => i.country).filter(Boolean))].sort();
  const who = new Set(S.market.map(i => i.leader_id));
  countUp($('[data-count="leaders"]'), who.size);
  countUp($('[data-count="bids"]'), open.filter(i => i.type === "Bid").length);
  countUp($('[data-count="asks"]'), open.filter(i => i.type === "Ask").length);
  countUp($('[data-count="countries"]'), countries.length);
  const sel = $("#countryFilter"), cur = sel.value;
  sel.innerHTML = `<option value="">All countries</option>` + countries.map(c => `<option>${esc(c)}</option>`).join("");
  sel.value = countries.includes(cur) ? cur : "";
  renderMarket();
}
/* Search: every word must be found. Short words (AI, LN, BTC) count only as a whole word, so "AI" does not find
   "training" or "email"; longer words also find longer forms ("mentor" finds "mentorship"). Hits are highlighted. */
function searchRegs(q) {
  return q.trim().split(/\s+/).filter(Boolean).map(w => {
    const e = w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    return new RegExp(w.length <= 3 ? `(?<![\\p{L}\\p{N}])${e}(?![\\p{L}\\p{N}])` : e, "giu");
  });
}
function hl(text, regs) {
  let h = esc(text);
  for (const r of regs) h = h.replace(new RegExp(r.source, r.flags), m => `<mark>${m}</mark>`);
  return h;
}
function renderMarket() {
  const f = S.filters, regs = searchRegs(f.q);
  const rows = S.market.filter(i => (!f.type || i.type === f.type) && (!f.status || i.state === f.status) && (!f.country || i.country === f.country)
    && (!f.freq || i.frequency === f.freq)
    && regs.every(r => new RegExp(r.source, r.flags).test([i.title, i.description, i.who, i.node, i.country, i.frequency].join(" "))));
  $("#hits").textContent = regs.length ? `${rows.length} found` : "";
  $("#marketBody").innerHTML = rows.length ? rows.map(i => `<tr>
    <td><span class="pill ${i.type}">${i.type.toUpperCase()}</span></td><td class="t">${hl(i.title, regs)}</td><td class="d">${hl(i.description, regs)}</td>
    <td class="when">${whenHTML(i)}</td>
    <td class="whocell"><b>${hl(i.who, regs)}</b>${i.node ? `<small>${hl(i.node, regs)}</small>` : ""}</td><td>${hl(i.country, regs)}</td>
    <td class="nowrap">${fmtDate(i.input_date)}</td><td><span class="pill ro ${i.state}">${i.state}</span></td><td>${reactBtn(i)}</td></tr>`).join("")
    : `<tr><td colspan="9" class="empty">Nothing found.</td></tr>`;
}
function seg(id, key) {
  $(id).addEventListener("click", e => { const b = e.target.closest("button"); if (!b) return;
    $$("button", $(id)).forEach(x => x.classList.toggle("on", x === b)); S.filters[key] = b.dataset.v; renderMarket(); });
}
seg("#typeSeg", "type"); seg("#statusSeg", "status");
$("#countryFilter").addEventListener("change", e => { S.filters.country = e.target.value; renderMarket(); });
$("#freqFilter").addEventListener("change", e => { S.filters.freq = e.target.value; renderMarket(); });
$("#search").addEventListener("input", e => { S.filters.q = e.target.value; renderMarket(); });

/* ------------------------------------------------------------ matches */
function side(it, label, mine) {
  const w = whenHTML(it);
  return `<div class="side"><span class="pill ${it.type}">${label}</span><h4>${esc(it.title)}</h4><p>${esc(it.description)}</p>
    ${w.includes("muted") ? "" : `<div class="when">${w}</div>`}
    ${mine ? "" : `<div class="contact"><b>${esc(it.who)}</b><span>${esc(it.node)}${it.country ? " · " + esc(it.country) : ""}</span>
      ${it.npub ? `<span class="muted">Nostr: ${esc(it.npub)}</span>` : ""}${it.email ? `<span class="muted">Email: <a href="mailto:${esc(it.email)}" style="color:inherit">${esc(it.email)}</a></span>` : ""}
      <div class="reactrow">${reactBtn(it)}</div></div>`}</div>`;
}
async function loadMatches() {
  const [d] = await Promise.all([api("/api/matches"), loadReactions()]); setMatchCount(d.matches.length);
  S.matchItems = d.matches.map(m => m.theirs);
  $("#matchIntro").textContent = `Where ${S.me.name}'s bid meets someone's ask, or an ask meets someone's bid. Reach out to the community leader on Nostr.`;
  $("#matchList").innerHTML = d.matches.length ? d.matches.map((m, k) => `
    <div class="match card" style="animation-delay:${k * .07}s">
      ${side(m.mine, m.mine.type === "Ask" ? "YOUR ASK" : "YOUR BID", true)}
      <div class="link"><span class="orb">✦</span></div>
      ${side(m.theirs, m.theirs.type === "Bid" ? "THEIR BID" : "THEIR ASK", false)}
      <div class="why">${esc(m.direction)} · in common: ${m.shared.map(s => `<i>${esc(s)}</i>`).join("")}</div>
    </div>`).join("") : `<div class="card empty">No matches yet. As more community leaders fill in their stars, matches appear here.</div>`;
}
function setMatchCount(n) { const b = $("#matchCount"); b.textContent = n; b.classList.toggle("hidden", !n); }
async function refreshMatchCount() { try { setMatchCount((await api("/api/matches")).matches.length); } catch (_) {} }

/* ------------------------------------------------------------ reactions (0.2) */
const isAdminOnly = () => !!(S.admin && S.me && S.me.role === "admin");
async function loadReactions() {
  S.reactions = S.me ? (await api("/api/reactions")).reactions : [];
  const n = S.reactions.filter(r => r.side === "received" && r.status === "New").length;
  const b = $("#reactCount"); b.textContent = n; b.classList.toggle("hidden", !n);
}
async function refreshCounts() { refreshMatchCount(); try { await loadReactions(); } catch (_) {} }
function reactBtn(it) {
  if (!S.me || it.leader_id === S.me.id) return `<span class="muted small">${it.leader_id === S.me?.id ? "Yours" : ""}</span>`;
  const sent = S.reactions.find(r => r.side === "sent" && r.item_id === it.id);
  if (sent) return `<span class="pill ro rs ${sent.status}" title="See the Reactions tab">${sent.status === "New" ? "Reacted ✓" : sent.status}</span>`;
  if (it.state !== "Open" || isAdminOnly()) return "";
  return `<button class="btn sm react ${it.type}" data-id="${it.id}">${it.type === "Ask" ? "I can help" : "Interested"}</button>`;
}
const reactModal = $("#reactModal");
let reactItem = null;
function openReact(id) {
  reactItem = S.market.find(i => i.id === id) || S.matchItems?.find(i => i.id === id); if (!reactItem) return;
  const ask = reactItem.type === "Ask";
  $("#reactTitle").textContent = ask ? "I can help" : "I'm interested";
  $("#reactItem").innerHTML = `<span class="pill ${reactItem.type}">${reactItem.type.toUpperCase()}</span> <b>${esc(reactItem.title)}</b>
    <small>${esc(reactItem.who)}${reactItem.node ? " · " + esc(reactItem.node) : ""}${reactItem.country ? " · " + esc(reactItem.country) : ""}</small>`;
  $("#reactLabel").textContent = ask ? `How can ${S.me.name} help? (optional)` : `Why is ${S.me.name} interested? (optional)`;
  $("#reactForm").reset(); $("#reactErr").textContent = "";
  reactModal.classList.remove("hidden"); setTimeout(() => $("textarea", reactModal).focus(), 50);
}
document.addEventListener("click", e => { const b = e.target.closest(".react"); if (b) openReact(+b.dataset.id); });
$("#reactCancel").addEventListener("click", () => reactModal.classList.add("hidden"));
reactModal.addEventListener("click", e => { if (e.target === reactModal) reactModal.classList.add("hidden"); });
$("#reactForm").addEventListener("submit", async e => {
  e.preventDefault();
  try {
    await api("/api/reactions", { method: "POST", body: { item_id: reactItem.id, message: e.target.message.value } });
    reactModal.classList.add("hidden");
    sparks($("#tabs [data-tab=reactions]"), reactItem.type === "Ask" ? "#FFD60A" : "#D9CCFF");
    toast(`Sent to ${reactItem.who} ✦ You'll see the answer under Reactions.`);
    await loadReactions();
    if (S.tab === "market") renderMarket(); else if (S.tab === "matches") loadMatches();
  } catch (err) { $("#reactErr").textContent = err.message; }
});

function reactionCard(r) {
  const recv = r.side === "received", o = r.other, ask = r.type === "Ask";
  const what = recv ? (ask ? "can help with your ask" : "is interested in your bid") : (ask ? "you offered help with their ask" : "you are interested in their bid");
  const contact = r.status === "Accepted" ? `<div class="contact">${o.npub ? `<span>Nostr: ${esc(o.npub)}</span>` : ""}${o.email ? `<span>Email: <a href="mailto:${esc(o.email)}">${esc(o.email)}</a></span>` : ""}${!o.npub && !o.email ? `<span class="muted">No npub or email on file yet: ask the admin.</span>` : ""}</div>` : "";
  let act = "";
  if (recv && r.status === "New") act = `<button class="btn sm gold answer" data-s="Accepted">Accept</button><button class="btn sm ghost answer" data-s="Declined">Decline</button>`;
  else if (recv && r.status === "Declined") act = `<button class="btn sm ghost answer" data-s="Accepted">Accept after all</button>`;
  else if (!recv && r.status === "New") act = `<button class="btn sm danger withdraw">Withdraw</button>`;
  return `<div class="rcard card ${r.status}" data-id="${r.id}">
    <div class="rtop"><span class="pill ${r.type}">${recv ? "YOUR" : "THEIR"} ${r.type.toUpperCase()}</span><b>${esc(r.title)}</b><span class="pill ro rs ${r.status}">${r.status}</span></div>
    <div class="rfrom"><div class="avatar sm">${esc(initials(o.name))}</div><div><b>${esc(o.name)}</b><small>${esc([o.node, o.country].filter(Boolean).join(" · "))}</small></div></div>
    <div class="rmeta">${recv ? esc(o.name) + " " + what : what.charAt(0).toUpperCase() + what.slice(1)} · ${fmtDate(r.created_at)}</div>
    ${r.message ? `<blockquote>${esc(r.message)}</blockquote>` : ""}${contact}
    ${act ? `<div class="actions">${act}</div>` : ""}</div>`;
}
async function showReactions() {
  await loadReactions();
  const recv = S.reactions.filter(r => r.side === "received"), sent = S.reactions.filter(r => r.side === "sent");
  $("#recvN").textContent = recv.length ? `(${recv.length})` : ""; $("#sentN").textContent = sent.length ? `(${sent.length})` : "";
  const none = isAdminOnly() ? "Choose a community leader first (Entering for)." : null;
  $("#recvList").innerHTML = recv.map(reactionCard).join("") || `<div class="card empty">${none || "No reactions yet. They arrive when another leader clicks “I can help” or “I'm interested” on your asks and bids."}</div>`;
  $("#sentList").innerHTML = sent.map(reactionCard).join("") || `<div class="card empty">${none || "Nothing sent yet. React from All Bids & Asks or My Matches."}</div>`;
}
$("#tab-reactions").addEventListener("click", async e => {
  const card = e.target.closest(".rcard"); if (!card) return;
  const id = +card.dataset.id;
  try {
    if (e.target.classList.contains("answer")) {
      const st = e.target.dataset.s;
      await api(`/api/reactions/${id}`, { method: "PUT", body: { status: st } });
      if (st === "Accepted") { sparks(e.target); toast("Accepted ✦ You now both see each other's contact details."); } else toast("Declined.");
      showReactions();
    } else if (e.target.classList.contains("withdraw")) {
      if (!e.target.classList.contains("armed")) {
        e.target.classList.add("armed"); e.target.textContent = "Sure?";
        setTimeout(() => { e.target.classList.remove("armed"); e.target.textContent = "Withdraw"; }, 3000); return;
      }
      await api(`/api/reactions/${id}`, { method: "DELETE" }); toast("Withdrawn."); showReactions();
    }
  } catch (err) { toast(err.message, true); }
});

/* ------------------------------------------------------------ admin */
async function loadLeaders() {
  if (!S.admin) return;
  S.leaders = (await api("/api/admin/leaders")).leaders;
  const leaders = S.leaders.filter(l => l.role !== "admin");
  const sel = $("#leaderSelect");
  sel.innerHTML = `<option value="">— choose a community leader —</option>` +
    leaders.map(l => `<option value="${l.id}">${esc(l.name)}${l.node ? " · " + esc(l.node) : ""}</option>`).join("");
  sel.value = S.me && S.me.role !== "admin" ? S.me.id : "";
  $("#countries").innerHTML = [...new Set(S.leaders.map(l => l.country).filter(Boolean))].map(c => `<option value="${esc(c)}">`).join("");
  $("#leaderBody").innerHTML = S.leaders.map(l => `<tr><td class="t">${esc(l.name)}</td><td>${esc(l.node)}</td><td>${esc(l.country)}</td>
    <td>${esc(l.npub)}</td><td>${esc(l.email)}</td><td>${esc(l.role)}${l.sample ? " (sample)" : ""}</td>
    <td>${l.role === "admin" ? "" : `<button class="btn sm gold actas" data-id="${l.id}">Enter bids &amp; asks</button>`}</td></tr>`).join("");
  const codes = (await api("/api/admin/codes")).codes;
  $("#codeBody").innerHTML = codes.length ? codes.map(c => `<tr data-lid="${c.leader_id}"><td class="t">${esc(c.name)}</td><td>${esc(c.node)}</td><td>${esc(c.country)}</td>
    <td>${esc(c.email)}</td><td class="nowrap"><code class="code">${esc(c.code)}</code></td>
    <td><div class="actions"><button class="btn sm copy" data-code="${esc(c.code)}">Copy</button><button class="btn sm gold handed">Handed over ✓</button></div></td></tr>`).join("")
    : `<tr><td colspan="6" class="empty">Every code has been handed over.</td></tr>`;
}
$("#codeBody").addEventListener("click", async e => {
  const tr = e.target.closest("tr[data-lid]"); if (!tr) return;
  try {
    if (e.target.classList.contains("copy")) {
      await navigator.clipboard.writeText(e.target.dataset.code); toast("Code copied.");
    } else if (e.target.classList.contains("handed")) {
      await api(`/api/admin/codes/${tr.dataset.lid}`, { method: "DELETE" }); toast("Marked as handed over."); loadLeaders();
    }
  } catch (err) { toast(err.message, true); }
});
async function actAs(id) {
  await api("/api/admin/act-as", { method: "POST", body: { leader_id: id || null } });
  await loadMe(); await loadMine(); renderAll(); show("mine"); refreshCounts();
  $("#leaderbar").classList.remove("flash"); void $("#leaderbar").offsetWidth; $("#leaderbar").classList.add("flash");
}
$("#leaderSelect").addEventListener("change", e => actAs(e.target.value));
$("#leaderBody").addEventListener("click", e => { const b = e.target.closest(".actas"); if (b) actAs(b.dataset.id); });
$("#exportBtn").addEventListener("click", async () => {
  try {
    const d = await api("/api/admin/export");
    const a = document.createElement("a"); const stamp = new Date().toISOString().slice(0, 16).replace(/[:T]/g, "-");
    a.href = URL.createObjectURL(new Blob([JSON.stringify(d, null, 2)], { type: "application/json" }));
    a.download = `node_market_export_${stamp}.json`; a.click(); URL.revokeObjectURL(a.href);
    toast(`Exported ${d.leaders.length} leaders and ${d.items.length} bids & asks.`);
  } catch (e) { toast(e.message, true); }
});
$("#importFile").addEventListener("change", async e => {
  const f = e.target.files[0]; if (!f) return;
  try {
    const rep = await api("/api/admin/import-leaders", { method: "POST", body: JSON.parse(await f.text()) });
    $("#importReport").textContent = JSON.stringify(rep, null, 2); $("#importReport").classList.remove("hidden");
    toast(`Import: ${rep.added} added, ${rep.updated} updated, ${rep.items_added} bids & asks.`);
    await loadLeaders();
  } catch (err) { toast("Import failed: " + err.message, true); }
  e.target.value = "";
});

/* new community leader */
const modal = $("#leaderModal");
$("#newLeaderBtn").addEventListener("click", () => { $("#leaderForm").reset(); $("#leaderErr").textContent = ""; modal.classList.remove("hidden"); setTimeout(() => $('[name="name"]', modal).focus(), 50); });
$("#leaderCancel").addEventListener("click", () => modal.classList.add("hidden"));
modal.addEventListener("click", e => { if (e.target === modal) modal.classList.add("hidden"); });
addEventListener("keydown", e => { if (e.key === "Escape") { modal.classList.add("hidden"); reactModal.classList.add("hidden"); $("#detailsModal").classList.add("hidden"); closeWhen(false); } });
$("#leaderForm").addEventListener("submit", async e => {
  e.preventDefault();
  const d = Object.fromEntries(new FormData(e.target));
  try {
    const res = await api("/api/admin/leaders", { method: "POST", body: d });
    d.code = res.code;     // made by the server for a new leader; null when an existing leader keeps their code
    modal.classList.add("hidden");
    await loadMe(); await loadMine(); await loadLeaders(); renderAll(); show("mine");
    if (d.code) {
      toast(`${res.what === "updated" ? "Updated" : "Welcome"} ${d.name}! Login code: ${d.code} (also under Admin › New codes)`);
      $("#lbNode").textContent += `  ·  login code ${d.code}`;
    } else toast(`Updated ${d.name}. Their login code is unchanged.`);
    const block = $("#bidBlock"); $(".world input", block).focus({ preventScroll: true });
    block.scrollIntoView({ behavior: "smooth", block: "start" });
    sparks($("#leaderbar"));
  } catch (err) { $("#leaderErr").textContent = err.message; }
});

/* my details: a leader edits their own country, npub and email (name and node stay with the admin) */
const detailsModal = $("#detailsModal");
$("#detailsBtn").addEventListener("click", () => {
  const f = $("#detailsForm");
  f.country.value = S.me.country || ""; f.npub.value = S.me.npub || ""; f.email.value = S.me.email || "";
  $("#detailsWho").textContent = [S.me.name, S.me.node].filter(Boolean).join(" · ");
  $("#detailsErr").textContent = ""; detailsModal.classList.remove("hidden"); setTimeout(() => f.npub.focus(), 50);
});
$("#detailsCancel").addEventListener("click", () => detailsModal.classList.add("hidden"));
detailsModal.addEventListener("click", e => { if (e.target === detailsModal) detailsModal.classList.add("hidden"); });
$("#detailsForm").addEventListener("submit", async e => {
  e.preventDefault();
  const f = e.target;
  try {
    await api("/api/me", { method: "PUT", body: { country: f.country.value, npub: f.npub.value.trim(), email: f.email.value } });
    detailsModal.classList.add("hidden");
    await loadMe(); renderAll(); if (S.admin) loadLeaders();
    toast(`Saved: details of ${S.me.name} ✦`);
  } catch (err) { $("#detailsErr").textContent = err.message; }
});

/* ------------------------------------------------------------ navigation and start */
function show(tab) {
  S.tab = tab;
  $$("#tabs button").forEach(b => b.classList.toggle("on", b.dataset.tab === tab));
  ["mine", "market", "matches", "reactions", "admin"].forEach(t => $("#tab-" + t).classList.toggle("hidden", t !== tab));
  closeWhen(false);
  if (tab === "market") loadMarket().catch(e => toast(e.message, true));
  if (tab === "matches") loadMatches().catch(e => toast(e.message, true));
  if (tab === "reactions") showReactions().catch(e => toast(e.message, true));
  if (tab === "admin") loadLeaders().catch(e => toast(e.message, true));
}
$("#tabs").addEventListener("click", e => { const b = e.target.closest("button"); if (b) show(b.dataset.tab); });

async function loadMe() { const d = await api("/api/me"); S.me = d.user; S.admin = d.admin; S.max = d.max; $("#ver").textContent = "version " + d.version; return d; }
async function loadMine() { S.items = S.me ? (await api("/api/my-items")).items : []; }

function renderAll() {
  const forAdminOnly = S.admin && S.me && S.me.role === "admin";      // admin has not chosen a leader yet
  $("#whoName").textContent = S.admin ? (forAdminOnly ? "Admin" : `Admin → ${S.me.name}`) : S.me.name;
  $("#adminTab").classList.toggle("hidden", !S.admin);
  $("#leaderbar").classList.toggle("hidden", !S.admin);
  $("#lbAvatar").textContent = forAdminOnly ? "✦" : initials(S.me.name);
  $("#lbName").textContent = forAdminOnly ? "Choose or add a community leader" : S.me.name;
  $("#lbNode").textContent = forAdminOnly ? "Then fill in their BID and ASK stars" : [S.me.node, S.me.country].filter(Boolean).join(" · ");
  $("#bidBlock").classList.toggle("hidden", !!forAdminOnly);
  $("#askBlock").classList.toggle("hidden", !!forAdminOnly);
  $("#detailsBtn").classList.toggle("hidden", !!forAdminOnly);
  if (S.admin) $("#leaderSelect").value = forAdminOnly ? "" : S.me.id;
  renderMine();
}

async function start() {
  if (!start.done) { setupStar($("#bidBlock"), "Bid"); setupStar($("#askBlock"), "Ask"); start.done = true; }
  const d = await loadMe();
  if (!d.user) { $("#login").classList.remove("hidden"); $("#app").classList.add("hidden"); setTimeout(() => $("#code").focus(), 50); return; }
  $("#login").classList.add("hidden"); $("#app").classList.remove("hidden");
  await loadMine(); if (S.admin) await loadLeaders(); renderAll(); refreshCounts();
}
$("#loginForm").addEventListener("submit", async e => {
  e.preventDefault(); $("#loginErr").textContent = "";
  try { await api("/api/login", { method: "POST", body: { code: $("#code").value } }); $("#code").value = ""; await start(); }
  catch (err) { $("#loginErr").textContent = err.message; }
});
$("#peek").addEventListener("click", () => { const c = $("#code"), show = c.type === "password";
  c.type = show ? "text" : "password"; $("#peek").classList.toggle("on", show); $("#peek").title = show ? "Hide code" : "Show code"; c.focus(); });
$("#logout").addEventListener("click", async () => { await api("/api/logout", { method: "POST" }); location.reload(); });
start().catch(e => toast(e.message, true));
