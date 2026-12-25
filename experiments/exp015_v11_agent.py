"""EXP015: the owner's written rules (v11, both setups) on seven OANDA pairs, 4H, against the owner's 262 replay trades.

qe/strategies/bpr_v11.py is a port of the MQL5 detector; the two are compared record by record here. The rules were fixed
before this run. The switches in "one_rule_off" only show which rule blocks owner trades; none is proposed as a strategy.
The session, 16:44 and 120 minute rules are written for M1. On 4H they are off ("clock": false) in the main run, because
one candle is longer than the limit; the run with them on is reported too. Costs are UNVERIFIED estimates.
Trades and bars from 2025-07-01 on are not used.

Usage: python experiments/exp015_v11_agent.py <seven_pairs_4h_bars.json>
"""
import csv
import json
import random
import subprocess
import sys
import tempfile
from bisect import bisect_left
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean, median

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "experiments")]
import exp011_bpr_replica_usdjpy_4h as e11  # noqa: E402
import exp012_owner_trades_replay as e12  # noqa: E402
import exp014_six_pairs as e14  # noqa: E402
from qe.strategies.bpr_v11 import backtest  # noqa: E402

ARGS = dict(setup_type=2, anticipate=1, t1_wait=0, rev_fvg=0, rev_rej_c=2, rev_body_box=1, use_session=0, sp=0,
            slippage_ticks=0, max_cost_r=.3, max_setups=5, fills=1, same_bar_sl=1, hold_bars=10**6, stop_buffer_ticks=10,
            bar_sec=14400)
OFF = dict(body_rule=dict(rev_body_box=0), two_green_candles=dict(rev_rej_c=0), second_close=dict(confirm_closes=1),
           continuation_fvg=dict(fvg_rule=2), sixty_candle_limit=dict(leg_expiry_bars=100000))


def same(side, bar, price, x):
    return side == x["s"] and abs(bar - x["f"]) <= 3 and abs(price - x["p"]) <= .5 * abs(x["p"] - x["sl"])


