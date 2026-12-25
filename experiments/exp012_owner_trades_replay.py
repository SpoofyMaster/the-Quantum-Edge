"""EXP012: the owner's hand-made USDJPY 4H replay trades (OANDA), read from their chart on 2026-12-25.

1. Outcome of each trade on OANDA 4H bars, and trade-by-trade parity with pine/badr_replay.pine on TradingView.
2. What losing and winning trades have in common (descriptive; seven losers only).
3. Rule families built on the LuxAlgo BPR: how many of the owner's entries each one finds, and its result after costs.
   Rules are chosen on 2020-2023 and read once on 2024-01 .. 2025-06.
The owner chose the trades by hand on past charts, so their win rate is not evidence of an edge. Trades and bars from
the locked final-test period (2025-07-01 on) are never used. No 120-minute time stop: these are 4H trades (see EXP011).

Usage: python experiments/exp012_owner_trades_replay.py <bars.json>   (vendor data, not committed; format as in EXP011)
"""
import csv
import itertools
import json
import math
import random
import subprocess
import sys
import tempfile
from bisect import bisect_left
from datetime import datetime, timezone
from pathlib import Path
from statistics import NormalDist, mean, median, stdev

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "experiments")]
import exp011_bpr_replica_usdjpy_4h as e11  # noqa: E402
from qe.indicators.luxalgo_bpr import BprParams, LuxBprEngine  # noqa: E402

LOCK = datetime(2025, 7, 1, tzinfo=timezone.utc).timestamp()
SPLIT = datetime(2024, 1, 1, tzinfo=timezone.utc).timestamp()
START = datetime(2019, 12, 20, tzinfo=timezone.utc).timestamp()
WARM = 100


def outcome(b, f, s, p, sl, tp):
    """Stop first when one bar holds both; the target counts only after the entry bar."""
    for i in range(f, len(b["t"])):
        if (b["l"][i] <= sl) if s > 0 else (b["h"][i] >= sl):
            return i, "SL"
        if i > f and ((b["h"][i] >= tp) if s > 0 else (b["l"][i] <= tp)):
            return i, "TP"
    return None, "OPEN"


def bprs(b):
    e, out, seen = LuxBprEngine(BprParams(mode="Historical"), None), [], set()
    for i in range(len(b["t"])):
        e.process_bar(i, b["o"][i], b["h"][i], b["l"][i], b["c"][i])
        for name in ("bpr_up", "bpr_dn"):
            z = getattr(e, name)
            if z and z[0].box and z[0].pos and (name, z[0].box.left) not in seen:
                seen.add((name, z[0].box.left))
                out.append((i, z[0].pos, z[0].box.bottom, z[0].box.top))
    return out


def leg_signals(b, zones, length, fib, closes, age, min_atr):
    """Pullback to `fib` of the leg that starts at the last confirmed swing and closed through a BPR. Causal."""
    o, h, l, c = (b[k] for k in "ohlc")
    out = []
    for s in (1, -1):
        lo, hi = (l, h) if s > 0 else ([-x for x in h], [-x for x in l])
        op, cl = ([s * x for x in o], [s * x for x in c])
        zs = [(i, bot, top) if s > 0 else (i, -top, -bot) for i, _, bot, top in zones]
        org = ext = None
        used = True
        k0 = 0
        atr = 0.0
        for u in range(1, len(o)):
            if org is not None and not used and u - 1 > org:
                rng = ext - lo[org]
                lvl = ext - fib / 100 * rng
                if lo[u] <= lvl and rng >= min_atr * atr:
                    while k0 < len(zs) and zs[k0][0] < u - age:
                        k0 += 1
                    if any(lo[org] < top and sum(x > top for x in cl[max(org, i):u]) >= closes
                           for i, bot, top in zs[k0:bisect_left(zs, (u,))]):
                        p = min(op[u], lvl)
                        sl = lo[org] - 0.010
                        if p > sl:
                            out.append((u, s, s * p, s * sl, s * ext))
                        used = True
            atr += (max(hi[u] - lo[u], abs(hi[u] - cl[u - 1]), abs(lo[u] - cl[u - 1])) - atr) / 14
            if org is not None:
                ext = max(ext, hi[u])
                if lo[u] < lo[org]:
                    org, used = None, True
            j = u - length
            if j >= length and lo[j] == min(lo[j - length:u + 1]):
                org, ext, used = j, max(hi[j:u + 1]), False
    return sorted(out)


