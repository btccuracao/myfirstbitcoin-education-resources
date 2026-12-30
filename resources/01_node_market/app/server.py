#!/usr/bin/env python3
"""Node Market - proof of concept for the My First Bitcoin community.

Every community leader offers up to 5 things (BIDS) and asks up to 5 things (ASKS).
Python standard library only (http.server + sqlite3): nothing to install.

  python3 server.py                          start on http://127.0.0.1:8765
  python3 server.py --host 0.0.0.0           let others on the same Wi-Fi open it
  python3 server.py --import data/leaders.json   import / update community leaders
  python3 server.py --export export.json     export all data (leaders + bids + asks)
  python3 server.py --reset                  empty database, load data/leaders.json and the demo bids/asks

Version 0.2: optional start/end time per item (an item past its end time shows as Expired, stops matching and frees
its place), a frequency (Once, Weekly, Monthly, Quarterly, Ongoing), reactions on other leaders' items (accept to
swap contact details), and new leaders' codes kept for the admin until they are handed over.

Same layout as the SSETP workshop app: storage (all SQL) and identity (codes, sessions)
are kept apart, so the backend can later move to PHP/MySQL on Bluehost or to PearBoard.
"""
import argparse
import hashlib
import hmac
import http.cookies
import json
import os
import re
import secrets
import shutil
import sqlite3
import sys
import time
from datetime import date, datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(HERE, "data", "node_market.db")
STATIC = os.path.join(HERE, "static")
VERSION = "0.2 (29-Oct-2026)"
MAX_PER_TYPE = 5
MAX_TITLE = 120
MAX_DESC = 1000
TYPES = ("Bid", "Ask")
STATUSES = ("Open", "Closed")
FREQUENCIES = ("Once", "Weekly", "Monthly", "Quarterly", "Ongoing")
REACTION_STATES = ("New", "Accepted", "Declined")
MAX_MESSAGE = 500
CODE_ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"     # no 0/O and 1/I/L to confuse
PRIVATE = os.path.join(HERE, "private")

# ------------------------------------------------------------------ storage (every SQL statement lives here)
SCHEMA = """
CREATE TABLE IF NOT EXISTS leaders (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL,
  node TEXT NOT NULL DEFAULT '',
  country TEXT NOT NULL DEFAULT '',
  npub TEXT NOT NULL DEFAULT '',
  email TEXT NOT NULL DEFAULT '',
  role TEXT NOT NULL DEFAULT 'leader',          -- leader | admin
  code_hash TEXT NOT NULL DEFAULT '',
  sample INTEGER NOT NULL DEFAULT 0,             -- 1 = demo leader, not a real person
  created_at TEXT NOT NULL,
  UNIQUE(name, node)
);
CREATE TABLE IF NOT EXISTS items (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  leader_id INTEGER NOT NULL REFERENCES leaders(id) ON DELETE CASCADE,
  type TEXT NOT NULL CHECK (type IN ('Bid','Ask')),
  title TEXT NOT NULL,
  description TEXT NOT NULL DEFAULT '',
  status TEXT NOT NULL DEFAULT 'Open' CHECK (status IN ('Open','Closed')),
  input_date TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  frequency TEXT NOT NULL DEFAULT 'Once',        -- 0.2: Once | Weekly | Monthly | Quarterly | Ongoing
  start_at TEXT NOT NULL DEFAULT '',             -- 0.2: local time YYYY-MM-DDTHH:MM, or empty
  end_at TEXT NOT NULL DEFAULT ''                -- 0.2: after this the item shows as Expired
);
CREATE INDEX IF NOT EXISTS items_leader ON items(leader_id, type);
CREATE TABLE IF NOT EXISTS reactions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  item_id INTEGER NOT NULL REFERENCES items(id) ON DELETE CASCADE,
  from_leader_id INTEGER NOT NULL REFERENCES leaders(id) ON DELETE CASCADE,
  message TEXT NOT NULL DEFAULT '',
  status TEXT NOT NULL DEFAULT 'New' CHECK (status IN ('New','Accepted','Declined')),
  created_at TEXT NOT NULL,
  answered_at TEXT NOT NULL DEFAULT '',
  UNIQUE(item_id, from_leader_id)
);
CREATE TABLE IF NOT EXISTS pending_codes (       -- a new leader's code in plain text, only until the admin hands it over
  leader_id INTEGER PRIMARY KEY REFERENCES leaders(id) ON DELETE CASCADE,
  code TEXT NOT NULL,
  created_at TEXT NOT NULL
);
"""
ITEM_COLUMNS_02 = {"frequency": "TEXT NOT NULL DEFAULT 'Once'", "start_at": "TEXT NOT NULL DEFAULT ''",
                   "end_at": "TEXT NOT NULL DEFAULT ''"}


