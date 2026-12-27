"""The owner's v11 rules in Python: the cases of their images, parity with the MQL5 detector, causality, clock rules."""
import json
import random
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "experiments"), str(ROOT / "tests")]
import bk_scenarios as bk  # noqa: E402
import exp011_bpr_replica_usdjpy_4h as e11  # noqa: E402
from qe.strategies.bpr_v11 import Detector, backtest, entry_window, next_flat  # noqa: E402

V11 = bk.v11_sequences()
ALL = {f"{f.__name__}:{k}": v for f in (bk.scenarios, bk.v5_sequences, bk.v6_sequences, bk.v7_sequences, bk.v8_sequences,
                                        bk.v9_sequences, bk.v11_sequences) for k, v in f().items()}


def go(bars, step=14400, start=0, **kw):
    kw = dict(clock=False, daily=False, max_cost_r=0) | kw
    return backtest([start + i * step for i in range(len(bars))], *map(list, zip(*bars)), .01, 2, kw.pop("cost", 0), **kw)


def walk(n, seed, vol=.3):
    rng, p, out = random.Random(seed), 100.0, []
    for _ in range(n):
        o, p = p, round(p + rng.gauss(0, vol), 2)
        out.append((o, round(max(o, p) + abs(rng.gauss(0, vol / 4)), 2), round(min(o, p) - abs(rng.gauss(0, vol / 4)), 2), p))
    return out


def story(bars, kind="reversal", side=1):
    """(bar, event, reason) of the setup on the box that forms on bar 13."""
    det = go(bars)[1]
    ids = [e[1] for e in det.events if e[2] == "ARMED" and e[0] == 13 and e[3] == side]
    return [(e[0], e[2], e[5]) for e in det.events if e[1] == ids[0 if kind == "continuation" else 1]]


def test_valid_reversal_places_three_sell_limits_at_the_second_close():
    s = story(V11["t1_wick_out_ok"])                            # the T1 wick leaves the box, its body does not
    assert [x[:2] for x in s if x[1] == "PLACE_LIMIT"][:3] == [(23, "PLACE_LIMIT")] * 3
    assert (23, "CONFIRM", None) in s
    e = next(x for x in go(V11["t1_wick_out_ok"])[1].events if x[2] == "PLACE_LIMIT" and x[0] == 23)
    assert e[3] == -1 and e[8] < e[6] < e[7]                    # a sell: target below, stop above


@pytest.mark.parametrize("name, end", [("t1_body_out", 17), ("c1_body_out", 18), ("c2_body_out", 20), ("t2_body_out", 21),
                                       ("early_t2", 19)])
@pytest.mark.parametrize("side", [1, -1])
def test_a_body_out_of_the_box_is_no_trade(name, end, side):
    s = story(V11[name] if side > 0 else bk.mirror(V11[name]), side=side)
    assert s[-1] == (end, "DONE", "BROKEN") and not [x for x in s if x[1] == "PLACE_LIMIT"]


def test_continuation_needs_the_box_to_hold():
    s = story(bk.scenarios()["broken"], "continuation")
    assert s[-1][1:] == ("DONE", "BROKEN")
    assert any(e[2] == "PLACE_LIMIT" and e[3] == 1 for b in ALL.values() for e in go(b)[1].events)


@pytest.mark.skipif(shutil.which("g++") is None, reason="g++ not installed")
def test_records_equal_the_mql5_detector(tmp_path):
    exe = e11.build(tmp_path)
    cases = {**ALL, **{k + ":mirror": bk.mirror(v) for k, v in ALL.items()}, **{f"walk{i}": walk(2500, i) for i in range(4)}}
    orders = 0
    for name, bars in cases.items():
        (tmp_path / "b.txt").write_text("".join(" ".join(map(repr, map(float, b))) + "\n" for b in bars))
        out = subprocess.run([str(exe), str(tmp_path / "b.txt"), *("setup_type=2 anticipate=1 t1_wait=0 rev_fvg=0 rev_rej_c=2 "
                              "rev_body_box=1 use_session=0 sp=0 max_cost_r=0 max_setups=5 same_bar_sl=1 hold_bars=1000000 "
                              "tick_size=0.01 digits=2").split()], capture_output=True, text=True, check=True).stdout
        ref = [tuple(json.loads(x)[k] for k in ("n", "id", "ev", "dir", "k", "reason", "P", "SL", "TP"))
               for x in out.splitlines() if x[0] == "{"]
        assert go(bars)[1].events == ref, name
        orders += sum(r[2] == "PLACE_LIMIT" for r in ref)
    assert orders > 300


