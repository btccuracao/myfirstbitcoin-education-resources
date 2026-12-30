#!/usr/bin/env python3
"""Tests for the Node Market server (server.py).

  python3 tests/test_server.py          run all tests
  python3 tests/test_server.py -v       show each test by name

Every test runs against a fresh database in a temporary folder and a server on a free port on 127.0.0.1.
The real database (data/node_market.db), the private code list and the running app on port 8765 are never touched.
"""
import http.cookiejar
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from datetime import datetime, timedelta
from http.server import ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import server  # noqa: E402

PAST = (datetime.now() - timedelta(days=2)).strftime("%Y-%m-%dT%H:%M")
NPUB = "npub1" + "qypqxpq9qcrsszg2pvxq6rs0zqg3yyc5z5tpwxqergd3c8g7rusqyp" + "x2c4"     # the shape of a real npub
FUTURE = (datetime.now() + timedelta(days=30)).strftime("%Y-%m-%dT%H:%M")


class Client:
    """A browser stand-in: keeps its own cookie (the login session)."""

    def __init__(self, base):
        self.base = base
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def call(self, method, path, body=None):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.base + path, data=data, method=method,
                                     headers={"Content-Type": "application/json"} if data else {})
        try:
            with self.opener.open(req) as r:
                return r.status, json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            raw = e.read()
            try:
                return e.code, json.loads(raw or b"{}")
            except ValueError:
                return e.code, {"raw": raw.decode(errors="replace")}

    def get(self, path):
        return self.call("GET", path)

    def post(self, path, body=None):
        return self.call("POST", path, body if body is not None else {})

    def put(self, path, body):
        return self.call("PUT", path, body)

    def delete(self, path):
        return self.call("DELETE", path)

    def login(self, code):
        st, d = self.post("/api/login", {"code": code})
        assert st == 200, (st, d)
        return self


class NodeMarketTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="node_market_test_")
        self._old = (server.DB_PATH, server.PRIVATE)
        server.DB_PATH = os.path.join(self.tmp, "node_market.db")
        server.PRIVATE = os.path.join(self.tmp, "private")
        server.SESSIONS.clear()
        server.FAILED.clear()
        server.storage_init()
        server.import_leaders_payload({"leaders": [
            {"name": "Admin", "node": "MFB", "role": "admin", "code": "ADMIN-T"},
            {"name": "Ana", "node": "Node A", "country": "Curaçao", "npub": "npub1ana", "email": "ana@example.org",
             "code": "ANA-T",
             "bids": [{"title": "Monthly mentorship AI agents", "description": "AI agents for education"}],
             "asks": [{"title": "How to run your LNbits node", "description": "Set up LNbits"}]},
            {"name": "Ben", "node": "Node B", "country": "Aruba", "npub": "npub1ben", "email": "ben@example.org",
             "code": "BEN-T",
             "bids": [{"title": "LNbits node workshop", "description": "Run your own LNbits node"}],
             "asks": [{"title": "AI agents mentorship", "description": "Learn AI agents"}]},
        ]})
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        self.httpd.RequestHandlerClass.log_message = lambda *a: None       # keep the test output clean
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.httpd.server_address[1]}"

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        server.DB_PATH, server.PRIVATE = self._old
        shutil.rmtree(self.tmp, ignore_errors=True)

    def client(self, code=None):
        c = Client(self.base)
        return c.login(code) if code else c

    def ids(self, c, typ=None, leader=None):
        items = c.get("/api/market")[1]["items"]
        return [i["id"] for i in items if (typ is None or i["type"] == typ) and (leader is None or i["who"] == leader)]

    def submit(self, c, typ, *entries):
        return c.post("/api/items", {"type": typ, "entries": [e if isinstance(e, dict) else {"title": e} for e in entries]})


