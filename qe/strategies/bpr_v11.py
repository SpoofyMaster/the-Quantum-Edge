"""The owner's written BPR rules, version 11 (message of 2026-12-25), as one standard-library module.

It ports the pure detector of mql5/BprFvgEA (v11 defaults, setup type BOTH) and adds the executor: fills, stops, targets,
the session, the 120 minute limit and the risk budget. tests/test_bpr_v11.py compares its records with the MQL5 detector.

Every BPR is followed as two setups, a continuation and a reversal. Before the breakout a setup is worked out in the
"zone frame", where the box is always tapped from above: for a box tested from below all prices are negated. Decisions use
closed bars; an order can fill from the next bar on. Prices are chart prices; `cost` (spread, commission and slippage, in
price units) is charged on the result and used by the 30 % cost rule.

The zones come from qe/indicators/luxalgo_bpr.py, a port of ICT Concepts [LuxAlgo], (c) LuxAlgo, CC BY-NC-SA 4.0: this file
is shared under the same licence, for non-commercial use. HYPOTHESIS H-14 / H-15, not a proven edge.
"""
import math
from collections import namedtuple
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from qe.indicators.luxalgo_bpr import BprParams, LuxBprEngine

FIBS = (50.0, 61.8, 71.0)
MAX_TOUCHES, GREEN, CLOSES = 2, 2, 2            # T1 / T2; C1 and C2; closes beyond the level
AT_BOX_BARS, ORDER_BARS = 240, 60               # at the box or breaking out; after the confirmation
STOP_TICKS, MAX_COST_R = 10, 0.30
MAX_SETUPS, TRACKED = 5, 128
RISK_PCT, DAY_LOSS_PCT = 0.20, 1.00             # % of equity: per setup (split over 3 entries), planned per FX day
MAX_HOLD_S = 120 * 60
NY, LONDON = ZoneInfo("America/New_York"), ZoneInfo("Europe/London")

Trade = namedtuple("Trade", "setup level kind side bar entry stop target exit_bar exit result net_r")


@dataclass(eq=False)
class Setup:
    id: int
    kind: str                                   # "continuation" / "reversal"
    zd: int                                     # +1 = support box, tested from above
    zone: object = field(kw_only=True)              # the BPR of the indicator engine
    B: float                                    # box bottom and top, zone frame
    T: float
    created: int
    phase: str = "WAIT"                         # WAIT, ZONE, BREAK, LEG, ORDERED, FILLED, DONE
    dir: int = 0                                # trade direction (real prices)
    touches: int = 0
    in_visit: bool = False
    tap: bool = False                           # the visit is a T1 / T2 (or an early tap): the body rule applies
    visit_bar: int = -1
    rejected: bool = False
    rej_bar: int = -1
    green: int = 0
    ref: int = -1                               # last touch candle
    high: float = 0.0                           # its high: the continuation level
    level: float = 0.0                          # reversal level: deepest wick of the taps
    wick: float | None = None                   # T2 wick, counts once that visit is rejected
    lo: float = 0.0                             # continuation leg: low, then high
    hi: float = 0.0
    top: float = 0.0                            # reversal leg: top of the last bounce, then low
    bot: float = 0.0
    bounce: tuple | None = None                 # (visit low, highest high after it, lowest low after that)
    closes: int = 0
    brk: int = -1
    confirm: int = -1
    O: float = 0.0                              # 100 % and 0 %, real prices, from the confirmation on
    X: float = 0.0
    x_bar: int = -1
    moved: int = -1                             # bar of the last re-anchor
    ready: bool = False
    filled: bool = False
    stop: float = 0.0
    tgt: float = 0.0
    orders: list | None = None                  # per level: None, "PENDING", "FILLED", "CLOSED", "CANCELLED"

    def any(self, status):
        return status in self.orders


def rounded(x, tick, digits):
    q = math.floor(abs(x / tick) + 0.5) * tick * 10 ** digits
    return math.copysign(math.floor(q + 0.5) / 10 ** digits, x)