def db():
    con = sqlite3.connect(DB_PATH, timeout=10)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    return con


def now_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def now_local():
    """Start and end times are typed in local time (datetime-local), so they are compared with local time."""
    return datetime.now().strftime("%Y-%m-%dT%H:%M")


def storage_init():
    """Create the tables, or bring a 0.1 database up to 0.2 (a copy is kept first; no data is removed)."""
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    with db() as con:
        cols = {r["name"] for r in con.execute("PRAGMA table_info(items)")}
    missing = [c for c in ITEM_COLUMNS_02 if cols and c not in cols]
    if missing:
        backup = DB_PATH.replace(".db", f"_backup_before_v0.2_{datetime.now():%Y%m%d_%H%M%S}.db")
        shutil.copy2(DB_PATH, backup)
        with db() as con:
            for c in missing:
                con.execute(f"ALTER TABLE items ADD COLUMN {c} {ITEM_COLUMNS_02[c]}")
        print(f"Database brought up to 0.2 (added {', '.join(missing)}). Copy of the old one: {backup}")
    with db() as con:
        con.executescript(SCHEMA)


def leader_public(r):
    return {k: r[k] for k in ("id", "name", "node", "country", "npub", "email", "role", "sample")}


def storage_leaders():
    with db() as con:
        return [leader_public(r) for r in con.execute("SELECT * FROM leaders ORDER BY country, node, name")]


def storage_leader(lid):
    with db() as con:
        r = con.execute("SELECT * FROM leaders WHERE id=?", (lid,)).fetchone()
        return leader_public(r) if r else None


def storage_all_leader_hashes():
    with db() as con:
        return [(r["id"], r["code_hash"]) for r in con.execute("SELECT id, code_hash FROM leaders WHERE code_hash<>''")]


def storage_upsert_leader(d):
    """Insert or update a leader keyed on (name, node). A code is hashed; an empty code keeps the old one."""
    name = clean(d.get("name"), 120)
    node = clean(d.get("node"), 120)
    if not name:
        raise ValueError("every leader needs a name")
    role = d.get("role") if d.get("role") in ("leader", "admin") else "leader"
    fields = {
        "country": clean(d.get("country"), 80), "npub": clean(d.get("npub"), 200),
        "email": clean(d.get("email"), 200), "role": role, "sample": 1 if d.get("sample") else 0,
    }
    code = str(d.get("code") or "").strip()
    with db() as con:
        r = con.execute("SELECT id FROM leaders WHERE name=? AND node=?", (name, node)).fetchone()
        if r:
            sets = ", ".join(f"{k}=?" for k in fields)
            con.execute(f"UPDATE leaders SET {sets} WHERE id=?", (*fields.values(), r["id"]))
            if code:
                con.execute("UPDATE leaders SET code_hash=? WHERE id=?", (hash_code(code), r["id"]))
            return r["id"], "updated"
        cur = con.execute(
            "INSERT INTO leaders (name, node, country, npub, email, role, sample, code_hash, created_at) VALUES (?,?,?,?,?,?,?,?,?)",
            (name, node, fields["country"], fields["npub"], fields["email"], role, fields["sample"],
             hash_code(code) if code else "", now_iso()))
        return cur.lastrowid, "added"


def storage_find_leader(name, node):
    with db() as con:
        r = con.execute("SELECT * FROM leaders WHERE name=? AND node=?", (clean(name, 120), clean(node, 120))).fetchone()
        return leader_public(r) if r else None


def storage_update_my_details(leader_id, f):
    """A leader changes their own country, npub and email. Name, node, role and code stay with the admin."""
    with db() as con:
        sets = ", ".join(f"{k}=?" for k in f)
        con.execute(f"UPDATE leaders SET {sets} WHERE id=?", (*f.values(), leader_id))


ITEM_SELECT = """SELECT i.*, l.name AS who, l.node, l.country, l.npub, l.email, l.sample
                 FROM items i JOIN leaders l ON l.id = i.leader_id"""


