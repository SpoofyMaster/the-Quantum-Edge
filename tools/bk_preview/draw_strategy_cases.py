"""Draws the cases of strategy_cases.py as SVG charts on four HTML sheets (research/indicators/preview/strategy_cases).

Every mark that comes from the EA (T1 / T2, breakout, confirmation, the limits with their stop and target, fills,
moves, cancels, NO TRADE) is taken from the records of the EA's detector (tools/mql5_cpp_harness) for that case. Only
the C1 / C2 labels, the reversal level line and the captions are written by hand. Needs g++.
"""
from __future__ import annotations

import html
import tempfile
from pathlib import Path

import strategy_cases as sc

GREEN, RED, BLUE, GREY, ORANGE, PURPLE = "#089981", "#f23645", "#2962ff", "#787b86", "#ff9800", "#9c27b0"
W, H = 640, 400
L_PAD, R_PAD, T_PAD, B_PAD = 14, 150, 30, 26


def esc(s: str) -> str:
    return html.escape(s, quote=True)


class Chart:
    def __init__(self, bars, extra_y=()):
        self.bars = bars
        ys = [v for b in bars for v in (b[1], b[2])] + list(extra_y)
        lo, hi = min(ys), max(ys)
        pad = (hi - lo) * 0.10
        self.lo, self.hi = lo - pad, hi + pad
        self.step = (W - L_PAD - R_PAD) / (len(bars) + 0.5)
        self.parts: list[str] = []

    def x(self, i: float) -> float:
        return L_PAD + (i + 0.75) * self.step

    def y(self, p: float) -> float:
        return T_PAD + (self.hi - p) / (self.hi - self.lo) * (H - T_PAD - B_PAD)

    def box(self, top, bot, i0=-0.6, i1=None, col=GREEN, text="BPR", fill_op=0.16, dash=None, at_top=False):
        i1 = len(self.bars) - 0.4 if i1 is None else i1
        x0, x1 = self.x(i0), self.x(i1)
        d = f' stroke-dasharray="{dash}"' if dash else ""
        self.parts.append(f'<rect x="{x0:.1f}" y="{self.y(top):.1f}" width="{x1 - x0:.1f}" '
                          f'height="{self.y(bot) - self.y(top):.1f}" fill="{col}" fill-opacity="{fill_op}" '
                          f'stroke="{col}" stroke-opacity="0.7"{d}/>')
        if text:
            ty = self.y(top) + 13 if at_top else self.y(bot) - 4
            self.parts.append(f'<text x="{x0 + 4:.1f}" y="{ty:.1f}" font-size="11" fill="{col}" '
                              f'font-weight="bold">{esc(text)}</text>')

    def candles(self, faded_from=None):
        for i, (o, h, l, c) in enumerate(self.bars):  # noqa: E741
            col = GREEN if c >= o else RED
            op = 0.3 if faded_from is not None and i >= faded_from else 1.0
            x = self.x(i)
            bw = self.step * 0.6
            top, bot = self.y(max(o, c)), self.y(min(o, c))
            self.parts.append(f'<g opacity="{op}"><line x1="{x:.1f}" x2="{x:.1f}" y1="{self.y(h):.1f}" '
                              f'y2="{self.y(l):.1f}" stroke="{col}" stroke-width="1.4"/>'
                              f'<rect x="{x - bw / 2:.1f}" y="{top:.1f}" width="{bw:.1f}" '
                              f'height="{max(bot - top, 1.2):.1f}" fill="{col}"/></g>')

    def hline(self, p, i0, text, col, dash="5,3", width=1.3, i1=None):
        i1 = len(self.bars) - 0.4 if i1 is None else i1
        self.parts.append(f'<line x1="{self.x(i0):.1f}" x2="{self.x(i1):.1f}" y1="{self.y(p):.1f}" '
                          f'y2="{self.y(p):.1f}" stroke="{col}" stroke-width="{width}" stroke-dasharray="{dash}"/>')
        if text:
            self.parts.append(f'<text x="{self.x(i1) + 4:.1f}" y="{self.y(p) + 4:.1f}" font-size="11" '
                              f'fill="{col}">{esc(text)}</text>')

    def label(self, i, text, where, col="#131722", bold=True, dy=0.0):
        o, h, l, c = self.bars[i]  # noqa: E741
        x = self.x(i)
        y = self.y(h) - 7 - dy if where == "above" else self.y(l) + 15 + dy
        w = "bold" if bold else "normal"
        self.parts.append(f'<text x="{x:.1f}" y="{y:.1f}" font-size="11.5" text-anchor="middle" fill="{col}" '
                          f'font-weight="{w}">{esc(text)}</text>')

    def dot(self, i, p, col, text=None):
        self.parts.append(f'<circle cx="{self.x(i):.1f}" cy="{self.y(p):.1f}" r="4" fill="{col}" stroke="white"/>')
        if text:
            self.parts.append(f'<text x="{self.x(i) - 7:.1f}" y="{self.y(p) + 4:.1f}" font-size="10.5" '
                              f'text-anchor="end" fill="{col}" font-weight="bold">{esc(text)}</text>')

    def banner(self, text, col):
        self.parts.append(f'<rect x="{L_PAD}" y="4" width="{W - L_PAD - 6}" height="20" rx="4" fill="{col}" '
                          f'fill-opacity="0.12"/><text x="{L_PAD + 8}" y="18" font-size="12.5" fill="{col}" '
                          f'font-weight="bold">{esc(text)}</text>')

    def svg(self) -> str:
        return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" '
                f'font-family="Helvetica, Arial, sans-serif"><style>text{{paint-order:stroke;stroke:white;stroke-width:3px;stroke-linejoin:round}}</style><rect width="{W}" height="{H}" fill="white"/>'
                + "".join(self.parts) + "</svg>")