class Detector:
    def __init__(self, tick, digits, cost, max_cost_r=MAX_COST_R, fibs=FIBS, stop_fib=100.0, target_fib=0.0,
                 box="luxalgo", visible=None, colour=False):
        self.tick, self.digits, self.cost, self.max_cost_r = tick, digits, cost, max_cost_r
        self.fibs, self.stop_fib, self.target_fib = fibs, stop_fib, target_fib
        self.box = box                          # "luxalgo", or for boxes larger than the overlap: "overlap", "skip"
        self.engine = LuxBprEngine(BprParams(mode="Historical", length=5, vis_boxes=visible or 2))
        self.visible = visible                  # "# Visible FVG's": a BPR the indicator no longer draws is dropped; None = kept
        self.colour = colour                    # T1 / T2 must close towards the box: red from above, green from below
        self.setups, self.events, self.placed, self.cancelled = [], [], [], []
        self.next_id, self.fvg = 1, {1: -1, -1: -1}

    def log(self, n, s, ev, k=0, reason=None, prices=(None, None, None)):
        self.events.append((n, s.id, ev, s.dir, k, reason, *prices))

    def done(self, s, n, reason):
        self.log(n, s, "DONE", reason=reason)
        s.phase = "DONE"

    def cancel(self, s, n, reason):
        for k, st in enumerate(s.orders):
            if st == "PENDING":
                s.orders[k] = "CANCELLED"
                self.log(n, s, "CANCEL", k + 1, reason)
                self.cancelled.append((s.id, k + 1))

    # ---------------------------------------------------------------------------------------- feedback of the executor
    def on_fill(self, s, k):
        s.orders[k - 1], s.filled, s.phase = "FILLED", True, "FILLED"

    def on_close(self, s, k, n):
        s.orders[k - 1] = "CLOSED"
        self.finish(s, n)

    def finish(self, s, n):
        if s.phase == "FILLED" and not s.any("PENDING") and not s.any("FILLED"):
            self.log(n, s, "CLOSED")
            s.phase = "DONE"

    # ------------------------------------------------------------------------------------------------- one closed bar
    def bar(self, n, o, h, l, c, entry_ok=True, budget=lambda s: True):  # noqa: E741
        self.placed, self.cancelled = [], []
        self.setups = [s for s in self.setups if s.phase != "DONE"]
        busy = {s.id for s in self.setups if s.phase in ("ORDERED", "FILLED")}
        self.engine.process_bar(n, o, h, l, c)
        ev = {(kind, what) for m, kind, what in self.engine.events if m == n}
        self.engine.events.clear()
        for d, kind in ((1, "FVG_UP"), (-1, "FVG_DN")):
            if (kind, "new") in ev or (kind, "update") in ev:
                self.fvg[d] = n
        frame = {1: (o, h, l, c), -1: (-o, -l, -h, -c)}
        if self.visible:
            drawn = {id(z) for z in (*self.engine.bpr_up, *self.engine.bpr_dn)}
            for s in self.setups:
                if s.phase in ("WAIT", "ZONE", "BREAK") and id(s.zone) not in drawn:
                    self.done(s, n, "NOT_DRAWN")
            self.setups = [s for s in self.setups if s.phase != "DONE"]
        for s in self.setups:
            if s.phase == "WAIT" and frame[s.zd][2] > s.T:
                continue                                        # price has not come to the box yet
            s.ready = False
            if s.phase in ("WAIT", "ZONE", "BREAK"):
                self.before_breakout(s, n, *frame[s.zd])
            else:
                self.after_confirmation(s, n, *frame[s.dir][1:3], entry_ok)
        self.setups = [s for s in self.setups if s.phase != "DONE"]
        for kind, zones in (("BPR_UP", self.engine.bpr_up), ("BPR_DN", self.engine.bpr_dn)):
            if (kind, "new") in ev and zones[0].pos in (1, -1):
                self.add(n, zones[0])
        self.decide(n, c, entry_ok, busy, budget)

    def add(self, n, z):
        bottom, top = z.box.bottom, z.box.top
        if self.box != "luxalgo":
            # with one FVG inside the other, LuxAlgo's box also covers a part that belongs to one FVG only
            up, dn = self.engine.fvg_up[0].box, self.engine.fvg_dn[0].box
            overlap = max(up.bottom, dn.bottom), min(up.top, dn.top)
            if self.box == "skip" and overlap != (bottom, top):
                return
            bottom, top = overlap
        B, T = (bottom, top) if z.pos > 0 else (-top, -bottom)
        for kind in ("continuation", "reversal"):
            s = Setup(self.next_id, kind, z.pos, B, T, n, dir=z.pos, zone=z, orders=[None] * len(self.fibs))
            self.next_id += 1
            if T <= B or not z.active:
                self.done(s, n, "BAD_GEOMETRY" if T <= B else "BROKEN_AT_CREATION")
                continue
            if len(self.setups) >= TRACKED:                     # the setup idle for the longest time makes room
                idle = [x for x in self.setups if x.created < n and (x.phase == "WAIT" or x.phase == "ZONE" and not x.in_visit)]
                if idle:
                    old = min(idle, key=lambda x: max(x.created, x.visit_bar, x.rej_bar))
                    self.done(old, n, "CAPACITY")
                    self.setups.remove(old)
                else:
                    self.done(s, n, "CAPACITY")
                    continue
            self.setups.append(s)
            self.log(n, s, "ARMED")

    # ------------------------------------------------------------------------ steps 1-5: taps, rejection, breakout
    def track(self, s, h, l):  # noqa: E741
        """The continuation leg (low, then high) and the reversal leg (top of the bounce, then low)."""
        if l < s.lo:
            s.lo, s.hi = l, h
        else:
            s.hi = max(s.hi, h)
        if s.bounce:
            low, top, bot = s.bounce
            s.bounce = (l, l, l) if l < low else (low, h, l) if h > top else (low, top, min(bot, l))
        if h > s.top:
            s.top, s.bot = h, l
        else:
            s.bot = min(s.bot, l)

    def open_visit(self, s, n, l):  # noqa: E741
        s.visit_bar, s.bounce = n, (l, l, l)

    def breakout_close(self, s, n, h, l):  # noqa: E741
        s.closes += 1
        self.track(s, h, l)
        return s.closes >= CLOSES

    def confirm(self, s, n):
        a, b = (s.lo, s.hi) if s.kind == "continuation" else (s.top, s.bot)
        s.O, s.X, s.phase, s.confirm = s.zd * a, s.zd * b, "LEG", n
        self.log(n, s, "CONFIRM")
        self.mark_ready(s)

    def mark_ready(self, s):
        s.ready = s.kind == "reversal" or self.fvg[s.dir] > s.ref

    def before_breakout(self, s, n, o, h, l, c):  # noqa: E741
        rev, was = s.kind == "reversal", s.phase
        body_out = min(o, c) < s.B
        if l < s.B and not rev:
            return self.done(s, n, "BROKEN")
        if s.touches and not (was == "ZONE" and not s.in_visit) and n - max(s.visit_bar, s.brk if was == "BREAK" else -1) > AT_BOX_BARS:
            return self.done(s, n, "EXPIRED")
        touching = l <= s.T
        beyond = c < s.level if rev else c > s.high
        if rev and was == "ZONE" and c > o and not beyond:      # C1, C2, ...
            s.green += 1
            if s.green <= GREEN and body_out:
                return self.done(s, n, "BROKEN")
        if was == "BREAK":
            if beyond:
                if self.breakout_close(s, n, h, l):
                    self.confirm(s, n)
                s.in_visit = touching
                return None
            self.log(n, s, "BREAK_FAIL")
            s.phase, s.closes, s.dir = "ZONE", 0, s.zd
        elif was == "ZONE" and beyond and ((s.rejected and s.green >= GREEN) if rev else not touching):
            s.phase, s.brk, s.closes, s.tap = "BREAK", n, 0, False
            if rev:
                s.dir = -s.zd
            self.breakout_close(s, n, h, l)
            if rev and not s.in_visit:
                self.open_visit(s, n, l)
            self.log(n, s, "BREAKOUT")
            s.in_visit = touching
            return None
        early = rev and was == "ZONE" and beyond                # back below the level before 2 green candles
        if early:
            s.green = 0
        if rev and touching and s.in_visit and c > s.T:
            touching = False                                    # a close above the box is the rejection
        if self.colour and touching and c >= o and not s.in_visit and not early and (s.touches < MAX_TOUCHES or not rev):
            if rev and body_out:
                return self.done(s, n, "BROKEN")
            touching = False                                    # not a retest: wait for a candle of the right colour
        if touching:
            return self.touch(s, n, h, l, rev, early, body_out)
        if s.phase == "ZONE":
            self.track(s, h, l)
        if s.in_visit:
            self.log(n, s, "REJECT")
            s.in_visit, s.tap, s.rejected, s.rej_bar = False, False, True, n
            if s.wick is not None:
                s.level, s.wick = min(s.level, s.wick), None
            if s.bounce:
                (_, s.top, s.bot), s.bounce = s.bounce, None
        return None

    def touch(self, s, n, h, l, rev, early, body_out):  # noqa: E741
        if s.in_visit:
            self.track(s, h, l)
        elif rev and (s.touches >= MAX_TOUCHES or early):       # the pullback, or an early tap
            self.track(s, h, l)
            self.open_visit(s, n, l)
            s.tap = early and s.touches < MAX_TOUCHES
        else:
            s.touches += 1
            if s.touches > MAX_TOUCHES:
                return self.done(s, n, "TOUCH_LIMIT")
            self.log(n, s, "TOUCH", s.touches)
            if s.touches == 1:
                s.level, s.top, s.bot = l, h, l
            else:
                s.wick = l
                self.track(s, h, l)
            s.lo, s.hi = l, h
            self.open_visit(s, n, l)
            s.tap = True
        if rev and s.tap and body_out:
            return self.done(s, n, "BROKEN")
        s.ref, s.high, s.phase, s.in_visit = n, h, "ZONE", True
        return None

    # -------------------------------------------------------------------------------- steps 6-8: Fibonacci and orders
    def after_confirmation(self, s, n, h, l, entry_ok):  # noqa: E741
        """h and l are in the trade frame: up is always the trade's direction."""
        d, late = s.dir, n - s.confirm > ORDER_BARS
        new_extreme, broken = h > d * s.X, l < d * s.O
        if s.phase == "LEG":
            if broken or late:
                return self.done(s, n, "LEG_BROKEN" if broken else "EXPIRED")
            if new_extreme:
                s.X, s.x_bar = d * h, n
            return self.mark_ready(s)
        if s.phase == "ORDERED":
            if new_extreme:
                self.cancel(s, n, "NEW_EXTREME")
                s.orders, s.X, s.x_bar, s.moved, s.phase = [None] * len(self.fibs), d * h, n, n, "LEG"
                if not late and entry_ok:
                    self.mark_ready(s)
                return None
            why = "LEG_BROKEN" if broken else "EXPIRED" if late else None if entry_ok else "SESSION_END"
            if why:
                self.cancel(s, n, why)
                self.done(s, n, why)
            return None
        why = "TARGET" if h >= d * s.tgt or new_extreme else "EXPIRED" if late else None if entry_ok else "SESSION_END"
        if why:
            self.cancel(s, n, why)
        return self.finish(s, n)

    def decide(self, n, c, entry_ok, busy, budget):
        free = MAX_SETUPS - len(busy)
        if not entry_ok:
            return
        for s in self.setups:
            if s.phase != "LEG" or not s.ready:
                continue
            if any(x is not s and x.dir == s.dir and abs(x.O - s.O) < self.tick / 2 and
                   (x.phase in ("ORDERED", "FILLED") or x.phase == "LEG" and (x.ready and x.moved == n or x.id in busy))
                   for x in self.setups):
                self.done(s, n, "NO_LEVEL")                     # one trade per leg
                continue
            if (s.moved != n and free <= 0) or not budget(s):
                continue
            if self.place(s, n, c) and s.moved != n:
                free -= 1

    def place(self, s, n, c):
        d, leg = s.dir, s.dir * (s.X - s.O)
        if leg <= 0:
            self.done(s, n, "BAD_GEOMETRY")
            return False
        stop = s.X - d * (self.stop_fib / 100) * leg - d * STOP_TICKS * self.tick
        target = s.X - d * (self.target_fib / 100) * leg
        why = {}
        for k, f in enumerate(self.fibs):
            p = s.X - d * (f / 100) * leg
            why[k] = p, ("MISSED" if d * (c - p) <= 0 else
                         "COST" if self.max_cost_r and self.cost / abs(p - stop) > self.max_cost_r else None)
        if all(w for _, w in why.values()) and n in (s.confirm, s.x_bar):
            return False                                        # decided again on a later bar
        s.stop, s.tgt = rounded(stop, self.tick, self.digits), rounded(target, self.tick, self.digits)
        for k, (p, w) in why.items():
            if w:
                self.log(n, s, "SKIP", k + 1, w)
                continue
            p = rounded(p, self.tick, self.digits)
            s.orders[k] = "PENDING"
            self.log(n, s, "PLACE_LIMIT", k + 1, prices=(p, s.stop, s.tgt))
            self.placed.append((s, k + 1, p))
        if not s.any("PENDING"):
            self.done(s, n, "NO_LEVEL")
            return False
        s.phase = "ORDERED"
        return True


