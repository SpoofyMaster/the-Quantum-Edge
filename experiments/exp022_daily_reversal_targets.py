"""EXP022: how far price goes after the Daily reversal entries of EXP021 (owner's request, 2026-12-26).

The same trades (v11 reversal, one entry at 50 %, stop 100 % + 10 ticks) with the target moved to 1:3, 1:4 and 1:5.
Each trade is followed on its own until its stop, its target or the last bar (30 June 2025); a trade still open there is
valued at the last close. Stop first when one bar holds both; the target counts from the bar after the fill.
Usage: python experiments/exp022_daily_reversal_targets.py bars_1d.json   (vendor bars, not in the repository)
Costs are UNVERIFIED estimates without overnight swap.
"""
import csv
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean, median, stdev

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "experiments")]
import exp012_owner_trades_replay as e12  # noqa: E402
import qe.strategies.bpr_v11 as v11  # noqa: E402
from exp021_daily_reversal import DATA as EXP021  # noqa: E402

START = 1577836800      # 2020-01-01, as on TradingView
SPLIT = 1704067200      # 2024-01-01
COST = dict(USDJPY=.0177, GBPAUD=.00030, NZDUSD=.00014, USDCHF=.00014, USDCAD=.00015)   # others 0.012 % of the price, as in the script
TARGETS = (None, 3, 4, 5)       # None = the 0 % level of the written rules


def trades(b, cost, tick, digits):
    """The fills of the reversal alone; the indicator also reads the bars before START, the rules do not."""
    class Reversal(v11.Detector):
        def add(self, n, z):
            if b["t"][n] >= START:
                super().add(n, z)
                self.setups = [s for s in self.setups if s.kind == "reversal"]
    old, v11.Detector = v11.Detector, Reversal
    try:
        tr, _ = v11.backtest(*(b[k] for k in "tohlc"), tick, digits, cost, clock=False, visible=20, fibs=(50.0,))
    finally:
        v11.Detector = old
    return tr


def follow(b, x, rr, cost):
    """(result, net R, bars held) of one fill with the target at rr times its risk."""
    risk = abs(x.entry - x.stop)
    goal = x.target if rr is None else x.entry + x.side * rr * risk
    for n in range(x.bar, len(b["t"])):
        if (b["l"][n] <= x.stop) if x.side > 0 else (b["h"][n] >= x.stop):
            return "SL", -1 - cost / risk, n - x.bar
        if n > x.bar and ((b["h"][n] >= goal) if x.side > 0 else (b["l"][n] <= goal)):
            return "TP", (abs(goal - x.entry) - cost) / risk, n - x.bar
    return "OPEN", (x.side * (b["c"][-1] - x.entry) - cost) / risk, len(b["t"]) - 1 - x.bar


def furthest(b, x):
    """Best price before the stop, in R; and whether the stop was reached."""
    risk, best = abs(x.entry - x.stop), 0.0
    for n in range(x.bar, len(b["t"])):
        if (b["l"][n] <= x.stop) if x.side > 0 else (b["h"][n] >= x.stop):
            return best, True
        if n > x.bar:
            best = max(best, x.side * ((b["h"][n] if x.side > 0 else b["l"][n]) - x.entry) / risk)
    return best, False


