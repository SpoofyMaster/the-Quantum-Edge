#!/usr/bin/env python3
"""Local backtest agent for the owner's 4H BPR trades on seven pairs. Simulation only: no broker, no orders.

  python3 bpr_agent.py replay   takes the owner's recorded trades (same entries on every run)
  python3 bpr_agent.py rules    finds entries by itself with the owner's written rules v11 (reversal and continuation)

Options: --pair NAME   one pair, such as USDJPY (default: every pair in the bars file)
         --bars FILE   OANDA 4H bars: the bars JSON, or a TradingView CSV export of one pair (needs --pair)
         --out FILE    where to write the trades (default <mode>_trades.csv)
         --box luxalgo|overlap        the BPR as LuxAlgo draws it (default), or only the part both FVGs share
         --levels v11|79|silver       50 / 61.8 / 71 % (default); the same plus 79 %; or the XAGUSD Daily example:
                                      enter at 79 %, stop at 107 %, target at -19 %
rules: each setup risks 1 R, split over its entries. The session, the 16:44 New York close and
the 120 minute limit apply to bars of 30 minutes or less; one 4H candle is longer than the limit, so on 4H they are off.
Bars from 2025-07-01 on are ignored: the project keeps them for its final test.
"""
import argparse
import csv
import json
import sys
from bisect import bisect_left
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
from qe.strategies.bpr_v11 import FIBS, backtest  # noqa: E402

LOCK = int(datetime(2025, 7, 1, tzinfo=timezone.utc).timestamp())
START = int(datetime(2019, 12, 20, tzinfo=timezone.utc).timestamp())
COST = dict(GBPAUD=.00030, NZDUSD=.00014, GBPJPY=.026, AUDUSD=.00012, USDCHF=.00014, USDCAD=.00015, USDJPY=.0177)
# ^ price units per round trip: spread + commission + slippage (UNVERIFIED broker values, as EXP011 / EXP014)
TRADES = [p for p in (HERE / "owner_trades.csv", HERE / "owner_trades_six_pairs.csv", HERE.parent / "results/exp012_owner_trades.csv",
                      HERE.parent / "results/exp014_owner_trades_six_pairs.csv") if p.exists()]


LEVELS = {"v11": {}, "79": dict(fibs=(*FIBS, 79.0)), "silver": dict(fibs=(79.0,), stop_fib=107.0, target_fib=-19.0)}


def utc(s):
    s = s.strip()
    if s.replace(".", "", 1).isdigit():
        return int(float(s))
    d = datetime.fromisoformat(s.replace("Z", "+00:00"))
    return int((d if d.tzinfo else d.replace(tzinfo=timezone.utc)).timestamp())


def load(path, pair):
    """{pair: [t, o, h, l, c]} without the locked period."""
    p, out = Path(path), {}
    if p.suffix == ".json":
        d = json.loads(p.read_text())
        d = d.get("bars", d)
        d = {pair or "USDJPY": d} if "t" in d else d
        for k, b in d.items():
            if pair in (None, k):
                out[k] = list(zip(b["t"], b["o"], b["h"], b["l"], b["c"]))
    else:
        if not pair:
            sys.exit("A CSV file holds one pair: add --pair, for example --pair USDJPY")
        with open(p, newline="", encoding="utf-8-sig") as f:
            out[pair] = [(utc(r["time"]), *(float(r[k]) for k in ("open", "high", "low", "close")))
                         for r in ({k.strip().lower(): v for k, v in x.items() if k} for x in csv.DictReader(f))]
    out = {k: sorted(r for r in v if r[0] < LOCK) for k, v in out.items()}
    if not out or not all(out.values()):
        sys.exit("No usable bars for that pair before July 2025.")
    return {k: [list(x) for x in zip(*v)] for k, v in out.items()}


def walk(h, l, f, s, sl, tp):  # noqa: E741
    """Stop first when one bar holds both; the target counts only after the entry bar."""
    for i in range(f, len(h)):
        if (l[i] <= sl) if s > 0 else (h[i] >= sl):
            return i, "SL"
        if i > f and ((h[i] >= tp) if s > 0 else (l[i] <= tp)):
            return i, "TP"
    return None, "OPEN"


