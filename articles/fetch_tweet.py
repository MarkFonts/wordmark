"""Bring tweets over from X: text, date, author, media and any quoted tweet, kept in the repo.

    python3 articles/fetch_tweet.py 2116190583027048813 https://x.com/MarkFonts/status/2124285309232026106
    python3 articles/fetch_tweet.py --dry 2116190583027048813        # print what it would write, download nothing
    python3 articles/build.py                                        # then rewrite the stream and its pages

Two free endpoints, no key:
  1. X's syndication JSON (what react-tweet's fetchTweet reads):
     https://cdn.syndication.twimg.com/tweet-result?id=ID&token=a
     Text, author, date, counts, photos, video files and the quoted tweet.
  2. If that fails, oEmbed: https://publish.x.com/oembed?url=TWEET_URL&omit_script=true
     Text, author and date only, no media.

X rate-limits the first and drops deleted tweets from both, so fetch once and keep the result:
the raw answer goes to <media>/raw/ID.json, the media beside it as ID.jpg (and ID.mp4 for a
video, the largest file no wider than 720px), and the entry into the JSON list, newest first.
Fetching again refreshes an entry but keeps a hand-written "alt" and anything else added by hand.

Defaults are the /articles stream. For another page (the /cal-sans endorsements, later):
    python3 articles/fetch_tweet.py --json cal-sans/data/tweets.json --media cal-sans/img/tweets ID
"""
import argparse
import html
import json
import re
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).parent
UA = {"User-Agent": "Mozilla/5.0"}


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
        return r.read()


def tweet_id(arg):
    m = re.search(r"(\d{6,})\s*$", arg.rstrip("/").split("?")[0])
    if not m:
        sys.exit(f"not a tweet id or URL: {arg}")
    return m.group(1)


def clean_text(t, entities, end=None):
    """The tweet's own words: the trailing media link cut, t.co links shown as their real URL."""
    if end is not None:
        t = t[:end]
    for u in (entities or {}).get("urls", []):
        t = t.replace(u["url"], u.get("expanded_url") or u.get("display_url") or u["url"])
    return html.unescape(t).strip()


def from_syndication(tid):
    d = json.loads(get(f"https://cdn.syndication.twimg.com/tweet-result?id={tid}&lang=en&token=a"))
    if d.get("__typename") != "Tweet":
        raise ValueError(f"no tweet in the answer ({d.get('__typename')})")
    rng = d.get("display_text_range") or [0, None]
    entry = {
        "id": d["id_str"],
        "date": d["created_at"].replace(".000Z", "+00:00"),
        "name": d["user"]["name"],
        "handle": d["user"]["screen_name"],
        "text": clean_text(d["text"], d.get("entities"), rng[1]),
        "likes": d.get("favorite_count", 0),
        "replies": d.get("conversation_count", 0),
    }
    media = []
    for i, m in enumerate(d.get("mediaDetails") or []):
        suffix = "" if i == 0 else f"-{i + 1}"
        item = {
            "kind": "video" if m["type"] in ("video", "animated_gif") else "image",
            "src": f"{d['id_str']}{suffix}.jpg",
            "width": m["original_info"]["width"],
            "height": m["original_info"]["height"],
            "alt": m.get("ext_alt_text") or "",
            "_from": m["media_url_https"] + ("?name=large" if m["type"] == "photo" else ""),
        }
        if item["kind"] == "video":
            vi = m.get("video_info", {})
            ms = vi.get("duration_millis")
            if ms:
                item["duration"] = f"{ms // 60000}:{ms // 1000 % 60:02d}"
            mp4s = [v for v in vi.get("variants", []) if v.get("content_type") == "video/mp4"]
            def wide(v):   # a GIF's file has no /WxH/ in its address: count it as small
                m = re.search(r"/(\d+)x\d+/", v["url"])
                return int(m.group(1)) if m else 0
            small = [v for v in mp4s if wide(v) <= 720] or mp4s
            if small:
                best = max(small, key=lambda v: v.get("bitrate", 0))
                item["video"] = f"{d['id_str']}{suffix}.mp4"
                item["_video_from"] = best["url"]
        media.append(item)
    if media:
        entry["media"] = media[0] if len(media) == 1 else media
    q = d.get("quoted_tweet")
    if q:
        entry["quote"] = {
            "id": q["id_str"], "name": q["user"]["name"], "handle": q["user"]["screen_name"],
            "date": q["created_at"][:10],
            "text": clean_text(q["text"], q.get("entities"), (q.get("display_text_range") or [0, None])[1]),
        }
    return entry, d


