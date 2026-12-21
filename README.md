# filing-chunk-recall

A retrieval eval built from SEC 10-K filings that labels itself. The gold answers come from the XBRL numbers each company reports, so there's no hand labeling and no LLM in the loop. It writes the cases in the NDJSON format that Captain Evals takes, and it runs the same cases locally with a plain BM25 baseline.

## Who this is for

[Captain](https://captain.dev) (YC W26, San Francisco) is file search infrastructure for AI agents. It syncs buckets and drives, parses and embeds the files, keeps the index fresh, and lets agents query it over an API or MCP ([YC page](https://www.ycombinator.com/companies/captain), [site](https://captain.dev)). Its [Evaluations](https://docs.captain.dev/guides/evaluations) feature takes an NDJSON file of `query` plus `expected_files`, runs up to eight query configs, and reports `recall_at_1/3/10`, `mrr`, and `ndcg_at_10`. The docs note that scoring is per document, and they suggest 300 to 500 questions phrased the way a user would ask.

Writing a few hundred good questions with known answers is the slow part for most teams. Financial filings are a corpus where the answers already exist in machine-readable form.

## What I built

1. `fetch.py` pulls the last three 10-Ks and the XBRL company facts for 15 large companies with December fiscal years (Alphabet, Meta, Amazon, Tesla, Coca-Cola, PepsiCo, J&J, Pfizer, Exxon, Chevron, Caterpillar, Union Pacific, McDonald's, Lockheed Martin, and AbbVie). That's 44 filings, since EDGAR's recent-filings list only reached back two 10-Ks for Meta.
2. `corpus.py` turns each filing into text. Table rows become one line with cells joined by ` | `, so "Total revenues | 350,018 | 402,836" stays together.
3. `evalset.py` builds the cases. For each company, fiscal year 2023 to 2025, and 12 line items (revenue, net income, operating income, diluted EPS, R&D, operating cash flow, capex, income tax, total assets, cash, equity, and total liabilities), it takes the XBRL value and formats it the way the filing prints it ("350,018" for $350.018B in millions, "8.04" for EPS). A filing is an expected file if its text contains that number. Every fact gets two questions.
   - user wording, like "How much cash did Coke's operations bring in during 2024?"
   - filing wording, like "COCA COLA CO Net Cash Provided by (Used in) Operating Activities fiscal year 2024"
4. `bench.py` runs every case through BM25 at five chunk sizes, with and without a ticker filter. It scores two things. File recall ranks files by their best chunk, which is how Captain Evals scores. Chunk hit asks whether any of the top-k chunks actually contains the answer number, which is what an agent reading the snippets needs.
5. `report.py` writes `results/summary.json` and `results/summary.md`. `check_readme.py` fails if any number in this README doesn't match those files.

My data ended with 457 facts and 914 questions. 83 facts were dropped (65 had no matching XBRL fact, 17 were too short to match safely, and 1 never showed up in the filing text).

## Results

Headline config is 512-word chunks with the ticker filter on, which is the setup an agent would use when it knows the company.

- File recall@3 is 100.0% for user wording. Each company only has three filings, so once the filter is on, file-level recall@3 can't tell configs apart.
- The chunk holding the answer is in the top 3 for 20.3% of user-worded questions and 48.6% of filing-worded ones. At top 10 it's 34.1% and 74.0%.
- Without the filter, the right filing is first for 63.7% of user-worded questions. The ticker filter lifts that to 79.9%.
- Bigger chunks help BM25 on numbers, since a whole statement table lands in one chunk. Full sweep in `results/summary.md`.

The gap between user and filing wording is biggest where people and filings use different words. Operating cash flow ("cash from operations" vs "Net Cash Provided by Operating Activities") goes from 66.7% to 2.2% at chunk hit@3. Cash goes from 57.1% to 7.1%. Diluted EPS holds up at 80.0% because "per share" and "diluted" are the words the filing uses too.

| line item | chunk hit@3, user wording | chunk hit@3, filing wording |
|---|---|---|
| operating cash flow | 2.2% | 66.7% |
| cash | 7.1% | 57.1% |
| R&D | 11.8% | 58.8% |
| net income | 16.7% | 69.0% |
| revenue | 13.3% | 24.4% |
| diluted EPS | 80.0% | 91.1% |

## How it could plug in

The four files in `evals/` upload as they are to Captain Evals (`captain_user.ndjson`, `captain_label.ndjson`, and `_filtered` versions with a `ticker` filter per case). The obvious runs are a `semantic_ratio` sweep and `rerank` on versus off, since the user-vs-filing wording gap is the case semantic matching exists for. Each case in `evals/cases.json` also carries `answer_string`, so a snippet-level check can run next to file-level recall. The same recipe works on any company's own filings or on any document set with structured values attached.

## Run it

```
python3.12 -m venv .venv && .venv/bin/pip install numpy lxml pytest requests
.venv/bin/python fetch.py      # about 215 MB from SEC EDGAR into data/raw (not committed)
.venv/bin/python corpus.py
.venv/bin/python evalset.py
.venv/bin/python bench.py      # about 3 minutes on a laptop
.venv/bin/python report.py
.venv/bin/python -m pytest -q && .venv/bin/python check_readme.py
```

## Limits

- The local retriever is BM25 only. A dense or hybrid retriever would do a lot better on user wording, so the user-wording numbers are a floor for keyword search and say nothing about Captain's own retrieval.
- A number can appear in a filing for a reason unrelated to the question. Matching only within the right company's filings and requiring at least "1,234" length keeps this rare, but it's not zero. EPS strings like "8.04" are the most exposed.
- Gold is the number, not the passage. A chunk with the right number in an unrelated table counts as a hit.
- Fiscal year means the calendar year the period ends in, which is why only December year-end companies are in the set.
- SEC filings are public domain. The raw HTML isn't committed, and `fetch.py` rebuilds it.
