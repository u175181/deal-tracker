#!/usr/bin/env python3
"""Refresh data.json: deal feed matches + prices for any product links in watchlist.json.

Runs on GitHub Actions (free). Uses only the Python standard library and never
calls an AI service, so it costs no Claude usage.
"""
import html
import json
import re
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WATCHLIST = ROOT / "watchlist.json"
DATA = ROOT / "data.json"

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/130.0 Safari/537.36")
HISTORY_LIMIT = 120          # price points kept per item+store
DEAL_MAX_AGE_DAYS = 21       # drop feed deals older than this

STORE_PATTERNS = {
    "Amazon": re.compile(r"\bamazon\b|amzn\.", re.I),
    "Costco": re.compile(r"\bcostco\b", re.I),
    "BJ's": re.compile(r"\bbj'?s\b(?!\s*restaurant)|bjs\.com", re.I),
    "Walmart": re.compile(r"\bwalmart\b", re.I),
}
STORE_HOSTS = {
    "Amazon": ("amazon.com", "amzn.to", "a.co"),
    "Costco": ("costco.com",),
    "BJ's": ("bjs.com",),
    "Walmart": ("walmart.com",),
}
BLOCK_SIGNS = re.compile(
    r"captcha|robot check|are you a human|access denied|px-captcha|"
    r"request unsuccessful|automated access", re.I)


def now_iso():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def fetch(url, timeout=25):
    req = urllib.request.Request(url, headers={
        "User-Agent": UA,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    })
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read(3_000_000).decode("utf-8", "replace")


# ---------------------------------------------------------------- deal feeds
def slickdeals_feed(query):
    q = urllib.parse.quote_plus(query)
    return ("https://slickdeals.net/newsearch.php?src=SearchBarV2&searcharea=deals"
            f"&searchin=first&rss=1&q={q}")


def parse_price(text):
    m = re.search(r"\$\s?(\d{1,5}(?:,\d{3})*(?:\.\d{2})?)", text or "")
    return float(m.group(1).replace(",", "")) if m else None


def strip_tags(s):
    return html.unescape(re.sub(r"<[^>]+>", " ", s or "")).strip()


def read_feed(query):
    xml = fetch(slickdeals_feed(query))
    root = ET.fromstring(xml)
    out = []
    for it in root.iter("item"):
        title = strip_tags(it.findtext("title"))
        link = (it.findtext("link") or "").strip()
        desc = strip_tags(it.findtext("description"))[:600]
        pub = it.findtext("pubDate") or ""
        try:
            when = datetime.strptime(pub[:25].strip(), "%a, %d %b %Y %H:%M:%S")
            when = when.replace(tzinfo=timezone.utc)
        except ValueError:
            when = datetime.now(timezone.utc)
        store = next((s for s, p in STORE_PATTERNS.items() if p.search(title)), None) \
            or next((s for s, p in STORE_PATTERNS.items() if p.search(desc)), None)
        if not store or not link.startswith("https://"):
            continue
        out.append({"title": title, "url": link, "store": store,
                    "price": parse_price(title), "posted": when.isoformat(),
                    "source": "Slickdeals", "query": query})
    return out


STOP = {"for", "and", "the", "with", "inch", "in", "of", "a", "to", "laser", "pack", "set", "kit"}
OTHER_SELLERS = re.compile(
    r"\b(?:at|@|from|via)\s+(?:woot|home\s*depot|lowe'?s|target|best\s*buy|ebay|newegg|"
    r"micro\s*center|harbor\s*freight|acme|ace|menards|sam'?s|kohl'?s|macy'?s|wayfair|"
    r"rockler|woodcraft|bambu\s*lab\s*store|aliexpress|temu|b&h|adorama|staples)\b", re.I)


def norm(word):
    word = word.lower().strip(".,!?()[]\"'")
    return word[:-1] if len(word) > 3 and word.endswith("s") else word


def relevant(title, keyword):
    """True when every meaningful word of the keyword appears in the deal title."""
    words = {norm(w) for w in re.split(r"[\s/,-]+", title)}
    need = [norm(w) for w in re.split(r"[\s/,-]+", keyword)
            if w and norm(w) not in STOP and (len(w) > 1 or w.isdigit())]
    return bool(need) and all(n in words for n in need)


# ------------------------------------------------------------- price checks
def jsonld_price(page):
    for block in re.findall(r'<script[^>]+application/ld\+json[^>]*>(.*?)</script>',
                            page, re.S | re.I):
        try:
            data = json.loads(block.strip())
        except ValueError:
            continue
        stack = [data]
        while stack:
            node = stack.pop()
            if isinstance(node, list):
                stack.extend(node)
            elif isinstance(node, dict):
                offers = node.get("offers")
                if offers:
                    for off in offers if isinstance(offers, list) else [offers]:
                        if isinstance(off, dict):
                            for k in ("price", "lowPrice"):
                                try:
                                    v = float(str(off.get(k)).replace(",", ""))
                                    if v > 0:
                                        return v
                                except (TypeError, ValueError):
                                    pass
                stack.extend(v for v in node.values() if isinstance(v, (dict, list)))
    return None


