"""EXP013: causality of the leg rule, and the local agent's replay mode."""
import csv
import json
import random
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
import bpr_agent  # noqa: E402
from qe.strategies.bpr_fib_leg import candidates, select  # noqa: E402


def _bars(n=900):
    rng, p, out = random.Random(5), 100.0, []
    for _ in range(n):
        o, p = p, p + rng.gauss(0, .3)
        out.append((o, max(o, p) + abs(rng.gauss(0, .1)), min(o, p) - abs(rng.gauss(0, .1)), p))
    return out


def test_leg_rule_does_not_depend_on_later_bars():
    bars = _bars()
    loose = dict(max_bpr_dist=9, min_broken=0, min_leg_atr=2.5, min_pullback=0, patterns=("shallow", "deep"))
    full = candidates(*zip(*bars))
    assert len(select(full, **loose)) > 20
    for n in range(100, 900, 80):
        cut = candidates(*zip(*bars[:n]))
        assert cut == [q for q in full if q.bar < n]
        assert select(cut, **loose) == [q for q in select(full, **loose) if q.bar < n]


def test_replay_mode_takes_the_recorded_trades(tmp_path):
    """Synthetic flat bars that touch each entry, then its recorded exit price."""
    rows = [("time", "open", "high", "low", "close"), (int(datetime(2019, 6, 1, tzinfo=timezone.utc).timestamp()),) + (1,) * 4]
    src = list(csv.DictReader(open(ROOT / "results/exp012_owner_trades.csv")))
    for r in src:
        a, x = (int(datetime.strptime(r[k], "%Y-%m-%d %H:%M").replace(tzinfo=timezone.utc).timestamp()) for k in ("entry_utc", "exit_utc"))
        rows.append((a, *[r["entry"]] * 4))
        rows.append((x + 1, *[r["target"] if r["result"] == "TP" else r["stop"]] * 4))
    f = tmp_path / "b.csv"
    with open(f, "w", newline="") as fh:
        csv.writer(fh).writerows(rows)
    got = bpr_agent.main(["replay", "--pair", "USDJPY", "--bars", str(f), "--out", str(tmp_path / "o.csv")])
    assert [g[1] for g in got] == [r["order"] for r in src] and len(got) == 54
    assert [g[10] for g in got] == [r["order"] for r in src]


def test_saved_result():
    r = json.loads((ROOT / "results/exp013_leg_rule.json").read_text())
    assert r["chosen_is_default"] and r["last_bar_utc"] < "2025-07-01"