def from_oembed(tid):
    url = urllib.parse.quote(f"https://x.com/i/status/{tid}", safe="")
    d = json.loads(get(f"https://publish.x.com/oembed?url={url}&omit_script=true"))
    p = re.search(r"<p[^>]*>(.*?)</p>", d["html"], re.S).group(1)
    p = re.sub(r"<br\s*/?>", "\n", p)
    p = re.sub(r'\s*<a href="https://t\.co/[^"]+">pic\.twitter\.com/\w+</a>', "", p)
    text = html.unescape(re.sub(r"<[^>]+>", "", p)).strip()
    when = re.findall(r">([A-Z][a-z]+ \d{1,2}, \d{4})</a>", d["html"])[-1]
    date = datetime.strptime(when, "%B %d, %Y").replace(tzinfo=timezone.utc).isoformat()
    handle = d["author_url"].rstrip("/").rsplit("/", 1)[-1]
    return {"id": tid, "date": date, "name": d["author_name"], "handle": handle, "text": text}, d


def merge(old, new):
    """Fetched fields win; what was written by hand (alt text, extra keys) stays."""
    out = dict(old, **{k: v for k, v in new.items() if k != "media"})
    if "media" in new:
        om, nm = old.get("media"), new["media"]
        if isinstance(om, dict) and isinstance(nm, dict):
            # keys added by hand ("poster": a better still than X's thumbnail) stay
            nm = dict(om, **nm, alt=nm["alt"] or om.get("alt", ""))
        out["media"] = nm
    return out


def main():
    ap = argparse.ArgumentParser(description="Bring tweets over from X into a JSON list and a media folder.")
    ap.add_argument("tweets", nargs="+", help="tweet ids or URLs")
    ap.add_argument("--json", default=str(HERE / "stream.json"), help="the list to add to (default: articles/stream.json)")
    ap.add_argument("--media", default=str(HERE / "stream"), help="where media and raw answers go (default: articles/stream)")
    ap.add_argument("--dry", action="store_true", help="print the entries; write and download nothing")
    a = ap.parse_args()

    jpath, mdir = Path(a.json), Path(a.media)
    items = json.loads(jpath.read_text()) if jpath.exists() else []
    by_id = {it["id"]: it for it in items}

    for arg in a.tweets:
        tid = tweet_id(arg)
        try:
            entry, raw = from_syndication(tid)
            via = "syndication"
        except Exception as e:
            print(f"{tid}: syndication failed ({e}), trying oEmbed", file=sys.stderr)
            entry, raw = from_oembed(tid)
            via = "oembed"

        media = entry.get("media")
        media = [media] if isinstance(media, dict) else (media or [])
        downloads = []
        for m in media:
            downloads.append((m.pop("_from"), mdir / m["src"]))
            if "_video_from" in m:
                downloads.append((m.pop("_video_from"), mdir / m["video"]))

        if a.dry:
            print(json.dumps(entry, ensure_ascii=False, indent=2))
            for src, dst in downloads:
                print(f"  would download {src}\n    -> {dst}")
            continue

        mdir.joinpath("raw").mkdir(parents=True, exist_ok=True)
        mdir.joinpath("raw", f"{tid}.json").write_text(json.dumps(raw, ensure_ascii=False, indent=2) + "\n")
        for src, dst in downloads:
            dst.write_bytes(get(src))
            print(f"  {dst} ({dst.stat().st_size // 1024} KB)")
        by_id[tid] = merge(by_id.get(tid, {}), entry)
        print(f"{tid}: {via}, {entry['name']}, {entry['date'][:10]}")

    if not a.dry:
        out = sorted(by_id.values(), key=lambda it: datetime.fromisoformat(it["date"]), reverse=True)
        jpath.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n")
        print(f"{jpath}: {len(out)} items")


main()