def item_out(r):
    d = {k: r[k] for k in ("id", "leader_id", "type", "title", "description", "status", "input_date", "updated_at",
                           "frequency", "start_at", "end_at", "who", "node", "country", "npub", "email", "sample")}
    d["expired"] = bool(d["end_at"]) and d["end_at"] <= now_local()
    d["state"] = "Expired" if d["status"] == "Open" and d["expired"] else d["status"]    # Open | Expired | Closed
    return d


def storage_items(leader_id=None):
    with db() as con:
        if leader_id is None:
            rows = con.execute(ITEM_SELECT + " ORDER BY i.input_date DESC, i.id DESC")
        else:
            rows = con.execute(ITEM_SELECT + " WHERE i.leader_id=? ORDER BY i.type, i.id", (leader_id,))
        return [item_out(r) for r in rows]


def storage_item(item_id):
    with db() as con:
        r = con.execute(ITEM_SELECT + " WHERE i.id=?", (item_id,)).fetchone()
        return item_out(r) if r else None


def storage_count_open(leader_id, typ, skip_id=None):
    """Open items that take a place: an expired item frees its place."""
    with db() as con:
        return con.execute("SELECT COUNT(*) FROM items WHERE leader_id=? AND type=? AND status='Open' "
                           "AND (end_at='' OR end_at>?) AND id<>?",
                           (leader_id, typ, now_local(), skip_id or 0)).fetchone()[0]


def storage_add_items(leader_id, typ, entries, input_date=None):
    d = input_date or date.today().isoformat()
    with db() as con:
        for e in entries:
            con.execute("INSERT INTO items (leader_id, type, title, description, status, input_date, updated_at, "
                        "frequency, start_at, end_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                        (leader_id, typ, e["title"], e["description"], e.get("status", "Open"), d, now_iso(),
                         e.get("frequency", "Once"), e.get("start_at", ""), e.get("end_at", "")))


def storage_update_item(item_id, f):
    with db() as con:
        con.execute("UPDATE items SET title=?, description=?, status=?, frequency=?, start_at=?, end_at=?, updated_at=? "
                    "WHERE id=?", (f["title"], f["description"], f["status"], f["frequency"], f["start_at"],
                                   f["end_at"], now_iso(), item_id))


def storage_delete_item(item_id):
    with db() as con:
        con.execute("DELETE FROM items WHERE id=?", (item_id,))


REACTION_SELECT = """SELECT r.*, i.type, i.title, i.description, i.leader_id AS owner_id,
       o.name AS owner_name, o.node AS owner_node, o.country AS owner_country, o.npub AS owner_npub, o.email AS owner_email,
       f.name AS from_name, f.node AS from_node, f.country AS from_country, f.npub AS from_npub, f.email AS from_email
  FROM reactions r JOIN items i ON i.id = r.item_id
  JOIN leaders o ON o.id = i.leader_id JOIN leaders f ON f.id = r.from_leader_id"""


def reaction_out(r, viewer_id):
    """The other leader's npub and email are shown only after the owner has accepted."""
    received = r["owner_id"] == viewer_id
    p = "from_" if received else "owner_"
    d = {k: r[k] for k in ("id", "item_id", "message", "status", "created_at", "answered_at", "type", "title", "description")}
    d["side"] = "received" if received else "sent"
    d["other"] = {"name": r[p + "name"], "node": r[p + "node"], "country": r[p + "country"]}
    if r["status"] == "Accepted":
        d["other"].update(npub=r[p + "npub"], email=r[p + "email"])
    return d


def storage_reactions(leader_id):
    with db() as con:
        rows = con.execute(REACTION_SELECT + " WHERE i.leader_id=? OR r.from_leader_id=? ORDER BY r.id DESC",
                           (leader_id, leader_id)).fetchall()
    return [reaction_out(r, leader_id) for r in rows]


def storage_reaction(rid):
    with db() as con:
        return con.execute(REACTION_SELECT + " WHERE r.id=?", (rid,)).fetchone()


def storage_add_reaction(item_id, from_id, message):
    with db() as con:
        if con.execute("SELECT 1 FROM reactions WHERE item_id=? AND from_leader_id=?", (item_id, from_id)).fetchone():
            raise ValueError("You have already reacted to this one. See the Reactions tab.")
        con.execute("INSERT INTO reactions (item_id, from_leader_id, message, created_at) VALUES (?,?,?,?)",
                    (item_id, from_id, message, now_iso()))


