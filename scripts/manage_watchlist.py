#!/usr/bin/env python3
"""Apply a 'track' / 'edit' / 'untrack' / 'remove_category' request from a GitHub issue to watchlist.json.

The issue body (created by the tracker page) holds one ```json block.
Reads ISSUE_TITLE and ISSUE_BODY from the environment; prints a result line.
"""
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WATCHLIST = ROOT / "watchlist.json"
sys.path.insert(0, str(Path(__file__).parent))
from update import store_for_url  # noqa: E402

STORES = ["Amazon", "Costco", "BJ's", "Walmart"]


def clean(s, n=120):
    return re.sub(r"[\x00-\x1f<>]", "", str(s or "")).strip()[:n]


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:48] or "item"


def main():
    title = os.environ.get("ISSUE_TITLE", "")
    body = os.environ.get("ISSUE_BODY", "")
    m = re.search(r"```json\s*(\{.*?\})\s*```", body, re.S)
    if not m:
        print("No tracker data found in the issue."); return 1
    req = json.loads(m.group(1))
    watch = json.loads(WATCHLIST.read_text())
    items = watch["items"]
    action = req.get("action")

    if action == "untrack":
        iid = clean(req.get("id"), 60)
        before = len(items)
        watch["items"] = [i for i in items if i["id"] != iid]
        msg = f"Removed `{iid}`." if len(watch["items"]) < before else f"`{iid}` wasn't on the list."

    elif action == "remove_category":
        cid = clean(req.get("id"), 60)
        cat = next((c for c in watch["categories"] if c["id"] == cid), None)
        if not cat:
            msg = f"Category `{cid}` wasn't on the list."
        else:
            gone = [i for i in items if i["category"] == cid]
            watch["items"] = [i for i in items if i["category"] != cid]
            watch["categories"] = [c for c in watch["categories"] if c["id"] != cid]
            msg = f"Removed category **{cat['name']}** and its {len(gone)} item(s)."

    elif action in ("track", "edit"):
        name = clean(req.get("name"))
        if not name:
            print("Item needs a name."); return 1
        cat_name = clean(req.get("category"), 40) or "Other"
        cats = watch["categories"]
        cat = next((c for c in cats if c["id"] == cat_name or c["name"].lower() == cat_name.lower()), None)
        if not cat:
            cat = {"id": slug(cat_name), "name": cat_name, "machine": ""}
            cats.append(cat)
        kws = [clean(k, 60) for k in req.get("keywords", []) if clean(k, 60)][:4] or [name]
        urls = {}
        for store, url in (req.get("urls") or {}).items():
            url = clean(url, 600)
            if store in STORES and url.startswith("https://") and store_for_url(url) == store:
                urls[store] = url
        try:
            target = round(float(req["target"]), 2) if req.get("target") not in (None, "") else None
        except (TypeError, ValueError):
            target = None
        iid = clean(req.get("id"), 60) if action == "edit" else slug(name)
        existing = next((i for i in items if i["id"] == iid), None)
        if action == "track":
            while existing:  # keep ids unique
                iid += "-2"; existing = next((i for i in items if i["id"] == iid), None)
        entry = {"id": iid, "category": cat["id"], "name": name, "keywords": kws,
                 "target": target, "urls": urls}
        if existing:
            existing.update(entry); msg = f"Updated **{name}**."
        else:
            items.append(entry); msg = f"Now tracking **{name}** in {cat['name']}."
    else:
        print(f"Unknown action in '{title}'."); return 1

    WATCHLIST.write_text(json.dumps(watch, indent=2, ensure_ascii=False) + "\n")
    print(msg)
    return 0


if __name__ == "__main__":
    sys.exit(main())
