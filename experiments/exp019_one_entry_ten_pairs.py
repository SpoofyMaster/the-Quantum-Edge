"""EXP019: v11 with one entry at 50 % on ten pairs, 4H (owner's request, 2026-12-26), next to the three entries.

Read on TradingView from the table of pine/bpr_v11_strategy.pine (version 6.0, OANDA, start 2020-01-01): one run with
orders until 2025-06-30 and one until 2023-12-31. Entry 2 % and entry 3 % set to 0 for the single entry. The owner asked
for 2025-12-01; from 2025-07-01 on is the locked final-test period and was not run. Costs are UNVERIFIED estimates.
"""
import csv
import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COLS = ["setups", "entries", "tp", "sl", "r"]
RUNS = ["one", "one_to_2023", "three", "three_to_2023"]
DATA = {
    "EURUSD": [[89, 89, 61, 28, 29.4], [62, 62, 42, 20, 19.6], [91, 204, 118, 86, 24.4], [64, 143, 81, 62, 15.7]],
    "GBPUSD": [[78, 78, 44, 34, 7.6], [56, 56, 32, 24, 6.4], [78, 189, 93, 96, 11.7], [56, 137, 69, 68, 10.4]],
    "USDJPY": [[91, 91, 55, 36, 15.0], [68, 68, 46, 22, 20.7], [91, 201, 99, 102, 8.4], [68, 144, 83, 61, 15.7]],
    "USDCAD": [[74, 74, 32, 42, -12.4], [59, 59, 27, 32, -6.8], [76, 187, 63, 124, -13.6], [61, 147, 51, 96, -9.9]],
    "USDCHF": [[73, 73, 35, 38, -6.0], [49, 49, 22, 27, -7.1], [75, 169, 63, 106, -8.9], [51, 112, 37, 75, -10.2]],
    "EURCAD": [[82, 82, 38, 44, -8.9], [64, 64, 29, 35, -8.1], [82, 198, 72, 126, -10.8], [64, 155, 56, 99, -8.0]],
    "CHFJPY": [[66, 66, 33, 33, -2.4], [53, 53, 27, 26, -0.9], [67, 171, 77, 94, 5.9], [53, 134, 60, 74, 3.9]],
    "GBPAUD": [[94, 94, 49, 45, 0.5], [70, 70, 36, 34, -0.7], [94, 223, 90, 133, -5.5], [70, 170, 70, 100, -2.4]],
    "GBPCAD": [[73, 73, 31, 42, -13.1], [55, 55, 22, 33, -12.6], [73, 176, 58, 118, -13.7], [55, 131, 36, 95, -17.1]],
    "NZDUSD": [[101, 101, 47, 54, -10.9], [77, 77, 34, 43, -11.7], [102, 248, 90, 158, -13.6], [78, 191, 64, 127, -14.6]],
}


def main():
    total = {k: [round(sum(v[i][j] for v in DATA.values()), 1) for j in range(5)] for i, k in enumerate(RUNS)}
    out = dict(experiment="EXP019", label="HYPOTHESIS, two entry sets on ten pairs; no edge claim", timeframe="4h",
               source="TradingView script version 6.0", period=["2020-01-01", "2025-06-30"], columns=COLS,
               pairs={p: dict(zip(RUNS, v)) for p, v in DATA.items()}, total=total)
    (ROOT / "results/exp019_one_entry_ten_pairs.json").write_text(json.dumps(out, indent=1) + "\n")
    with open(ROOT / "results/exp019_one_entry_ten_pairs.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["pair", "trades", "targets", "stops", "win_rate_%", "R_total", "R_2020_2023", "R_2024_to_June_2025", "R_with_three_entries"])
        for p, v in [*DATA.items(), ("TOTAL", [total[k] for k in RUNS])]:
            a, b, c, _ = v
            w.writerow([p, a[1], a[2], a[3], round(100 * a[2] / (a[2] + a[3]), 1), a[4], b[4], round(a[4] - b[4], 1), c[4]])
    reg = ROOT / "results/trial_registry.jsonl"
    if '"exp019_one_entry_ten_pairs"' not in reg.read_text():
        ts = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with open(reg, "a") as fh:
            for p, v in DATA.items():
                for k, x in (("50 %", v[0]), ("50 / 61.8 / 71 %", v[2])):
                    fh.write(json.dumps(dict(ts=ts, experiment="exp019_one_entry_ten_pairs", data_kind="market_bpr_owner_rules",
                                             variant=dict(tf="4h", symbol=p, entries=k, visible=20),
                                             metrics=dict(n=x[1], win=round(x[2] / (x[2] + x[3]), 3), total_r_per_setup=x[4]))) + "\n")
    print(total)


if __name__ == "__main__":
    main()
