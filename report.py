"""Write results/summary.json (headline numbers the README quotes) and results/summary.md."""
import json
import os
from collections import defaultdict

from corpus import ROOT

HEAD = (512, 0.0, True)  # headline config: 512-word chunks, ticker filter on


def pct(x):
    return round(100 * x, 1)


def main():
    rows = json.load(open(os.path.join(ROOT, "results", "results.json")))
    detail = json.load(open(os.path.join(ROOT, "results", "per_case.json")))
    cases = json.load(open(os.path.join(ROOT, "evals", "cases.json")))

    def row(size, ov, flt, style):
        return next(r for r in rows if r["chunk_size"] == size and r["overlap"] == ov
                    and r["filter"] == flt and r["style"] == style)

    u, l = row(*HEAD, "user"), row(*HEAD, "label")
    u_nf = row(512, 0.0, False, "user")
    summary = {
        "n_filings": 44,
        "n_facts": u["n_cases"],
        "n_questions": u["n_cases"] + l["n_cases"],
        "dropped": cases["dropped"],
        "headline_config": "512-word chunks, ticker filter",
        "file_recall_at_3_user": pct(u["doc_recall_at_3"]),
        "file_recall_at_3_label": pct(l["doc_recall_at_3"]),
        "chunk_hit_at_3_user": pct(u["chunk_hit_at_3"]),
        "chunk_hit_at_3_label": pct(l["chunk_hit_at_3"]),
        "chunk_hit_at_10_user": pct(u["chunk_hit_at_10"]),
        "chunk_hit_at_10_label": pct(l["chunk_hit_at_10"]),
        "file_recall_at_1_user_nofilter": pct(u_nf["doc_recall_at_1"]),
        "file_recall_at_1_user_filter": pct(u["doc_recall_at_1"]),
    }
    # per line item, headline config
    by_item = {}
    for style in ("user", "label"):
        agg = defaultdict(list)
        for p in detail[f"{HEAD[0]}_{HEAD[1]}_{HEAD[2]}_{style}"]:
            agg[p["item"]].append(p["chunk_rank"] is not None and p["chunk_rank"] <= 3)
        for item, v in agg.items():
            by_item.setdefault(item, {"n": len(v)})[f"chunk_hit_at_3_{style}"] = pct(sum(v) / len(v))
    summary["by_item"] = dict(sorted(by_item.items(), key=lambda kv: kv[1]["chunk_hit_at_3_user"]))
    json.dump(summary, open(os.path.join(ROOT, "results", "summary.json"), "w"), indent=1)

    lines = ["| chunk words | overlap | ticker filter | style | file recall@1 | file recall@3 | chunk hit@1 | chunk hit@3 | chunk hit@10 |",
             "|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        lines.append(f"| {r['chunk_size']} | {int(r['overlap']*100)}% | {'yes' if r['filter'] else 'no'} | {r['style']} | "
                     f"{pct(r['doc_recall_at_1'])}% | {pct(r['doc_recall_at_3'])}% | {pct(r['chunk_hit_at_1'])}% | "
                     f"{pct(r['chunk_hit_at_3'])}% | {pct(r['chunk_hit_at_10'])}% |")
    lines += ["", "| line item | facts | chunk hit@3 user wording | chunk hit@3 filing wording |", "|---|---|---|---|"]
    for item, v in summary["by_item"].items():
        lines.append(f"| {item} | {v['n']} | {v['chunk_hit_at_3_user']}% | {v['chunk_hit_at_3_label']}% |")
    open(os.path.join(ROOT, "results", "summary.md"), "w").write("\n".join(lines) + "\n")
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
