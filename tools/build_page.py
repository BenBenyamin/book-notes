#!/usr/bin/env python3
"""Build the phone-friendly notes page for one book.

Usage: build_page.py BOOK      (BOOK = books/<slug>)
Reads BOOK/notes.md, BOOK/book.json, BOOK/glossary.json and BOOK/audio/<voice>/;
writes BOOK/page/index.html with img/ and audio/ next to it (images downloaded once).
"""
import hashlib
import html as htmllib
import json
import os
import re
import shutil
import sys
import urllib.request
from pathlib import Path

import markdown
from bs4 import BeautifulSoup, NavigableString

import tracks

HERE = os.path.dirname(os.path.abspath(__file__))
BOOK = os.path.abspath(sys.argv[1])
SRC = os.path.join(BOOK, "notes.md")
META = json.load(open(os.path.join(BOOK, "book.json"), encoding="utf-8"))
OUT = os.path.join(BOOK, "page")
IMG_DIR = os.path.join(OUT, "img")
os.makedirs(IMG_DIR, exist_ok=True)

# glossary.json: {"term": {"def": "...", "simple": url|null, "wiki": url|null}}; matched case-insensitively.
_g = os.path.join(BOOK, "glossary.json")
_g = json.load(open(_g, encoding="utf-8")) if os.path.exists(_g) else {}
GLOSSARY = {k: v["def"] for k, v in _g.items() if v.get("def")}
LINKS = {k: {"simple": v.get("simple"), "wiki": v.get("wiki")} for k, v in _g.items() if v.get("simple") or v.get("wiki")}

# Narration: the book's voice, plus any "other_voices" offered as a toggle on the page.
# A track missing in one voice falls back to another, so the toggle never leaves a gap.
VOICE = META.get("voice", "G")
VOICES = [VOICE] + [v for v in META.get("other_voices", []) if v != VOICE]
AUDIO_TRACKS = []
shutil.rmtree(os.path.join(OUT, "audio"), ignore_errors=True)
for t in tracks.tracks(Path(BOOK)):
    srcs = {}
    for v in VOICES:
        f = os.path.join(BOOK, "audio", v, t["id"] + ".mp3")
        if os.path.exists(f):
            os.makedirs(os.path.join(OUT, "audio", v), exist_ok=True)
            shutil.copy2(f, os.path.join(OUT, "audio", v, t["id"] + ".mp3"))
            srcs[v] = f"audio/{v}/{t['id']}.mp3"
    if srcs:
        AUDIO_TRACKS.append({"src": next(iter(srcs.values())), "srcs": srcs, "point": t["point"], "sections": t["sections"]})
VOICES = [v for v in VOICES if any(v in t["srcs"] for t in AUDIO_TRACKS)]


