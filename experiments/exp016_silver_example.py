"""EXP016: two points the owner raised on 2026-12-25, tested on their 262 replay trades (seven pairs, 4H).

1. "BPR must be created between two overlapped FVG, not only one FVG." Every LuxAlgo BPR comes from two overlapping FVGs,
   but when one FVG lies inside the other the drawn box is larger than the overlap. box: as drawn / the overlap / skipped.
2. Their XAGUSD Daily example (February to May 2026) has the v11 sequence, but enters near 79 %, with the stop near 107 %
   and the target near -19 %. levels: v11 / v11 plus 79 % / the example's.
The example lies in the locked final-test period. The owner asked for it to be read; no result there is used here.
Nine variants, all counted in the registry. Costs are UNVERIFIED estimates; one R per setup, split over its entries.

Usage: python experiments/exp016_silver_example.py <seven_pairs_4h_bars.json>
"""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "experiments")]
import exp012_owner_trades_replay as e12  # noqa: E402
import exp014_six_pairs as e14  # noqa: E402
from exp015_v11_agent import same  # noqa: E402
from qe.indicators.luxalgo_bpr import BprParams, LuxBprEngine  # noqa: E402
from qe.strategies.bpr_v11 import backtest  # noqa: E402

LEVELS = {"v11": {}, "v11 + 79 %": dict(fibs=(50.0, 61.8, 71.0, 79.0)),
          "silver example": dict(fibs=(79.0,), stop_fib=107.0, target_fib=-19.0)}


def boxes(b):
    e, out = LuxBprEngine(BprParams(mode="Historical")), [0, 0, 0]
    for n in range(len(b["t"])):
        e.process_bar(n, b["o"][n], b["h"][n], b["l"][n], b["c"][n])
        for kind, z in (("BPR_UP", e.bpr_up), ("BPR_DN", e.bpr_dn)):
            if (n, kind, "new") in e.events:
                u, d, x = e.fvg_up[0].box, e.fvg_dn[0].box, z[0].box
                low, high = max(u.bottom, d.bottom), min(u.top, d.top)
                out = [out[0] + 1, out[1] + (low >= high), out[2] + ((low, high) != (x.bottom, x.top))]
        e.events.clear()
    return out


def main(path):
    bars = json.loads(Path(path).read_text())
    assert max(max(b["t"]) for b in bars.values()) < e12.LOCK, "bars of the locked final-test period are not allowed"
    t = {p: b["t"] for p, b in bars.items()}
    own = {**e14.owner(ROOT / "results/exp014_owner_trades_six_pairs.csv", t), **e14.owner(ROOT / "results/exp012_owner_trades.csv", t)}
    n = [sum(x) for x in zip(*map(boxes, bars.values()))]
    rows = []
    for box in ("luxalgo", "overlap", "skip"):
        for name, lv in LEVELS.items():
            found, entries, r = 0, 0, {"2020-2023": [], "2024-2025H1": []}
            for p, b in bars.items():
                j = p.endswith("JPY")
                tr, _ = backtest(b["t"], b["o"], b["h"], b["l"], b["c"], .001 if j else .00001, 3 if j else 5, e14.COST[p],
                                 clock=False, trade_from=e12.START, box=box, **lv)
                found += sum(any(same(y.side, y.bar, y.entry, x) for y in tr) for x in own[p])
                entries += len(tr)
                for x in tr:
                    if x.result != "OPEN":
                        r["2020-2023" if b["t"][x.bar] < e12.SPLIT else "2024-2025H1"].append(x.net_r)
            k = len(lv.get("fibs", (1, 2, 3)))
            both = r["2020-2023"] + r["2024-2025H1"]
            rows.append(dict(box=box, levels=name, owner_found=found, entries=entries, total_r_per_setup=round(sum(both) / k, 1),
                             all=e12.stats(both), **{q: e12.stats(v) for q, v in r.items()}))
    out = dict(experiment="EXP016", label="HYPOTHESIS, nine variants; none is an edge claim", timeframe="4h", owner_trades=262,
               bprs=dict(n=n[0], without_two_overlapping_fvgs=n[1], drawn_larger_than_the_overlap=n[2]), variants=rows)
    (ROOT / "results/exp016_silver_example.json").write_text(json.dumps(out, indent=1) + "\n")
    reg = ROOT / "results/trial_registry.jsonl"
    if '"exp016_silver_example"' not in reg.read_text():
        ts = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with open(reg, "a") as fh:
            for x in rows:
                fh.write(json.dumps(dict(ts=ts, experiment="exp016_silver_example", data_kind="market_bpr_owner_rules",
                                         variant=dict(tf="4h", symbol="7 pairs", box=x["box"], levels=x["levels"]), metrics=x["all"])) + "\n")
    print(out["bprs"])
    for x in rows:
        print(x["box"], "|", x["levels"], x["owner_found"], x["entries"], x["total_r_per_setup"], x["all"], x["2020-2023"], x["2024-2025H1"])


if __name__ == "__main__":
    main(sys.argv[1])
