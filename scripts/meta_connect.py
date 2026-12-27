"""Connect the Facebook Pages and their Instagram accounts once. Run it yourself: it asks for secrets and never shows them.

    python scripts/meta_connect.py

Asks for the Meta app id, app secret and a user token from the Graph API Explorer, swaps the token for a long-lived one,
reads your Pages, and saves only the Page tokens (no expiry date) as META_PAGES in Doppler.
"""
from __future__ import annotations

import getpass
import json
import subprocess
import sys

import requests

if __package__:
    from .post import GRAPH, SLOTS, Problem, call
else:
    from post import GRAPH, SLOTS, Problem, call


def long_lived(app_id: str, secret: str, token: str) -> str:
    try:
        r = requests.post(f"{GRAPH}/oauth/access_token", timeout=60, data={
            "grant_type": "fb_exchange_token", "client_id": app_id, "client_secret": secret, "fb_exchange_token": token})
        d = r.json()
    except (requests.RequestException, ValueError) as e:
        raise SystemExit(f"no usable answer from Meta ({type(e).__name__})") from None
    if not r.ok or not d.get("access_token"):
        raise SystemExit(f"Meta refused: {(d.get('error') or {}).get('message', r.status_code)}")
    return d["access_token"]


def match(pages: list[dict]) -> tuple[dict, list[str]]:
    """Our accounts, found by the Instagram username linked to each Page."""
    found, notes = {}, []
    for p in pages:
        ig = p.get("instagram_business_account") or {}
        name = ig.get("username")
        if name not in SLOTS:
            notes.append(f"skipped Page {p.get('name')!r}: " + (f"Instagram is {name}" if name else "no professional Instagram linked"))
        elif "CREATE_CONTENT" not in p.get("tasks", []):
            notes.append(f"skipped Page {p.get('name')!r}: you cannot post on it")
        else:
            found[name] = {"page_id": p["id"], "page": p.get("name"), "ig_id": ig["id"], "token": p["access_token"]}
    return found, notes + [f"MISSING {a}: no Page of yours has it linked" for a in SLOTS if a not in found]


def main() -> int:
    app_id = input("Meta app id: ").strip()
    if not app_id.isdigit():
        raise SystemExit("the app id is a number")
    user = long_lived(app_id, getpass.getpass("App secret (hidden): ").strip(), getpass.getpass("User token (hidden): ").strip())
    try:
        got = {p["permission"] for p in call("GET", f"{GRAPH}/me/permissions", user).get("data", []) if p.get("status") == "granted"}
        need = {"instagram_basic", "instagram_content_publish", "pages_show_list", "pages_read_engagement", "pages_manage_posts"} - got
        if need:
            raise SystemExit(f"the token is missing: {', '.join(sorted(need))}. Tick them in the Graph API Explorer and make a new token.")
        found, notes = match(call("GET", f"{GRAPH}/me/accounts", user, params={
            "fields": "id,name,access_token,tasks,instagram_business_account{id,username}", "limit": 100}).get("data", []))
    except Problem as e:
        raise SystemExit(f"Meta refused: {e}") from None
    print("\n".join(notes + [f"OK {a}: Page {p['page']!r}" for a, p in found.items()]))
    if not found:
        raise SystemExit("nothing to save")
    r = subprocess.run(["doppler", "secrets", "set", "META_PAGES", "--silent", "--no-interactive"], input=json.dumps(found), text=True, capture_output=True)
    if r.returncode:
        raise SystemExit("Doppler did not save it. Run `doppler setup` in this folder and try again.")
    print("Saved in Doppler as META_PAGES. Next: doppler run -- python scripts/post.py --check")
    return 0


if __name__ == "__main__":
    sys.exit(main())
