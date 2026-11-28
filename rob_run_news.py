"""Post new ROB RUN Steam news to a Discord channel through a webhook."""
import email.utils
import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET

FEED_URL = "https://store.steampowered.com/feeds/news/app/4262460/"
NAME = "ROB RUN NEWS"
AVATAR = ("https://shared.fastly.steamstatic.com/community_assets/images/apps/"
          "4262460/6925066dc70cf9453455a8c1db9539521a116f63.jpg")
COLOR = 0xE53935  # red bar on the left of each post
SEEN_FILE = "seen.json"
WEBHOOK = os.environ.get("DISCORD_WEBHOOK_URL", "").strip()
HEADERS = {"User-Agent": "Mozilla/5.0 (rob-run-news)"}


def fetch_feed():
    req = urllib.request.Request(FEED_URL, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return ET.fromstring(resp.read())


def clean(text, limit=400):
    text = text or ""
    text = re.sub(r"<br\s*/?>|</p>|</li>|</h\d>", "\n", text, flags=re.I)
    text = re.sub(r"<li[^>]*>", "• ", text, flags=re.I)
    text = re.sub(r"<[^>]+>", "", text)
    text = html.unescape(text)
    text = re.sub(r"\n\s*\n+", "\n\n", text).strip()
    if len(text) > limit:
        text = text[:limit].rsplit(" ", 1)[0] + "…"
    return text


def first_image(item, description):
    enclosure = item.find("enclosure")
    if enclosure is not None and enclosure.get("url"):
        return enclosure.get("url")
    match = re.search(r'<img[^>]+src="([^"]+)"', description or "", flags=re.I)
    return html.unescape(match.group(1)) if match else None


def post(item):
    description = item.findtext("description") or ""
    embed = {
        "title": (item.findtext("title") or "ROB RUN update")[:256],
        "url": item.findtext("link"),
        "description": clean(description),
        "color": COLOR,
        "footer": {"text": "Steam News"},
    }
    pub = item.findtext("pubDate")
    if pub:
        try:
            embed["timestamp"] = email.utils.parsedate_to_datetime(pub).isoformat()
        except (TypeError, ValueError):
            pass
    image = first_image(item, description)
    if image:
        embed["image"] = {"url": image}

    body = json.dumps({"username": NAME, "avatar_url": AVATAR,
                       "embeds": [embed]}).encode()
    for _ in range(3):
        req = urllib.request.Request(
            WEBHOOK, data=body, method="POST",
            headers={**HEADERS, "Content-Type": "application/json"})
        try:
            urllib.request.urlopen(req, timeout=30)
            return
        except urllib.error.HTTPError as err:
            if err.code == 429:  # Discord rate limit: wait and retry
                time.sleep(float(err.headers.get("Retry-After", 2)))
                continue
            raise
    raise RuntimeError("Discord kept rate-limiting the webhook")


def main():
    if not WEBHOOK:
        sys.exit("DISCORD_WEBHOOK_URL secret is missing")

    first_run = not os.path.exists(SEEN_FILE)
    seen = [] if first_run else json.load(open(SEEN_FILE))

    items = fetch_feed().findall("./channel/item")
    new = [i for i in items
           if (i.findtext("guid") or i.findtext("link")) not in seen]
    new.reverse()  # oldest first, so the channel reads in order

    if first_run:
        # Post only the latest item as a test, mark the rest as already seen.
        seen = [i.findtext("guid") or i.findtext("link") for i in new]
        new = new[-1:]

    for item in new:
        post(item)
        key = item.findtext("guid") or item.findtext("link")
        if key not in seen:
            seen.append(key)
        print("Posted:", item.findtext("title"))
        time.sleep(1)

    json.dump(seen[-300:], open(SEEN_FILE, "w"), indent=1)
    if not new:
        print("No new news.")


if __name__ == "__main__":
    main()
