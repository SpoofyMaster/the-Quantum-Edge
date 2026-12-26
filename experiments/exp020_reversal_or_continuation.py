"""EXP020: EXP019's single 50 % entry with one setup at a time (owner's question, 2026-12-26). Ten pairs, 4H.

Read on TradingView from the table of pine/bpr_v11_strategy.pine (version 6.0, OANDA), orders from 2020-01-01 to 2025-06-30
and to 2023-12-31. Costs are UNVERIFIED estimates. The two setups do not add up exactly to EXP019: with both on, a leg is
traded only once and at most five setups run at the same time.
"""
import csv
import json
from datetime import datetime, timezone
from math import sqrt
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# pair: setup -> [trades, targets, stops, R] to 2025-06-30, then to 2023-12-31
DATA = {
    "EURUSD": dict(reversal=[[67, 44, 23, 18.3], [47, 31, 16, 13.2]], continuation=[[22, 17, 5, 11.1], [15, 11, 4, 6.5]]),
    "GBPUSD": dict(reversal=[[58, 33, 25, 6.1], [41, 24, 17, 5.8]], continuation=[[21, 12, 9, 2.4], [16, 9, 7, 1.6]]),
    "USDJPY": dict(reversal=[[67, 43, 24, 16.1], [50, 35, 15, 17.7]], continuation=[[24, 12, 12, -1.1], [18, 11, 7, 3.0]]),
    "USDCAD": dict(reversal=[[55, 25, 30, -6.8], [43, 22, 21, -0.4]], continuation=[[20, 8, 12, -4.6], [17, 6, 11, -5.5]]),
    "USDCHF": dict(reversal=[[59, 26, 33, -9.4], [44, 17, 27, -11.8]], continuation=[[15, 9, 6, 2.4], [6, 5, 1, 3.7]]),
    "EURCAD": dict(reversal=[[63, 27, 36, -11.3], [49, 20, 29, -10.7]], continuation=[[19, 11, 8, 2.4], [15, 9, 6, 2.6]]),
    "CHFJPY": dict(reversal=[[50, 25, 25, -1.9], [40, 21, 19, 0.4]], continuation=[[17, 8, 9, -1.5], [14, 6, 8, -2.4]]),
    "GBPAUD": dict(reversal=[[70, 36, 34, -0.7], [53, 29, 24, 2.9]], continuation=[[26, 14, 12, 1.1], [19, 8, 11, -3.6]]),
    "GBPCAD": dict(reversal=[[62, 23, 39, -17.8], [48, 18, 30, -13.3]], continuation=[[11, 8, 3, 4.7], [7, 4, 3, 0.8]]),
    "NZDUSD": dict(reversal=[[71, 31, 40, -11.7], [53, 22, 31, -10.8]], continuation=[[30, 16, 14, 0.7], [24, 12, 12, -1.0]]),
}


def main():
    total = {}
    for k in ("reversal", "continuation"):
        a, b = ([round(sum(v[k][i][j] for v in DATA.values()), 1) for j in range(4)] for i in (0, 1))
        n, p = a[1] + a[2], a[1] / (a[1] + a[2])
        # a win pays about +1R and a loss costs about -1R: t of the mean R per trade
        total[k] = dict(all=a, to_2023=b, r_2024_on=round(a[3] - b[3], 1), win=round(p, 3), t=round(a[3] / n / (2 * sqrt(p * (1 - p)) / sqrt(n)), 2))
    out = dict(experiment="EXP020", label="HYPOTHESIS, two variants on ten pairs; no edge claim", timeframe="4h", entry="50 %",
               columns=["trades", "tp", "sl", "r"], runs=["to 2025-06-30", "to 2023-12-31"], pairs=DATA, total=total)
    (ROOT / "results/exp020_reversal_or_continuation.json").write_text(json.dumps(out, indent=1) + "\n")
    with open(ROOT / "results/exp020_reversal_or_continuation.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["pair", "setup", "trades", "targets", "stops", "R_total", "R_2020_2023", "R_2024_to_June_2025"])
        for p, v in DATA.items():
            for k, (a, b) in v.items():
                w.writerow([p, k, *a, b[3], round(a[3] - b[3], 1)])
    reg = ROOT / "results/trial_registry.jsonl"
    if '"exp020_reversal_or_continuation"' not in reg.read_text():
        ts = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with open(reg, "a") as fh:
            for p, v in DATA.items():
                for k, (a, _) in v.items():
                    fh.write(json.dumps(dict(ts=ts, experiment="exp020_reversal_or_continuation", data_kind="market_bpr_owner_rules",
                                             variant=dict(tf="4h", symbol=p, entries="50 %", setup=k, visible=20),
                                             metrics=dict(n=a[0], win=round(a[1] / (a[1] + a[2]), 3), total_r_per_setup=a[3]))) + "\n")
    print(json.dumps(total, indent=1))


if __name__ == "__main__":
    main()