# ---------------------------------------------------------------- login and sessions
class TestLogin(NodeMarketTest):
    def test_page_and_static_files(self):
        for path in ("/", "/app.js", "/app.css"):
            with urllib.request.urlopen(self.base + path) as r:
                self.assertEqual(r.status, 200)

    def test_no_files_outside_static(self):
        st, _ = Client(self.base).get("/../server.py")
        self.assertEqual(st, 404)

    def test_login_is_case_and_dash_insensitive(self):
        st, _ = Client(self.base).post("/api/login", {"code": "ana t"})
        self.assertEqual(st, 200)

    def test_wrong_code(self):
        st, d = Client(self.base).post("/api/login", {"code": "NOPE"})
        self.assertEqual(st, 401)
        self.assertIn("not valid", d["error"])

    def test_too_many_attempts_blocks(self):
        c = Client(self.base)
        for _ in range(8):
            c.post("/api/login", {"code": "NOPE"})
        st, d = c.post("/api/login", {"code": "ANA-T"})
        self.assertEqual(st, 401)
        self.assertIn("Too many", d["error"])

    def test_me_and_logout(self):
        c = self.client("ANA-T")
        d = c.get("/api/me")[1]
        self.assertEqual(d["user"]["name"], "Ana")
        self.assertIsNone(d["admin"])
        self.assertTrue(d["version"].startswith("0.2"))
        c.post("/api/logout")
        self.assertIsNone(c.get("/api/me")[1]["user"])

    def test_api_needs_login(self):
        for path in ("/api/my-items", "/api/market", "/api/matches", "/api/reactions"):
            self.assertEqual(Client(self.base).get(path)[0], 401, path)

    def test_codes_are_stored_as_hashes_only(self):
        con = sqlite3.connect(server.DB_PATH)
        hashes = [r[0] for r in con.execute("SELECT code_hash FROM leaders")]
        con.close()
        self.assertTrue(all(h.startswith("pbkdf2$") for h in hashes))
        self.assertFalse(any("ANA-T" in h for h in hashes))


# ---------------------------------------------------------------- bids and asks
class TestItems(NodeMarketTest):
    def test_submit_and_list_my_items(self):
        c = self.client("ANA-T")
        st, d = self.submit(c, "Bid", {"title": "Card games", "description": "Paper exercises"})
        self.assertEqual((st, d["added"]), (200, 1))
        mine = c.get("/api/my-items")[1]["items"]
        new = [i for i in mine if i["title"] == "Card games"][0]
        self.assertEqual((new["status"], new["state"], new["frequency"], new["who"]), ("Open", "Open", "Once", "Ana"))

    def test_description_without_title_is_refused(self):
        st, d = self.submit(self.client("ANA-T"), "Bid", {"title": "", "description": "orphan"})
        self.assertEqual(st, 400)
        self.assertIn("needs a title", d["error"])

    def test_wrong_type_is_refused(self):
        self.assertEqual(self.submit(self.client("ANA-T"), "Gift", "x")[0], 400)

    def test_at_most_five_open_per_type(self):
        c = self.client("ANA-T")                                     # Ana has 1 open bid already
        self.assertEqual(self.submit(c, "Bid", "b2", "b3", "b4", "b5")[0], 200)
        st, d = self.submit(c, "Bid", "b6")
        self.assertEqual(st, 400)
        self.assertIn("maximum is 5", d["error"])
        self.assertEqual(self.submit(c, "Ask", "a2")[0], 200)        # the ask limit is separate

    def test_closed_item_frees_a_place_and_reopen_is_refused_when_full(self):
        c = self.client("ANA-T")
        self.submit(c, "Bid", "b2", "b3", "b4", "b5")
        first = [i for i in c.get("/api/my-items")[1]["items"] if i["type"] == "Bid"][0]["id"]
        self.assertEqual(c.put(f"/api/items/{first}", {"status": "Closed"})[0], 200)
        self.assertEqual(self.submit(c, "Bid", "b6")[0], 200)
        st, d = c.put(f"/api/items/{first}", {"status": "Open"})
        self.assertEqual(st, 400)
        self.assertIn("already 5", d["error"])

    def test_edit_and_delete_own(self):
        c = self.client("ANA-T")
        iid = self.ids(c, "Bid", "Ana")[0]
        self.assertEqual(c.put(f"/api/items/{iid}", {"title": "New title", "description": "New"})[0], 200)
        self.assertEqual(server.storage_item(iid)["title"], "New title")
        self.assertEqual(c.put(f"/api/items/{iid}", {"title": ""})[0], 400)
        self.assertEqual(c.delete(f"/api/items/{iid}")[0], 200)
        self.assertIsNone(server.storage_item(iid))

    def test_cannot_change_someone_else(self):
        ben = self.client("BEN-T")
        iid = self.ids(ben, "Bid", "Ana")[0]
        self.assertEqual(ben.put(f"/api/items/{iid}", {"title": "hacked"})[0], 403)
        self.assertEqual(ben.delete(f"/api/items/{iid}")[0], 403)

    def test_admin_can_change_anyone(self):
        adm = self.client("ADMIN-T")
        iid = self.ids(adm, "Bid", "Ana")[0]
        self.assertEqual(adm.put(f"/api/items/{iid}", {"status": "Closed"})[0], 200)

    def test_market_shows_everyone_with_country(self):
        items = self.client("BEN-T").get("/api/market")[1]["items"]
        self.assertEqual({i["who"] for i in items}, {"Ana", "Ben"})
        self.assertIn("Curaçao", {i["country"] for i in items})


