"""EXP012: causality of its rule signals, the replay list in Pine against the chart data, and the saved parity result."""
import json
import random
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "experiments"))
import exp012_owner_trades_replay as exp  # noqa: E402


def _bars(n=700):
    rng, b, p = random.Random(3), {k: [] for k in "ohlc"}, 100.0
    for _ in range(n):
        o = p
        p += rng.gauss(0, .3)
        b["o"].append(o)
        b["c"].append(p)
        b["h"].append(max(o, p) + abs(rng.gauss(0, .1)))
        b["l"].append(min(o, p) - abs(rng.gauss(0, .1)))
    b["t"] = list(range(n))
    return b


def test_rule_signals_do_not_depend_on_later_bars():
    b = _bars()
    mid = sum(b["c"]) / len(b["c"])
    zones = [(i, 1, mid - .2, mid + .2) for i in range(30, 700, 40)]

    def both(x, z):
        return (exp.leg_signals(x, z, 5, 50, 1, 250, 0), sorted(exp.retest_signals(x, z, 1, .5, 250, 1, 0)))
    full = both(b, zones)
    assert all(full)
    for n in range(60, 700, 37):
        cut = both({k: v[:n] for k, v in b.items()}, [z for z in zones if z[0] < n])
        assert cut == tuple([x for x in part if x[0] < n] for part in full)


def test_pine_list_equals_the_trades_read_from_the_chart():
    raw = json.loads((ROOT / "results/owner_trades_raw.json").read_text())
    want = sorted([(1, *x[2:], "false") for x in raw["long"]] + [(-1, *x[2:], "false") for x in raw["short"]]
                  + [(1, *x[2:], "true") for x in raw["locked_long"]])
    src = (ROOT / "pine/badr_replay.pine").read_text()
    got = re.findall(r"^    add\(\d+, (-?1), ([\d.]+), (\d+), (\d+), (true|false)\)", src, re.M)
    assert sorted((int(s), float(p), int(tp), int(sl), k) for s, p, tp, sl, k in got) == want
    assert len(got) == 63


def test_saved_result_matches_tradingview():
    r = json.loads((ROOT / "results/exp012_owner_trades_replay.json").read_text())
    assert r["tradingview_parity"] == {"trades": 54, "differences": []}
    assert r["last_bar_utc"] < "2025-07-01"