@pytest.mark.skipif(shutil.which("g++") is None, reason="g++ not installed")
def test_other_fibonacci_levels_equal_the_mql5_detector(tmp_path):
    exe, bars = e11.build(tmp_path), walk(2500, 7)
    (tmp_path / "b.txt").write_text("".join(" ".join(map(repr, map(float, b))) + "\n" for b in bars))
    out = subprocess.run([str(exe), str(tmp_path / "b.txt"), *("setup_type=2 anticipate=1 t1_wait=0 rev_fvg=0 rev_rej_c=2 rev_body_box=1 "
                          "use_session=0 sp=0 max_cost_r=0 max_setups=5 same_bar_sl=1 hold_bars=1000000 tick_size=0.01 digits=2 fib1=79 "
                          "fib2=0 fib3=0 stop_fib=107 target_fib=-19").split()], capture_output=True, text=True, check=True).stdout
    ref = [tuple(json.loads(x)[k] for k in ("n", "id", "ev", "dir", "k", "reason", "P", "SL", "TP"))
           for x in out.splitlines() if x[0] == "{"]
    assert sum(r[2] == "PLACE_LIMIT" for r in ref) > 10
    assert go(bars, fibs=(79.0,), stop_fib=107.0, target_fib=-19.0)[1].events == ref


def test_every_box_comes_from_two_overlapping_gaps():
    """box="overlap" keeps only the part both FVGs share; box="skip" drops the boxes LuxAlgo draws larger than that."""
    seen = {"luxalgo": {}, "overlap": {}, "skip": {}}
    for mode, out in seen.items():
        class Spy(Detector):
            def add(self, n, z):
                k = len(self.setups)
                super().add(n, z)
                u, d = self.engine.fvg_up[0].box, self.engine.fvg_dn[0].box
                assert max(u.bottom, d.bottom) < min(u.top, d.top)
                for s in self.setups[k:]:
                    out[n, s.zd, s.kind] = (tuple(sorted((s.zd * s.B, s.zd * s.T))), (max(u.bottom, d.bottom), min(u.top, d.top)))
        det = Spy(.01, 2, 0, box=mode)
        for n, b in enumerate(walk(2500, 11)):
            det.bar(n, *b)
    larger = {k for k, (box, both) in seen["luxalgo"].items() if box != both}
    assert larger and all(box == both for box, both in seen["overlap"].values())
    assert set(seen["skip"]) == set(seen["luxalgo"]) - larger


def test_decisions_do_not_depend_on_later_bars():
    bars = walk(1500, 9)
    full = go(bars)
    assert len(full[0]) > 20
    for n in range(200, 1500, 130):
        cut = go(bars[:n])
        # the executor reports a close on the next bar, with the number of the bar before it
        assert [e for e in cut[1].events if e[0] < n - 1] == [e for e in full[1].events if e[0] < n - 1]
        assert [x[:8] for x in cut[0]] == [x[:8] for x in full[0] if x.bar < n]


def ts(*a):
    return int(datetime(*a, tzinfo=timezone.utc).timestamp())


def test_session_follows_london_and_new_york_clocks():
    assert not entry_window(ts(2024, 1, 10, 7, 59)) and entry_window(ts(2024, 1, 10, 8))        # winter
    assert entry_window(ts(2024, 1, 10, 19, 44)) and not entry_window(ts(2024, 1, 10, 19, 45))
    assert entry_window(ts(2024, 7, 10, 7)) and not entry_window(ts(2024, 7, 10, 18, 45))       # summer
    assert not entry_window(ts(2024, 1, 13, 12))                                                # Saturday
    assert next_flat(ts(2024, 1, 10, 12)) == ts(2024, 1, 10, 21, 44)