# ---------------------------------------------------------------- 0.2: when (frequency, start, end)
class TestWhen(NodeMarketTest):
    def test_frequency_and_dates_are_saved(self):
        c = self.client("ANA-T")
        self.submit(c, "Bid", {"title": "Monthly call", "frequency": "Monthly", "start_at": "2026-11-01", "end_at": "2027-03-31"})
        it = [i for i in c.get("/api/my-items")[1]["items"] if i["title"] == "Monthly call"][0]
        self.assertEqual((it["frequency"], it["start_at"], it["end_at"]), ("Monthly", "2026-11-01T00:00", "2027-03-31T23:59"))

    def test_bad_frequency_and_bad_dates_are_refused(self):
        c = self.client("ANA-T")
        self.assertEqual(self.submit(c, "Bid", {"title": "x", "frequency": "Daily"})[0], 400)
        self.assertEqual(self.submit(c, "Bid", {"title": "x", "start_at": "2026-13-45"})[0], 400)
        st, d = self.submit(c, "Bid", {"title": "x", "start_at": "2026-11-02", "end_at": "2026-11-01"})
        self.assertEqual(st, 400)
        self.assertIn("after the start", d["error"])

    def test_expired_item_frees_its_place_and_does_not_match(self):
        c = self.client("ANA-T")
        self.submit(c, "Bid", "b2", "b3", "b4", {"title": "Old event", "end_at": PAST})
        old = [i for i in c.get("/api/my-items")[1]["items"] if i["title"] == "Old event"][0]
        self.assertEqual((old["status"], old["state"]), ("Open", "Expired"))
        self.assertEqual(self.submit(c, "Bid", "b5")[0], 200)             # 4 live + 1 expired → one more fits
        self.assertEqual(server.storage_count_open(old["leader_id"], "Bid"), 5)

    def test_moving_the_end_reopens_only_when_there_is_room(self):
        c = self.client("ANA-T")
        self.submit(c, "Bid", {"title": "Old event", "end_at": PAST}, "b2", "b3", "b4")   # Ana already has 1 bid
        self.assertEqual(self.submit(c, "Bid", "b5")[0], 200)                        # the expired one frees a place
        old = [i for i in c.get("/api/my-items")[1]["items"] if i["title"] == "Old event"][0]["id"]
        st, d = c.put(f"/api/items/{old}", {"end_at": FUTURE})
        self.assertEqual(st, 400)
        b5 = [i for i in c.get("/api/my-items")[1]["items"] if i["title"] == "b5"][0]["id"]
        c.put(f"/api/items/{b5}", {"status": "Closed"})
        self.assertEqual(c.put(f"/api/items/{old}", {"end_at": FUTURE})[0], 200)
        self.assertEqual(server.storage_item(old)["state"], "Open")

    def test_expired_items_leave_matching(self):
        ana = self.client("ANA-T")
        self.assertTrue(ana.get("/api/matches")[1]["matches"])
        for iid in self.ids(ana, leader="Ben"):
            server.storage_update_item(iid, {**server.storage_item(iid), "end_at": PAST})
        self.assertEqual(ana.get("/api/matches")[1]["matches"], [])


