"""Download the last three 10-K filings and the XBRL company facts for each company.

Public SEC EDGAR data only. Generic contact-style User-Agent as SEC asks.
Raw files land in data/raw/ (not committed, rerun this script to rebuild).
"""
import json
import os
import time

import requests

UA = {"User-Agent": "research-client admin@example.org", "Accept-Encoding": "gzip, deflate"}
RAW = os.path.join(os.path.dirname(__file__), "data", "raw")

# Dec fiscal year-end companies across sectors, so "fiscal 2024" means calendar 2024.
COMPANIES = {
    "GOOGL": "0001652044", "META": "0001326801", "AMZN": "0001018724", "TSLA": "0001318605",
    "KO": "0000021344", "PEP": "0000077476", "JNJ": "0000200406", "PFE": "0000078003",
    "XOM": "0000034088", "CVX": "0000093410", "CAT": "0000018230", "UNP": "0000100885",
    "MCD": "0000063908", "LMT": "0000936468", "ABBV": "0001551152",
}
N_FILINGS = 3


def get(url):
    for attempt in range(4):
        r = requests.get(url, headers=UA, timeout=120)
        if r.status_code == 200:
            time.sleep(0.15)
            return r
        time.sleep(2 * (attempt + 1))
    r.raise_for_status()


def main():
    os.makedirs(RAW, exist_ok=True)
    manifest = []
    for tic, cik in COMPANIES.items():
        sub = get(f"https://data.sec.gov/submissions/CIK{cik}.json").json()
        rec = sub["filings"]["recent"]
        got = 0
        for i, form in enumerate(rec["form"]):
            if form != "10-K" or got >= N_FILINGS:
                continue
            acc = rec["accessionNumber"][i]
            doc = rec["primaryDocument"][i]
            fy = int(rec["reportDate"][i][:4])
            fname = f"{tic}_10K_FY{fy}.html"
            path = os.path.join(RAW, fname)
            if not os.path.exists(path):
                url = f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{acc.replace('-', '')}/{doc}"
                with open(path, "wb") as f:
                    f.write(get(url).content)
            manifest.append({"ticker": tic, "cik": cik, "accession": acc, "fiscal_year": fy,
                             "report_date": rec["reportDate"][i], "filing_date": rec["filingDate"][i],
                             "file": fname})
            got += 1
        facts_path = os.path.join(RAW, f"{tic}_companyfacts.json")
        if not os.path.exists(facts_path):
            with open(facts_path, "wb") as f:
                f.write(get(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json").content)
        print(tic, got, "filings")
    with open(os.path.join(os.path.dirname(__file__), "data", "manifest.json"), "w") as f:
        json.dump(manifest, f, indent=1)


if __name__ == "__main__":
    main()
