"""EXP013: rules learned by stepping replay through the owner's 54 USDJPY 4H trades (OANDA).

The owner's chart was put in replay just before each entry and every BPR drawn by ICT Concepts [LuxAlgo] was read; the
Python engine (Present mode, 20 visible FVGs) gives the same list, status included, at all 54 stops.
1. Which of two entry patterns each trade follows. 2. The leg rule of qe/strategies/bpr_fib_leg.py: grid of 162 filters,
chosen on 2020-2023 by agreement with the owner's trades (F1), then read on 2024-01 .. 2025-06.
2024-2025H1 had already been read for EXP012's variants, and the rule was designed after seeing all 54 trades, so it is
not a clean out-of-sample test. The locked period (2025-07-01 on) is not used. No 120-minute time stop (4H, as EXP011).

Usage: python experiments/exp013_leg_rule.py <bars.json>
"""
import csv
import itertools
import json
import sys
from bisect import bisect_left
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean, stdev

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "experiments")]
import exp012_owner_trades_replay as e12  # noqa: E402
from qe.strategies.bpr_fib_leg import DEFAULT, atr14, candidates, select  # noqa: E402


def legs(b, u, s, atr):
    """Nested legs known before bar u (swing = lowest of the bar and the one before it)."""
    hi, lo = (b["h"], b["l"]) if s > 0 else ([-x for x in b["l"][:u]], [-x for x in b["h"][:u]])
    low, ext = float("inf"), float("-inf")
    for j in range(u - 1, max(2, u - 300), -1):
        ext = max(ext, hi[j])
        if lo[j] < low:
            low = lo[j]
            if low <= lo[j - 1] and ext - low >= 2 * atr:
                yield low, ext


def pattern(b, x, atr):
    """Closest leg whose extreme is the owner's target (within 10 % of the leg) and whose entry / stop fit a pattern."""
    s, best = x["s"], ("other", None, None)
    score = 1e9
    for low, ext in legs(b, x["f"], s, atr):
        e, st, tp = (100 * (ext - s * x[k]) / (ext - low) for k in ("p", "sl", "tp"))
        for name, ok, d in (("shallow", 45 <= e <= 61 and 56 <= st <= 71, abs(e - 50) + abs(st - 66)),
                            ("deep", 60 <= e <= 88 and 92 <= st <= 107, abs(st - 101))):
            if ok and abs(tp) <= 10 and d < score:
                score, best = d, (name, round(e), round(st))
    return best


def main(path):
    b = json.loads(Path(path).read_text())
    b = b.get("bars", b)
    t = b["t"]
    assert max(t) < e12.LOCK, "bars of the locked final-test period are not allowed"
    own = []
    for r in csv.DictReader(open(ROOT / "results/exp012_owner_trades.csv")):
        f = bisect_left(t, datetime.strptime(r["entry_utc"], "%Y-%m-%d %H:%M").replace(tzinfo=timezone.utc).timestamp())
        own.append(dict(id=r["order"], f=f, s=1 if r["side"] == "BUY" else -1, p=float(r["entry"]), sl=float(r["stop"]),
                        tp=float(r["target"]), res=r["result"]))
    atr = atr14(b["h"], b["l"], b["c"])
    pats = {x["id"]: pattern(b, x, atr[x["f"] - 1]) for x in own}
    lo, cut = bisect_left(t, e12.START), bisect_left(t, e12.SPLIT)
    parts = {"2020-2023": (lo, cut), "2024-2025H1": (cut, len(t))}
    cand = candidates(b["o"], b["h"], b["l"], b["c"], lo)

    def measure(sig):
        out = {}
        for k, (i, j) in parts.items():
            sg = [(q.bar, q.side, q.entry, q.stop, q.target) for q in sig if i <= q.bar < j]
            ow = [x for x in own if i <= x["f"] < j]
            r = e12.net(b, sg)
            out[k] = dict(signals=len(sg), owner_hits=e12.hits(sg, ow), owner=len(ow), net=e12.stats(r), r=r)
        return out
    grid = []
    for d, br, lg, pl, pt in itertools.product((.1, .5, 9), (0, 1, 3), (2.5, 4.5), (0, 1, 3),
                                               (("shallow", "deep"), ("shallow",), ("deep",))):
        p = dict(max_bpr_dist=d, min_broken=br, min_leg_atr=lg, min_pullback=pl, patterns=pt)
        grid.append((p, measure(select(cand, **p))))
    dev = "2020-2023"
    best = max(grid, key=lambda g: 2 * g[1][dev]["owner_hits"] / (g[1][dev]["signals"] + g[1][dev]["owner"]))
    sharpes = [mean(m[dev]["r"]) / stdev(m[dev]["r"]) for _, m in grid if len(m[dev]["r"]) >= 40]
    dsr = {k: e12.deflated(best[1][k]["r"], sharpes) for k in parts}

    def clean(m):
        return {k: {q: w for q, w in v.items() if q != "r"} for k, v in m.items()}
    sig = select(cand, **best[0])
    row = [(q.bar, q.side, q.entry) for q in sig]
    found = [x["id"] for x in own if e12.hits(row, [x])]
    pool = [(q.bar, q.side, q.entry) for q in cand]
    res = dict(experiment="EXP013", label="HYPOTHESIS H-17; designed on the owner's trades, not a clean out-of-sample test",
               symbol="OANDA:USDJPY", timeframe="4h", last_bar_utc=datetime.fromtimestamp(t[-1], timezone.utc).isoformat(),
               replay_check="BPR lists read in TradingView replay equal the Python engine at 54 of 54 stops",
               owner_patterns={n: sum(p[0] == n for p in pats.values()) for n in ("shallow", "deep", "other")},
               owner_trades={k: dict(pattern=v[0], entry_fib=v[1], stop_fib=v[2]) for k, v in pats.items()},
               owner_entries_in_unfiltered_candidates=e12.hits(pool, own), unfiltered_candidates=len(cand),
               grid=len(grid), chosen=best[0], chosen_is_default=best[0] == DEFAULT, result=clean(best[1]), owner_found=found,
               deflated_sharpe=dsr, grid_positive={k: sum(sum(m[k]["r"]) > 0 for _, m in grid) for k in parts})
    (ROOT / "results/exp013_leg_rule.json").write_text(json.dumps(res, indent=1) + "\n")
    reg = ROOT / "results/trial_registry.jsonl"
    if '"exp013_leg_rule"' not in reg.read_text():
        ts = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with open(reg, "a") as fh:
            for p, m in grid:
                fh.write(json.dumps(dict(ts=ts, experiment="exp013_leg_rule", data_kind="market_bpr_owner_rules",
                                         variant=dict(tf="4h", symbol="OANDA:USDJPY", params=p), metrics=clean(m))) + "\n")
    print(json.dumps({k: v for k, v in res.items() if k != "owner_trades"}, indent=1))


if __name__ == "__main__":
    main(sys.argv[1])