# ---------------------------------------------------------------- matching
class TestMatching(NodeMarketTest):
    def test_bid_meets_ask_both_ways(self):
        ana = self.client("ANA-T").get("/api/matches")[1]["matches"]
        ben = self.client("BEN-T").get("/api/matches")[1]["matches"]
        self.assertEqual(len(ana), 2)
        self.assertEqual(len(ben), 2)
        self.assertEqual({m["direction"] for m in ana}, {"Your ask meets their bid", "Your bid meets their ask"})
        self.assertIn("lnbits", sum((m["shared"] for m in ana), []))

    def test_only_weak_words_do_not_match(self):
        self.assertEqual(server.terms("Bitcoin education online") - server.WEAK, set())

    def test_closed_items_do_not_match(self):
        ben = self.client("BEN-T")
        for iid in self.ids(ben, leader="Ben"):
            ben.put(f"/api/items/{iid}", {"status": "Closed"})
        self.assertEqual(self.client("ANA-T").get("/api/matches")[1]["matches"], [])

    def test_synonyms(self):
        self.assertIn("multisig", server.terms("multi signature"))
        self.assertIn("geyser", server.terms("crowdfunding"))
        self.assertIn("ai", server.terms("agents"))


# ---------------------------------------------------------------- 0.2: reactions
class TestReactions(NodeMarketTest):
    def test_full_flow_accept_reveals_contacts(self):
        ana, ben = self.client("ANA-T"), self.client("BEN-T")
        ben_ask = self.ids(ana, "Ask", "Ben")[0]
        self.assertEqual(ana.post("/api/reactions", {"item_id": ben_ask, "message": "I can help"})[0], 200)
        got = ben.get("/api/reactions")[1]["reactions"][0]
        self.assertEqual((got["side"], got["status"], got["other"]["name"]), ("received", "New", "Ana"))
        self.assertNotIn("email", got["other"])                         # hidden until accepted
        self.assertEqual(ana.put(f"/api/reactions/{got['id']}", {"status": "Accepted"})[0], 403)  # only the owner
        self.assertEqual(ben.put(f"/api/reactions/{got['id']}", {"status": "Accepted"})[0], 200)
        self.assertEqual(ben.get("/api/reactions")[1]["reactions"][0]["other"]["email"], "ana@example.org")
        self.assertEqual(ana.get("/api/reactions")[1]["reactions"][0]["other"]["npub"], "npub1ben")

    def test_decline_keeps_contacts_hidden(self):
        ana, ben = self.client("ANA-T"), self.client("BEN-T")
        ana.post("/api/reactions", {"item_id": self.ids(ana, "Ask", "Ben")[0]})
        rid = ben.get("/api/reactions")[1]["reactions"][0]["id"]
        ben.put(f"/api/reactions/{rid}", {"status": "Declined"})
        self.assertNotIn("email", ana.get("/api/reactions")[1]["reactions"][0]["other"])

    def test_refusals(self):
        ana, adm = self.client("ANA-T"), self.client("ADMIN-T")
        own = self.ids(ana, "Bid", "Ana")[0]
        ben_ask = self.ids(ana, "Ask", "Ben")[0]
        self.assertIn("your own", ana.post("/api/reactions", {"item_id": own})[1]["error"])
        self.assertEqual(ana.post("/api/reactions", {"item_id": ben_ask})[0], 200)
        self.assertIn("already reacted", ana.post("/api/reactions", {"item_id": ben_ask})[1]["error"])
        self.assertIn("Choose a community leader", adm.post("/api/reactions", {"item_id": ben_ask})[1]["error"])
        self.assertEqual(ana.post("/api/reactions", {"item_id": 9999})[0], 404)

    def test_no_reaction_on_closed_or_expired(self):
        ana, ben = self.client("ANA-T"), self.client("BEN-T")
        bid, ask = self.ids(ana, "Bid", "Ben")[0], self.ids(ana, "Ask", "Ben")[0]
        ben.put(f"/api/items/{bid}", {"status": "Closed"})
        ben.put(f"/api/items/{ask}", {"end_at": PAST})
        self.assertIn("closed", ana.post("/api/reactions", {"item_id": bid})[1]["error"])
        self.assertIn("expired", ana.post("/api/reactions", {"item_id": ask})[1]["error"])

    def test_withdraw_only_own_and_delete_item_removes_reactions(self):
        ana, ben = self.client("ANA-T"), self.client("BEN-T")
        ask = self.ids(ana, "Ask", "Ben")[0]
        ana.post("/api/reactions", {"item_id": ask})
        rid = ana.get("/api/reactions")[1]["reactions"][0]["id"]
        self.assertEqual(ben.delete(f"/api/reactions/{rid}")[0], 403)
        self.assertEqual(ana.delete(f"/api/reactions/{rid}")[0], 200)
        ana.post("/api/reactions", {"item_id": ask})
        ben.delete(f"/api/items/{ask}")
        self.assertEqual(ana.get("/api/reactions")[1]["reactions"], [])