def storage_answer_reaction(rid, status):
    with db() as con:
        con.execute("UPDATE reactions SET status=?, answered_at=? WHERE id=?", (status, now_iso(), rid))


def storage_delete_reaction(rid):
    with db() as con:
        con.execute("DELETE FROM reactions WHERE id=?", (rid,))


def storage_add_pending_code(leader_id, code):
    with db() as con:
        con.execute("INSERT OR REPLACE INTO pending_codes (leader_id, code, created_at) VALUES (?,?,?)",
                    (leader_id, code, now_iso()))


def storage_pending_codes():
    with db() as con:
        return [dict(r) for r in con.execute(
            """SELECT p.leader_id, p.code, p.created_at, l.name, l.node, l.country, l.email
                 FROM pending_codes p JOIN leaders l ON l.id = p.leader_id ORDER BY p.created_at""")]


def storage_pending_code_handed(leader_id):
    """The admin has given the code to the leader: the plain text is removed, only the hash stays."""
    with db() as con:
        con.execute("DELETE FROM pending_codes WHERE leader_id=?", (leader_id,))


def ledger_add_code(leader, code):
    """Runy's private list of handed-out codes (private/, chmod 600, never uploaded)."""
    os.makedirs(PRIVATE, exist_ok=True)
    path = os.path.join(PRIVATE, "codes_handed_out.md")
    new = not os.path.exists(path)
    with open(path, "a", encoding="utf-8") as fh:
        if new:
            fh.write("# Node Market — codes handed out (PRIVATE, never upload)\n\n"
                     "| Date | Name | Node | Country | Code | Note |\n|---|---|---|---|---|---|\n")
        cell = lambda v: str(v or "").replace("|", "/")
        fh.write(f"| {datetime.now():%d-%b-%Y} | {cell(leader['name'])} | {cell(leader['node'])} | "
                 f"{cell(leader['country'])} | `{code}` | added in the app by the admin |\n")
    os.chmod(path, 0o600)


def storage_export():
    with db() as con:
        items = [dict(r) for r in con.execute("SELECT * FROM items ORDER BY id")]
        reactions = [dict(r) for r in con.execute("SELECT * FROM reactions ORDER BY id")]
    return {"app": "Node Market", "version": VERSION, "exported_at": now_iso(),
            "leaders": storage_leaders(), "items": items, "reactions": reactions}


# ------------------------------------------------------------------ identity (codes and sessions)
SESSIONS = {}          # token -> {"leader_id", "seen"}
SESSION_IDLE = 8 * 3600
FAILED = {}            # ip -> [timestamps]


def hash_code(code):
    code = normalize_code(code)
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", code.encode(), salt.encode(), 200_000)
    return f"pbkdf2${salt}${dk.hex()}"


def check_code(code, stored):
    try:
        _, salt, hexdk = stored.split("$")
    except ValueError:
        return False
    dk = hashlib.pbkdf2_hmac("sha256", normalize_code(code).encode(), salt.encode(), 200_000)
    return hmac.compare_digest(dk.hex(), hexdk)


def normalize_code(s):
    return re.sub(r"[\s\-]+", "", str(s)).upper()[:100]


def new_code():
    c = "".join(secrets.choice(CODE_ALPHABET) for _ in range(8))
    return f"NODE-{c[:4]}-{c[4:]}"


def identity_login(code, ip):
    recent = [t for t in FAILED.get(ip, []) if t > time.time() - 900]
    if len(recent) >= 8:
        return None, "Too many attempts. Please wait 15 minutes."
    for lid, h in storage_all_leader_hashes():
        if check_code(code, h):
            token = secrets.token_urlsafe(32)
            SESSIONS[token] = {"leader_id": lid, "seen": time.time(), "acting_as": None}
            return token, None
    FAILED[ip] = recent + [time.time()]
    return None, "This code is not valid."


def identity_current(token):
    """Returns (logged-in leader, leader the bids and asks are entered for). An admin can enter for any leader."""
    s = SESSIONS.get(token or "")
    if not s or time.time() - s["seen"] > SESSION_IDLE:
        SESSIONS.pop(token or "", None)
        return None, None
    s["seen"] = time.time()
    real = storage_leader(s["leader_id"])
    if not real:
        return None, None
    acting = storage_leader(s["acting_as"]) if real["role"] == "admin" and s.get("acting_as") else None
    return real, acting or real