def flip(p):
    return 100.0 - p


def draw_case(exe, tmp, name, below=False, cl=(), level=None, extra=(), banner=None, faded_from=None):
    """cl: (candle, text) hand labels on the rejection side; extra: (candle, text, side) more hand labels."""
    case = sc.CASES[name]
    recs = sc.run(exe, tmp, case, below=below)
    bars = sc.mirror(case["bars"]) if below else case["bars"]
    up = not below                                     # tapped from above
    tside, cside = ("below", "above") if up else ("above", "below")
    B, T = (40.0, 50.0) if up else (50.0, 60.0)
    rev = case["params"]["setup_type"] == 1
    ys = [B, T]
    lim = [r for r in recs if r["ev"] == "PLACE_LIMIT"]
    for r in lim:
        ys += [r["P"], r["SL"], r["TP"]]
    ch = Chart(bars, ys)
    ch.box(T, B, col=GREEN if up else RED, text="BPR (support)" if up else "BPR (resistance)", at_top=not up)
    if level is not None:
        lv = level if up else flip(level)
        first = next(r["n"] for r in recs if r["ev"] == "TOUCH") - sc.START
        ch.hline(lv, first, None, ORANGE, dash="2,2", width=1.6)
        ch.parts.append(f'<text x="{ch.x(first) + 26:.1f}" y="{ch.y(lv) + (13 if up else -5):.1f}" font-size="10.5" '
                        f'fill="{ORANGE}" font-weight="bold">reversal level</text>')
    ch.candles(faded_from)
    stacked: dict[int, float] = {}

    def lab(i, text, where, col="#131722"):
        k = (i, where)
        dy = stacked.get(k, 0.0)
        ch.label(i, text, where, col, dy=dy)
        stacked[k] = dy + 14

    def lines(i, texts, where, col):
        for t in (texts if where == "below" else list(reversed(texts))):
            lab(i, t, where, col)

    for i, t in cl:
        lab(i, t, cside, GREEN if up else RED)
    for i, t, s in extra:
        lab(i, t, cside if s == "c" else tside, PURPLE)
    groups: dict[int, list] = {}
    for r in lim:
        groups.setdefault(r["n"], []).append(r)
    dec = sorted(groups)
    sell = rev == up                                   # reversal from above / continuation from below sell
    fill_seen = set()
    for r in recs:
        i = r["n"] - sc.START
        ev = r["ev"]
        if i < 0:
            continue
        if ev == "TOUCH":
            lab(i, f"T{r['k']}", tside, BLUE)
        elif ev == "BREAKOUT":
            lab(i, "breakout", tside if rev else cside, PURPLE)
        elif ev == "BREAK_FAIL":
            lab(i, "breakout failed", tside if rev else cside, RED)
        elif ev == "CONFIRM":
            lines(i, ["close 2:", ("SELL" if sell else "BUY") + " limits"], tside if rev else cside, PURPLE)
        elif ev == "H_FILL":
            ch.dot(i, r["P"], BLUE, None if i in fill_seen else "filled")
            fill_seen.add(i)
        elif ev == "DONE" and r.get("bo"):
            who = {1: "T1", 2: "T2", 11: "C1", 12: "C2"}.get(r["bo"], "T1-touch")
            lines(i, ["NO TRADE:", f"{who} body out"], cside if r["bo"] < 10 else tside, RED)
        elif ev == "DONE" and r.get("reason") == "BROKEN":
            lab(i, "BPR broken: setup ends", tside, RED)
    closes = [r for r in recs if r["ev"] == "CLOSED"]
    for gi, n in enumerate(dec):
        rs = sorted(groups[n], key=lambda r: r["k"])
        i0 = n - sc.START
        i1 = (dec[gi + 1] - sc.START) if gi + 1 < len(dec) else None
        old = i1 is not None
        col = GREY if old else BLUE
        names = {1: "50 %", 2: "61.8 %", 3: "71 %"}
        for r in rs:
            ch.hline(r["P"], i0, None if old else f"{names[r['k']]}  {'SELL' if sell else 'BUY'} limit",
                     col, dash="4,3" if old else "6,0", width=1.1, i1=i1)
        ch.hline(rs[0]["SL"], i0, None if old else "SL (100 % + 10 ticks)", GREY if old else RED, "6,3", 1.3, i1)
        ch.hline(rs[0]["TP"], i0, None if old else "TP (0 %)", GREY if old else GREEN, "6,3", 1.3, i1)
        if old:
            lab(i1, "new " + ("low" if sell else "high") + ": orders moved", tside if rev else cside, PURPLE)
    if closes:
        i = closes[-1]["n"] - sc.START
        tgt = any(r["ev"] == "CANCEL" and r["reason"] == "TARGET" for r in recs)
        if tgt:
            lab(i, "TP hit", tside if sell == up else cside, GREEN)
        else:
            lab(i + 1, "SL hit", cside if rev else tside, RED)
    if banner:
        ch.banner(*banner)
    return ch.svg()