def retest_signals(b, zones, closes, depth, age, both, once):
    """Close(s) beyond a BPR, then the first return to it. Entry list only (no stop or target rule)."""
    h, l, c = b["h"], b["l"], b["c"]
    out = []
    for i, pos, bot, top in zones:
        for s in ((1, -1) if both else (pos,)):
            k, armed = 0, False
            lvl = top - depth * (top - bot) if s > 0 else bot + depth * (top - bot)
            for u in range(i, min(len(c), i + age)):
                if armed and ((l[u] <= lvl) if s > 0 else (h[u] >= lvl)):
                    out.append((u, s, lvl))
                    k, armed = 0, False
                    if once:
                        break
                    continue
                k = k + 1 if ((c[u] > top) if s > 0 else (c[u] < bot)) else 0
                armed = armed or k >= closes
    return out


def hits(sig, owner, tol=3):
    return sum(any(g[1] == x["s"] and abs(g[0] - x["f"]) <= tol and abs(g[2] - x["p"]) <= .5 * abs(x["p"] - x["sl"])
                   for g in sig) for x in owner)


def net(b, sig):
    r = []
    for f, s, p, sl, tp in sig:
        _, res = outcome(b, f, s, p, sl, tp)
        risk = abs(p - sl)
        if res != "OPEN" and risk > 0:
            r.append(((tp - p) * s / risk if res == "TP" else -1.0) - e11.COST / risk)
    return r


def stats(r):
    if len(r) < 3:
        return dict(n=len(r))
    return dict(n=len(r), win=round(sum(x > 0 for x in r) / len(r), 3), mean_r=round(mean(r), 3), total_r=round(sum(r), 1),
                t=round(mean(r) / stdev(r) * math.sqrt(len(r)), 2))


def deflated(r, sharpes):
    """Deflated Sharpe Ratio (Bailey and Lopez de Prado 2014), per-trade Sharpe, all variants counted."""
    nd, n, g = NormalDist(), len(sharpes), 0.5772156649
    sr0 = stdev(sharpes) * ((1 - g) * nd.inv_cdf(1 - 1 / n) + g * nd.inv_cdf(1 - 1 / (n * math.e)))
    m, sd = mean(r), stdev(r)
    sk, ku = (mean(((x - m) / sd) ** q for x in r) for q in (3, 4))
    sr = m / sd
    return round(nd.cdf((sr - sr0) * math.sqrt(len(r) - 1) / math.sqrt(1 - sk * sr + (ku - 1) / 4 * sr * sr)), 3)


