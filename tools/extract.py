#!/usr/bin/env python3
"""Extract a book's text, one file per part, so it can be read chapter by chapter.

Usage: extract.py BOOKFILE OUTDIR      (.epub, .pdf, .txt or .md)
EPUB: one file per spine document, in reading order, named NN-<first heading>.txt.
PDF: one file per page (pNNNN.txt). TXT/MD: copied as is.
"""
import re
import shutil
import sys
import zipfile
from pathlib import Path, PurePosixPath


def slug(t):
    return re.sub(r"[^a-z0-9]+", "-", t.lower()).strip("-")[:50] or "part"


def epub(path, out):
    from bs4 import BeautifulSoup
    z = zipfile.ZipFile(path)
    opf = BeautifulSoup(z.read("META-INF/container.xml"), "xml").find("rootfile")["full-path"]
    base = PurePosixPath(opf).parent
    pkg = BeautifulSoup(z.read(opf), "xml")
    items = {i["id"]: i["href"] for i in pkg.find_all("item")}
    n = 0
    for ref in pkg.find("spine").find_all("itemref"):
        name = str(base / items[ref["idref"]]).lstrip("./") if str(base) != "." else items[ref["idref"]]
        soup = BeautifulSoup(z.read(name), "html.parser")
        for tag in soup(["script", "style"]):
            tag.decompose()
        blocks = [b.get_text(" ", strip=True) for b in soup.find_all(["h1", "h2", "h3", "h4", "p", "li", "blockquote"])]
        text = "\n\n".join(b for b in blocks if b)
        if not text.strip():
            continue
        head = soup.find(["h1", "h2", "h3"])
        title = head.get_text(" ", strip=True) if head else PurePosixPath(name).stem
        n += 1
        (out / f"{n:02d}-{slug(title)}.txt").write_text(text + "\n", encoding="utf-8")
    return n


def pdf(path, out):
    from pypdf import PdfReader
    pages = PdfReader(path).pages
    for i, p in enumerate(pages, 1):
        (out / f"p{i:04d}.txt").write_text((p.extract_text() or "") + "\n", encoding="utf-8")
    return len(pages)


def main():
    src, out = Path(sys.argv[1]), Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    ext = src.suffix.lower()
    if ext == ".epub":
        n = epub(src, out)
    elif ext == ".pdf":
        n = pdf(src, out)
    elif ext in (".txt", ".md"):
        shutil.copy(src, out / src.name)
        n = 1
    else:
        sys.exit(f"unsupported file type: {ext}")
    print(f"{n} files in {out}")


if __name__ == "__main__":
    main()