def draw_formation():
    f = sc.FORM
    ch = Chart(f)
    ch.box(56.0, 40.0, -0.4, 6.6, RED, "", 0.06, "4,3")
    ch.box(50.0, 38.0, 2.6, 6.6, GREEN, "", 0.06, "4,3")
    ch.box(50.0, 40.0, 4.6, 6.6, GREEN, "", 0.35)
    ch.candles()
    ch.hline(56.0, 6.6, "bearish FVG top", RED, "1,0", 0.01)
    ch.hline(38.0, 6.6, "bullish FVG bottom", GREEN, "1,0", 0.01)
    ch.hline(45.0, 6.6, "BPR = the overlap", GREEN, "1,0", 0.01)
    ch.label(1, "1 bearish", "above", RED, dy=14)
    ch.label(1, "displacement", "above", RED)
    ch.label(2, "2 gap: bearish FVG", "below", RED)
    ch.label(4, "3 bullish displacement", "below", GREEN)
    ch.label(5, "4 gap: bullish FVG", "above", GREEN, dy=14)
    ch.label(5, "BPR appears", "above", GREEN)
    ch.banner("How LuxAlgo draws a BPR (ICT Concepts, Balance Price Range on)", BLUE)
    return ch.svg()


PANELS = {
    "1": ("BPR and reversal trades", [
        ("formation", "How the BPR forms",
         ["A bearish displacement candle leaves a bearish FVG; a bullish one leaves a bullish FVG.",
          "Where the two FVGs overlap, LuxAlgo draws the BPR.",
          "Price closes above the BPR when it appears: it is support, tested from above."]),
        ("rev_sell", "Reversal SELL: BPR tapped from above",
         ["T1 taps the box: its wick sets the reversal level, its body stays in / above the box.",
          "C1, C2: 2 green candles, the rejection.",
          "Breakout: a close below the level; close 2 below it confirms.",
          "SELL limits at 50 / 61.8 / 71 % from the top of the bounce (100 %) to the low (0 %).",
          "SL above 100 % + 10 ticks, TP at 0 %."]),
        ("rev_buy", "Reversal BUY: BPR tapped from below (the mirror)",
         ["T1 taps the box from below; its body stays in / below the box.",
          "C1, C2: 2 red candles, the rejection.",
          "Breakout: a close above the level (the T1 high); close 2 confirms.",
          "BUY limits at 50 / 61.8 / 71 %, SL below 100 % - 10 ticks, TP at 0 % (the high)."]),
        ("rev_t2", "Reversal with a second tap (T2)",
         ["Up to 2 touches. The level is the deepest wick of T1 and T2 (here T2).",
          "C1 can come before T2 and C2 after it: they need not be successive.",
          "A visit after T2 is the pullback, not a third touch."]),
    ]),
    "2": ("Reversal: special cases", [
        ("early_tap", "Early tap: the count starts again",
         ["A close below the level after only 1 green candle is not the breakout.",
          "The green-candle count goes back to 0 (its body must stay in / above the box).",
          "2 new green candles, then the breakout and close 2: the trade is taken."]),
        ("break_fail", "Breakout failed",
         ["One close below the level, then the next candle closes back above it.",
          "No orders. The setup waits for price again."]),
        ("reanchor", "New low before a fill: the orders move",
         ["The limits wait at 50 / 61.8 / 71 % of the leg.",
          "A new low before any fill: the old orders (grey) are cancelled,",
          "new ones go in at the same % of the longer leg (100 % stays, 0 % moves)."]),
        ("stop_loss", "Losing trade: price goes back above 100 %",
         ["All 3 limits fill, then price goes above the stop: the position closes at the SL.",
          "Not shown: orders not filled within 60 candles, or at 14:45 New York, are cancelled;",
          "positions close at 16:44 New York and after 120 minutes at the latest."]),
    ]),
    "3": ("Reversal: the body rule (v11)", [
        ("t1_body_ok", "Allowed: only the T1 wick goes out of the box",
         ["The wick may go below the box. The body (open and close) stays in it: the setup goes on."]),
        ("t1_body_out", "NO TRADE: the T1 body closes below the box",
         ["T1 closes below the box bottom: the setup ends at once, whatever comes next."]),
        ("c2_body_out", "NO TRADE: a C1 / C2 body goes below the box",
         ["C1 and C2 must stay in the box or above it.",
          "Here C2 opens below the box after a gap: no trade.",
          "(Without a gap, the candle before it would already have broken the level or the box.)"]),
    ]),
    "4": ("Continuation trades (InpSetupType = CONTINUATION or BOTH)", [
        ("cont_buy", "Continuation BUY: BPR tapped from above",
         ["T1 taps the box; the breakout level is the high of the last touch candle.",
          "A candle that does not touch the box closes above it; close 2 confirms.",
          "An FVG of the move up is needed (default). BUY limits at 50 / 61.8 / 71 %,",
          "SL below the leg low (T1 wick) - 10 ticks, TP at the high."]),
        ("cont_sell", "Continuation SELL: BPR tapped from below (the mirror)",
         ["The same rules upside down: SELL limits, SL above the leg high, TP at the low."]),
        ("cont_broken", "Continuation ends: the BPR is broken",
         ["A wick below the box bottom ends the continuation setup.",
          "(A reversal setup on the same BPR goes on: it trades the break.)"]),
    ]),
}

