"""Write the stream from stream.json: the column on /articles, and a page of its own for each item.

    python3 articles/build.py

stream.json is newest first; articles/fetch_tweet.py writes it. An item's picture sits in
articles/stream/, named in "src", and a video's file in "video". "poster", set by hand, is a
better still than X's thumbnail (ffmpeg -ss 12 -i ID.mp4 -frames:v 1 ID-poster.jpg). Dates show in New York time.
"""
import html
import json
import os
import re
from datetime import datetime
from zoneinfo import ZoneInfo
from pathlib import Path

HERE = Path(__file__).parent
NY = ZoneInfo("America/New_York")


def when(iso, long=False):
    d = datetime.fromisoformat(iso).astimezone(NY)
    if long:
        return f"{d.strftime('%B')} {d.day}, {d.year}, {d.strftime('%I:%M %p').lstrip('0')}"
    return f"{d.strftime('%b')} {d.day}, {d.year}"


def text(t, links):
    t = html.escape(t).replace("\n", "<br>")
    if links:
        return re.sub(r"@(\w+)", r'<a href="https://x.com/\1" target="_blank" rel="noopener">@\1</a>', t)
    return re.sub(r"@(\w+)", r'<span class="st-at">@\1</span>', t)


def first(m):
    return m[0] if isinstance(m, list) else m


def who(it):
    return html.escape(it.get("name", "Mark Davis"))


def url(it):
    return f'https://x.com/{it.get("handle", "MarkFonts")}/status/{it["id"]}'


def player(m, src_prefix):
    """On an item's own page a video plays here, from the copy kept in the repo."""
    return (f'<div class="si-media"><video src="{src_prefix}{m["video"]}" poster="{src_prefix}{m.get("poster", m["src"])}" width="{m["width"]}"'
            f' height="{m["height"]}" controls playsinline preload="metadata" aria-label="{html.escape(m["alt"])}"></video></div>')


def media(m, src_prefix, cls):
    dur = f'<span class="st-dur">&#9654; {m["duration"]}</span>' if m["kind"] == "video" else ""
    return (f'<{cls[0]} class="{cls[1]}"{cls[2]}><img src="{src_prefix}{m.get("poster", m["src"])}" width="{m["width"]}" height="{m["height"]}"'
            f' alt="{html.escape(m["alt"])}" loading="lazy">{dur}</{cls[0]}>')


def quote(q, links):
    if not q:
        return ""
    who = f'<span class="st-q-who">{html.escape(q["name"])}</span> <span class="st-q-handle">@{q["handle"]}</span>'
    return f'<div class="st-quote"><p>{who}</p><p>{text(q["text"], False)}</p></div>'


# The column shows this many at first; "More tweets" brings the next lot. The rest are in the page
# all the same (hidden, their pictures lazy), so every tweet's words and its link can be read without the button.
FIRST = int(os.environ.get("STREAM_FIRST", 6))


def column(items):
    out = ['<ol class="stream">']
    for n, it in enumerate(items):
        held = " hidden" if n >= FIRST else ""
        mm = first(it.get("media"))
        # a picture over twice as tall as wide (a phone screen) is cropped from its top
        tall = " st-media--tall" if mm and mm["height"] > 2 * mm["width"] else ""
        m = media(mm, "stream/", ("div", "st-media" + tall, "")) if mm else ""
        out.append(
            f'  <li{held}><a href="stream/{it["id"]}/">'
            f'<p class="st-meta"><span class="st-who">{who(it)}</span><time class="st-when" datetime="{it["date"]}">{when(it["date"])}</time></p>'
            f'<p class="st-text">{text(it["text"], False)}</p>{m}{quote(it.get("quote"), False)}</a></li>')
    out.append("</ol>")
    if len(items) > FIRST:
        out.append(f'<button type="button" class="stream-more pill pill--ghost" data-step="{FIRST}">More tweets</button>')
        out.append('<noscript><style>.stream li[hidden] { display: list-item; } .stream-more { display: none; }</style></noscript>')
    return "\n".join(out)


def page(it, shell):
    link = url(it)
    m = first(it.get("media"))
    if m and m.get("video"):
        pic = player(m, "../")
    elif m:
        pic = media(m, "../", ("a", "si-media", f' href="{link}" target="_blank" rel="noopener"'))
    else:
        pic = ""
    words = it["text"]
    body = f"""<div class="wm-grid"><a class="si-back" href="/articles/">&larr; Articles</a></div>
<article class="si wm-grid">
  <div style="--start:1;--span:12;--span-md:12">{pic}</div>
  <div style="--start:14;--span:10;--span-md:12">
    <p class="st-meta"><span class="st-who">{who(it)}</span><time class="st-when" datetime="{it["date"]}">{when(it["date"], True)}</time></p>
    <p class="si-text">{text(it["text"], True)}</p>
    {quote(it.get("quote"), True)}
    <a class="pill pill--ghost" data-scrollover="ital" href="{link}" target="_blank" rel="noopener">View on X <span class="arrow">&#x2197;</span></a>
  </div>
</article>"""
    title = html.escape(words if len(words) <= 60 else words[:57].rstrip() + "…")
    return (shell.replace("<title>Articles — WORDMARK</title>", f"<title>{title} — WORDMARK</title>")
                 .replace('content="Articles from WORDMARK."', f'content="{html.escape(it["text"])}"')
                 .replace('href="https://wordmark.nyc/articles/"', f'href="https://wordmark.nyc/articles/stream/{it["id"]}/"')
                 .replace("<!--main-->", body))


def main():
    items = json.loads((HERE / "stream.json").read_text())
    index = HERE / "index.html"
    src = index.read_text()
    src = re.sub(r"<!-- stream:start -->.*?<!-- stream:end -->",
                 lambda _: "<!-- stream:start -->\n" + column(items) + "\n<!-- stream:end -->", src, flags=re.S)
    index.write_text(src)

    # an item's page is /articles with its <main> swapped out
    shell = re.sub(r"<main>.*?</main>", "<main><!--main--></main>", src, flags=re.S)
    for it in items:
        d = HERE / "stream" / it["id"]
        d.mkdir(parents=True, exist_ok=True)
        (d / "index.html").write_text(page(it, shell))
    print(f"{len(items)} items")


main()
