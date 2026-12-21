"""Build a labeled retrieval eval from SEC XBRL facts, with no human or LLM labeling.

For each company, fiscal year (2023 to 2025), and line item, the gold answer is the number
the company reported in XBRL. A filing counts as an expected file if its text contains that
number in the form the filing prints it (millions with commas, or EPS to two decimals).

Each fact yields two questions.
  user   : how a person would ask ("What were Coke's total sales in 2024?")
  label  : the filing's own wording ("The Coca-Cola Company Revenues fiscal year 2024")

Output is Captain Evals NDJSON (query, expected_files, id, filters) plus a richer
cases.json the local benchmark uses.
"""
import json
import os
import re
from datetime import date

from corpus import ROOT, TEXT

YEARS = (2023, 2024, 2025)

COMMON = {
    "GOOGL": "Google", "META": "Meta", "AMZN": "Amazon", "TSLA": "Tesla", "KO": "Coke",
    "PEP": "Pepsi", "JNJ": "J&J", "PFE": "Pfizer", "XOM": "Exxon", "CVX": "Chevron",
    "CAT": "Caterpillar", "UNP": "Union Pacific", "MCD": "McDonald's", "LMT": "Lockheed",
    "ABBV": "AbbVie",
}

# key: (candidate us-gaap concepts in priority order, instant?, user question template)
ITEMS = {
    "revenue": (["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "SalesRevenueNet"], False,
                "What were {co}'s total sales in {fy}?"),
    "net_income": (["NetIncomeLoss"], False, "How much profit did {co} make in {fy}?"),
    "operating_income": (["OperatingIncomeLoss"], False, "What was {co}'s operating profit for {fy}?"),
    "eps_diluted": (["EarningsPerShareDiluted"], False, "What did {co} earn per share in {fy}, diluted?"),
    "rnd": (["ResearchAndDevelopmentExpense"], False, "How much did {co} spend on R&D in {fy}?"),
    "op_cash_flow": (["NetCashProvidedByUsedInOperatingActivities"], False,
                     "How much cash did {co}'s operations bring in during {fy}?"),
    "capex": (["PaymentsToAcquirePropertyPlantAndEquipment"], False, "What was {co}'s capex in {fy}?"),
    "income_tax": (["IncomeTaxExpenseBenefit"], False, "How much did {co} pay in income taxes for {fy}?"),
    "total_assets": (["Assets"], True, "What were {co}'s total assets at the end of {fy}?"),
    "cash": (["CashAndCashEquivalentsAtCarryingValue"], True, "How much cash did {co} have at the end of {fy}?"),
    "equity": (["StockholdersEquity"], True, "What was {co}'s shareholders' equity at year-end {fy}?"),
    "total_liabilities": (["Liabilities"], True, "What were {co}'s total liabilities at the end of {fy}?"),
}


def fmt_number(val, unit):
    """The string a 10-K table prints for this value, or None if it is too short to be a safe match."""
    if unit == "USD/shares":
        s = f"{abs(val):.2f}"
        return s if len(s) >= 4 else None
    v = abs(val)
    if v % 1_000_000 == 0:
        s = f"{int(v // 1_000_000):,}"
    elif v % 1_000 == 0:
        s = f"{int(v // 1_000):,}"
    else:
        return None
    return s if len(s) >= 5 else None  # needs at least "1,234" to avoid chance matches


def number_regex(s):
    return re.compile(r"(?<![\d,.])" + re.escape(s) + r"(?![\d,]|\.\d)")


def pick_fact(facts, concepts, instant, fy):
    g = facts["facts"].get("us-gaap", {})
    for c in concepts:
        if c not in g:
            continue
        unit = "USD/shares" if "USD/shares" in g[c]["units"] else "USD"
        if unit not in g[c]["units"]:
            continue
        for x in reversed(g[c]["units"][unit]):
            if x.get("form") != "10-K" or x.get("fp") != "FY":
                continue
            end = date.fromisoformat(x["end"])
            if end.year != fy or end.month != 12:
                continue
            if instant and "start" in x:
                continue
            if not instant:
                if "start" not in x:
                    continue
                days = (end - date.fromisoformat(x["start"])).days
                if not 350 <= days <= 380:
                    continue
            return c, g[c]["label"], unit, x["val"]
    return None


def build():
    manifest = json.load(open(os.path.join(ROOT, "data", "manifest.json")))
    texts = {m["file"]: open(os.path.join(TEXT, m["file"].replace(".html", ".txt"))).read() for m in manifest}
    by_tic = {}
    for m in manifest:
        by_tic.setdefault(m["ticker"], []).append(m)
    cases, dropped = [], {"no_xbrl_fact": 0, "unsafe_format": 0, "not_in_any_filing": 0}
    for tic, ms in by_tic.items():
        facts = json.load(open(os.path.join(ROOT, "data", "raw", f"{tic}_companyfacts.json")))
        legal = facts["entityName"]
        for fy in YEARS:
            for key, (concepts, instant, tmpl) in ITEMS.items():
                hit = pick_fact(facts, concepts, instant, fy)
                if not hit:
                    dropped["no_xbrl_fact"] += 1
                    continue
                concept, label, unit, val = hit
                s = fmt_number(val, unit)
                if not s:
                    dropped["unsafe_format"] += 1
                    continue
                rx = number_regex(s)
                expected = sorted(m["file"] for m in ms if rx.search(texts[m["file"]]))
                if not expected:
                    dropped["not_in_any_filing"] += 1
                    continue
                base = {"ticker": tic, "fiscal_year": fy, "item": key, "concept": concept, "value": val,
                        "answer_string": s, "expected_files": expected}
                cases.append(dict(base, id=f"{tic}_{fy}_{key}_user", style="user",
                                  query=tmpl.format(co=COMMON[tic], fy=fy)))
                cases.append(dict(base, id=f"{tic}_{fy}_{key}_label", style="label",
                                  query=f"{legal} {label} fiscal year {fy}"))
    os.makedirs(os.path.join(ROOT, "evals"), exist_ok=True)
    with open(os.path.join(ROOT, "evals", "cases.json"), "w") as f:
        json.dump({"dropped": dropped, "cases": cases}, f, indent=1)
    # Captain Evals upload format, one file per question style, with and without a ticker filter.
    for style in ("user", "label"):
        with open(os.path.join(ROOT, "evals", f"captain_{style}.ndjson"), "w") as f:
            for c in cases:
                if c["style"] == style:
                    f.write(json.dumps({"id": c["id"], "query": c["query"],
                                        "expected_files": c["expected_files"]}) + "\n")
        with open(os.path.join(ROOT, "evals", f"captain_{style}_filtered.ndjson"), "w") as f:
            for c in cases:
                if c["style"] == style:
                    f.write(json.dumps({"id": c["id"], "query": c["query"],
                                        "expected_files": c["expected_files"],
                                        "filters": {"ticker": c["ticker"]}}) + "\n")
    return cases, dropped


if __name__ == "__main__":
    cases, dropped = build()
    print(len(cases), "cases", dropped)