# ---------------------------------------------------------------- admin
class TestAdmin(NodeMarketTest):
    def test_admin_only(self):
        ana = self.client("ANA-T")
        for path in ("/api/admin/leaders", "/api/admin/export", "/api/admin/codes"):
            self.assertEqual(ana.get(path)[0], 403, path)

    def test_new_leader_gets_a_code_that_is_listed_until_handed_over(self):
        adm = self.client("ADMIN-T")
        st, d = adm.post("/api/admin/leaders", {"name": "Cleo", "node": "Node C", "country": "Bonaire"})
        self.assertEqual(st, 200)
        self.assertRegex(d["code"], r"^NODE-[A-Z2-9]{4}-[A-Z2-9]{4}$")
        self.assertEqual(adm.get("/api/me")[1]["user"]["name"], "Cleo")          # admin now enters for Cleo
        self.client(d["code"])                                                      # the code works
        codes = adm.get("/api/admin/codes")[1]["codes"]
        self.assertEqual([c["name"] for c in codes], ["Cleo"])
        with open(os.path.join(server.PRIVATE, "codes_handed_out.md"), encoding="utf-8") as fh:
            self.assertIn(d["code"], fh.read())
        self.assertEqual(oct(os.stat(os.path.join(server.PRIVATE, "codes_handed_out.md")).st_mode & 0o777), "0o600")
        adm.delete(f"/api/admin/codes/{d['id']}")
        self.assertEqual(adm.get("/api/admin/codes")[1]["codes"], [])

    def test_admin_typed_code(self):
        adm = self.client("ADMIN-T")
        d = adm.post("/api/admin/leaders", {"name": "Dan", "node": "Node D", "code": "DAN-2026"})[1]
        self.assertEqual(d["code"], "DAN-2026")
        self.client("dan-2026")

    def test_updating_an_existing_leader_without_a_code_keeps_the_code(self):
        adm = self.client("ADMIN-T")
        st, d = adm.post("/api/admin/leaders", {"name": "Ana", "node": "Node A", "country": "Curaçao", "email": "new@example.org"})
        self.assertEqual((st, d["what"]), (200, "updated"))
        self.assertIsNone(d["code"])
        self.client("ANA-T")                                                        # old code still works
        self.assertEqual(server.storage_leader(d["id"])["email"], "new@example.org")
        self.assertEqual(adm.get("/api/admin/codes")[1]["codes"], [])

    def test_act_as(self):
        adm = self.client("ADMIN-T")
        ana_id = [l for l in adm.get("/api/admin/leaders")[1]["leaders"] if l["name"] == "Ana"][0]["id"]
        adm.post("/api/admin/act-as", {"leader_id": ana_id})
        self.assertEqual(adm.get("/api/me")[1]["user"]["name"], "Ana")
        self.assertEqual(adm.get("/api/me")[1]["admin"]["name"], "Admin")
        self.assertEqual(adm.post("/api/admin/act-as", {"leader_id": 9999})[0], 400)

    def test_export_has_everything_but_codes(self):
        adm = self.client("ADMIN-T")
        self.client("ANA-T").post("/api/reactions", {"item_id": self.ids(adm, "Ask", "Ben")[0]})
        d = adm.get("/api/admin/export")[1]
        self.assertEqual((len(d["leaders"]), len(d["items"]), len(d["reactions"])), (3, 4, 1))
        self.assertNotIn("code_hash", json.dumps(d))
        self.assertIn("frequency", d["items"][0])

    def test_import_updates_without_touching_codes_or_items(self):
        adm = self.client("ADMIN-T")
        rep = adm.post("/api/admin/import-leaders", {"leaders": [
            {"name": "Ana", "node": "Node A", "npub": "npub1new", "bids": [{"title": "ignored"}]},
            {"name": "Eve", "node": "Node E", "bids": [{"title": "Monthly mentoring", "frequency": "Monthly"}]},
            {"node": "no name"}]})[1]
        self.assertEqual((rep["added"], rep["updated"], rep["items_added"], len(rep["errors"])), (1, 1, 1, 1))
        self.client("ANA-T")
        self.assertEqual(len(self.ids(adm, "Bid", "Ana")), 1)