CALLS = {
    "rev_sell": dict(name="rev_sell", cl=[(2, "C1"), (3, "C2")], level=46),
    "rev_buy": dict(name="rev_sell", below=True, cl=[(2, "C1"), (3, "C2")], level=46),
    "rev_t2": dict(name="rev_t2", cl=[(2, "C1"), (5, "C2")], level=43),
    "early_tap": dict(name="early_tap", cl=[(2, "C1"), (4, "C1"), (5, "C2")], level=46,
                      extra=[(3, "early tap:", "t"), (3, "count = 0", "t")]),
    "break_fail": dict(name="break_fail", cl=[(2, "C1"), (3, "C2")], level=46),
    "reanchor": dict(name="reanchor", cl=[(2, "C1"), (3, "C2")], level=46),
    "stop_loss": dict(name="stop_loss", cl=[(2, "C1"), (3, "C2")], level=46),
    "t1_body_ok": dict(name="t1_body_ok", cl=[(2, "C1"), (3, "C2")], level=37,
                       extra=[(1, "wick out: OK", "t")]),
    "t1_body_out": dict(name="t1_body_out", level=37, faded_from=2),
    "c2_body_out": dict(name="c2_body_out", cl=[(2, "C1")], level=41, faded_from=5),
    "cont_buy": dict(name="cont_buy"),
    "cont_sell": dict(name="cont_buy", below=True),
    "cont_broken": dict(name="cont_broken", faded_from=3),
}