# ------------------------------------------------------------------ matching
STOP = set("""a an the and or of to for in on with your you my me i we our how what why when where who is are be
can could will would about into from by at as it its this that these those any anyone some more most need needs
wanted want info information help learn learning know knows run running set setting up create creating make making
use using get getting do doing new good small short class""".split())
# words that mean the same thing for matching
SYNONYMS = {
    "lnbits": "lnbits", "ln": "lightning", "lightning": "lightning",
    "multisig": "multisig", "multisignature": "multisig", "multi": "multisig", "signature": "multisig",
    "geyser": "geyser", "crowdfunding": "geyser", "fund": "geyser", "fundraising": "geyser",
    "ai": "ai", "agent": "ai", "agents": "ai", "llm": "ai",
    "business": "business", "businesses": "business", "merchant": "business", "merchants": "business",
    "shop": "business", "store": "business", "commerce": "business", "ecommerce": "business",
    "btcpay": "btcpay", "boltcard": "boltcard", "bolt": "boltcard", "card": "card", "cards": "card",
    "node": "node", "nodes": "node", "nostr": "nostr", "npub": "nostr",
    "wallet": "wallet", "wallets": "wallet", "self": "custody", "custody": "custody",
    "exercise": "exercise", "exercises": "exercise", "game": "exercise", "games": "exercise",
    "workshop": "workshop", "workshops": "workshop", "training": "workshop", "course": "workshop",
    "mentor": "mentorship", "mentoring": "mentorship", "mentorship": "mentorship", "coaching": "mentorship",
    "education": "education", "educational": "education", "teaching": "education", "teacher": "education",
    "teachers": "education", "school": "education", "classroom": "education",
    "film": "video", "films": "video", "video": "video", "videos": "video",
    "test": "testing", "tester": "testing", "testers": "testing", "testing": "testing",
    "cbdc": "cbdc", "bitcoin": "bitcoin", "btc": "bitcoin", "sats": "bitcoin", "satoshi": "bitcoin",
}
# terms that appear in almost everything in this community: they never make a match on their own
WEAK = {"bitcoin", "education", "online"}


def terms(text):
    out = set()
    for w in re.findall(r"[a-z0-9]+", text.lower()):
        if len(w) < 2 or w in STOP:
            continue
        if w in SYNONYMS:
            out.add(SYNONYMS[w])
            continue
        for suf in ("ing", "es", "s"):
            if w.endswith(suf) and len(w) - len(suf) >= 4:
                w = w[: -len(suf)]
                break
        out.add(SYNONYMS.get(w, w))
    return out


def find_matches(leader_id):
    """My open Asks against other leaders' open Bids, and my open Bids against their open Asks. Expired items do not match."""
    items = [i for i in storage_items() if i["state"] == "Open"]
    mine = [i for i in items if i["leader_id"] == leader_id]
    others = [i for i in items if i["leader_id"] != leader_id]
    cache = {i["id"]: terms(i["title"] + " " + i["description"]) for i in items}
    title_terms = {i["id"]: terms(i["title"]) for i in items}
    out = []
    for m in mine:
        want = "Bid" if m["type"] == "Ask" else "Ask"
        for o in others:
            if o["type"] != want:
                continue
            shared = cache[m["id"]] & cache[o["id"]]
            strong = shared - WEAK
            if not strong:
                continue
            in_titles = title_terms[m["id"]] & title_terms[o["id"]] - WEAK
            score = len(strong) + len(in_titles)
            if score < 2:
                continue
            out.append({"score": score, "shared": sorted(strong), "mine": m, "theirs": o,
                        "direction": "Your ask meets their bid" if m["type"] == "Ask" else "Your bid meets their ask"})
    out.sort(key=lambda x: (-x["score"], x["mine"]["type"], x["mine"]["id"]))
    return out


# ------------------------------------------------------------------ input checks
def clean(s, n):
    s = str(s or "").replace("\r\n", "\n")
    s = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", s)
    return s.strip()[:n]


