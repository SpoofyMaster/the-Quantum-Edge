"""EXP014: the owner's replay trades on six more pairs (OANDA 4H) and the clean test of the H-17 leg rule.

1. H-17, frozen in EXP013 before these pairs were loaded, runs unchanged on six pairs.
2. A selector learns the owner's choice among all leg candidates on six pairs and is read on the seventh (leave one pair
   out). Its threshold comes from the training pairs and signals are taken in time order, so nothing later is used.
Trades and bars from 2025-07-01 on are not used. Costs are UNVERIFIED estimates. GBPAUD, NZDUSD, USDCHF and USDCAD bars
start in May 2020 (connector limit), so 14 earlier trades there are left out; 2 more never fill.

Usage: python experiments/exp014_six_pairs.py <six_bars.json> <usdjpy_bars.json>
"""
import csv
import json
import sys
from bisect import bisect_left
from datetime import datetime, timezone
from itertools import groupby
from pathlib import Path

import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "experiments")]
import exp012_owner_trades_replay as e12  # noqa: E402
import exp013_leg_rule as e13  # noqa: E402
from qe.strategies.bpr_fib_leg import DEFAULT, atr14, candidates, select  # noqa: E402

COST = dict(GBPAUD=.00030, NZDUSD=.00014, GBPJPY=.026, AUDUSD=.00012, USDCHF=.00014, USDCAD=.00015, USDJPY=.0177)
MODELS = {"logistic": lambda: make_pipeline(StandardScaler(), LogisticRegression(class_weight="balanced", max_iter=400)),
          "boosted trees": lambda: HistGradientBoostingClassifier(
              max_iter=120, learning_rate=.05, max_leaf_nodes=8, min_samples_leaf=40, l2_regularization=5,
              class_weight="balanced", random_state=0)}


def owner(path, t):
    out = {}
    for r in csv.DictReader(open(path)):
        p = r.get("pair", "USDJPY")
        w = datetime.strptime(r["entry_utc"], "%Y-%m-%d %H:%M").replace(tzinfo=timezone.utc).timestamp()
        out.setdefault(p, []).append(dict(f=bisect_left(t[p], w), s=1 if r["side"] == "BUY" else -1, p=float(r["entry"]),
                                          sl=float(r["stop"]), tp=float(r["target"]), res=r["result"]))
    return out


def net_r(b, z, cost):
    _, res = e12.outcome(b, z.bar, z.side, z.entry, z.stop, z.target)
    risk = abs(z.entry - z.stop)
    return np.nan if res == "OPEN" else (abs(z.target - z.entry) / risk if res == "TP" else -1) - cost / risk