# =================================================================================================== clock and executor
def entry_window(ts):
    """08:00 London to 14:45 New York, Monday to Friday, for a UTC timestamp."""
    u = datetime.fromtimestamp(ts, timezone.utc)
    ny, ldn = u.astimezone(NY), u.astimezone(LONDON)
    return ny.weekday() < 5 and ldn.hour >= 8 and (ny.hour, ny.minute) < (14, 45)


def next_flat(ts):
    """The first 16:44 New York at or after a UTC timestamp."""
    ny = datetime.fromtimestamp(ts, timezone.utc).astimezone(NY)
    cut = ny.replace(hour=16, minute=44, second=0, microsecond=0)
    return (cut if ny <= cut else cut + timedelta(days=1)).timestamp()


def fx_day(ts):
    return (datetime.fromtimestamp(ts, timezone.utc).astimezone(NY) + timedelta(hours=7)).date()


def backtest(t, o, h, l, c, tick, digits, cost, clock=True, trade_from=0, daily=True, max_cost_r=MAX_COST_R, **levels):  # noqa: E741
    """(trades, detector). clock = the session, 16:44 and 120 minute rules; they need bars much shorter than 120 minutes.

    trade_from (timestamp): earlier fills are left out of the result. Stop first when one bar holds stop and target; the
    target counts only after the fill bar. net_r is per entry, after cost; one entry risks an equal part of RISK_PCT of equity.
    levels: fibs, stop_fib, target_fib, box, visible and colour of the Detector; the defaults are the written v11 rules.
    """
    det = Detector(tick, digits, cost, max_cost_r, **levels)
    pending, open_, trades = {}, {}, []
    lost, share, today = 0.0, RISK_PCT / len(det.fibs), None

    def close(key, n, price, result):
        nonlocal lost
        s, k, p, f = open_.pop(key)
        risk = abs(p - s.stop)
        r = (s.dir * (price - p) - cost) / risk
        lost -= r * share
        if t[f] >= trade_from:
            trades.append(Trade(s.id, k, s.kind, s.dir, f, p, s.stop, s.tgt, n, price, result, r))
        return s, k

    def budget(s):
        planned = sum(x is not s for x in (q[0] for q in (*pending.values(), *open_.values())))
        return not daily or max(lost, 0) + (planned + len(det.fibs)) * share <= DAY_LOSS_PCT + 1e-9

    for n in range(len(t)):
        if daily and fx_day(t[n]) != today:
            today, lost = fx_day(t[n]), 0.0
        closed = []
        for key, (s, k, p, f) in sorted(open_.items(), key=lambda x: x[0]):
            d = s.dir
            if clock and (t[n] - t[f] >= MAX_HOLD_S or t[n] >= next_flat(t[f])):
                closed.append(close(key, n, o[n], "TIME"))
            elif (l[n] <= s.stop) if d > 0 else (h[n] >= s.stop):
                closed.append(close(key, n, s.stop, "SL"))
            elif (h[n] >= s.tgt) if d > 0 else (l[n] <= s.tgt):
                closed.append(close(key, n, s.tgt, "TP"))
        for s, k in closed:
            det.on_close(s, k, n - 1)
        closed = []
        for key, (s, k, p) in sorted(pending.items(), key=lambda x: x[0]):
            if (l[n] <= p) if s.dir > 0 else (h[n] >= p):
                del pending[key]
                open_[key] = s, k, p, n
                det.on_fill(s, k)
                if (l[n] <= s.stop) if s.dir > 0 else (h[n] >= s.stop):
                    closed.append(close(key, n, s.stop, "SL"))
        for s, k in closed:
            det.on_close(s, k, n - 1)
        ts = t[n + 1] if n + 1 < len(t) else t[n] + (t[n] - t[n - 1] if n else 60)
        det.bar(n, o[n], h[n], l[n], c[n], not clock or entry_window(ts), budget)
        for key in det.cancelled:
            pending.pop(key, None)
        for s, k, p in det.placed:
            pending[s.id, k] = s, k, p
    for s, k, p, f in open_.values():
        if t[f] >= trade_from:
            trades.append(Trade(s.id, k, s.kind, s.dir, f, p, s.stop, s.tgt, None, None, "OPEN", 0.0))
    return sorted(trades, key=lambda x: (x.bar, x.setup, x.level)), det