def main(path):
    bars = json.loads(Path(path).read_text())
    assert max(max(b["t"]) for b in bars.values()) < e12.LOCK, "bars of the locked final-test period are not allowed"
    rows, same = [], {}
    for p in EXP021:
        b, j = bars[p], p.endswith("JPY")
        cost = COST.get(p)
        tr = trades(b, cost or b["c"][-1] * .00012, .001 if j else .00001, 3 if j else 5)
        for x in tr:
            c = cost or x.entry * .00012
            far, stopped = furthest(b, x)
            rows.append(dict(pair=p, setup=x.setup, entry_day=datetime.fromtimestamp(b["t"][x.bar] + 10800, timezone.utc).date().isoformat(),
                             side="BUY" if x.side > 0 else "SELL", entry=x.entry, stop=x.stop, ts=b["t"][x.bar],
                             furthest_R=round(far, 2), stopped_later=stopped, **{f"rr{k or 0}": follow(b, x, k, c) for k in TARGETS}))
        q = [r for r in rows if r["pair"] == p]
        same[p] = [len(q), sum(r["rr0"][0] == "TP" for r in q), sum(r["rr0"][0] == "SL" for r in q), round(sum(r["rr0"][1] for r in q), 1)]
    out = {}
    for k in TARGETS:
        g = [r[f"rr{k or 0}"] for r in rows]
        rs = [x[1] for x in g]
        out[f"1:{k}" if k else "0 % level"] = dict(
            trades=len(g), tp=sum(x[0] == "TP" for x in g), sl=sum(x[0] == "SL" for x in g), open=sum(x[0] == "OPEN" for x in g),
            r=round(sum(rs), 1), r_open=round(sum(x[1] for x in g if x[0] == "OPEN"), 1),
            r_2020_2023=round(sum(x[1] for x, r in zip(g, rows) if r["ts"] < SPLIT), 1),
            r_2024_on=round(sum(x[1] for x, r in zip(g, rows) if r["ts"] >= SPLIT), 1),
            t=round(mean(rs) / stdev(rs) * len(rs) ** .5, 2), median_days=median(x[2] for x in g),
            pairs={p: round(sum(r[f"rr{k or 0}"][1] for r in rows if r["pair"] == p), 1) for p in EXP021})
    reach = {str(k): sum(r["furthest_R"] >= k for r in rows) for k in (.5, 1, 1.5, 2, 3, 4, 5, 6, 8, 10)}
    res = dict(experiment="EXP022", label="HYPOTHESIS, three targets on ten pairs; no edge claim", timeframe="1D", setup="reversal", entry="50 %",
               period=["2020-01-01", "2025-06-30"], targets=out, reached_before_stop=reach,
               median_furthest_R=median(r["furthest_R"] for r in rows), check_against_exp021=same)
    (ROOT / "results/exp022_daily_reversal_targets.json").write_text(json.dumps(res, indent=1) + "\n")
    with open(ROOT / "results/exp022_daily_reversal_targets.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["pair", "setup", "entry_day", "side", "entry", "stop", "furthest_R_before_stop",
                    *(f"{n}_{c}" for n in ("target_0pct", "1:3", "1:4", "1:5") for c in ("result", "R"))])
        for r in rows:
            w.writerow([r["pair"], f"R{r['setup']}", r["entry_day"], r["side"], r["entry"], r["stop"], r["furthest_R"],
                        *(v for k in TARGETS for v in (r[f"rr{k or 0}"][0], round(r[f"rr{k or 0}"][1], 2)))])
    reg = ROOT / "results/trial_registry.jsonl"
    if '"exp022_daily_reversal_targets"' not in reg.read_text():
        ts = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with open(reg, "a") as fh:
            for k in TARGETS[1:]:
                x = out[f"1:{k}"]
                fh.write(json.dumps(dict(ts=ts, experiment="exp022_daily_reversal_targets", data_kind="market_bpr_owner_rules",
                                         variant=dict(tf="1D", symbol="10 pairs", setup="reversal", entries="50 %", target=f"1:{k}"),
                                         metrics=dict(n=x["trades"], win=round(x["tp"] / x["trades"], 3), total_r=x["r"], t=x["t"]))) + "\n")
    for p, v in same.items():
        a = EXP021[p][0]
        print(p, v, [a[1], a[2], a[3], a[4]], "same" if v[:3] == a[1:4] else "DIFFERENT")
    print(json.dumps(out, indent=1), reach, res["median_furthest_R"])


if __name__ == "__main__":
    main(sys.argv[1])