def clean_when(e, old=None):
    """Frequency, start and end of one bid or ask. A date alone gets a time: 00:00 for a start, 23:59 for an end."""
    old = old or {"frequency": "Once", "start_at": "", "end_at": ""}
    freq = e.get("frequency", old["frequency"]) or "Once"
    if freq not in FREQUENCIES:
        raise ValueError("Frequency must be one of: " + ", ".join(FREQUENCIES) + ".")
    out = {"frequency": freq}
    for key, default_time in (("start_at", "00:00"), ("end_at", "23:59")):
        v = str(e.get(key, old[key]) or "").strip().replace(" ", "T")[:16]
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", v):
            v += "T" + default_time
        if v:
            try:
                datetime.strptime(v, "%Y-%m-%dT%H:%M")
            except ValueError:
                raise ValueError(f"'{v}' is not a valid date and time.")
        out[key] = v
    if out["start_at"] and out["end_at"] and out["end_at"] <= out["start_at"]:
        raise ValueError("The end must come after the start.")
    return out


def import_leaders_payload(payload):
    rows = payload.get("leaders") if isinstance(payload, dict) else payload
    if not isinstance(rows, list):
        raise ValueError('expected {"leaders": [ ... ]} or a list of leaders')
    report = {"added": 0, "updated": 0, "items_added": 0, "errors": []}
    for n, d in enumerate(rows, 1):
        try:
            lid, what = storage_upsert_leader(d)
            report[what] += 1
            for typ, key in (("Bid", "bids"), ("Ask", "asks")):
                entries = []
                for e in (d.get(key) or [])[:MAX_PER_TYPE]:
                    e = {"title": clean(e.get("title") if isinstance(e, dict) else e, MAX_TITLE),
                         "description": clean(e.get("description", "") if isinstance(e, dict) else "", MAX_DESC),
                         **clean_when(e if isinstance(e, dict) else {})}
                    if e["title"] and storage_count_open(lid, typ) + len(entries) < MAX_PER_TYPE:
                        entries.append(e)
                if entries and what == "added":
                    storage_add_items(lid, typ, entries)
                    report["items_added"] += len(entries)
        except Exception as ex:  # one bad row does not stop the import
            report["errors"].append(f"row {n}: {ex}")
    return report


# ------------------------------------------------------------------ HTTP
MIME = {".html": "text/html", ".css": "text/css", ".js": "application/javascript", ".png": "image/png",
        ".svg": "image/svg+xml", ".json": "application/json", ".ico": "image/x-icon"}