# ---------------------------------------------------------------- my details (a leader edits their own npub, email, country)
class TestMyDetails(NodeMarketTest):
    def test_leader_edits_own_details(self):
        ana = self.client("ANA-T")
        st, d = ana.put("/api/me", {"npub": NPUB, "email": "ana@new.org", "country": "Bonaire"})
        self.assertEqual(st, 200, d)
        me = ana.get("/api/me")[1]["user"]
        self.assertEqual((me["npub"], me["email"], me["country"]), (NPUB, "ana@new.org", "Bonaire"))

    def test_name_node_role_and_code_cannot_be_changed(self):
        ana = self.client("ANA-T")
        ana.put("/api/me", {"name": "Hacker", "node": "X", "role": "admin", "code": "NEW", "email": "a@b.org"})
        me = ana.get("/api/me")[1]
        self.assertEqual((me["user"]["name"], me["user"]["node"], me["user"]["role"]), ("Ana", "Node A", "leader"))
        self.assertIsNone(me["admin"])
        self.client("ANA-T")

    def test_bad_input_is_refused(self):
        ana = self.client("ANA-T")
        self.assertEqual(ana.put("/api/me", {"email": "not-an-email"})[0], 400)
        self.assertEqual(ana.put("/api/me", {"npub": "nsec1secret"})[0], 400)        # never a private key
        self.assertEqual(ana.put("/api/me", {"npub": "", "email": ""})[0], 200)      # emptying is allowed

    def test_only_given_fields_change(self):
        ana = self.client("ANA-T")
        ana.put("/api/me", {"npub": NPUB})
        me = ana.get("/api/me")[1]["user"]
        self.assertEqual((me["npub"], me["email"]), (NPUB, "ana@example.org"))

    def test_admin_entering_for_a_leader_edits_that_leader(self):
        adm = self.client("ADMIN-T")
        ben_id = [l for l in adm.get("/api/admin/leaders")[1]["leaders"] if l["name"] == "Ben"][0]["id"]
        adm.post("/api/admin/act-as", {"leader_id": ben_id})
        adm.put("/api/me", {"email": "ben@new.org"})
        self.assertEqual(server.storage_leader(ben_id)["email"], "ben@new.org")

    def test_needs_login(self):
        self.assertEqual(Client(self.base).put("/api/me", {"email": "a@b.org"})[0], 401)


# ---------------------------------------------------------------- migration of a 0.1 database
class TestMigration(unittest.TestCase):
    def test_v01_database_is_upgraded_without_losing_data(self):
        tmp = tempfile.mkdtemp(prefix="node_market_mig_")
        old = server.DB_PATH
        try:
            server.DB_PATH = os.path.join(tmp, "node_market.db")
            con = sqlite3.connect(server.DB_PATH)
            con.executescript("""
              CREATE TABLE leaders (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, node TEXT NOT NULL DEFAULT '',
                country TEXT NOT NULL DEFAULT '', npub TEXT NOT NULL DEFAULT '', email TEXT NOT NULL DEFAULT '',
                role TEXT NOT NULL DEFAULT 'leader', code_hash TEXT NOT NULL DEFAULT '', sample INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL, UNIQUE(name, node));
              CREATE TABLE items (id INTEGER PRIMARY KEY AUTOINCREMENT, leader_id INTEGER NOT NULL REFERENCES leaders(id) ON DELETE CASCADE,
                type TEXT NOT NULL CHECK (type IN ('Bid','Ask')), title TEXT NOT NULL, description TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'Open' CHECK (status IN ('Open','Closed')), input_date TEXT NOT NULL, updated_at TEXT NOT NULL);
              INSERT INTO leaders (name, created_at) VALUES ('Old leader', '2026-10-29');
              INSERT INTO items (leader_id, type, title, input_date, updated_at) VALUES (1, 'Bid', 'Old bid', '2026-10-29', '2026-10-29');
            """)
            con.commit()
            con.close()
            server.storage_init()
            server.storage_init()                                               # a second start changes nothing
            it = server.storage_items(1)[0]
            self.assertEqual((it["title"], it["frequency"], it["state"]), ("Old bid", "Once", "Open"))
            backups = [f for f in os.listdir(tmp) if "backup_before_v0.2" in f]
            self.assertEqual(len(backups), 1)
        finally:
            server.DB_PATH = old
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