PRICE_PATTERNS = [
    r'<meta[^>]+(?:property|itemprop)="(?:product:price:amount|og:price:amount|price)"[^>]+content="([\d.,]+)"',
    r'"priceToPay"[^$]{0,400}?a-offscreen">\$([\d.,]+)',            # Amazon
    r'id="corePrice[^"]*"[\s\S]{0,1500}?a-offscreen">\$([\d.,]+)',  # Amazon
    r'"priceAmount"\s*:\s*([\d.]+)',                                # Amazon
    r'"currentPrice"\s*:\s*\{[^}]*?"price"\s*:\s*([\d.]+)',          # Walmart
    r'"finalOnlinePrice"\s*:\s*"?([\d.]+)',                          # Costco
    r'"displayPrice"\s*:\s*\{[^}]*?"amount"\s*:\s*"?([\d.]+)',       # BJ's
]


def page_price(url):
    try:
        page = fetch(url)
    except Exception as e:  # network errors, 403s, timeouts
        return None, f"error: {type(e).__name__}"
    if BLOCK_SIGNS.search(page[:20000]) and not jsonld_price(page):
        return None, "blocked"
    price = jsonld_price(page)
    if price is None:
        for pat in PRICE_PATTERNS:
            m = re.search(pat, page, re.I)
            if m:
                try:
                    price = float(m.group(1).replace(",", ""))
                    break
                except ValueError:
                    pass
    return (price, "ok") if price else (None, "no price found")


def store_for_url(url):
    host = urllib.parse.urlparse(url).hostname or ""
    for store, hosts in STORE_HOSTS.items():
        if any(host == h or host.endswith("." + h) for h in hosts):
            return store
    return None


# ------------------------------------------------------------------- main
def main():
    watch = json.loads(WATCHLIST.read_text())
    old = json.loads(DATA.read_text()) if DATA.exists() else {}
    old_items = {i["id"]: i for i in old.get("items", [])}
    max_deals = watch.get("settings", {}).get("max_deals_per_item", 6)
    cutoff = time.time() - DEAL_MAX_AGE_DAYS * 86400
    feed_cache, errors = {}, []
    items_out = []

    for item in watch["items"]:
        prev = old_items.get(item["id"], {})
        # 1) deal feed matches
        deals = {d["url"]: d for d in prev.get("deals", [])}
        for kw in item.get("keywords", [])[:4]:
            if kw not in feed_cache:
                try:
                    feed_cache[kw] = read_feed(kw)
                except Exception as e:
                    feed_cache[kw] = []
                    errors.append(f"feed '{kw}': {type(e).__name__}")
                time.sleep(1.5)
            for d in feed_cache[kw]:
                if relevant(d["title"], kw) and not OTHER_SELLERS.search(d["title"]):
                    deals.setdefault(d["url"], d)
        kws = item.get("keywords", [])[:4]
        fresh = [d for d in deals.values()
                 if datetime.fromisoformat(d["posted"]).timestamp() >= cutoff
                 and any(relevant(d["title"], k) for k in kws)
                 and not OTHER_SELLERS.search(d["title"])]
        fresh.sort(key=lambda d: d["posted"], reverse=True)

        # 2) direct price checks for pasted product links
        prices = prev.get("prices", {})
        for store, url in (item.get("urls") or {}).items():
            if not url or store_for_url(url) != store:
                continue
            price, status = page_price(url)
            rec = prices.get(store, {"history": []})
            rec.update({"url": url, "status": status, "checked": now_iso()})
            if price:
                rec["current"] = price
                rec["low"] = min(price, rec.get("low") or price)
                today = now_iso()[:10]
                hist = [h for h in rec["history"] if h[0] != today]  # one point per day
                rec["history"] = (hist + [[today, price]])[-HISTORY_LIMIT:]
            prices[store] = rec
            time.sleep(2)
        # forget stores whose link was removed
        prices = {s: v for s, v in prices.items() if (item.get("urls") or {}).get(s)}

        items_out.append({"id": item["id"], "deals": fresh[:max_deals], "prices": prices})

    out = {"updated": now_iso(), "errors": errors[:20], "items": items_out}
    DATA.write_text(json.dumps(out, indent=1) + "\n")
    print(f"Updated {len(items_out)} items; {sum(len(i['deals']) for i in items_out)} deals; "
          f"{len(errors)} feed errors")


if __name__ == "__main__":
    sys.exit(main())