def test_clock_rules_and_daily_budget_on_five_minute_bars():
    start, m5 = ts(2024, 1, 8), 300
    bars = walk(12000, 3, .05)
    trades, _ = go(bars, m5, start, clock=True, daily=True, cost=.02)
    assert len(trades) > 50 and any(x.result == "TIME" for x in trades)
    for x in trades:
        a = start + x.bar * m5
        assert entry_window(a) and (x.exit is None or start + x.exit_bar * m5 <= min(a + 7200, next_flat(a) + m5 - 1))
    loud, _ = go(bars, m5, start, clock=True, daily=True, cost=5)   # huge costs use up the daily budget
    assert len(loud) < len(go(bars, m5, start, clock=True, daily=False, cost=5)[0])


def test_saved_result():
    r = json.loads((ROOT / "results/exp015_v11_agent.json").read_text())
    assert sum(r["owner_trades"]["why"].values()) == r["owner_trades"]["n"] == 262
    assert r["owner_trades"]["why"]["taken"] == r["v11"]["ALL"]["owner_found"]


def test_a_box_the_indicator_no_longer_draws_ends_its_setups():
    bars = walk(6000, 7)
    det = go(bars, visible=2)[1]
    gone = [e for e in det.events if e[5] == "NOT_DRAWN"]
    assert gone and not [e for e in go(bars)[1].events if e[5] == "NOT_DRAWN"]
    confirmed = {e[1]: e[0] for e in det.events if e[2] == "CONFIRM"}
    assert not [e for e in gone if e[1] in confirmed]           # only setups that are not confirmed yet
    cut = go(bars[:3000], visible=2)[1].events                  # causal: later bars change nothing earlier
    assert cut == [e for e in det.events if e[0] < 3000]


def retests(bars, **kw):
    """Every candle that opens a T1 or T2, as (red in the frame "tapped from above", setup, bar)."""
    det = go(bars, **kw)[1]
    zd = {e[1]: e[3] for e in det.events if e[2] == "ARMED"}
    return [(zd[e[1]] * (bars[e[0]][3] - bars[e[0]][0]) < 0, e[1], e[0]) for e in det.events if e[2] == "TOUCH"]


def test_colour_rule_only_counts_retests_that_close_towards_the_box():
    """Owner, 2026-12-27: T1 / T2 are red on a box tested from above, green on one tested from below."""
    bars = walk(6000, 21)
    assert not all(x[0] for x in retests(bars))                 # without the rule there are wrong candles
    got = retests(bars, colour=True)
    assert len(got) > 50 and all(x[0] for x in got)


def test_colour_rule_waits_for_the_next_candle_and_is_causal():
    bars = walk(6000, 21)
    first = {}
    for ok, sid, n in retests(bars):
        first.setdefault(sid, (ok, n))
    later = {}
    for _, sid, n in retests(bars, colour=True):
        later.setdefault(sid, n)
    assert any(not ok and later.get(sid, -1) > n for sid, (ok, n) in first.items())     # a later candle became T1
    assert all(later[sid] == n for sid, (ok, n) in first.items() if ok)                 # a right first tap stays T1
    full, cut = go(bars, colour=True)[1].events, go(bars[:3000], colour=True)[1].events
    assert cut == [e for e in full if e[0] < 3000]


def test_colour_rule_keeps_the_body_rule():
    """A green candle that opens below the box still ends the reversal."""
    det = Detector(.01, 2, 0, colour=True)
    for n, b in enumerate(bk.prefix() + [bk.bar(97.8, 99.5, 97.7, 99.0)]):
        det.bar(n, *b)
    assert [e[5] for e in det.events if e[0] == 14 and e[2] == "DONE"] == ["BROKEN", "BROKEN"]
