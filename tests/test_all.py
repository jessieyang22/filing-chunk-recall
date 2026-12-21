import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from bench import BM25  # noqa: E402
from corpus import chunk_words, html_to_text  # noqa: E402
from evalset import fmt_number, number_regex  # noqa: E402
import check_readme  # noqa: E402


def test_fmt_number_millions_and_eps():
    assert fmt_number(350018000000, "USD") == "350,018"
    assert fmt_number(-1465000000, "USD") == "1,465"
    assert fmt_number(8.04, "USD/shares") == "8.04"
    assert fmt_number(12000000, "USD") is None  # "12" is too short to match safely
    assert fmt_number(123456789, "USD") is None  # not a round thousand


def test_number_regex_boundaries():
    rx = number_regex("6,805")
    assert rx.search("Net cash | 6,805 | 6,123")
    assert rx.search("(6,805)")
    assert not rx.search("16,805")
    assert not rx.search("6,8050")
    assert not rx.search("6,805.5")
    assert number_regex("8.04").search("diluted | $8.04 |")
    assert not number_regex("8.04").search("18.04")


def test_table_rows_keep_label_with_numbers():
    html = b"<html><body><p>Intro text</p><table><tr><td>Total revenues</td><td>$</td><td>350,018</td>" \
           b"<td>402,836</td></tr></table><div style='display:none'>hidden</div></body></html>"
    txt = html_to_text(html)
    assert "Total revenues | 350,018 | 402,836" in txt
    assert "hidden" not in txt


def test_chunk_words_covers_everything():
    text = " ".join(str(i) for i in range(1000))
    ch = chunk_words(text, 256)
    assert len(ch) == 4 and ch[-1].split()[-1] == "999"
    ch2 = chunk_words(text, 256, 0.25)
    assert ch2[1].split()[0] == "192"


def test_bm25_ranks_matching_chunk_first():
    idx = BM25(["apples and oranges", "net cash provided by operating activities 6,805", "the weather"])
    s = idx.scores("cash from operating activities")
    assert s.argmax() == 1


def test_captain_ndjson_format():
    path = os.path.join(ROOT, "evals", "captain_user_filtered.ndjson")
    ids = set()
    for line in open(path):
        d = json.loads(line)
        assert d["query"] and 1 <= len(d["expected_files"]) <= 50
        assert d["filters"]["ticker"]
        assert d["id"] not in ids
        ids.add(d["id"])
    assert len(ids) == json.load(open(os.path.join(ROOT, "results", "summary.json")))["n_facts"]


def test_readme_numbers_match_results():
    assert check_readme.problems() == []
