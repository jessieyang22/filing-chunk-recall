"""Turn 10-K HTML into plain text and split it into chunks.

Tables become one line per row with cells joined by " | ", so a row label and its numbers
stay together. Hidden inline-XBRL header blocks are dropped.
"""
import json
import os
import re

from lxml import html as lhtml

ROOT = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(ROOT, "data", "raw")
TEXT = os.path.join(ROOT, "data", "text")

BLOCK_TAGS = {"p", "div", "br", "li", "h1", "h2", "h3", "h4", "h5", "h6", "table", "tr"}


def html_to_text(raw_bytes):
    doc = lhtml.fromstring(raw_bytes)
    for bad in doc.xpath("//*[local-name()='header'] | //script | //style"):
        bad.getparent().remove(bad)
    for el in doc.xpath("//*[@style]"):
        if re.search(r"display\s*:\s*none", el.get("style", ""), re.I) and el.getparent() is not None:
            el.getparent().remove(el)
    # Rewrite each table row as one line of cells.
    for tr in doc.xpath("//tr"):
        cells = []
        for td in tr.xpath("./td|./th"):
            t = " ".join(td.text_content().split())
            if t and t not in {"$", "%", ")"}:
                cells.append(t)
        tr.clear()
        tr.tag = "div"
        tr.text = " | ".join(cells)
    out = []

    def walk(el):
        if not isinstance(el.tag, str):
            return
        tag = el.tag.split("}")[-1].lower()
        if el.text:
            out.append(el.text)
        for ch in el:
            walk(ch)
            if ch.tail:
                out.append(ch.tail)
        if tag in BLOCK_TAGS:
            out.append("\n")

    walk(doc)
    text = "".join(out).replace("\xa0", " ")
    lines = [" ".join(l.split()) for l in text.split("\n")]
    return "\n".join(l for l in lines if l)


def build_text():
    os.makedirs(TEXT, exist_ok=True)
    manifest = json.load(open(os.path.join(ROOT, "data", "manifest.json")))
    for m in manifest:
        dst = os.path.join(TEXT, m["file"].replace(".html", ".txt"))
        if os.path.exists(dst):
            continue
        with open(os.path.join(RAW, m["file"]), "rb") as f:
            txt = html_to_text(f.read())
        with open(dst, "w") as f:
            f.write(txt)
    return manifest


def chunk_words(text, size, overlap=0.0):
    """Fixed-size word windows. Returns list of strings."""
    words = text.split()
    step = max(1, int(size * (1 - overlap)))
    chunks = []
    for start in range(0, len(words), step):
        chunks.append(" ".join(words[start:start + size]))
        if start + size >= len(words):
            break
    return chunks


if __name__ == "__main__":
    ms = build_text()
    for m in ms:
        p = os.path.join(TEXT, m["file"].replace(".html", ".txt"))
        print(m["file"], len(open(p).read().split()), "words")
