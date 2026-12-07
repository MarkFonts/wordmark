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
    # a GIF comes from X as a video with no length: it gets the mark and the word
    dur = f'<span class="st-dur">&#9654; {m.get("duration", "GIF")}</span>' if m["kind"] == "video" else ""
    return (f'<{cls[0]} class="{cls[1]}"{cls[2]}><img src="{src_prefix}{m.get("poster", m["src"])}" width="{m["width"]}" height="{m["height"]}"'
            f' alt="{html.escape(m["alt"])}" loading="lazy">{dur}</{cls[0]}>')


def every(m):
    return m if isinstance(m, list) else ([m] if m else [])


def swipe(ms, src_prefix, own_page):
    """A tweet with several pictures: all of them in one row to swipe through sideways, one at a time.
    The row takes the first picture's shape (not taller than 5:4, so a phone screenshot does not own the page)."""
    cls = "si-media" if own_page else "st-media"
    slides = "".join(player(m, src_prefix) if own_page and m.get("video") else media(m, src_prefix, ("div", cls, "")) for m in ms)
    w, h = ms[0]["width"], min(ms[0]["height"], round(ms[0]["width"] * 1.25))
    icon = lambda name: f'<span class="wm-icon material-symbols-outlined" style="font-size:22px;--icon-opsz:24" aria-hidden="true" translate="no">{name}</span>'
    dots = "".join(f'<button type="button" class="sw-dot{" on" if n == 0 else ""}" aria-label="Picture {n + 1} of {len(ms)}"></button>' for n in range(len(ms)))
    # the bar under the row: back, a dot for each picture (the one in view long), next
    bar = (f'<div class="sw-bar"><button type="button" class="sw-arrow sw-prev" aria-label="Previous picture">{icon("chevron_left")}</button>'
           f'<div class="sw-dots">{dots}</div>'
           f'<button type="button" class="sw-arrow sw-next" aria-label="Next picture">{icon("chevron_right")}</button></div>')
    return (f'<div class="st-swipe-wrap"><div class="st-swipe{" si-swipe" if own_page else ""}" style="--ar: {w} / {h}; --ar-n: {w / h:.4f}" tabindex="0"'
            f' aria-label="{len(ms)} pictures: swipe sideways">{slides}</div><span class="st-dur st-n" aria-hidden="true">1/{len(ms)}</span>{bar}</div>')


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
        head = (f'<p class="st-meta"><span class="st-who">{who(it)}</span><time class="st-when" datetime="{it["date"]}">{when(it["date"])}</time></p>'
                f'<p class="st-text">{text(it["text"], False)}</p>')
        if len(every(it.get("media"))) > 1:
            # the row has buttons, and a button cannot sit inside a link: the link stops above the row and starts again below it
            q = quote(it.get("quote"), False)
            q = f'<a href="stream/{it["id"]}/" tabindex="-1">{q}</a>' if q else ""
            out.append(f'  <li class="st-multi"{held}><a href="stream/{it["id"]}/">{head}</a>{swipe(every(it.get("media")), "stream/", False)}{q}</li>')
            continue
        out.append(f'  <li{held}><a href="stream/{it["id"]}/">{head}{m}{quote(it.get("quote"), False)}</a></li>')
    out.append("</ol>")
    if len(items) > FIRST:
        out.append(f'<button type="button" class="stream-more pill pill--ghost" data-step="{FIRST}">More tweets</button>')
        out.append('<noscript><style>.stream li[hidden] { display: list-item; } .stream-more { display: none; }</style></noscript>')
    return "\n".join(out)


SITE = "https://wordmark.nyc/articles/"


def share(it, title):
    """An item's own share tags: its words, and its own picture when it has one (a video's still),
    else the picture /articles shares. The loop (og:video) belongs to /articles alone."""
    m = first(it.get("media"))
    if m:
        pic, w, h, alt = f'{SITE}stream/{m.get("poster", m["src"])}', m["width"], m["height"], m["alt"]
    else:
        pic, w, h, alt = f"{SITE}og.jpg", 1200, 630, "Articles: Mark’s remarks. A hand drawing the letter a, over the WORDMARK letterbox."
    tags = [f'<meta property="og:title" content="{title} — WORDMARK">',
            f'<meta property="og:description" content="{html.escape(it["text"])}">',
            f'<meta property="og:url" content="{SITE}stream/{it["id"]}/">',
            '<meta property="og:type" content="article">',
            f'<meta property="og:image" content="{pic}">',
            f'<meta property="og:image:width" content="{w}">',
            f'<meta property="og:image:height" content="{h}">']
    if alt:
        tags.append(f'<meta property="og:image:alt" content="{html.escape(alt)}">')
    tags += ['<meta name="twitter:card" content="summary_large_image">',
             f'<meta name="twitter:image" content="{pic}">']
    return "\n".join(tags)


def page(it, shell):
    link = url(it)
    m = first(it.get("media"))
    if m and m.get("video"):
        pic = player(m, "../")
    elif m:
        pic = media(m, "../", ("a", "si-media", f' href="{link}" target="_blank" rel="noopener"'))
    else:
        pic = ""
    if len(every(it.get("media"))) > 1:
        pic = swipe(every(it.get("media")), "../", True)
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
    shell = re.sub(r"<!-- share:start -->.*?<!-- share:end -->", lambda _: share(it, title), shell, flags=re.S)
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
