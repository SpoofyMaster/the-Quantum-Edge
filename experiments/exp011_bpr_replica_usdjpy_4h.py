"""EXP011: the owner's BPR reversal rules (BprFvgEA v11, REVERSAL) on OANDA:USDJPY 4H, 2020-01-01 .. 2023-12-31.

Purpose: a deterministic list of the entries the written rules give, to compare with the owner's replay trades, and a
trade-by-trade parity check of pine/bpr_reversal_replica.pine (TradingView) against the MQL5 detector (compiled through
tools/mql5_cpp_harness). It is NOT an edge test: no significance or profitability claim is made.

Deviation from CLAUDE.md, on purpose: no 120-minute time stop (one 4H candle is already longer; the owner's replay
trades are 4H trades). Limits, stops and targets are at chart prices; cost_r gives spread + commission + slippage.

Usage: python experiments/exp011_bpr_replica_usdjpy_4h.py <bars.json>
bars.json = the "bars" columns object {t,o,h,l,c} of the TradingView MCP get-ohlcv (not committed: vendor data).
"""
import csv
import json
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HARNESS = ROOT / "tools/mql5_cpp_harness"
INC = ROOT / "mql5/BprFvgEA/include"
DEV_END = datetime(2024, 1, 1, tzinfo=timezone.utc).timestamp()
ARGS = ("setup_type=1 anticipate=1 t1_wait=0 rev_fvg=0 rev_rej_c=2 rev_body_box=1 use_session=0 tick_size=0.001 digits=3 "
        "sp=0 max_cost_r=0 max_setups=5 fills=1 closes=1 same_bar_sl=1 ext=1 hold_bars=1000000 stop_buffer_ticks=10 "
        "bar_sec=14400").split()
COST = 0.008 + 0.007 * 1.1 + 0.002  # JPY per USD: 0.8 pip spread + ~7 USD per lot round trip + 2 ticks (UNVERIFIED)


def build(d: Path) -> Path:
    sys.path.insert(0, str(HARNESS))
    from mq5_to_cpp import transform_pure
    src = [(INC / f).read_text(encoding="utf-8") for f in ("BfDefines.mqh", "BfEngine.mqh", "BfDetector.mqh")]
    (d / "bf_pure.cpp").write_text(transform_pure(src))
    for f in ("shim.h", "bk_main.cpp"):
        shutil.copy(HARNESS / f, d / f)
    subprocess.run(["g++", "-std=c++17", "-O1", "-w", "-o", str(d / "bk"), str(d / "bk_main.cpp")], check=True)
    return d / "bk"


