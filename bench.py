"""Run the eval locally with a plain BM25 retriever and write results/.

Two scores per config.
  doc_*   : Captain Evals style. Files ranked by their best chunk, scored against expected_files.
  chunk_* : did any of the top-k chunks actually contain the answer number. This is what an
            agent reading the snippets needs, and it is stricter than file-level recall.

Configs sweep chunk size, overlap, a ticker metadata filter, and question style.
"""
import json
import math
import os
import re
from collections import Counter, defaultdict

import numpy as np

from corpus import ROOT, TEXT, chunk_words
from evalset import number_regex

K1, B = 1.2, 0.75
TOKEN = re.compile(r"[a-z0-9]+")
KS = (1, 3, 10)
CHUNK_SIZES = (64, 128, 256, 512, 1024)


def tokenize(s):
    return TOKEN.findall(s.lower())


class BM25:
    def __init__(self, chunks):
        self.n = len(chunks)
        lens = np.zeros(self.n)
        post = defaultdict(lambda: ([], []))
        for i, c in enumerate(chunks):
            tf = Counter(tokenize(c))
            lens[i] = sum(tf.values())
            for t, f in tf.items():
                post[t][0].append(i)
                post[t][1].append(f)
        self.norm = K1 * (1 - B + B * lens / lens.mean())
        self.post = {t: (np.array(ix), np.array(f, dtype=float)) for t, (ix, f) in post.items()}

    def scores(self, query):
        s = np.zeros(self.n)
        for t in set(tokenize(query)):
            if t not in self.post:
                continue
            ix, f = self.post[t]
            idf = math.log(1 + (self.n - len(ix) + 0.5) / (len(ix) + 0.5))
            s[ix] += idf * f * (K1 + 1) / (f + self.norm[ix])
        return s


def build_index(size, overlap):
    manifest = json.load(open(os.path.join(ROOT, "data", "manifest.json")))
    chunks, owner, tick = [], [], []
    for m in manifest:
        text = open(os.path.join(TEXT, m["file"].replace(".html", ".txt"))).read()
        for c in chunk_words(text, size, overlap):
            chunks.append(c)
            owner.append(m["file"])
            tick.append(m["ticker"])
    owner, tick = np.array(owner), np.array(tick)
    return chunks, owner, tick, BM25(chunks)


def evaluate(cases, built, size, overlap, use_filter, style):
    chunks, owner, tick, index = built
    per_case = []
    for c in cases:
        if c["style"] != style:
            continue
        s = index.scores(c["query"])
        if use_filter:
            s = np.where(tick == c["ticker"], s, -1.0)
        order = np.argsort(-s, kind="stable")[:200]
        # file ranking from best chunk per file
        files, seen = [], set()
        for i in order:
            if owner[i] not in seen:
                seen.add(owner[i])
                files.append(owner[i])
        exp = set(c["expected_files"])
        first = next((r for r, f in enumerate(files, 1) if f in exp), None)
        rx = number_regex(c["answer_string"])
        chunk_first = next((r for r, i in enumerate(order[:10], 1) if rx.search(chunks[i])), None)
        per_case.append({"id": c["id"], "item": c["item"], "doc_rank": first, "chunk_rank": chunk_first})
    out = {"chunk_size": size, "overlap": overlap, "filter": use_filter, "style": style,
           "n_cases": len(per_case), "n_chunks": len(chunks)}
    for k in KS:
        out[f"doc_recall_at_{k}"] = round(np.mean([p["doc_rank"] is not None and p["doc_rank"] <= k for p in per_case]), 4)
        out[f"chunk_hit_at_{k}"] = round(np.mean([p["chunk_rank"] is not None and p["chunk_rank"] <= k for p in per_case]), 4)
    out["doc_mrr"] = round(np.mean([1 / p["doc_rank"] if p["doc_rank"] else 0 for p in per_case]), 4)
    return out, per_case


def main():
    cases = json.load(open(os.path.join(ROOT, "evals", "cases.json")))["cases"]
    os.makedirs(os.path.join(ROOT, "results"), exist_ok=True)
    rows, detail = [], {}
    configs = [(s, 0.0) for s in CHUNK_SIZES] + [(256, 0.25)]
    for size, ov in configs:
        built = build_index(size, ov)
        for use_filter in (False, True):
            for style in ("user", "label"):
                r, pc = evaluate(cases, built, size, ov, use_filter, style)
                rows.append(r)
                detail[f"{size}_{ov}_{use_filter}_{style}"] = pc
                print(json.dumps(r))
    json.dump(rows, open(os.path.join(ROOT, "results", "results.json"), "w"), indent=1)
    json.dump(detail, open(os.path.join(ROOT, "results", "per_case.json"), "w"))


if __name__ == "__main__":
    main()
