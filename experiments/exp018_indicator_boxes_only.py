"""EXP018: v11 trading a BPR only while ICT Concepts [LuxAlgo] still draws it (owner's request, 2026-12-26).

`visible` is the indicator's "# Visible FVG's". A setup that is not confirmed yet ends when the indicator removes its box.
Usage: python experiments/exp018_indicator_boxes_only.py bars_4h.json   (vendor bars, not in the repository)
Four new variants, all counted in the registry. Costs are UNVERIFIED estimates; one R per setup, split over its entries.
"""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "experiments")]
import exp012_owner_trades_replay as e12  # noqa: E402
import exp014_six_pairs as e14  # noqa: E402
from exp016_silver_example import same  # noqa: E402
from qe.strategies.bpr_v11 import backtest  # noqa: E402

# read on TradingView, version 3.0 of pine/bpr_v11_strategy.pine: setups, entries, TP, SL, R
PINE = {
    "from_2020_01_01": {"USDJPY": [91, 201, 99, 102, 8.4], "GBPAUD": [94, 223, 90, 133, -5.5], "NZDUSD": [102, 248, 90, 158, -13.6],
                        "GBPJPY": [76, 179, 57, 122, -17.1], "AUDUSD": [94, 227, 78, 149, -15.8], "USDCHF": [75, 169, 63, 106, -8.9],
                        "USDCAD": [76, 187, 63, 124, -13.6]},
    "from_first_python_bar": {"USDJPY": [91, 201, 99, 102, 8.4], "GBPAUD": [90, 212, 85, 127, -6.1], "NZDUSD": [98, 239, 84, 155, -15.4],
                              "GBPJPY": [76, 179, 57, 122, -17.1], "AUDUSD": [94, 227, 78, 149, -15.8],
                              "USDCHF": [70, 162, 58, 104, -10.5], "USDCAD": [71, 174, 59, 115, -12.4]},
    "note": "USDCAD has one setup more than Python (R6, three targets, +1.67R): its box uses an FVG older than the first Python bar.",
}
START = 1577836800  # 2020-01-01, as on TradingView
BOXES = dict(symbol="OANDA:USDJPY", timeframe="4h", compared="price edges, left edge, colour, style; right edge up to the forming candle",
             replay_dates=["2020-06-29", "2021-01-29", "2021-09-15", "2022-05-24", "2023-03-10", "2024-01-09", "2024-09-20", "2025-05-30"],
             indicator_boxes=[14, 13, 16, 6, 13, 9, 15, 15], found_in_strategy=[14, 13, 16, 6, 13, 9, 15, 15],
             extra_in_strategy_on_loaded_bars=0,
             note="Open boxes end one candle earlier in the strategy, and one had not turned dashed yet: it uses closed candles only.")


def main(path):
    bars = json.loads(Path(path).read_text())
    assert max(max(b["t"]) for b in bars.values()) < e12.LOCK, "bars of the locked final-test period are not allowed"
    t = {p: b["t"] for p, b in bars.items()}
    own = {**e14.owner(ROOT / "results/exp014_owner_trades_six_pairs.csv", t), **e14.owner(ROOT / "results/exp012_owner_trades.csv", t)}
    rows = []
    for visible in (None, 20, 10, 5, 2):
        found, every, pairs = 0, [], {}
        for p, b in bars.items():
            i = next(i for i, x in enumerate(b["t"]) if x >= START)
            j = p.endswith("JPY")
            tr, _ = backtest(*(b[k][i:] for k in "tohlc"), .001 if j else .00001, 3 if j else 5, e14.COST[p], clock=False, visible=visible)
            found += sum(any(same(y.side, y.bar + i, y.entry, x) for y in tr) for x in own[p])
            done = [x for x in tr if x.result != "OPEN"]
            pairs[p] = [len({x.setup for x in tr}), len(tr), sum(x.result == "TP" for x in tr), sum(x.result == "SL" for x in tr),
                        round(sum(x.net_r for x in done) / 3, 1)]
            every += [x.net_r for x in done]
        rows.append(dict(visible=visible, owner_found=found, total_r_per_setup=round(sum(every) / 3, 1), all=e12.stats(every), pairs=pairs))
    out = dict(experiment="EXP018", label="HYPOTHESIS, four variants; none is an edge claim", timeframe="4h", owner_trades=262,
               pairs_columns=["setups", "entries", "tp", "sl", "r_per_setup"], variants=rows, tradingview=PINE, boxes=BOXES)
    (ROOT / "results/exp018_indicator_boxes_only.json").write_text(json.dumps(out, indent=1) + "\n")
    reg = ROOT / "results/trial_registry.jsonl"
    if '"exp018_indicator_boxes_only"' not in reg.read_text():
        ts = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with open(reg, "a") as fh:
            for x in rows[1:]:
                fh.write(json.dumps(dict(ts=ts, experiment="exp018_indicator_boxes_only", data_kind="market_bpr_owner_rules",
                                         variant=dict(tf="4h", symbol="7 pairs", visible=x["visible"]), metrics=x["all"])) + "\n")
    for x in rows:
        print(x["visible"], x["owner_found"], x["total_r_per_setup"], x["all"], x["pairs"])


if __name__ == "__main__":
    main(sys.argv[1])
