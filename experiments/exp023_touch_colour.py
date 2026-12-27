"""EXP023: T1 / T2 must close towards the box, red from above and green from below (owner's rule, 2026-12-27).

4H, ten pairs, one entry at 50 %. Read on TradingView from the table of pine/bpr_v11_strategy.pine (version 7.0, OANDA),
orders from 2020-01-01 to 2025-06-30 and to 2023-12-31. The runs without the rule are EXP019 and EXP020; version 7 with
the rule switched off gave the EXP019 numbers again on all ten pairs.
With a path to the vendor bars (bars_1d.json, not in the repository) the Daily reversal of EXP021 / EXP022 is run in
Python as well. Costs are UNVERIFIED estimates without overnight swap.
Usage: python experiments/exp023_touch_colour.py [bars_1d.json]
"""
import csv
import json
import sys
from datetime import datetime, timezone
from math import sqrt
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "experiments")]
import exp012_owner_trades_replay as e12  # noqa: E402
import exp022_daily_reversal_targets as e22  # noqa: E402
import qe.strategies.bpr_v11 as v11  # noqa: E402
from exp020_reversal_or_continuation import DATA as EXP020  # noqa: E402

# pair: setups -> [trades, targets, stops, R] to 2025-06-30, then to 2023-12-31; all with the colour rule
DATA = {
    "EURUSD": dict(both=[[76, 53, 23, 27.1], [53, 36, 17, 17.1]], reversal=[[59, 39, 20, 16.8], [41, 27, 14, 11.6]], continuation=[[18, 15, 3, 11.2], [13, 10, 3, 6.5]]),
    "GBPUSD": dict(both=[[63, 36, 27, 7.1], [47, 27, 20, 5.7]], reversal=[[50, 28, 22, 4.4], [35, 20, 15, 4.0]], continuation=[[14, 9, 5, 3.6], [13, 8, 5, 2.6]]),
    "USDJPY": dict(both=[[75, 42, 33, 5.6], [60, 36, 24, 9.2]], reversal=[[56, 33, 23, 7.6], [43, 27, 16, 9.1]], continuation=[[20, 9, 11, -3.0], [18, 9, 9, -1.0]]),
    "USDCAD": dict(both=[[63, 28, 35, -8.9], [50, 24, 26, -3.5]], reversal=[[47, 21, 26, -6.4], [37, 19, 18, 0.0]], continuation=[[17, 8, 9, -1.6], [14, 6, 8, -2.4]]),
    "USDCHF": dict(both=[[67, 30, 37, -9.7], [45, 18, 27, -10.9]], reversal=[[54, 21, 33, -14.2], [40, 13, 27, -15.6]], continuation=[[13, 9, 4, 4.4], [5, 5, 0, 4.7]]),
    "EURCAD": dict(both=[[72, 31, 41, -12.3], [58, 23, 35, -13.7]], reversal=[[57, 24, 33, -10.9], [45, 17, 28, -12.4]], continuation=[[16, 7, 9, -2.4], [13, 6, 7, -1.3]]),
    "CHFJPY": dict(both=[[53, 30, 23, 5.0], [39, 23, 16, 5.5]], reversal=[[41, 23, 18, 3.3], [31, 18, 13, 3.7]], continuation=[[13, 7, 6, 0.6], [9, 5, 4, 0.8]]),
    "GBPAUD": dict(both=[[75, 44, 31, 10.3], [54, 32, 22, 8.1]], reversal=[[58, 34, 24, 7.9], [43, 28, 15, 11.4]], continuation=[[19, 11, 8, 2.4], [13, 5, 8, -3.4]]),
    "GBPCAD": dict(both=[[59, 29, 30, -2.8], [44, 20, 24, -5.3]], reversal=[[50, 22, 28, -7.5], [39, 17, 22, -6.2]], continuation=[[10, 7, 3, 3.7], [6, 3, 3, -0.2]]),
    "NZDUSD": dict(both=[[90, 42, 48, -9.4], [68, 32, 36, -6.3]], reversal=[[66, 29, 37, -10.5], [50, 22, 28, -7.6]], continuation=[[25, 14, 11, 2.0], [19, 11, 8, 2.3]]),
}


