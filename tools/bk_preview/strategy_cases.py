"""Illustrated trade cases of the BprFvgEA v11 strategy (reversal and continuation), checked against the EA's detector.

Every case is a bar sequence after the same LuxAlgo BPR formation (PREFIX): the BPR box is [40, 50] and price is above
it (tested from above). `mirror()` gives the tapped-from-below image (price -> 100 - price, box [50, 60]).

    python3 tools/bk_preview/strategy_cases.py check   # runs every case through tools/mql5_cpp_harness (needs g++)
    python3 tools/bk_preview/strategy_cases.py draw    # writes research/indicators/preview/strategy_cases/*.html

The drawings are teaching charts with made-up prices, not market data. `check` prints the detector's records of the
tracked setup, so each caption can be compared with what the EA code does.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HARNESS = ROOT / "tools" / "mql5_cpp_harness"
INC = ROOT / "mql5" / "BprFvgEA" / "include"
OUT = ROOT / "research" / "indicators" / "preview" / "strategy_cases"

QUIET = [(60.0, 60.6, 59.9, 60.5), (60.5, 60.6, 59.9, 60.0)] * 3          # 6 bars: body history for the SMA(5)
FORM = [
    (60.0, 62.0, 56.0, 57.0),   # F0  its low 56 = top of the bearish FVG
    (57.0, 58.0, 41.0, 42.0),   # F1  bearish displacement
    (39.0, 40.0, 33.0, 37.0),   # F2  bearish FVG [40, 56]
    (37.0, 38.0, 30.0, 31.0),   # F3
    (31.0, 50.0, 30.0, 49.0),   # F4  bullish displacement
    (51.0, 58.0, 50.0, 56.0),   # F5  bullish FVG [38, 50] -> BPR [40, 50], price above it
    (56.0, 62.5, 55.5, 62.0),   # F6
]
PREFIX = QUIET + FORM
ARM = len(QUIET) + 5            # bar index where the tracked setup is ARMED
START = len(PREFIX)             # bar index of a case's candle 0
BOX = (40.0, 50.0)

REV = dict(setup_type=1, anticipate=1, t1_wait=0, rev_fvg=0, rev_rej_c=2, rev_body_box=1, max_setups=5)
CONT = dict(setup_type=0, anticipate=1, t1_wait=0, max_setups=5)

LEAD = [(62.0, 63.0, 55.0, 56.0)]   # candle 0 of most cases: the drop toward the box

# Each case: candles (o, h, l, c) from START, the EA parameters, and what the detector must record for the setup.
CASES: dict[str, dict] = {}

CASES["rev_sell"] = dict(params=REV, bars=LEAD + [
    (56.0, 57.0, 46.0, 50.0),   # 1 T1: wick 46 in the box, body 56-50 above / on it -> reversal level 46
    (50.0, 55.0, 49.0, 54.0),   # 2 C1 green, closes above the box: rejection
    (54.0, 58.0, 53.0, 57.0),   # 3 C2 green
    (57.0, 59.0, 54.0, 55.0),   # 4 top of the bounce 59 = 100 %
    (55.0, 56.0, 51.0, 52.0),   # 5
    (52.0, 53.0, 41.0, 44.0),   # 6 breakout: close 44 below the level 46
    (44.0, 45.0, 36.0, 38.0),   # 7 2nd close below 46: confirmed, SELL limits at 50 / 61.8 / 71 %
    (38.0, 43.0, 37.0, 42.0),   # 8
    (42.0, 51.0, 41.0, 49.0),   # 9 pullback fills 50 % (47.5) and 61.8 % (50.21)
    (49.0, 50.0, 40.0, 41.0),   # 10
    (41.0, 42.0, 35.0, 36.0),   # 11 low 35 reaches the target 36 (0 %)
])

CASES["rev_t2"] = dict(params=REV, bars=[
    (62.0, 63.0, 55.0, 56.0),
    (56.0, 57.0, 47.0, 49.0),   # 1 T1 wick 47
    (49.0, 55.0, 48.0, 54.0),   # 2 C1 green, rejection
    (54.0, 57.0, 51.0, 52.0),   # 3
    (52.0, 53.0, 43.0, 48.0),   # 4 T2 wick 43, deeper: the level becomes 43
    (48.0, 53.0, 47.0, 52.0),   # 5 C2 green, rejection
    (52.0, 56.0, 51.0, 55.0),   # 6 top of the bounce 56 = 100 %
    (55.0, 56.0, 51.0, 52.0),   # 7
    (52.0, 53.0, 40.5, 41.0),   # 8 breakout: close 41 below 43
    (41.0, 42.0, 35.0, 37.0),   # 9 confirmed: SELL limits
    (37.0, 49.0, 36.0, 47.0),   # 10 fills 50 % (45.5) and 61.8 % (47.62)
    (47.0, 48.0, 38.0, 39.0),
    (39.0, 40.0, 34.0, 35.0),   # 12 target 35
])

CASES["early_tap"] = dict(params=REV, bars=LEAD + [
    (56.0, 57.0, 46.0, 50.0),   # 1 T1, level 46
    (50.0, 54.0, 49.0, 53.0),   # 2 C1, rejection
    (53.0, 54.0, 43.0, 44.0),   # 3 early tap: closes below 46 after only 1 green candle -> count back to 0
    (44.0, 49.0, 43.0, 48.0),   # 4 new C1
    (48.0, 53.0, 47.0, 52.0),   # 5 new C2, rejection
    (52.0, 55.0, 51.0, 54.0),   # 6 top 55 = 100 %
    (54.0, 55.0, 44.0, 45.0),   # 7 breakout: close 45 below 46
    (45.0, 46.0, 38.0, 39.0),   # 8 confirmed: SELL limits
])

CASES["break_fail"] = dict(params=REV, bars=LEAD + [
    (56.0, 57.0, 46.0, 50.0),   # 1 T1, level 46
    (50.0, 54.0, 49.0, 53.0),   # 2 C1, rejection
    (53.0, 57.0, 52.0, 56.0),   # 3 C2
    (56.0, 57.0, 51.0, 52.0),   # 4
    (52.0, 53.0, 42.0, 44.0),   # 5 breakout: close 44 below 46
    (44.0, 52.0, 43.0, 49.0),   # 6 closes back above 46: breakout failed, the setup waits again
    (49.0, 53.0, 48.0, 52.0),   # 7
])

CASES["reanchor"] = dict(params=REV, bars=CASES["rev_sell"]["bars"][:8] + [
    (38.0, 40.0, 32.0, 34.0),   # 8 new low 32 before any fill: the limits move (100 % 59, 0 % 32)
    (34.0, 47.0, 33.0, 46.0),   # 9 fills 50 % (45.5)
    (46.0, 47.0, 38.0, 39.0),
    (39.0, 40.0, 31.0, 32.0),   # 11 target 32
])

CASES["stop_loss"] = dict(params=REV, bars=CASES["rev_sell"]["bars"][:8] + [
    (38.0, 44.0, 37.0, 43.0),   # 8
    (43.0, 53.0, 42.0, 52.0),   # 9 fills 50 %, 61.8 % and 71 % (52.33)
    (52.0, 61.0, 51.0, 60.0),   # 10 high 61 above the stop (59 + 10 ticks + spread): stop loss
])

CASES["t1_body_ok"] = dict(params=REV, bars=LEAD + [
    (56.0, 57.0, 37.0, 45.0),   # 1 T1: wick below the box, body 56-45 in it: allowed
    (45.0, 52.0, 44.0, 51.0),   # 2 C1, rejection
    (51.0, 55.0, 50.5, 54.0),   # 3 C2
    (54.0, 56.0, 50.5, 51.0),   # 4 top 56
    (51.0, 52.0, 35.0, 36.0),   # 5 breakout: close 36 below 37
    (36.0, 37.0, 30.0, 31.0),   # 6 confirmed: SELL limits
])

CASES["t1_body_out"] = dict(params=REV, bars=LEAD + [
    (56.0, 57.0, 37.0, 38.0),   # 1 T1: close 38 below the box bottom 40 -> NO TRADE
    (38.0, 46.0, 37.0, 45.0),
    (45.0, 52.0, 44.0, 51.0),
    (51.0, 52.0, 35.0, 36.0),
    (36.0, 37.0, 30.0, 31.0),
])

CASES["c2_body_out"] = dict(params=REV, bars=LEAD + [
    (56.0, 57.0, 41.0, 47.0),   # 1 T1, level 41
    (47.0, 50.0, 44.0, 49.0),   # 2 C1 green, body in the box
    (49.0, 50.0, 42.0, 43.0),   # 3
    (39.0, 44.0, 38.5, 43.0),   # 4 C2 green after a gap: body 39-43, open 39 below the box -> NO TRADE
    (43.0, 46.0, 42.0, 45.0),
    (45.0, 46.0, 36.0, 37.0),
    (37.0, 38.0, 32.0, 33.0),
])

CASES["cont_buy"] = dict(params=CONT, bars=LEAD + [
    (56.0, 57.0, 45.0, 48.0),   # 1 T1 (touch candle), leg origin = its low 45
    (48.0, 53.0, 47.0, 52.0),   # 2 same touch: breakout level = its high 53
    (52.0, 59.2, 51.8, 59.0),   # 3 breakout: no touch, close 59 above 53 (a bullish displacement candle)
    (59.0, 63.0, 58.0, 62.0),   # 4 2nd close above 53 + a bullish FVG (58 > 53): BUY limits (0 % = 45, 100 % = 63)
    (62.0, 63.0, 57.0, 58.0),   # 5
    (58.0, 59.0, 51.0, 53.0),   # 6 fills 50 % (54) and 61.8 % (51.88)
    (53.0, 59.0, 52.0, 58.0),
    (58.0, 64.0, 57.0, 63.0),   # 8 target 63
])

CASES["cont_broken"] = dict(params=CONT, bars=LEAD + [
    (56.0, 57.0, 45.0, 48.0),   # 1 T1
    (48.0, 49.0, 38.0, 39.0),   # 2 wick below the box bottom 40: the BPR is broken, the continuation setup ends
    (39.0, 42.0, 36.0, 37.0),
])


def mirror(bars, k: float = 100.0):
    return [(k - o, k - l, k - h, k - c) for (o, h, l, c) in bars]


def valid(bars):
    for i, (o, h, l, c) in enumerate(bars):  # noqa: E741
        assert l <= min(o, c) and max(o, c) <= h, (i, (o, h, l, c))
    return bars


def build(tmp: Path) -> Path:
    sys.path.insert(0, str(HARNESS))
    from mq5_to_cpp import transform_pure  # noqa: PLC0415
    sys.path.pop(0)
    src = [(INC / f).read_text(encoding="utf-8") for f in ("BfDefines.mqh", "BfEngine.mqh", "BfDetector.mqh")]
    (tmp / "bf_pure.cpp").write_text(transform_pure(src))
    shutil.copy(HARNESS / "shim.h", tmp / "shim.h")
    shutil.copy(HARNESS / "bk_main.cpp", tmp / "bk_main.cpp")
    exe = tmp / "bk_harness"
    r = subprocess.run(["g++", "-std=c++17", "-O1", "-w", "-o", str(exe), str(tmp / "bk_main.cpp")],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-3000:]
    return exe


def run(exe: Path, tmp: Path, case: dict, below: bool = False) -> list[dict]:
    bars = valid(PREFIX + case["bars"])
    if below:
        bars = mirror(bars)
    f = tmp / "bars.txt"
    f.write_text("".join(f"{o!r} {h!r} {l!r} {c!r}\n" for (o, h, l, c) in bars))  # noqa: E741
    args = [f"{k}={v}" for k, v in case["params"].items()] + ["ext=1", "fills=1", "hold_bars=50", "sp=0.02"]
    r = subprocess.run([str(exe), str(f), *args], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    recs = [json.loads(x) for x in r.stdout.splitlines() if x.startswith("{")]
    kind = 1 if case["params"]["setup_type"] == 1 else 0
    sid = next(x["id"] for x in recs if x["ev"] == "ARMED" and x["n"] == ARM and x.get("kind") == kind)
    return [x for x in recs if x["id"] == sid]


def show(recs: list[dict]) -> list[str]:
    out = []
    for x in recs:
        n = x["n"] - START
        s = f"c{n:>2} {x['ev']}"
        if x["ev"] in ("TOUCH",):
            s += f" T{x['k']}"
        if x["ev"] in ("PLACE_LIMIT", "H_FILL"):
            s += f" L{x['k']} P={x['P']:.2f} SL={x['SL']:.2f} TP={x['TP']:.2f}"
        if x["ev"] == "CONFIRM":
            s += f" O={x['O']} X={x['X']}"
        if x.get("reason"):
            s += f" {x['reason']}"
        if x.get("bo"):
            s += f" bodyOut={x['bo']}"
        out.append(s)
    return out


def check() -> dict:
    tmp = Path(tempfile.mkdtemp())
    exe = build(tmp)
    res = {}
    for name, case in CASES.items():
        a = show(run(exe, tmp, case))
        b = show(run(exe, tmp, case, below=True))
        res[name] = a
        same = [s.split()[:3] for s in a] == [s.split()[:3] for s in b]
        print(f"== {name}  (tapped from below gives the same records: {same})")
        for s in a:
            print("   ", s)
    return res


if __name__ == "__main__":
    if sys.argv[1:] == ["check"]:
        check()
    else:
        import draw_strategy_cases  # noqa: F401,PLC0415