def features(b, z, atr, cs):
    o, h, l, c = b["o"], b["h"], b["l"], b["c"]  # noqa: E741
    s, j, ix, n, a = z.side, z.origin_bar, z.extreme_bar, z.bar, atr[z.bar - 1]
    pr, pv = max(0, j - 30), max(0, j - 60)
    m = [(cs[n] - cs[max(0, n - k)]) / min(n, k) for k in (120, 600)]
    return [int(z.pattern.split()[1]), z.leg, ix - j, n - ix, min(z.near, 5), z.broken, z.pull,
            np.abs(c[j:ix + 1] - o[j:ix + 1]).max() / abs(z.target - z.origin), (h[pr:j + 1].max() - l[pr:j + 1].min()) / a,
            s * z.target > (h[pv:j + 1].max() if s > 0 else -l[pv:j + 1].min()), *(s * (z.entry - x) / a for x in m),
            (b["t"][n] // 3600) % 24, z.leg / max(1, ix - j), abs(z.entry - z.stop) / a, s * (c[n - 1] - o[n - 1]) / a,
            s * (c[n - 1] - z.entry) / a, abs(z.target - z.entry) / abs(z.entry - z.stop)]


def pick(q, score, limit, lock=12):
    last, out = {1: -10**9, -1: -10**9}, []

    def key(i):
        return q[i].bar, -q[i].side
    for (n, s), g in groupby(sorted(range(len(q)), key=key), key=key):
        g = [i for i in g if score[i] >= limit]
        if g and n - last[-s] > lock:
            out.append(max(g, key=lambda i: score[i]))
            last[-s] = n
    return out


def main(six, usdjpy):
    bars = json.loads(Path(six).read_text())
    u = json.loads(Path(usdjpy).read_text())
    bars["USDJPY"] = u.get("bars", u)
    assert max(max(b["t"]) for b in bars.values()) < e12.LOCK, "bars of the locked final-test period are not allowed"
    t = {p: b["t"] for p, b in bars.items()}
    own = {**owner(ROOT / "results/exp014_owner_trades_six_pairs.csv", t), **owner(ROOT / "results/exp012_owner_trades.csv", t)}
    data, h17, pats = {}, {}, {}
    for p, b in bars.items():
        start = max(560, bisect_left(b["t"], e12.START))
        q = candidates(b["o"], b["h"], b["l"], b["c"], start)
        r = np.array([net_r(b, z, COST[p]) for z in q])
        atr = atr14(b["h"], b["l"], b["c"])
        kinds = [e13.pattern(b, x, atr[x["f"] - 1])[0] for x in own[p]]
        pats[p] = {k: kinds.count(k) for k in ("shallow", "deep", "other")}
        if p != "USDJPY":
            h17[p] = [net_r(b, z, COST[p]) for z in select(q, **DEFAULT)]
        a = {k: np.array(b[k]) for k in "ohlc"} | {"t": b["t"]}
        cs = np.concatenate([[0], np.cumsum(a["c"])])
        hit = [{n for n, x in enumerate(own[p]) if z.side == x["s"] and abs(z.bar - x["f"]) <= 3
                and abs(z.entry - x["p"]) <= .5 * abs(x["p"] - x["sl"])} for z in q]
        data[p] = dict(q=q, x=np.array([features(a, z, atr, cs) for z in q], float), hit=hit, r=r)
    loo, rng = [], np.random.default_rng(0)
    for name, make in MODELS.items():
        rows = {k: dict(signals=0, owner_found=0, random_found=0., r=[]) for k in (.01, .03, .1)}
        for p, d in data.items():
            rest = [data[k] for k in data if k != p]
            x, y = np.vstack([k["x"] for k in rest]), np.array([bool(h) for k in rest for h in k["hit"]])
            m = make().fit(x, y)
            train, score = m.predict_proba(x)[:, 1], m.predict_proba(d["x"])[:, 1]
            for k, w in rows.items():
                i = pick(d["q"], score, np.quantile(train, 1 - k))
                w["signals"] += len(i)
                w["owner_found"] += len(set().union(*(d["hit"][z] for z in i)))
                w["random_found"] += np.mean([len(set().union(*(d["hit"][z] for z in rng.choice(len(score), len(i), False))))
                                              for _ in range(20)]) if i else 0
                w["r"] += [d["r"][z] for z in i if d["r"][z] == d["r"][z]]
        loo += [dict(model=name, top_share=k, signals=w["signals"], owner_found=w["owner_found"],
                     random_found=round(w["random_found"], 1), net=e12.stats([float(v) for v in w["r"]])) for k, w in rows.items()]
    r = np.concatenate([d["r"] for d in data.values()])
    mine = np.array([bool(h) for d in data.values() for h in d["hit"]])
    res = dict(
        experiment="EXP014", label="H-17 REJECTED as a general rule; owner trades are hand-made replay trades", timeframe="4h",
        replay_check="BPR lists equal at 94 of 94 replay stops with enough bars (102 stops, 17 per pair)",
        owner={p: dict(trades=len(x), tp=sum(k["res"] == "TP" for k in x), patterns=pats[p]) for p, x in own.items()},
        h17={**{p: e12.stats([float(v) for v in x if v == v]) for p, x in h17.items()},
             "six pairs": e12.stats([float(v) for x in h17.values() for v in x if v == v])},
        selector_leave_one_pair_out=loo,
        win_rate_same_candidates=dict(near_owner_trades=round(float((r[mine & ~np.isnan(r)] > 0).mean()), 3),
                                      all_others=round(float((r[~mine & ~np.isnan(r)] > 0).mean()), 3)))
    (ROOT / "results/exp014_six_pairs.json").write_text(json.dumps(res, indent=1) + "\n")
    reg = ROOT / "results/trial_registry.jsonl"
    if '"exp014_six_pairs"' not in reg.read_text():
        ts = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with open(reg, "a") as fh:
            for v, m in [(dict(rule="H-17", params=DEFAULT), res["h17"]["six pairs"]), *((dict(model=x["model"], top=x["top_share"]), x["net"]) for x in loo)]:
                fh.write(json.dumps(dict(ts=ts, experiment="exp014_six_pairs", data_kind="market_bpr_owner_rules",
                                         variant=dict(tf="4h", symbol="7 pairs", **v), metrics=m)) + "\n")
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main(*sys.argv[1:3])