def recorded(pair):
    for path in TRADES:
        with open(path, newline="") as f:
            for r in csv.DictReader(f):
                if r.get("pair", "USDJPY") == pair:
                    yield (utc(r["entry_utc"]), 1 if r["side"] == "BUY" else -1, float(r["entry"]), float(r["stop"]),
                           float(r["target"]), r["order"])


def run(mode, pair, t, o, h, l, c, box="luxalgo", levels="v11"):  # noqa: E741
    """Trades of one pair as output rows, with the unrounded net result last."""
    mine = [m for m in recorded(pair) if m[0] >= t[0]]
    d = 3 if pair.endswith("JPY") else 5
    cost = COST.get(pair, 0)
    done = []                                   # bar, side, entry, stop, target, name, exit bar, result, net R
    if mode == "replay":
        for when, s, p, sl, tp, name in mine:
            i = bisect_left(t, when)
            f = next((k for k in range(i, min(i + 60, len(t))) if l[k] <= p <= h[k]), None)
            if f is None:
                print(f"{pair} {name}: price never reached {p}; the bars differ from OANDA's")
                continue
            x, res = walk(h, l, f, s, sl, tp)
            r = 0.0 if res == "OPEN" else ((tp - p) / (p - sl) if res == "TP" else -1.0) - cost / abs(p - sl)
            done.append((f, s, p, sl, tp, name, x, res, r))
    else:
        clock = min(b - a for a, b in zip(t, t[1:])) <= 1800
        for q in backtest(t, o, h, l, c, 10 ** -d, d, cost, clock=clock, trade_from=START, box=box, **LEVELS[levels])[0]:
            done.append((q.bar, q.side, q.entry, q.stop, q.target, f"{q.kind[0].upper()}{q.setup}-{q.level}", q.exit_bar,
                         q.result, q.net_r / len(LEVELS[levels].get("fibs", FIBS))))
    day = "%Y-%m-%d %H:%M"
    rows = []
    for f, s, p, sl, tp, name, x, res, r in done:
        near = min(((abs(bisect_left(t, m[0]) - f), m[5]) for m in mine if m[1] == s and abs(bisect_left(t, m[0]) - f) <= 3
                    and abs(m[2] - p) <= .5 * abs(m[2] - m[3])), default=(0, ""))[1]
        rows.append([pair, name, "BUY" if s > 0 else "SELL", datetime.fromtimestamp(t[f], timezone.utc).strftime(day),
                     round(p, d), round(sl, d), round(tp, d),
                     datetime.fromtimestamp(t[x], timezone.utc).strftime(day) if x is not None else "", res, round(r, 2), near, r])
    return rows, len(mine)


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("mode", choices=("replay", "rules"))
    a.add_argument("--pair", type=str.upper)
    a.add_argument("--bars", default=str(HERE / "bars_4h.json"))
    a.add_argument("--box", choices=("luxalgo", "overlap"), default="luxalgo")
    a.add_argument("--levels", choices=tuple(LEVELS), default="v11")
    a.add_argument("--out")
    a = a.parse_args(argv)
    every, total = [], 0
    print(f"{'pair':8}{'entries':>8}{'target':>8}{'stop':>6}{'other':>6}{'net R':>9}{'yours':>12}")

    def line(name, rows, n):
        tp, sl = (sum(r[8] == k for r in rows) for k in ("TP", "SL"))
        yours = f"{len({(r[0], r[10]) for r in rows if r[10]})} of {n}"
        print(f"{name:8}{len(rows):8}{tp:8}{sl:6}{len(rows) - tp - sl:6}{sum(r[11] for r in rows):+9.1f}{yours:>12}")
    for pair, bars in load(a.bars, a.pair).items():
        rows, n = run(a.mode, pair, *bars, a.box, a.levels)
        every, total = every + rows, total + n
        line(pair, rows, n)
    line("ALL", every, total)
    out = Path(a.out or f"{a.mode}_trades.csv")
    with open(out, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow("pair order side entry_utc entry stop target exit_utc result net_r same_as_your_trade".split())
        w.writerows(r[:-1] for r in every)
    print(f"trades written to {out}")
    return every


if __name__ == "__main__":
    main()
