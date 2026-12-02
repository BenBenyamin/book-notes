#!/usr/bin/env python3
"""Audio tracks for a book's notes.

  tracks.py BOOK            list tracks and what's missing for the book's voice
  tracks.py BOOK drafts     write a spoken-text draft for each track without a script (scripts/drafts/<id>.txt)
  tracks.py BOOK run        narrate every track that has a script but no audio in the current voice
  tracks.py BOOK prune      delete audio for tracks that no longer exist (notes changed)

A track is one point's text (plus its questions), split at ~1100 words. Its id is a hash of
that text, so editing a point gives it a new id and it needs narrating again.
"""
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

MAX_WORDS = 1100


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:40]


def table_to_speech(rows):
    cells = [[c.strip() for c in r.strip().strip("|").split("|")] for r in rows]
    head, body = cells[0], [r for r in cells[1:] if not all(re.fullmatch(r":?-+:?", c) for c in r)]
    out = []
    for r in body:
        if len(head) == 2:
            out.append(f"{r[0].rstrip('.')}: {r[1].rstrip('.')}." if r[1] else r[0])
            continue
        parts = [r[0]] + [f"{h}: {c}" for h, c in zip(head[1:], r[1:]) if c]
        out.append(". ".join(p.rstrip(".") for p in parts if p) + ".")
    return out


def speakable(md):
    """Markdown -> plain text. Words stay as written; visual-only bits go."""
    lines, out, i = md.split("\n"), [], 0
    while i < len(lines):
        line = lines[i]
        if line.lstrip().startswith("<img"):
            i += 1
            if i < len(lines) and re.fullmatch(r"\s*\*[^*].*\*\s*", lines[i]):
                i += 1
            continue
        if line.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                rows.append(lines[i])
                i += 1
            out.append("\n".join(table_to_speech(rows)))
            continue
        if re.fullmatch(r"\s*-{3,}\s*", line):
            i += 1
            continue
        m = re.match(r"#{4,}\s*(.*)", line)
        if m:
            line = m.group(1).rstrip(".:") + "."
        out.append(line)
        i += 1
    t = "\n".join(out)
    t = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", t)
    t = re.sub(r"<[^>]+>", "", t)
    t = t.replace("**", "").replace("`", "")
    t = re.sub(r"(?<![\w*])\*([^*\n]+)\*(?![\w*])", r"\1", t)
    t = re.sub(r"^\s*[-*]\s+", "", t, flags=re.M)
    t = re.sub(r"^\s*>\s?", "", t, flags=re.M)
    t = t.replace("⚠️", "Note:").replace("✅", "")
    for a, b in [("→", " leads to "), ("≈", "about "), ("~", "about "), ("×", " times "),
                 ("e.g.", "for example"), ("i.e.", "that is"), (" vs ", " versus "), (" & ", " and ")]:
        t = t.replace(a, b)
    t = re.sub(r"[ \t]+", " ", t)
    return re.sub(r"\n{3,}", "\n\n", t).strip()


def sections(notes):
    """Chapters (##) -> points (###) -> main text + each **Q:** / **Extra:**, with the page's ids."""
    out, ch, pt = [], None, None
    for block in re.split(r"(?m)^(?=#{2,3} )", notes):
        m2, m3 = re.match(r"## (.*)", block), re.match(r"### (.*)", block)
        if m2:
            ch = {"title": m2.group(1).strip(), "id": "ch-" + slug(m2.group(1).strip())}
            continue
        if not (m3 and ch):
            continue
        title = m3.group(1).strip()
        pid = ch["id"] + "--" + slug(title)
        body = block.split("\n", 1)[1] if "\n" in block else ""
        parts = re.split(r"(?m)^\*\*((?:Q|Extra):[^\n]*?)\*\*\s*$", body)
        num = re.match(r"Point (\d+)\s*[—-]\s*(.*)", title)
        name = num.group(2) if num else re.sub(r"^[^\w]+", "", title)
        intro = f"{ch['title'].replace(':', ',')}. " if not pt or pt != ch["id"] else ""
        intro += f"Point {num.group(1)}: {name}." if num else f"{name}."
        pt = ch["id"]
        out.append({"point": pid, "id": pid, "text": intro + "\n\n" + speakable(parts[0])})
        nq = nx = 0
        for label, sbody in zip(parts[1::2], parts[2::2]):
            if label.startswith("Q:"):
                nq += 1
                sid, lead = f"{pid}--q{nq}", "You asked: " + label[2:].strip()
            else:
                nx += 1
                sid, lead = f"{pid}--x{nx}", "Extra: " + label[6:].strip()
            end = "?" if label.rstrip().endswith("?") else "."
            out.append({"point": pid, "id": sid, "text": lead.rstrip(".?") + end + "\n\n" + speakable(sbody)})
    return out