def main(path: str) -> None:
    b = json.loads(Path(path).read_text())
    assert max(b["t"]) < DEV_END, "bars after the development period are not allowed here"

    def iso(n):
        return datetime.fromtimestamp(b["t"][n], timezone.utc).strftime("%Y-%m-%d %H:%M")

    with tempfile.TemporaryDirectory() as td:
        d = Path(td)
        exe = build(d)
        (d / "bars.txt").write_text("".join(f"{o!r} {h!r} {lo!r} {c!r}\n" for o, h, lo, c in
                                            zip(b["o"], b["h"], b["l"], b["c"])))
        out = [subprocess.run([str(exe), str(d / "bars.txt"), *ARGS], capture_output=True, text=True, check=True).stdout
               for _ in range(2)]
    assert out[0] == out[1], "not deterministic"
    recs = [json.loads(x) for x in out[0].splitlines() if x.startswith("{")]
    ctx, trades = {}, {}
    for r in recs:
        c = ctx.setdefault(r["id"], {"touches": [], "c": 0})
        if r["ev"] in ("ARMED", "TOUCH", "CONFIRM", "BREAKOUT"):
            c["box"] = [r["zb"], r["zt"]]
            if r["ev"] == "ARMED":
                c["bpr"], c["bpr_dir"] = iso(r["n"]), "bullish" if r["zdir"] > 0 else "bearish"
            elif r["ev"] == "TOUCH":
                c["touches"].append(iso(r["n"]))
            else:
                c[r["ev"].lower()] = iso(r["n"])
        elif r["ev"] == "H_FILL":
            c["filled"] = True
            trades[(r["id"], r["k"])] = dict(
                order=f"{'B' if r['dir'] > 0 else 'S'}{r['id']}-{r['k']}", fib={1: 50.0, 2: 61.8, 3: 71.0}[r["k"]],
                side="BUY" if r["dir"] > 0 else "SELL", entry_t=iso(r["n"]), entry=r["P"], sl=round(r["SL"], 3),
                tp=round(r["TP"], 3), cost_r=round(COST / abs(r["P"] - r["SL"]), 3), _n=r["n"])
        elif r["ev"] == "H_CLOSE":
            trades[(r["id"], r["k"])].update(exit_t=iso(r["n"]), exit=round(r["P"], 3), result=r["reason"], _x=r["n"])
    tv = {r["order"]: r for r in csv.DictReader(open(ROOT / "results/exp011_tradingview_trades.csv"))}
    mine = {t["order"]: t for t in trades.values()}
    diff = [f"only in reference: {k}" for k in mine.keys() - tv.keys()]
    diff += [f"only on TradingView: {k}" for k in tv.keys() - mine.keys()]
    for k in mine.keys() & tv.keys():
        m, v = mine[k], tv[k]
        a = (b["t"][m["_n"]], round(m["entry"], 3), b["t"][m["_x"]], m["exit"])
        z = (int(v["entry_t"]), float(v["entry"]), int(v["exit_t"]), float(v["exit"]))
        if a != z:
            diff.append(f"{k}: reference {a} TradingView {z}")
    setups = []
    for i, c in ctx.items():
        if c.get("filled"):
            tr = [{k: v for k, v in t.items() if k[0] != "_"} for (j, _), t in sorted(trades.items()) if j == i]
            setups.append(dict(id=i, bpr=c["bpr"], bpr_dir=c["bpr_dir"], box=c["box"], touches=c["touches"],
                               breakout=c["breakout"], confirm=c["confirm"], trades=tr))
    setups.sort(key=lambda s: s["trades"][0]["entry_t"])
    res = dict(experiment="EXP011", label="HYPOTHESIS (H-15); replication run, not an edge test", symbol="OANDA:USDJPY",
               timeframe="4h", first_bar_utc=iso(0), last_bar_utc=iso(-1), bars=len(b["t"]), args=ARGS,
               bprs=sum(r["ev"] == "ARMED" for r in recs), confirmed=sum(r["ev"] == "CONFIRM" for r in recs),
               setups_traded=len(setups), entries=len(trades),
               tp=sum(t["result"] == "TP" for t in trades.values()), sl=sum(t["result"] == "SL" for t in trades.values()),
               deterministic_two_runs=True,
               tradingview_parity=dict(trades=len(tv), differences=sorted(diff)),
               setups=setups)
    (ROOT / "results/exp011_bpr_replica_usdjpy_4h.json").write_text(json.dumps(res, indent=1) + "\n")
    with open(ROOT / "results/exp011_entries_usdjpy_4h.csv", "w", newline="") as f:
        cols = ["order", "side", "fib", "entry_t", "entry", "sl", "tp", "exit_t", "exit", "result", "cost_r"]
        w = csv.DictWriter(f, ["bpr", "bpr_dir", "box_bottom", "box_top", "T1", "T2", "confirm", *cols, "your_trade"])
        w.writeheader()
        for s in setups:
            for t in s["trades"]:
                w.writerow(dict(bpr=s["bpr"], bpr_dir=s["bpr_dir"], box_bottom=s["box"][0], box_top=s["box"][1],
                                T1=s["touches"][0], T2=(s["touches"] + [""])[1], confirm=s["confirm"],
                                **{k: t[k] for k in cols}, your_trade=""))
    print({k: v for k, v in res.items() if k not in ("setups", "args")})


if __name__ == "__main__":
    main(sys.argv[1])
