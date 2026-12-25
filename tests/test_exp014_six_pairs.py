"""EXP014: saved result and trade list stay out of the locked period and agree with each other."""
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_saved_result_and_trades():
    r = json.loads((ROOT / "results/exp014_six_pairs.json").read_text())
    rows = list(csv.DictReader(open(ROOT / "results/exp014_owner_trades_six_pairs.csv")))
    assert len(rows) == 208 and all(x["exit_utc"] < "2025-07-01" for x in rows)
    for p, o in r["owner"].items():
        if p != "USDJPY":
            mine = [x for x in rows if x["pair"] == p]
            assert (o["trades"], o["tp"]) == (len(mine), sum(x["result"] == "TP" for x in mine))
