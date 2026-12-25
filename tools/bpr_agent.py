#!/usr/bin/env python3
"""Local backtest agent for the owner's USDJPY 4H BPR trades. Simulation only: it has no broker and places no orders.

  python3 bpr_agent.py replay   takes the owner's 54 recorded trades (same entries on every run)
  python3 bpr_agent.py rules    finds entries by itself with the learned leg rule (HYPOTHESIS H-17, not a proven edge)

Options: --bars FILE   OANDA:USDJPY 4H bars: a TradingView CSV export (time,open,high,low,close) or a bars JSON
         --out FILE    where to write the trades (default <mode>_trades.csv)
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
from qe.strategies.bpr_fib_leg import DEFAULT, candidates, select  # noqa: E402

LOCK = int(datetime(2025, 7, 1, tzinfo=timezone.utc).timestamp())
START = int(datetime(2019, 12, 20, tzinfo=timezone.utc).timestamp())
COST = 0.0177  # JPY per USD, spread + commission + slippage (UNVERIFIED broker values, as EXP011)
TRADES = next((p for p in (HERE / "owner_trades.csv", HERE.parent / "results/exp012_owner_trades.csv") if p.exists()), None)


def utc(s):
    s = s.strip()
    if s.replace(".", "", 1).isdigit():
        return int(float(s))
    d = datetime.fromisoformat(s.replace("Z", "+00:00"))
    return int((d if d.tzinfo else d.replace(tzinfo=timezone.utc)).timestamp())


def load(path):
    p = Path(path)
    if p.suffix == ".json":
        b = json.loads(p.read_text())
        b = b.get("bars", b)
        rows = list(zip(b["t"], b["o"], b["h"], b["l"], b["c"]))
    else:
        with open(p, newline="", encoding="utf-8-sig") as f:
            rows = [(utc(r["time"]), *(float(r[k]) for k in ("open", "high", "low", "close")))
                    for r in ({k.strip().lower(): v for k, v in x.items() if k} for x in csv.DictReader(f))]
    rows = sorted(r for r in rows if r[0] < LOCK)
    if not rows or rows[0][0] > START:
        sys.exit("The bars must start before 20 December 2019 (better: mid 2019, so that older BPRs exist).")
    return [list(x) for x in zip(*rows)]


def walk(h, l, f, s, sl, tp):  # noqa: E741
    """Stop first when one bar holds both; the target counts only after the entry bar."""
    for i in range(f, len(h)):
        if (l[i] <= sl) if s > 0 else (h[i] >= sl):
            return i, "SL"
        if i > f and ((h[i] >= tp) if s > 0 else (l[i] <= tp)):
            return i, "TP"
    return None, "OPEN"


def recorded():
    with open(TRADES, newline="") as f:
        for r in csv.DictReader(f):
            yield (utc(r["entry_utc"]), 1 if r["side"] == "BUY" else -1, float(r["entry"]), float(r["stop"]),
                   float(r["target"]), r["order"])


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("mode", choices=("replay", "rules"))
    a.add_argument("--bars", default=str(HERE / "usdjpy_4h_bars.json"))
    a.add_argument("--out")
    a = a.parse_args(argv)
    t, o, h, l, c = load(a.bars)  # noqa: E741
    mine = list(recorded())
    orders = []
    if a.mode == "replay":
        for when, s, p, sl, tp, name in mine:
            i = bisect_left(t, when)
            f = next((k for k in range(i, min(i + 60, len(t))) if l[k] <= p <= h[k]), None)
            if f is None:
                print(f"{name}: price never reached {p}; the bars differ from OANDA's")
                continue
            orders.append((f, s, p, sl, tp, name))
    else:
        for n, q in enumerate(select(candidates(o, h, l, c, bisect_left(t, START)), **DEFAULT), 1):
            orders.append((q.bar, q.side, q.entry, q.stop, q.target, f"R{n}"))
    rows, total = [], 0.0
    for f, s, p, sl, tp, name in orders:
        x, res = walk(h, l, f, s, sl, tp)
        r = None if res == "OPEN" else ((tp - p) / (p - sl) if res == "TP" else -1.0) - COST / abs(p - sl)
        total += r or 0
        near = min(((abs(bisect_left(t, m[0]) - f), m[5]) for m in mine if m[1] == s and abs(bisect_left(t, m[0]) - f) <= 3
                    and abs(m[2] - p) <= .5 * abs(m[2] - m[3])), default=(0, ""))[1]
        rows.append([name, "BUY" if s > 0 else "SELL", datetime.fromtimestamp(t[f], timezone.utc).strftime("%Y-%m-%d %H:%M"),
                     round(p, 3), round(sl, 3), round(tp, 3),
                     datetime.fromtimestamp(t[x], timezone.utc).strftime("%Y-%m-%d %H:%M") if x is not None else "", res,
                     None if r is None else round(r, 2), near])
    out = Path(a.out or f"{a.mode}_trades.csv")
    with open(out, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow("order side entry_utc entry stop target exit_utc result net_r same_as_your_trade".split())
        w.writerows(rows)
    tp, sl = (sum(r[7] == k for r in rows) for k in ("TP", "SL"))
    print(f"{a.mode}: {len(rows)} trades, {tp} hit the target, {sl} hit the stop, {len(rows) - tp - sl} still open")
    print(f"net result after costs: {total:+.1f} R")
    print(f"your trades taken: {len({r[9] for r in rows if r[9]})} of {len(mine)}")
    print(f"trades written to {out}")
    return rows


if __name__ == "__main__":
    main()
