#!/usr/bin/env python3
"""Make the login codes of community leaders from their name + node + a secret phrase that only Runy knows.

  python3 make_codes.py data/all_leaders.json            show the codes and write the private code list
  python3 make_codes.py data/all_leaders.json --import   also import the leaders with these codes into the database

- code = HMAC-SHA256(secret phrase, name | node | round)  ->  e.g. MFB-7KQ3-XW9D
- The same phrase always gives the same code, so a lost code can be made again; nothing secret is stored in the app.
- The phrase is typed when the script asks for it (it is not shown and never saved), or taken from the
  environment variable NODE_MARKET_SECRET.
- Changing one leader's code: give that leader "code_round": 2 (3, 4 …) in the JSON and run the script again.
- Leaders with role "admin" keep their own code and are skipped.
- The code list (names + codes) is written to private/ — never upload or share that folder.
"""
import argparse
import getpass
import hashlib
import hmac
import json
import os
import sys
import unicodedata
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"     # 32 signs, no 0/O and 1/I/L to confuse
MIN_SECRET = 16


def norm(s):
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode()
    return " ".join(s.lower().split())


def make_code(secret, name, node, rnd=1):
    msg = f"{norm(name)}|{norm(node)}|{int(rnd)}".encode()
    digest = hmac.new(secret.encode(), msg, hashlib.sha256).digest()
    n = int.from_bytes(digest[:8], "big")
    chars = "".join(ALPHABET[(n >> (5 * i)) & 31] for i in range(8))     # 8 signs = 40 bits
    return f"MFB-{chars[:4]}-{chars[4:]}"


def main():
    ap = argparse.ArgumentParser(description="Make Node Market login codes from name + node + secret phrase")
    ap.add_argument("file", help="JSON with {\"leaders\": [...]} or a list of leaders")
    ap.add_argument("--import", dest="do_import", action="store_true", help="import the leaders with their codes into the database")
    a = ap.parse_args()

    with open(a.file, encoding="utf-8") as fh:
        payload = json.load(fh)
    leaders = payload.get("leaders") if isinstance(payload, dict) else payload
    if not isinstance(leaders, list):
        sys.exit('Expected {"leaders": [ ... ]} or a list of leaders.')

    secret = os.environ.get("NODE_MARKET_SECRET") or getpass.getpass("Secret phrase (not shown): ")
    if len(secret) < MIN_SECRET:
        sys.exit(f"The phrase is too short ({len(secret)} signs). Use at least {MIN_SECRET}, e.g. four words "
                 "that do not belong together: 'kite mango harbour violet'.")
    if not os.environ.get("NODE_MARKET_SECRET") and getpass.getpass("Type it again: ") != secret:
        sys.exit("The two phrases are not the same.")

    rows = []
    for d in leaders:
        if d.get("role") == "admin":
            continue
        if not str(d.get("name") or "").strip():
            print("Skipped a leader without a name.")
            continue
        d["code"] = make_code(secret, d["name"], d.get("node", ""), d.get("code_round", 1))
        rows.append(d)

    os.makedirs(os.path.join(HERE, "private"), exist_ok=True)
    stamp = datetime.now().strftime("%Y-%m-%d_%H%M")
    out = os.path.join(HERE, "private", f"codes_{stamp}.md")
    with open(out, "w", encoding="utf-8") as fh:
        fh.write(f"# Node Market login codes — {stamp}\n\nPRIVATE. Send each leader only their own code. Never upload this file.\n\n")
        fh.write("| Name | Node | Country | Email | Code |\n|---|---|---|---|---|\n")
        for d in rows:
            fh.write(f"| {d['name']} | {d.get('node', '')} | {d.get('country', '')} | {d.get('email', '')} | `{d['code']}` |\n")
    os.chmod(out, 0o600)

    for d in rows:
        print(f"{d['code']}   {d['name']} · {d.get('node', '')}")
    print(f"\n{len(rows)} codes. Code list: {out}")

    if a.do_import:
        sys.path.insert(0, HERE)
        import server
        server.storage_init()
        print(json.dumps(server.import_leaders_payload({"leaders": rows}), indent=2))
        print("Imported. Only the hashes of the codes are stored in the database.")


if __name__ == "__main__":
    main()