def main(path):
    b = json.loads(Path(path).read_text())
    b = b.get("bars", b)
    assert max(b["t"]) < LOCK, "bars of the locked final-test period are not allowed"
    t = b["t"]
    raw = json.loads((ROOT / "results/owner_trades_raw.json").read_text())
    tv = list(csv.DictReader(open(ROOT / "results/exp012_tradingview_trades.csv")))
    zones = bprs(b)
    atr, a = [], 0.0
    for i in range(len(t)):
        pc = b["c"][i - 1] if i else b["o"][0]
        a += (max(b["h"][i] - b["l"][i], abs(b["h"][i] - pc), abs(b["l"][i] - pc)) - a) / 14
        atr.append(a)
    own = []
    for s, key in ((1, "long"), (-1, "short")):
        for t0, _, p, tpt, slt in raw[key]:
            assert t0 < LOCK
            i = bisect_left(t, t0)
            f = next(i for i in range(i, i + 60) if b["l"][i] <= p <= b["h"][i])
            x = dict(s=s, f=f, p=p, sl=round(p - s * slt / 1000, 3), tp=round(p + s * tpt / 1000, 3))
            x["x"], x["res"] = outcome(b, f, s, p, x["sl"], x["tp"])
            risk = abs(p - x["sl"])
            x["rr"] = tpt / slt
            x["net_r"] = (x["rr"] if x["res"] == "TP" else -1) - e11.COST / risk
            x["stop_atr"] = risk / atr[f - 1]
            x["trend"] = s * (p - mean(b["c"][f - 120:f])) / atr[f - 1]
            x["hour"] = datetime.fromtimestamp(t[f], timezone.utc).hour
            near = [z for z in zones if f - 500 <= z[0] <= f and z[2] - risk <= p <= z[3] + risk]
            x["bpr_near"] = bool(near)
            own.append(x)
    own.sort(key=lambda x: x["f"])
    diff = []
    for n, (x, v) in enumerate(zip(own, tv, strict=True), 1):
        m = (("B" if x["s"] > 0 else "S") + str(n), t[x["f"]], x["p"], t[x["x"]], x["tp"] if x["res"] == "TP" else x["sl"])
        w = (v["order"], int(v["entry_t"]), float(v["entry"]), int(v["exit_t"]), float(v["exit"]))
        if m != w:
            diff.append([m, w])

    def group(xs):
        return dict(n=len(xs), tp=sum(x["res"] == "TP" for x in xs), net_r=round(sum(x["net_r"] for x in xs), 1))
    cuts = {"direction": lambda x: "buy" if x["s"] > 0 else "sell",
            "stop_size": lambda x: "<0.5 ATR" if x["stop_atr"] < .5 else "0.5-1 ATR" if x["stop_atr"] < 1 else ">=1 ATR",
            "reward_risk": lambda x: "<3" if x["rr"] < 3 else "3-5" if x["rr"] < 5 else ">=5",
            "with_20_day_mean": lambda x: "with" if x["trend"] > 0 else "against",
            "bpr_within_one_stop": lambda x: x["bpr_near"] and "yes" or "no",
            "entry_hour_utc": lambda x: "21-04" if x["hour"] >= 21 or x["hour"] < 5 else "05-12" if x["hour"] < 13 else "13-20",
            "year": lambda x: str(datetime.fromtimestamp(t[x["f"]], timezone.utc).year)}
    groups = {k: {g: group([x for x in own if fn(x) == g]) for g in sorted({fn(x) for x in own})} for k, fn in cuts.items()}
    med = {r: {k: round(median(x[k] for x in own if x["res"] == r), 2) for k in ("stop_atr", "rr", "trend")} for r in ("TP", "SL")}

    lo, cut = bisect_left(t, START), bisect_left(t, SPLIT)
    parts = {"2020-2023": (lo, cut), "2024-2025H1": (cut, len(t))}
    base = [q for q in e11.ARGS if q.split("=")[0] not in ("setup_type", "rev_rej_c", "rev_body_box", "max_setups")]
    base += ["max_setups=10", "setup_expiry_bars=500", "leg_expiry_bars=120"]
    variants = []

    def add(family, params, sig):
        v = dict(family=family, params=params, sig=sig)
        for name, (i, j) in parts.items():
            sg = [x for x in sig if i <= x[0] < j]
            ow = [x for x in own if i <= x["f"] < j]
            v[name] = dict(signals=len(sg), owner_hits=hits(sg, ow), owner=len(ow))
            if sg and len(sg[0]) == 5:
                v[name]["r"] = net(b, sg)
        variants.append(v)
    with tempfile.TemporaryDirectory() as td:
        d = Path(td)
        exe = e11.build(d)
        (d / "b.txt").write_text("".join(f"{o!r} {h!r} {q!r} {c!r}\n" for o, h, q, c in zip(b["o"], b["h"], b["l"], b["c"])))
        runs = [("written continuation", dict(setup_type=0, fvg_rule=fr, max_touches=mt)) for fr in (0, 2) for mt in (2, 5)]
        runs += [("written reversal", dict(setup_type=1, rev_rej_c=rc, rev_body_box=bb, confirm_closes=cc, rev_level=rl))
                 for rc, bb, cc, rl in itertools.product((0, 1, 2), (0, 1), (1, 2, 3), (0, 1, 2))]
        for fam, p in runs:
            txt = subprocess.run([str(exe), str(d / "b.txt"), *base, *(f"{k}={v}" for k, v in p.items())],
                                 capture_output=True, text=True, check=True).stdout
            ev = [json.loads(x) for x in txt.splitlines() if x.startswith("{")]
            add(fam, p, [(q["n"], q["dir"], q["P"], q["SL"], q["TP"]) for q in ev if q["ev"] == "H_FILL"])
    for cl, dp, ag, bo, on in itertools.product((1, 2), (0, .5, 1), (250, 500), (0, 1), (0, 1)):
        add("BPR retest", dict(closes=cl, depth=dp, age=ag, both=bo, once=on), retest_signals(b, zones, cl, dp, ag, bo, on))
    for ln, fb, cl, ag, ma in itertools.product((5, 10, 20, 30), (50, 62, 71), (1, 2), (100, 250, 500), (0, 3)):
        add("leg through BPR", dict(length=ln, fib=fb, closes=cl, age=ag, min_atr=ma),
            leg_signals(b, zones, ln, fb, cl, ag, ma))
    tr = next(iter(parts))
    # Improvement ideas taken from the owner's losers and targets, applied to the written v11 reversal rules.
    v11 = next(v for v in variants if v["params"] == dict(setup_type=1, rev_rej_c=2, rev_body_box=1, confirm_closes=2, rev_level=0))
    for against, rr in itertools.product((0, 1), (0, 3, 5)):
        sg = []
        for f, s, p, sl, tp in v11["sig"]:
            if against and s * (p - mean(b["c"][f - 120:f])) > 0:
                continue
            sg.append((f, s, p, sl, p + s * rr * abs(p - sl) if rr else tp))
        add("v11 reversal + improvement", dict(only_against_20_day_mean=against, target_r=rr or "fib 0"), sg)

    def f1(v):
        return 2 * v[tr]["owner_hits"] / (v[tr]["signals"] + v[tr]["owner"])

    def show(v):
        out = dict(family=v["family"], params=v["params"])
        for k in parts:
            out[k] = {q: w for q, w in v[k].items() if q != "r"}
            if "r" in v[k]:
                out[k]["net"] = stats(v[k]["r"])
        return out
    best = {fam: dict(closest_to_owner=show(max((v for v in variants if v["family"] == fam), key=f1)),
                      most_owner_entries=show(max((v for v in variants if v["family"] == fam), key=lambda v: v[tr]["owner_hits"])))
            for fam in dict.fromkeys(v["family"] for v in variants)}
    money = [v for v in variants if len(v[tr].get("r", [])) >= 40]
    top = max(money, key=lambda v: mean(v[tr]["r"]) / stdev(v[tr]["r"]))
    sharpes = [mean(v[tr]["r"]) / stdev(v[tr]["r"]) for v in money]
    random.seed(1)
    chance = {}
    for n in (50, 100, 200, 400):
        k = [hits([(u, random.choice((1, -1)), random.uniform(b["l"][u], b["h"][u])) for u in random.sample(range(lo, len(t)), n)],
                  own) for _ in range(100)]
        chance[n] = mean(k)
    iso = lambda i: datetime.fromtimestamp(t[i], timezone.utc).strftime("%Y-%m-%d %H:%M")  # noqa: E731
    res = dict(
        experiment="EXP012", label="hand-made trades: replication only. Rules: HYPOTHESIS (H-15 family), not an edge claim",
        symbol="OANDA:USDJPY", timeframe="4h", first_bar_utc=iso(0), last_bar_utc=iso(-1), cost_jpy_per_usd=e11.COST,
        owner=dict(trades=len(own), locked_not_evaluated=len(raw["locked_long"]), **group(own),
                   gross_r=round(sum(x["rr"] if x["res"] == "TP" else -1 for x in own), 1),
                   median=med, groups=groups),
        tradingview_parity=dict(trades=len(tv), differences=diff),
        improvements=[show(v) for v in variants if v["family"].startswith("v11")],
        variants=len(variants), best_by_family=best, chance_hits_random_signals=chance,
        best_net_on_2020_2023=dict(**show(top), variants_compared=len(money), deflated_sharpe_2020_2023=deflated(top[tr]["r"], sharpes)),
        variants_with_positive_net={k: sum(mean(v[k]["r"]) > 0 for v in money if v[k].get("r")) for k in parts})
    (ROOT / "results/exp012_owner_trades_replay.json").write_text(json.dumps(res, indent=1) + "\n")
    with open(ROOT / "results/exp012_owner_trades.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow("order side entry_utc entry stop target exit_utc result reward_risk net_r stop_in_atr bpr_within_one_stop".split())
        for n, x in enumerate(own, 1):
            w.writerow([("B" if x["s"] > 0 else "S") + str(n), "BUY" if x["s"] > 0 else "SELL", iso(x["f"]), x["p"], x["sl"], x["tp"],
                        iso(x["x"]), x["res"], round(x["rr"], 2), round(x["net_r"], 2), round(x["stop_atr"], 2),
                        "yes" if x["bpr_near"] else "no"])
    reg = ROOT / "results/trial_registry.jsonl"
    if '"exp012_owner_trades_replay"' not in reg.read_text():
        ts = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with open(reg, "a") as fh:
            for v in variants:
                q = show(v)
                fh.write(json.dumps(dict(ts=ts, experiment="exp012_owner_trades_replay", data_kind="market_bpr_owner_rules",
                                         variant=dict(tf="4h", symbol="OANDA:USDJPY", family=q["family"], params=q["params"]),
                                         metrics={k: q[k] for k in parts})) + "\n")
    print(json.dumps({k: res[k] for k in ("tradingview_parity", "improvements", "best_net_on_2020_2023")}, indent=1))


if __name__ == "__main__":
    main(sys.argv[1])
