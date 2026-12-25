"""EXP011: harness options closes / same_bar_sl, causality of the replica's entries, and the saved parity result."""
import csv
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "experiments"))
import exp011_bpr_replica_usdjpy_4h as exp  # noqa: E402
from bk_scenarios import v11_sequences  # noqa: E402


@pytest.fixture(scope="module")
def exe(tmp_path_factory):
    if shutil.which("g++") is None:
        pytest.skip("g++ not installed")
    return exp.build(tmp_path_factory.mktemp("exp011"))


def run(exe, tmp_path, bars):
    f = tmp_path / "b.txt"
    f.write_text("".join(f"{o!r} {h!r} {lo!r} {c!r}\n" for o, h, lo, c in bars))
    out = subprocess.run([str(exe), str(f), *exp.ARGS], capture_output=True, text=True, check=True).stdout
    return [json.loads(x) for x in out.splitlines() if x.startswith("{")]


def test_entries_do_not_depend_on_later_bars(exe, tmp_path):
    """Cutting the series after any bar never changes the fills and closes up to that bar."""
    bars = v11_sequences()["t1_wick_out_ok"]
    bars = bars + [(bars[-1][3], bars[-1][3] + 8.0, bars[-1][3] - 0.1, bars[-1][3] + 7.0)]
    full = [r for r in run(exe, tmp_path, bars) if r["ev"] in ("H_FILL", "H_CLOSE")]
    assert full
    for n in range(20, len(bars)):
        cut = [r for r in run(exe, tmp_path, bars[:n]) if r["ev"] in ("H_FILL", "H_CLOSE")]
        assert cut == [r for r in full if r["n"] < n]


def test_stop_on_the_fill_bar_closes_the_level(exe, tmp_path):
    bars = v11_sequences()["t1_wick_out_ok"]
    n = len(bars)
    bars = bars + [(bars[-1][3], bars[-1][3] + 50.0, bars[-1][3] - 0.1, bars[-1][3] + 49.0)]
    last = [r for r in run(exe, tmp_path, bars) if r["n"] == n]
    fills = {(r["id"], r["k"]) for r in last if r["ev"] == "H_FILL"}
    stops = {(r["id"], r["k"]) for r in last if r["ev"] == "H_CLOSE" and r["reason"] == "SL"}
    assert fills and fills <= stops


def test_saved_tradingview_parity():
    res = json.loads((ROOT / "results/exp011_bpr_replica_usdjpy_4h.json").read_text())
    tv = {r["order"]: r for r in csv.DictReader(open(ROOT / "results/exp011_tradingview_trades.csv"))}
    mine = {t["order"]: t for s in res["setups"] for t in s["trades"]}
    assert mine.keys() == tv.keys() and len(mine) == 109
    assert all(float(tv[k]["entry"]) == round(mine[k]["entry"], 3) for k in mine)
    # the only difference: a gap beyond the target, which the TradingView tester fills at the better open
    assert [d.split(":")[0] for d in res["tradingview_parity"]["differences"]] == ["S81-1"]