def main():
    tmp = Path(tempfile.mkdtemp())
    exe = sc.build(tmp)
    sc.OUT.mkdir(parents=True, exist_ok=True)
    for key, (title, panels) in PANELS.items():
        cells = []
        for pid, head, notes in panels:
            svg = draw_formation() if pid == "formation" else draw_case(exe, tmp, **CALLS[pid])
            li = "".join(f"<li>{esc(n)}</li>" for n in notes)
            cells.append(f'<div class="cell"><h2>{esc(head)}</h2>{svg}<ul>{li}</ul></div>')
        page = (f'<!DOCTYPE html><html><head><meta charset="utf-8"><title>{esc(title)}</title><style>'
                'body{font-family:Helvetica,Arial,sans-serif;margin:0;padding:18px;background:#f0f3fa;color:#131722}'
                'h1{font-size:20px;margin:0 0 4px}p.sub{margin:0 0 14px;color:#555;font-size:13px}'
                '.grid{display:grid;grid-template-columns:repeat(2,660px);gap:14px}'
                '.cell{background:white;border-radius:8px;padding:10px;box-shadow:0 1px 3px #0002}'
                'h2{font-size:15px;margin:2px 0 6px}ul{margin:6px 0 2px 18px;padding:0;font-size:12.5px}'
                f'</style></head><body><div id="sheet"><h1>BprFvgEA v11 strategy: {esc(title)}</h1>'
                '<p class="sub">Teaching charts with made-up prices. Every T1/T2, breakout, limit, stop, target, fill '
                'and NO TRADE mark is what the EA detector code records for these candles (checked from above and '
                'from below). Not a backtest result.</p>'
                f'<div class="grid">{"".join(cells)}</div></div></body></html>')
        (sc.OUT / f"sheet{key}.html").write_text(page, encoding="utf-8")
        print("wrote", sc.OUT / f"sheet{key}.html")


main()