class Handler(BaseHTTPRequestHandler):
    server_version = "NodeMarket"

    def log_message(self, fmt, *args):
        sys.stderr.write("%s  %s\n" % (datetime.now().strftime("%H:%M:%S"), fmt % args))

    # -- helpers
    def send(self, status, body, ctype="application/json", headers=None):
        data = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", ctype + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def token(self):
        c = http.cookies.SimpleCookie(self.headers.get("Cookie", ""))
        return c["NM_SID"].value if "NM_SID" in c else None

    def body(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n > 2_000_000:
            raise ValueError("request too large")
        if n and "application/json" not in (self.headers.get("Content-Type") or ""):
            raise ValueError("send JSON")
        return json.loads(self.rfile.read(n) or b"{}")

    def user(self):
        return identity_current(self.token())[1]

    # -- routes
    def do_GET(self):
        path = urlparse(self.path).path
        if path.startswith("/api/"):
            return self.api("GET", path)
        if path == "/":
            path = "/index.html"
        f = os.path.normpath(os.path.join(STATIC, path.lstrip("/")))
        if not f.startswith(STATIC) or not os.path.isfile(f):
            return self.send(404, b"Not found", "text/plain")
        with open(f, "rb") as fh:
            self.send(200, fh.read(), MIME.get(os.path.splitext(f)[1], "application/octet-stream"))

    def do_POST(self):
        self.api("POST", urlparse(self.path).path)

    def do_PUT(self):
        self.api("PUT", urlparse(self.path).path)

    def do_DELETE(self):
        self.api("DELETE", urlparse(self.path).path)

    def api(self, method, path):
        try:
            self.route(method, path)
        except ValueError as ex:
            self.send(400, {"error": str(ex)})
        except Exception as ex:
            self.log_message("ERROR %s", ex)
            self.send(500, {"error": "Something went wrong on the server."})

    def route(self, method, path):
        if method == "POST" and path == "/api/login":
            b = self.body()
            token, err = identity_login(str(b.get("code", "")), self.client_address[0])
            if not token:
                return self.send(401, {"error": err})
            return self.send(200, {"ok": True}, headers={
                "Set-Cookie": f"NM_SID={token}; HttpOnly; SameSite=Strict; Path=/"})
        if method == "POST" and path == "/api/logout":
            SESSIONS.pop(self.token() or "", None)
            return self.send(200, {"ok": True}, headers={"Set-Cookie": "NM_SID=; Max-Age=0; Path=/"})
        real, u = identity_current(self.token())
        if path == "/api/me" and method == "GET":
            return self.send(200, {"user": u, "admin": real if real and real["role"] == "admin" else None,
                                   "version": VERSION, "max": MAX_PER_TYPE})
        if not u:
            return self.send(401, {"error": "Please log in with your code."})

        if method == "PUT" and path == "/api/me":                 # my details: only country, npub and email
            b = self.body()
            f = {k: clean(b[k], n) for k, n in (("country", 80), ("npub", 200), ("email", 200)) if k in b}
            if f.get("email") and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", f["email"]):
                raise ValueError("That email address does not look right.")
            if f.get("npub") and not re.fullmatch(r"npub1[02-9ac-hj-np-z]{20,}", f["npub"].lower()):
                raise ValueError("A Nostr npub starts with npub1 (never share your nsec).")
            if f:
                storage_update_my_details(u["id"], f)
            return self.send(200, {"ok": True, "user": storage_leader(u["id"])})

        if method == "GET" and path == "/api/my-items":
            return self.send(200, {"items": storage_items(u["id"])})
        if method == "GET" and path == "/api/market":
            return self.send(200, {"items": storage_items(), "leaders": len(storage_leaders())})
        if method == "GET" and path == "/api/matches":
            return self.send(200, {"matches": find_matches(u["id"])})

        if method == "POST" and path == "/api/items":
            b = self.body()
            typ = b.get("type")
            if typ not in TYPES:
                raise ValueError("type must be Bid or Ask")
            entries = []
            for e in (b.get("entries") or [])[:MAX_PER_TYPE]:
                t, d = clean(e.get("title"), MAX_TITLE), clean(e.get("description"), MAX_DESC)
                if d and not t:
                    raise ValueError("Every description needs a title.")
                if t:
                    entries.append({"title": t, "description": d, **clean_when(e)})
            if not entries:
                raise ValueError("Fill in at least one title.")
            have = storage_count_open(u["id"], typ)
            if have + len(entries) > MAX_PER_TYPE:
                raise ValueError(f"You already have {have} open {typ.lower()}s. The maximum is {MAX_PER_TYPE}: "
                                 f"close or delete one first.")
            storage_add_items(u["id"], typ, entries)
            return self.send(200, {"ok": True, "added": len(entries)})

        m = re.fullmatch(r"/api/items/(\d+)", path)
        if m and method in ("PUT", "DELETE"):
            it = storage_item(int(m.group(1)))
            if not it:
                return self.send(404, {"error": "Not found."})
            if it["leader_id"] != u["id"] and real["role"] != "admin":
                return self.send(403, {"error": "You can only change your own bids and asks."})
            if method == "DELETE":
                storage_delete_item(it["id"])
                return self.send(200, {"ok": True})
            b = self.body()
            f = {"title": clean(b.get("title", it["title"]), MAX_TITLE),
                 "description": clean(b.get("description", it["description"]), MAX_DESC),
                 "status": b.get("status", it["status"]), **clean_when(b, it)}
            if not f["title"]:
                raise ValueError("A title cannot be empty.")
            if f["status"] not in STATUSES:
                raise ValueError("Status must be Open or Closed.")
            live = f["status"] == "Open" and not (f["end_at"] and f["end_at"] <= now_local())
            if live and it["state"] != "Open" and \
                    storage_count_open(it["leader_id"], it["type"], skip_id=it["id"]) >= MAX_PER_TYPE:
                raise ValueError(f"There are already {MAX_PER_TYPE} open {it['type'].lower()}s. Close one first.")
            storage_update_item(it["id"], f)
            return self.send(200, {"ok": True})

        if method == "GET" and path == "/api/reactions":
            return self.send(200, {"reactions": storage_reactions(u["id"])})
        if method == "POST" and path == "/api/reactions":
            b = self.body()
            it = storage_item(int(b.get("item_id") or 0))
            if not it:
                return self.send(404, {"error": "Not found."})
            if u["role"] == "admin":
                raise ValueError("Choose a community leader first: reactions are sent in a leader's name.")
            if it["leader_id"] == u["id"]:
                raise ValueError("This is your own bid or ask.")
            if it["state"] != "Open":
                raise ValueError(f"This {it['type'].lower()} is {it['state'].lower()}.")
            storage_add_reaction(it["id"], u["id"], clean(b.get("message"), MAX_MESSAGE))
            return self.send(200, {"ok": True})
        m = re.fullmatch(r"/api/reactions/(\d+)", path)
        if m and method in ("PUT", "DELETE"):
            r = storage_reaction(int(m.group(1)))
            if not r:
                return self.send(404, {"error": "Not found."})
            if method == "PUT":                      # the owner of the bid or ask answers
                if r["owner_id"] != u["id"]:
                    return self.send(403, {"error": "Only the owner of this bid or ask can answer."})
                st = self.body().get("status")
                if st not in ("Accepted", "Declined"):
                    raise ValueError("Answer Accepted or Declined.")
                storage_answer_reaction(r["id"], st)
                return self.send(200, {"ok": True})
            if r["from_leader_id"] != u["id"]:       # the sender withdraws
                return self.send(403, {"error": "You can only withdraw your own reaction."})
            storage_delete_reaction(r["id"])
            return self.send(200, {"ok": True})

        if path.startswith("/api/admin/"):
            if real["role"] != "admin":
                return self.send(403, {"error": "Administrators only."})
            if method == "POST" and path == "/api/admin/leaders":
                b = self.body()
                if not clean(b.get("name"), 120):
                    raise ValueError("Fill in the leader's name.")
                b["role"] = "leader"
                b["code"] = str(b.get("code") or "").strip()
                if not b["code"] and not storage_find_leader(b.get("name"), b.get("node")):
                    b["code"] = new_code()           # a new leader always gets a code; an existing one keeps theirs
                lid, what = storage_upsert_leader(b)
                if b["code"]:
                    storage_add_pending_code(lid, b["code"])
                    ledger_add_code(storage_leader(lid), b["code"])
                SESSIONS[self.token()]["acting_as"] = lid
                return self.send(200, {"ok": True, "id": lid, "what": what, "code": b["code"] or None})
            if method == "GET" and path == "/api/admin/codes":
                return self.send(200, {"codes": storage_pending_codes()})
            m = re.fullmatch(r"/api/admin/codes/(\d+)", path)
            if m and method == "DELETE":
                storage_pending_code_handed(int(m.group(1)))
                return self.send(200, {"ok": True})
            if method == "POST" and path == "/api/admin/act-as":
                lid = self.body().get("leader_id")
                if lid and not storage_leader(int(lid)):
                    raise ValueError("Unknown leader.")
                SESSIONS[self.token()]["acting_as"] = int(lid) if lid else None
                return self.send(200, {"ok": True})
            if method == "GET" and path == "/api/admin/export":
                stamp = datetime.now().strftime("%Y-%m-%d_%H%M")
                return self.send(200, storage_export(), headers={
                    "Content-Disposition": f'attachment; filename="node_market_export_{stamp}.json"'})
            if method == "GET" and path == "/api/admin/leaders":
                return self.send(200, {"leaders": storage_leaders()})
            if method == "POST" and path == "/api/admin/import-leaders":
                return self.send(200, import_leaders_payload(self.body()))
        return self.send(404, {"error": "Unknown request."})


# ------------------------------------------------------------------ command line
def main():
    ap = argparse.ArgumentParser(description="Node Market proof of concept")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--import", dest="imp", metavar="FILE", help="import community leaders from a JSON file")
    ap.add_argument("--export", metavar="FILE", help="export all data to a JSON file")
    ap.add_argument("--reset", action="store_true", help="empty the database and load data/leaders.json")
    a = ap.parse_args()

    if a.reset and os.path.exists(DB_PATH):
        os.rename(DB_PATH, DB_PATH.replace(".db", f"_backup_{datetime.now():%Y%m%d_%H%M%S}.db"))
    storage_init()
    if a.reset:
        a.imp = a.imp or os.path.join(HERE, "data", "leaders.json")
    if a.imp:
        with open(a.imp, encoding="utf-8") as fh:
            print(json.dumps(import_leaders_payload(json.load(fh)), indent=2))
    if a.export:
        with open(a.export, "w", encoding="utf-8") as fh:
            json.dump(storage_export(), fh, indent=2, ensure_ascii=False)
        print("Exported to", a.export)
    if a.imp or a.export:
        return
    srv = ThreadingHTTPServer((a.host, a.port), Handler)
    print(f"Node Market {VERSION} running on http://{'localhost' if a.host == '127.0.0.1' else a.host}:{a.port}  (Ctrl+C to stop)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