def total(data, k):
    a, b = ([round(sum(v[k][i][j] for v in data.values()), 1) for j in range(4)] for i in (0, 1))
    n, p = a[1] + a[2], a[1] / (a[1] + a[2])
    # a win pays about +1R and a loss costs about -1R: t of the mean R per trade
    return dict(trades=a[0], tp=a[1], sl=a[2], r=a[3], r_2020_2023=b[3], r_2024_on=round(a[3] - b[3], 1), win=round(p, 3),
                t=round(a[3] / n / (2 * sqrt(p * (1 - p)) / sqrt(n)), 2))


def daily(path):
    """The Daily reversal with and without the rule, target at the 0 % level and at 1:3."""
    bars = json.loads(Path(path).read_text())
    assert max(max(b["t"]) for b in bars.values()) < e12.LOCK, "bars of the locked final-test period are not allowed"
    plain, out = v11.Detector, {}
    for rule in (False, True):
        class Colour(plain):
            def __init__(self, *a, **kw):
                super().__init__(*a, colour=rule, **kw)
        v11.Detector = Colour
        try:
            rows = []
            for p in DATA:
                b, j = bars[p], p.endswith("JPY")
                cost = e22.COST.get(p)
                for x in e22.trades(b, cost or b["c"][-1] * .00012, .001 if j else .00001, 3 if j else 5):
                    rows.append((p, b["t"][x.bar], *(e22.follow(b, x, k, cost or x.entry * .00012) for k in (None, 3))))
        finally:
            v11.Detector = plain
        for i, name in ((2, "0 % level"), (3, "1:3")):
            out[f"{'with' if rule else 'without'} rule, target {name}"] = dict(
                trades=len(rows), tp=sum(r[i][0] == "TP" for r in rows), sl=sum(r[i][0] == "SL" for r in rows),
                r=round(sum(r[i][1] for r in rows), 1), r_2020_2023=round(sum(r[i][1] for r in rows if r[1] < e22.SPLIT), 1),
                r_without_CHFJPY=round(sum(r[i][1] for r in rows if r[0] != "CHFJPY"), 1))
    return out


def main(path=None):
    e19 = json.loads((ROOT / "results/exp019_one_entry_ten_pairs.json").read_text())
    one, cut = e19["total"]["one"], e19["total"]["one_to_2023"]
    dst = ROOT / "results/exp023_touch_colour.json"
    old = json.loads(dst.read_text()) if dst.exists() else {}
    out = dict(experiment="EXP023", label="HYPOTHESIS, the owner's colour rule on ten pairs; no edge claim", timeframe="4h", entry="50 %",
               columns=["trades", "tp", "sl", "r"], runs=["to 2025-06-30", "to 2023-12-31"], pairs=DATA,
               with_rule={k: total(DATA, k) for k in ("both", "reversal", "continuation")},
               without_rule=dict(both=dict(zip(("trades", "tp", "sl", "r"), one[1:]), r_2020_2023=cut[-1], r_2024_on=round(one[-1] - cut[-1], 1)), **{k: total(EXP020, k) for k in ("reversal", "continuation")}),
               daily_reversal=daily(path) if path else old.get("daily_reversal"))
    dst.write_text(json.dumps(out, indent=1) + "\n")
    with open(ROOT / "results/exp023_touch_colour.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["pair", "setups", "trades", "targets", "stops", "R_total", "R_2020_2023", "R_2024_to_June_2025"])
        for p, v in DATA.items():
            for k, (a, b) in v.items():
                w.writerow([p, k, *a, b[3], round(a[3] - b[3], 1)])
    reg = ROOT / "results/trial_registry.jsonl"
    if '"exp023_touch_colour"' not in reg.read_text():
        ts = datetime.now(timezone.utc).isoformat(timespec="seconds")
        rows = [("4h", k, "0 %", x["trades"], x["win"], x["r"]) for k, x in out["with_rule"].items()]
        rows += [("1D", "reversal", k.split("target ")[1], x["trades"], round(x["tp"] / x["trades"], 3), x["r"])
                 for k, x in (out["daily_reversal"] or {}).items() if k.startswith("with rule")]
        with open(reg, "a") as fh:
            for tf, k, tgt, n, win, r in rows:
                fh.write(json.dumps(dict(ts=ts, experiment="exp023_touch_colour", data_kind="market_bpr_owner_rules",
                                         variant=dict(tf=tf, symbol="10 pairs", entries="50 %", setup=k, target=tgt, touch_colour=True),
                                         metrics=dict(n=n, win=win, total_r=r))) + "\n")
    print(json.dumps({k: out[k] for k in ("with_rule", "without_rule", "daily_reversal")}, indent=1))


if __name__ == "__main__":
    main(*sys.argv[1:2])