def main(path):
    bars = json.loads(Path(path).read_text())
    assert max(max(b["t"]) for b in bars.values()) < e12.LOCK, "bars of the locked final-test period are not allowed"
    t = {p: b["t"] for p, b in bars.items()}
    own = {**e14.owner(ROOT / "results/exp014_owner_trades_six_pairs.csv", t), **e14.owner(ROOT / "results/exp012_owner_trades.csv", t)}
    total = sum(map(len, own.values()))
    main_run, clock_run, dead, parity = {}, {}, {}, 0
    off = {k: dict(owner_found=0, entries=0) for k in OFF}
    with tempfile.TemporaryDirectory() as td:
        exe = e11.build(Path(td))
        for p, b in bars.items():
            j = p.endswith("JPY")
            tick, digits = (.001, 3) if j else (.00001, 5)
            f = Path(td) / "bars.txt"
            f.write_text("".join(f"{o!r} {h!r} {lo!r} {c!r}\n" for o, h, lo, c in zip(b["o"], b["h"], b["l"], b["c"])))

            def mql5(**kv):
                a = ARGS | dict(tick_size=tick, digits=digits, comm_price=e14.COST[p]) | kv
                out = subprocess.run([str(exe), str(f), *(f"{k}={v}" for k, v in a.items())], capture_output=True, text=True, check=True)
                return [json.loads(x) for x in out.stdout.splitlines() if x[0] == "{"]
            q = (b["t"], b["o"], b["h"], b["l"], b["c"], tick, digits, e14.COST[p])
            _, det = backtest(*q, clock=False, daily=False)
            recs = mql5(ext=1)
            dead[p] = [(r["n"], r["zb"], r["zt"], r["zdir"]) for r in recs
                       if r["ev"] == "DONE" and r["reason"] == "BROKEN" and r["kind"] == 1]
            ref = [tuple(r[k] for k in ("n", "id", "ev", "dir", "k", "reason", "P", "SL", "TP")) for r in recs if r["ev"][:2] != "H_"]
            assert ref == det.events, f"{p}: the port differs from the MQL5 detector"
            parity += len(ref)
            main_run[p] = backtest(*q, clock=False, trade_from=e12.START)
            clock_run[p] = backtest(*q, clock=True, trade_from=e12.START)
            i0 = bisect_left(b["t"], e12.START)
            for k, kv in OFF.items():
                fills = [r for r in mql5(**kv) if r["ev"] == "H_FILL" and r["n"] >= i0]
                off[k]["entries"] += len(fills)
                off[k]["owner_found"] += sum(any(same(r["dir"], r["n"], r["P"], x) for r in fills) for x in own[p])

    def summary(run):
        out = {}
        for p in [*run, "ALL"]:
            tr = [(k, x) for k in ([p] if p != "ALL" else run) for x in run[k][0]]
            mine = own.get(p) or [x for v in own.values() for x in v]
            found = sum(any(same(y.side, y.bar, y.entry, x) for y in run[k][0]) for k in ([p] if p != "ALL" else run) for x in own[k])
            out[p] = dict(setups=len({(k, x.setup) for k, x in tr}), owner_trades=len(mine), owner_found=found,
                          tp=sum(x.result == "TP" for _, x in tr), sl=sum(x.result == "SL" for _, x in tr),
                          time=sum(x.result == "TIME" for _, x in tr), entries=e12.stats([x.net_r for _, x in tr if x.result != "OPEN"]))
        return out
    res = summary(main_run)
    split = {n: e12.stats([x.net_r for p, (tr, _) in main_run.items() for x in tr if x.result != "OPEN" and
                           (t[p][x.bar] < e12.SPLIT) == (n == "2020-2023")]) for n in ("2020-2023", "2024-2025H1")}
    kinds = {k: e12.stats([x.net_r for tr, _ in main_run.values() for x in tr if x.result != "OPEN" and x.kind == k])
             for k in ("reversal", "continuation")}
    # chance level: the same signals moved in time, each at the same distance from the previous close
    rng, chance = random.Random(0), []
    for _ in range(200):
        hit = 0
        for p, (tr, _) in main_run.items():
            c = bars[p]["c"]
            i0 = bisect_left(t[p], e12.START)
            span, k = len(c) - i0, rng.randint(50, len(c) - i0 - 50)
            g = [(x.side, m, c[m - 1] + x.entry - c[x.bar - 1]) for x in tr for m in [i0 + (x.bar - i0 + k) % span]]
            hit += sum(any(same(*y, x) for y in g) for x in own[p])
        chance.append(hit)
    # why the owner's trades are taken or missed
    why, rows, matched = {}, [], []
    for p, (tr, det) in main_run.items():
        live = {}
        for n, i, ev, d, *_ in det.events:
            if ev == "PLACE_LIMIT":
                live.setdefault(i, [d, n + 1, 10**9])
            elif ev in ("DONE", "CLOSED") and i in live:
                live[i][2] = n
        for x in sorted(own[p], key=lambda x: x["f"]):
            m = min((y for y in tr if same(y.side, y.bar, y.entry, x)), key=lambda y: abs(y.entry - x["p"]), default=None)
            if m:
                w = "taken"
                matched.append((x["res"], m.result, abs(m.target - m.entry) / abs(m.entry - m.stop)))
            else:
                w = "setup there, other price" if any(d == x["s"] and a <= x["f"] <= z for d, a, z in live.values()) else "no v11 setup"
            why[w] = why.get(w, 0) + 1
            rows.append([p, "BUY" if x["s"] > 0 else "SELL", datetime.fromtimestamp(t[p][x["f"]], timezone.utc).strftime("%Y-%m-%d %H:%M"),
                         x["p"], x["sl"], x["tp"], x["res"], round(abs(x["tp"] - x["p"]) / abs(x["p"] - x["sl"]), 2), w,
                         *((m.entry, m.stop, m.target, m.result) if m else [""] * 4)])
    # entries on a box that the body rule had ruled out in the 120 candles before, in the direction of that break
    def retest(p, f, s, entry, stop):
        m = .5 * abs(entry - stop)
        return any(f - 120 <= n < f and zd == -s and zb - m <= entry <= zt + m for n, zb, zt, zd in dead[p])
    missed = [(p, x) for p, v in own.items() for x, w in zip(sorted(v, key=lambda x: x["f"]), [r[8] for r in rows if r[0] == p])
              if w != "taken"]
    moved = []
    for p, x in missed:
        c = bars[p]["c"]
        for m in (rng.randint(600, len(c) - 1) for _ in range(50)):
            e = c[m - 1] + x["p"] - c[x["f"] - 1]
            moved.append(retest(p, m, x["s"], e, e + x["sl"] - x["p"]))
    broken = dict(missed_trades=len(missed), on_a_ruled_out_box=sum(retest(p, x["f"], x["s"], x["p"], x["sl"]) for p, x in missed),
                  expected_by_chance=round(mean(moved) * len(missed), 1))
    rr = [r[7] for r in rows]
    hold = [(t[p][e12.outcome(bars[p], x["f"], x["s"], x["p"], x["sl"], x["tp"])[0]] - t[p][x["f"]]) / 3600 for p in own for x in own[p]]
    out = dict(experiment="EXP015", label="v11 rules as written: VERIFIED port; edge on 4H REJECTED", timeframe="4h",
               parity=dict(records_equal_to_mql5_detector=parity), v11=res, by_period=split, by_setup=kinds,
               v11_with_clock_rules=summary(clock_run)["ALL"],
               owner_trades=dict(n=total, why=why, found_by_chance=dict(mean=round(mean(chance), 1), max=max(chance)),
                                 reward_risk_median=median(rr), v11_max_reward_risk=2.45, above_v11_max=sum(r > 2.4483 for r in rr),
                                 holding_hours_median=median(hold), closed_within_the_entry_candle=sum(h == 0 for h in hold)),
               matched=dict(n=len(matched), owner_tp=sum(m[0] == "TP" for m in matched), agent_tp=sum(m[1] == "TP" for m in matched),
                            agent_reward_risk_median=round(median(m[2] for m in matched), 2)),
               retest_of_ruled_out_box=broken, one_rule_off=off)
    (ROOT / "results/exp015_v11_agent.json").write_text(json.dumps(out, indent=1) + "\n")
    with open(ROOT / "results/exp015_owner_vs_v11.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow("pair side entry_utc entry stop target result reward_risk v11 v11_entry v11_stop v11_target v11_result".split())
        w.writerows(rows)
    reg = ROOT / "results/trial_registry.jsonl"
    if '"exp015_v11_agent"' not in reg.read_text():
        ts = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with open(reg, "a") as fh:
            for v, m in [("v11 both setups", res["ALL"]["entries"]), ("v11 with clock rules", out["v11_with_clock_rules"]["entries"]),
                         *((f"diagnostic, {k} off", v) for k, v in off.items())]:
                fh.write(json.dumps(dict(ts=ts, experiment="exp015_v11_agent", data_kind="market_bpr_owner_rules",
                                         variant=dict(tf="4h", symbol="7 pairs", rule=v), metrics=m)) + "\n")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main(sys.argv[1])