def tracks(book):
    out, cur = [], None
    for s in sections((book / "notes.md").read_text(encoding="utf-8")):
        pieces, buf = [], []
        for para in s["text"].split("\n\n"):
            if buf and len(" ".join(buf + [para]).split()) > MAX_WORDS:
                pieces.append("\n\n".join(buf))
                buf = []
            buf.append(para)
        pieces += ["\n\n".join(buf)] if buf else []
        for piece in pieces:
            words = len(piece.split())
            entry = {"id": s["id"], "words": words}
            if cur and cur["point"] == s["point"] and cur["words"] + words <= MAX_WORDS:
                cur["text"] += "\n\n" + piece
                cur["words"] += words
                cur["sections"].append(entry)
            else:
                cur = {"point": s["point"], "text": piece, "words": words, "sections": [entry]}
                out.append(cur)
    for t in out:
        t["id"] = hashlib.sha1(t["text"].encode()).hexdigest()[:10]
    return out


def voice(book):
    return json.loads((book / "book.json").read_text()).get("voice", "G")


def main():
    book = Path(sys.argv[1])
    cmd = sys.argv[2] if len(sys.argv) > 2 else "list"
    v = voice(book)
    ts = tracks(book)
    adir, sdir = book / "audio" / v, book / "scripts"
    if cmd == "list":
        for t in ts:
            has_s = (sdir / f"{t['id']}.json").exists()
            has_a = (adir / f"{t['id']}.mp3").exists()
            print(f"{t['id']}  {t['words']:4d} words  script:{'yes' if has_s else 'NO '}  audio[{v}]:{'yes' if has_a else 'NO '}  "
                  f"{', '.join(s['id'].split('--', 1)[1] for s in t['sections'])}")
    elif cmd == "drafts":
        (sdir / "drafts").mkdir(parents=True, exist_ok=True)
        n = 0
        for t in ts:
            if not (sdir / f"{t['id']}.json").exists():
                (sdir / "drafts" / f"{t['id']}.txt").write_text(t["text"] + "\n", encoding="utf-8")
                n += 1
        print(f"{n} drafts in {sdir / 'drafts'}; turn each into scripts/<id>.json (see the narrate skill)")
    elif cmd == "run":
        adir.mkdir(parents=True, exist_ok=True)
        todo = [t for t in ts if (sdir / f"{t['id']}.json").exists() and not (adir / f"{t['id']}.mp3").exists()]
        print(f"{len(todo)} tracks to narrate in voice {v}", flush=True)
        failed = []
        for t in todo:
            print(f"== {t['id']}", flush=True)
            r = subprocess.run(["narrate", str(sdir / f"{t['id']}.json"), "-o", str(adir / f"{t['id']}.mp3"),
                                "--voice", v] + sys.argv[3:])
            if r.returncode:
                failed.append(t["id"])
        print("failed:", failed or "none")
    elif cmd == "prune":
        keep = {t["id"] for t in ts}
        for f in (book / "audio").glob("*/*.mp3"):
            if f.stem not in keep:
                f.unlink()
                f.with_suffix(".report.json").unlink(missing_ok=True)
                print("removed", f)
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
