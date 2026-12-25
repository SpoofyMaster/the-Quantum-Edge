"""Leg pullback rule learned from the owner's 54 replay trades (EXP013, HYPOTHESIS H-17). Standard library only.

For a buy (a sell is the mirror):
1. a leg runs from a swing low O (lowest low of the 2 bars on each side, not undercut since) to the highest high X;
2. its size is at least `min_leg_atr` x ATR(14), and one of its closes went above at least `min_broken` LuxAlgo BPRs
   whose top lies above O (BPRs of the last 500 bars, as the indicator shows them with 20 visible FVGs);
3. at least `min_pullback` bars after X traded beyond the 38.2 % retracement;
4. buy limit at a Fibonacci level of the leg, only if a BPR is within `max_bpr_dist` x the stop distance of it;
5. stop at the pattern's stop level, target X. One entry per side in `lock` bars.
Patterns: shallow = enter 50 or 57 %, stop 66 %. Deep = enter 64, 72 or 80 %, stop 101 %.
Everything used at bar u comes from bars before u; bar u only fills the limit.
"""
from bisect import bisect_left
from collections import namedtuple
from itertools import groupby

from qe.indicators.luxalgo_bpr import BprParams, LuxBprEngine

Signal = namedtuple("Signal", "bar side pattern entry stop target origin_bar origin extreme_bar near broken leg pull")
LEVELS = (("shallow", 50, 66), ("shallow", 57, 66), ("deep", 64, 101), ("deep", 72, 101), ("deep", 80, 101))
DEFAULT = dict(max_bpr_dist=.5, min_broken=1, min_leg_atr=4.5, min_pullback=1, patterns=("shallow",))


def bpr_zones(o, h, l, c):  # noqa: E741
    """Every LuxAlgo BPR as (bar known, bottom, top)."""
    e, out, seen = LuxBprEngine(BprParams(mode="Historical"), None), [], set()
    for i in range(len(c)):
        e.process_bar(i, o[i], h[i], l[i], c[i])
        for name in ("bpr_up", "bpr_dn"):
            z = getattr(e, name)[0]
            if z.box and (name, z.box.left) not in seen:
                seen.add((name, z.box.left))
                out.append((i, z.box.bottom, z.box.top))
    return out


def atr14(h, l, c):  # noqa: E741
    out, a = [], 0.0
    for i in range(len(c)):
        pc = c[i - 1] if i else c[0]
        a += (max(h[i] - l[i], abs(h[i] - pc), abs(l[i] - pc)) - a) / 14
        out.append(a)
    return out


def candidates(o, h, l, c, start=0, min_leg=2.5, pivot=2, max_age=300):  # noqa: E741
    """All first touches of the entry levels, with what the filters need. Sorted by bar."""
    zones, atr = bpr_zones(o, h, l, c), atr14(h, l, c)
    zi = [z[0] for z in zones]
    side = {1: (o, h, l, c), -1: tuple([-x for x in q] for q in (o, l, h, c))}
    zs = {1: zones, -1: [(i, -t, -b) for i, b, t in zones]}
    out = []
    for u in range(max(start, 30), len(c)):
        z0, z1 = bisect_left(zi, u - 500), bisect_left(zi, u)
        for s in (1, -1):
            op, hi, lo, cl = side[s]
            low, ext, ix = float("inf"), float("-inf"), None
            for j in range(u - 1, max(pivot, u - max_age), -1):
                if hi[j] > ext:
                    ext, ix = hi[j], j
                if lo[j] >= low:
                    continue
                low = lo[j]
                g = ext - low
                if low > min(lo[j - pivot:j]) or u - j <= pivot or g < min_leg * atr[u - 1]:
                    continue
                since = min(lo[ix:u])
                near = broken = None
                for name, fe, fs in LEVELS:
                    p, sl = ext - fe / 100 * g, ext - fs / 100 * g
                    if lo[u] > p or since <= p:
                        continue
                    e = min(op[u], p)
                    if e - sl <= .02 * g:
                        continue
                    if broken is None:
                        top = max(cl[j:u])
                        broken = sum(low < t < top and i <= ix for i, _, t in zs[s][z0:z1])
                        pull = sum(x <= ext - .382 * g for x in lo[ix + 1:u])
                    near = min((max(b - e, e - t, 0) for _, b, t in zs[s][z0:z1]), default=9e9) / (e - sl)
                    out.append(Signal(u, s, f"{name} {fe}", s * e, s * sl, s * ext, j, s * low, ix, near, broken,
                                      g / atr[u - 1], pull))
    return out


def select(cands, max_bpr_dist, min_broken, min_leg_atr, min_pullback, patterns, lock=12):
    """Apply the filters in time order; on one bar the entry closest to a BPR wins."""
    last, out = {1: -10**9, -1: -10**9}, []
    for (u, s), g in groupby(sorted(cands, key=lambda q: (q.bar, -q.side)), key=lambda q: (q.bar, q.side)):
        g = [q for q in g if q.near <= max_bpr_dist and q.broken >= min_broken and q.leg >= min_leg_atr
             and q.pull >= min_pullback and q.pattern.split()[0] in patterns]
        if g and u - last[s] > lock:
            out.append(min(g, key=lambda q: q.near))
            last[s] = u
    return out
