"""EXP021: the v11 reversal alone on Daily, ten pairs, one entry at 50 % and three entries (owner's request, 2026-12-26).

Read on TradingView from the table of pine/bpr_v11_strategy.pine (version 6.0, OANDA), orders from 2020-01-01 to 2025-06-30
and, for the single entry, to 2023-12-31. Costs are UNVERIFIED estimates without overnight swap, which matters on Daily.
"""
import csv
import json
from datetime import datetime, timezone
from math import sqrt
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COLS = ["setups", "entries", "tp", "sl", "r"]
RUNS = ["one", "one_to_2023", "three"]
DATA = {
    "EURUSD": [[7, 7, 4, 3, 0.9], [4, 4, 2, 2, 0.0], [8, 18, 8, 10, 0.6]],
    "GBPUSD": [[6, 6, 6, 0, 5.9], [3, 3, 3, 0, 2.9], [6, 9, 9, 0, 3.8]],
    "USDJPY": [[6, 6, 2, 4, -2.1], [5, 5, 2, 3, -1.1], [6, 16, 4, 12, -2.1]],
    "USDCAD": [[14, 14, 4, 10, -6.2], [13, 13, 4, 9, -5.2], [14, 37, 7, 30, -7.0]],
    "USDCHF": [[9, 9, 7, 2, 4.8], [8, 8, 7, 1, 5.9], [9, 20, 16, 4, 6.8]],
    "EURCAD": [[8, 8, 5, 3, 1.8], [6, 6, 4, 2, 1.9], [8, 17, 8, 9, 0.4]],
    "CHFJPY": [[13, 13, 12, 1, 10.8], [10, 10, 9, 1, 7.9], [14, 28, 23, 5, 9.2]],
    "GBPAUD": [[12, 12, 5, 7, -2.2], [7, 7, 3, 4, -1.1], [12, 34, 13, 21, -0.4]],
    "GBPCAD": [[8, 8, 4, 4, -0.1], [5, 5, 3, 2, 0.9], [8, 18, 6, 12, -1.4]],
    "NZDUSD": [[8, 8, 5, 3, 1.9], [7, 7, 4, 3, 0.9], [8, 19, 10, 9, 1.8]],
}


def main():
    total = {k: [round(sum(v[i][j] for v in DATA.values()), 1) for j in range(5)] for i, k in enumerate(RUNS)}
    a = total["one"]
    n, p = a[1], a[2] / (a[2] + a[3])
    # a win pays about +1R and a loss costs about -1R: t of the mean R per trade
    stats = dict(win=round(p, 3), t=round(a[4] / n / (2 * sqrt(p * (1 - p) / n)), 2))
    out = dict(experiment="EXP021", label="HYPOTHESIS, two entry sets on ten pairs; no edge claim", timeframe="1D", setup="reversal",
               period=["2020-01-01", "2025-06-30"], columns=COLS, pairs={k: dict(zip(RUNS, v)) for k, v in DATA.items()},
               total=total, one_entry=stats)
    (ROOT / "results/exp021_daily_reversal.json").write_text(json.dumps(out, indent=1) + "\n")
    with open(ROOT / "results/exp021_daily_reversal.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["pair", "trades", "targets", "stops", "R_total", "R_2020_2023", "R_2024_to_June_2025", "R_with_three_entries"])
        for k, v in [*DATA.items(), ("TOTAL", [total[r] for r in RUNS])]:
            w.writerow([k, *v[0][1:], v[1][4], round(v[0][4] - v[1][4], 1), v[2][4]])
    reg = ROOT / "results/trial_registry.jsonl"
    if '"exp021_daily_reversal"' not in reg.read_text():
        ts = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with open(reg, "a") as fh:
            for k, v in DATA.items():
                for e, x in (("50 %", v[0]), ("50 / 61.8 / 71 %", v[2])):
                    fh.write(json.dumps(dict(ts=ts, experiment="exp021_daily_reversal", data_kind="market_bpr_owner_rules",
                                             variant=dict(tf="1D", symbol=k, entries=e, setup="reversal", visible=20),
                                             metrics=dict(n=x[1], win=round(x[2] / (x[2] + x[3]), 3), total_r_per_setup=x[4]))) + "\n")
    print(total, stats)


if __name__ == "__main__":
    main()