def fetch_image(url):
    base = hashlib.sha1(url.encode()).hexdigest()[:12]
    for ext in (".jpg", ".png"):
        if os.path.exists(os.path.join(IMG_DIR, base + ext)):
            return "img/" + base + ext
    req = urllib.request.Request(url, headers={"User-Agent": "notes-script/1.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        data = r.read()
    ext = ".png" if data[:8] == b"\x89PNG\r\n\x1a\n" else ".jpg"
    with open(os.path.join(IMG_DIR, base + ext), "wb") as f:
        f.write(data)
    return "img/" + base + ext


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:40]


def normalise(text):
    """Python-Markdown needs a blank line before lists and tables, and after a bold
    heading line; the notes are written GitHub-style without them."""
    out, prev = [], ""
    item = re.compile(r"^\s*(?:[-*]|\d+\.)\s")
    for line in text.split("\n"):
        # Nested list items are indented 2 spaces in the notes; Python-Markdown wants 4.
        line = re.sub(r"^ {2}(?=(?:[-*]|\d+\.)\s)", "    ", line)
        starts_block = bool(item.match(line)) or line.startswith("|")
        prev_is_same = bool(item.match(prev)) or prev.startswith("|") or prev.startswith("  ")
        if prev.strip() and starts_block and not prev_is_same:
            out.append("")
        if prev.strip() and re.fullmatch(r"\*\*[^*]+\*\*", prev.strip()) and line.strip():
            out.append("")
        out.append(line)
        prev = line
    return "\n".join(out)


md = normalise(open(SRC, encoding="utf-8").read())
html = markdown.markdown(md, extensions=["tables", "sane_lists"])
soup = BeautifulSoup(html, "html.parser")

# Images: localise, lazy-load, wrap each with its caption in a <figure>.
for img in soup.find_all("img"):
    img["src"] = fetch_image(img["src"])
    img["loading"] = "lazy"
    img["decoding"] = "async"
    img.attrs.pop("width", None)
    p = img.parent
    cap = img.find_next_sibling("em")
    fig = soup.new_tag("figure")
    img.extract()
    fig.append(img)
    if cap is not None and cap.parent is p:
        fc = soup.new_tag("figcaption")
        fc.string = cap.get_text()
        cap.extract()
        fig.append(fc)
    for br in p.find_all("br"):
        br.extract()
    p.insert_before(fig)
    if not p.get_text(strip=True) and not p.find(True):
        p.extract()
# Put runs of adjacent figures into a gallery strip.
for fig in soup.find_all("figure"):
    if fig.parent is None or (fig.parent.name == "div" and "gallery" in fig.parent.get("class", [])):
        continue
    run = [fig]
    nxt = fig.find_next_sibling()
    while nxt is not None and nxt.name == "figure":
        run.append(nxt)
        nxt = nxt.find_next_sibling()
    g = soup.new_tag("div", attrs={"class": "gallery" + (" single" if len(run) == 1 else "")})
    fig.insert_before(g)
    for f in run:
        g.append(f.extract())

# Tables: wrap and add data-labels so they can stack into cards on phones.
for table in soup.find_all("table"):
    heads = [th.get_text(strip=True) for th in table.find_all("th")]
    for tr in table.find_all("tr"):
        for i, td in enumerate(tr.find_all("td")):
            if i < len(heads):
                td["data-label"] = heads[i]
    wrap = soup.new_tag("div", attrs={"class": "tablewrap"})
    table.insert_before(wrap)
    wrap.append(table.extract())

# Split the flat document into chapters (h2) and points (h3).
title = soup.find("h1")
title_text = title.get_text() if title else "Review notes"
intro_nodes = []
chapters = []
cur_ch = None
cur_pt = None
for node in list(soup.children):
    if isinstance(node, NavigableString):
        continue
    if node.name == "h1":
        continue
    if node.name == "hr":
        continue
    if node.name == "h2":
        cur_ch = {"title": node.get_text(), "points": [], "body": []}
        chapters.append(cur_ch)
        cur_pt = None
        continue
    if node.name == "h3" and cur_ch is not None:
        cur_pt = {"title": node.get_text(), "body": []}
        cur_ch["points"].append(cur_pt)
        continue
    if cur_pt is not None:
        cur_pt["body"].append(node)
    elif cur_ch is not None:
        cur_ch["body"].append(node)
    else:
        intro_nodes.append(node)


def is_subhead(node):
    """A paragraph that is entirely bold and starts with "Q:" or "Extra:", e.g. **Q: ...**.
    Other bold-only lines are ordinary text inside a point."""
    if getattr(node, "name", None) != "p":
        return False
    kids = [k for k in node.contents if not (isinstance(k, NavigableString) and not k.strip())]
    if not (len(kids) == 1 and getattr(kids[0], "name", None) == "strong"):
        return False
    return node.get_text().startswith(("Q:", "Extra:"))


def render_body(nodes, pid):
    """Main text first, then each question (or extra) as its own inline section."""
    main, subs = [], []
    for n in nodes:
        if is_subhead(n):
            subs.append({"title": n.get_text(), "body": []})
        elif subs:
            subs[-1]["body"].append(n)
        else:
            main.append(n)
    out = '<div class="pbody">' + "".join(str(n) for n in main) + "</div>"
    nq = nx = 0
    for s in subs:
        t = s["title"]
        body = "".join(str(n) for n in s["body"])
        if t.startswith("Q:"):
            nq += 1
            label = htmllib.escape(t[2:].strip(), quote=False)
            out += (
                f'<section class="qa" id="{pid}--q{nq}" data-label="{htmllib.escape(t[2:].strip())}">'
                f'<div class="ask"><span class="tag">You asked</span><p class="qtext">{label}</p></div>'
                f'<div class="answer">{body}</div></section>'
            )
        else:
            nx += 1
            label = t[len("Extra:"):].strip()
            out += (
                f'<section class="extra" id="{pid}--x{nx}" data-label="{htmllib.escape(label)}">'
                f'<div class="xhead"><span class="tag">Extra</span>'
                f'<p class="xtitle">{htmllib.escape(label, quote=False)}</p></div>'
                f'<div class="answer">{body}</div></section>'
            )
    return out


toc = []
sections_html = []
for ci, ch in enumerate(chapters):
    cid = "ch-" + slug(ch["title"])
    ch_title = ch["title"]
    cm = re.match(r"(Prologue|Chapter \d+):\s*(.*)", ch_title)
    eyebrow, chname = (cm.group(1), cm.group(2)) if cm else ("", ch_title)
    short = eyebrow.replace("Chapter ", "Ch ") if eyebrow else chname
    pts_html = []
    toc_pts = []
    for pt in ch["points"]:
        pid = cid + "--" + slug(pt["title"])
        kind = ""
        if "overview" in pt["title"].lower():
            kind = " overview"
        elif pt["title"].startswith("⚠️"):
            kind = " warnings"
        m = re.match(r"Point (\d+)\s*[—-]\s*(.*)", pt["title"])
        num = m.group(1) if m else ""
        name = m.group(2) if m else re.sub(r"^[^\w]+", "", pt["title"])
        badge = f'<span class="num">Point {num}</span>' if num else (
            '<span class="num">Chapter wrap-up</span>' if kind else "")
        nq = sum(1 for n in pt["body"] if is_subhead(n) and n.get_text().startswith("Q:"))
        qchip = f'<span class="qcount">{nq} question{"s" if nq != 1 else ""}</span>' if nq else ""
        pts_html.append(
            f'<article class="point{kind}" id="{pid}" data-title="{htmllib.escape(name)}" '
            f'data-num="{num}" data-chapter="{htmllib.escape(short)}">'
            f'<header class="phead"><div class="ptop">{badge}{qchip}</div>'
            f'<h3 class="pname">{htmllib.escape(name, quote=False)}</h3></header>'
            f"{render_body(pt['body'], pid)}</article>"
        )
        toc_pts.append({"id": pid, "label": (f"{num}. " if num else "") + name, "q": nq,
                        "kind": kind.strip()})
    pending = ""
    if not ch["points"]:
        pending = '<p class="pending">Not covered yet. Coming up next in the walkthrough.</p>'
    extra = "".join(str(n) for n in ch["body"]) if ch["points"] else ""
    npts = len([p for p in ch["points"] if p["title"].startswith("Point")])
    nqs = sum(t["q"] for t in toc_pts)
    meta = f"{npts} points" + (f" · {nqs} question{'s' if nqs != 1 else ''}" if nqs else "")
    sections_html.append(
        f'<section class="chapter" id="{cid}"><header class="chhead">'
        f'<span class="eyebrow">{eyebrow}</span><h2>{htmllib.escape(chname, quote=False)}</h2>'
        f'<span class="chmeta">{meta if ch["points"] else ""}</span>'
        f"</header>{extra}{pending}<div class=\"points\">{''.join(pts_html)}</div></section>"
    )
    toc.append({"id": cid, "label": ch_title, "short": short, "points": toc_pts})

intro_html = "".join(str(n) for n in intro_nodes)
# "Title (Author) — Review Notes, Chapters 1–4" -> big name + small kicker line.
tm = re.match(r"(.+?)\s*\((.+?)\)\s*[—-]\s*(.+)", title_text)
book, kicker = (tm.group(1), f"{tm.group(2)} · {tm.group(3)}") if tm else (title_text, "")

template = open(os.path.join(HERE, "..", "template", "page.html"), encoding="utf-8").read()
short = META.get("short") or META["title"]
page = (
    template.replace("{{SHORT}}", htmllib.escape(short))
    .replace("{{SLUG}}", os.path.basename(BOOK))
    .replace("{{FOOTER}}", htmllib.escape(f"{META.get('author', '')}, ") + f"<i>{htmllib.escape(META['title'])}</i>"
             + (f" ({META['published']})." if META.get("published") else "."))
    .replace("{{ARTIST_JSON}}", json.dumps(META["title"] + " · notes"))
    .replace("{{TITLE}}", htmllib.escape(book))
    .replace("{{KICKER}}", htmllib.escape(kicker))
    .replace("{{INTRO}}", intro_html)
    .replace("{{SECTIONS}}", "".join(sections_html))
    .replace("{{TOC_JSON}}", json.dumps(toc, ensure_ascii=False))
    .replace("{{GLOSSARY_JSON}}", json.dumps(GLOSSARY, ensure_ascii=False))
    .replace("{{LINKS_JSON}}", json.dumps(LINKS, ensure_ascii=False))
    .replace("{{AUDIO_JSON}}", json.dumps(AUDIO_TRACKS, ensure_ascii=False))
    .replace("{{VOICES_JSON}}", json.dumps(VOICES))
)
open(os.path.join(OUT, "index.html"), "w", encoding="utf-8").write(page)
print("wrote", os.path.join(OUT, "index.html"), "images:", len(os.listdir(IMG_DIR)), "audio tracks:", len(AUDIO_TRACKS))
