"""0.9.0 tools (trees): create_tree grows a tree or bush by branch recursion instead of placing copied twigs.

The trunk is a curved, tapering path with a root flare (oak, bush, birch) or ring bands (palm). Children leave their
parent from its axis at the species' height, angle and spacing (whorls for pine and spruce, a spiral elsewhere), so
each child starts inside the parent. Radii follow a pipe model (a child is thinner than the parent where it leaves).
Each branch is one swept tube; leaves are clumps of cards at branch tips and along the last level, placed in one
numpy pass.
"""
import math

import bpy
import numpy as np

from . import checkpoints, core, geo
from .core import ToolError, rnd, tool

TWO_PI = 2.0 * math.pi
GOLDEN = math.radians(137.5)
ZUP = np.array([0.0, 0.0, 1.0])
XUP = np.array([1.0, 0.0, 0.0])
SIDES = {0: 12, 1: 8, 2: 6, 3: 5}      # ring sides by level, before the lod multiplier
SEGS = {0: 16, 1: 5, 2: 4, 3: 3}       # segments per branch by level, before the lod multiplier
LOD = {"low": (0.6, 0.7, 0.5), "medium": (1.0, 1.0, 1.0), "high": (1.4, 1.5, 1.8)}  # sides, segments, leaf cards
CARD_T = np.linspace(0.0, 1.0, 4)
_CARD_W = CARD_T ** 0.55 * (1.0 - CARD_T) ** 0.6
CARD_W = np.maximum(0.12, _CARD_W / _CARD_W.max())   # leaf outline across its length: pointed tip, rounded base

# levels: children of the trunk (0), of level-1 branches (1), of level-2 branches (2). Lengths are fractions of the
# parent's length; down is the angle from the parent's direction; grav > 0 droops, < 0 turns up.
SPECIES = {
    "oak": dict(height=9.0, ratio=0.035, clear=0.30, lean=6.0, curv=18.0, flare=1.8, lobes=5, lobe_amp=0.25, taper=0.65,
                crown="sphere", tip=0.25, card=0.026, cards=16, spread=0.9, width=0.6, dense=True,
                bark=((58, 46, 36), (122, 104, 86)), leaf=((40, 84, 30), (112, 160, 62)),
                levels=[dict(n=(4, 6), down=(50, 65), frac=0.62, grav=0.0, curv=20),
                        dict(n=(6, 8), down=(40, 55), frac=0.60, grav=-0.10, curv=18),
                        dict(n=(4, 6), down=(36, 46), frac=0.55, grav=-0.15, curv=20)]),
    "birch": dict(height=12.0, ratio=0.02, clear=0.35, lean=3.0, curv=6.0, flare=1.15, lobes=0, lobe_amp=0.0, taper=0.6,
                  crown="narrow", tip=0.2, card=0.014, cards=9, spread=0.8, width=0.7, marks=True,
                  bark=((226, 222, 212), (40, 36, 32)), leaf=((70, 130, 40), (140, 185, 70)),
                  levels=[dict(n=(7, 10), down=(30, 40), frac=0.30, grav=0.05, curv=10),
                          dict(n=(3, 4), down=(30, 40), frac=0.45, grav=0.25, curv=14),
                          dict(n=(2, 3), down=(28, 38), frac=0.45, grav=0.50, curv=20)]),
    "pine": dict(height=16.0, ratio=0.025, clear=0.60, lean=6.0, curv=6.0, flare=1.3, lobes=0, lobe_amp=0.0, taper=0.6,
                 crown="dome", tip=0.2, card=0.04, cards=0, spread=0.5, width=0.5, needle=True, tufts=True,
                 warm_top=True, bark=((80, 60, 44), (124, 96, 72)), leaf=((35, 55, 38), (60, 85, 55)), strip_t0=0.0,
                 levels=[dict(n=(5, 9), down=(40, 65), frac=0.34, grav=0.05, curv=22),
                         dict(n=(3, 4), down=(35, 55), frac=0.50, grav=0.05, curv=16),
                         dict(n=(2, 3), down=(30, 50), frac=0.50, grav=0.05, curv=16)]),
    "spruce": dict(height=14.0, ratio=0.022, clear=0.10, lean=2.0, curv=4.0, flare=1.25, lobes=0, lobe_amp=0.0, taper=0.6,
                   crown="cone", tip=0.2, card=0.021, cards=3, spread=0.5, width=0.5, needle=True,
                   bark=((70, 52, 40), (104, 82, 64)), leaf=((35, 55, 38), (60, 85, 55)), strip_t0=0.0,
                   levels=[dict(whorl=0.4, wn=(6, 9), down=(80, 92), frac=0.16, grav=0.25, curv=6)]),
    "bush": dict(height=1.6, ratio=0.03, clear=0.02, lean=4.0, curv=10.0, flare=1.2, lobes=0, lobe_amp=0.0, taper=0.5,
                 crown="mound", tip=0.3, card=0.07, cards=16, spread=1.0, width=0.7,
                 bark=((80, 62, 46), (130, 110, 88)), leaf=((46, 96, 34), (108, 158, 60)),
                 levels=[dict(n=(6, 9), down=(70, 88), frac=0.90, grav=0.0, curv=15),
                         dict(n=(3, 5), down=(40, 60), frac=0.60, grav=-0.05, curv=15),
                         dict(n=(2, 4), down=(40, 60), frac=0.60, grav=-0.05, curv=20)]),
    "dead": dict(height=7.0, ratio=0.03, clear=0.30, lean=6.0, curv=18.0, flare=1.5, lobes=4, lobe_amp=0.25, taper=0.6,
                 crown="sphere", tip=0.2, card=0.0, cards=0, spread=0.9, width=0.6, broken=True,
                 bark=((96, 88, 80), (150, 138, 126)), leaf=None,
                 levels=[dict(n=(5, 7), down=(45, 62), frac=0.55, grav=0.0, curv=20),
                         dict(n=(4, 6), down=(40, 55), frac=0.55, grav=-0.10, curv=18),
                         dict(n=(3, 4), down=(36, 46), frac=0.50, grav=-0.15, curv=20)]),
    "palm": dict(height=8.0, ratio=0.024, clear=1.0, lean=4.0, curv=28.0, flare=1.0, lobes=0, lobe_amp=0.0, taper=0.3,
                 crown="palm", tip=0.25, card=0.11, cards=0, spread=0.0, width=0.2, palm=True, fronds=(10, 16),
                 bark=((150, 128, 96), (196, 172, 134)), leaf=((50, 110, 40), (118, 168, 66)), levels=[]),
}


# ------------------------------------------------------------------------------------------------------------ geometry
def _unit(v):
    v = np.asarray(v, dtype=np.float64)
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)


def _rot(d, ax, ang):
    """Rotate d about ax (ax perpendicular to d)."""
    return d * math.cos(ang) + np.cross(ax, d) * math.sin(ang)


def _perp(rng, d):
    a = rng.normal(size=3)
    return _unit(a - d * np.dot(a, d))


def _spread(t, down, az):
    """Direction at angle down from t, turned by az around t."""
    ref = ZUP if abs(t[2]) < 0.9 else XUP
    u = _unit(np.cross(t, ref))
    v = np.cross(t, u)
    return _unit(t * math.cos(down) + math.sin(down) * (math.cos(az) * u + math.sin(az) * v))


def _envelope(kind, u):
    """How far the crown reaches at height fraction u (0 = crown base, 1 = top), 0..1."""
    u = min(1.0, max(0.0, u))
    if kind == "cone":
        return max(0.3, 1.0 - 0.8 * u)
    lens = math.sqrt(max(0.0, 1.0 - (2.0 * u - 1.0) ** 2))
    if kind == "dome":
        return 0.3 + 0.7 * lens
    if kind == "mound":
        return 0.6 + 0.4 * lens
    if kind == "narrow":
        return 0.2 + 0.8 * lens
    return 0.25 + 0.75 * lens


def _grow(rng, start, d0, lengths, curv_deg, grav, bend=None):
    """A path of len(lengths) segments: random curvature, optional gravity (grav > 0 droops) or a fixed bend axis."""
    n = len(lengths)
    total = float(np.sum(lengths)) or 1e-9
    pts = np.zeros((n + 1, 3))
    pts[0] = start
    d = _unit(d0)
    sc = math.radians(curv_deg)
    for i in range(n):
        if bend is not None:
            ax = _unit(bend - d * np.dot(bend, d))
            d = _unit(_rot(d, ax, sc / n))
        elif sc > 0:
            d = _unit(_rot(d, _perp(rng, d), sc * 1.2 * rng.normal() / n))
        if grav:
            d = _unit(d + np.array([0.0, 0.0, -grav * 1.5]) * (lengths[i] / total))
        pts[i + 1] = pts[i] + d * lengths[i]
    return pts


def _branch(pts, level, rad_fn):
    seg = pts[1:] - pts[:-1]
    ln = np.maximum(np.linalg.norm(seg, axis=1), 1e-9)
    cum = np.concatenate([[0.0], np.cumsum(ln)])
    rad = rad_fn(cum / cum[-1], pts)
    return {"pts": pts, "rad": rad, "seg": seg / ln[:, None], "cum": cum, "total": float(cum[-1]),
            "level": level, "kids": []}


def _sample(b, t):
    """Position, segment direction and radius at fraction t of the branch's length."""
    cum = b["cum"]
    s = min(1.0, max(0.0, t)) * cum[-1]
    i = int(np.clip(np.searchsorted(cum, s, side="right") - 1, 0, len(cum) - 2))
    span = cum[i + 1] - cum[i]
    f = 0.0 if span <= 1e-12 else min(1.0, max(0.0, (s - cum[i]) / span))
    pos = b["pts"][i] + (b["pts"][i + 1] - b["pts"][i]) * f
    r = b["rad"][i] + (b["rad"][i + 1] - b["rad"][i]) * f
    return pos, b["seg"][i], float(r)


def _tube(b, sides, phase, base, lobe=None, cap_base=False):
    """Ring-swept tube for one branch, indices starting at base. Returns verts, quads, tris."""
    pts, rad = b["pts"], b["rad"]
    n = len(pts)
    T = np.empty_like(pts)
    T[0] = _unit(pts[1] - pts[0])
    T[-1] = _unit(pts[-1] - pts[-2])
    if n > 2:
        T[1:-1] = _unit(pts[2:] - pts[:-2])
    U = np.empty_like(pts)
    ref = ZUP if abs(T[0, 2]) < 0.9 else XUP
    u = _unit(ref - T[0] * np.dot(ref, T[0]))
    for i in range(n):                       # parallel transport: no twist along the branch
        u = _unit(u - T[i] * np.dot(u, T[i]))
        U[i] = u
    V = np.cross(T, U)
    th = phase + np.arange(sides) * (TWO_PI / sides)
    cs, sn = np.cos(th), np.sin(th)
    mult = np.ones((n, sides))
    if lobe is not None:                     # buttress lobes at the root
        count, amp = lobe
        mult = 1.0 + amp * ((0.5 + 0.5 * np.cos(count * th)) ** 3)[None, :] * np.clip(1.0 - pts[:, 2:3] / 0.06, 0.0, 1.0)
    r = rad[:, None] * mult
    ring = pts[:, None, :] + r[:, :, None] * (cs[None, :, None] * U[:, None, :] + sn[None, :, None] * V[:, None, :])
    k = np.arange(sides)
    k1 = (k + 1) % sides
    i = np.arange(n - 1)[:, None]
    quads = np.stack([base + i * sides + k, base + i * sides + k1,
                      base + (i + 1) * sides + k1, base + (i + 1) * sides + k], axis=-1).reshape(-1, 4)
    tip = base + n * sides
    last = base + (n - 1) * sides
    verts = [ring.reshape(-1, 3), pts[-1][None, :]]
    tris = [np.stack([last + k, last + k1, np.full(sides, tip)], axis=-1)]
    if cap_base:
        c0 = tip + 1
        verts.append(pts[0][None, :])
        tris.append(np.stack([base + k1, base + k, np.full(sides, c0)], axis=-1))
    return np.vstack(verts), quads, np.vstack(tris)


def _cards(base, D, L, ratio, aux):
    """Leaf cards: base (N,3), unit length direction D (N,3), length L (N,), width ratio (N,), width hint aux (N,3).
    Each card is a 4-row strip folded along its midrib: 3 quads. Returns verts, quads, card count."""
    N = len(base)
    W = _unit(np.cross(D, aux))
    Nn = np.cross(W, D)
    R = len(CARD_T)
    V = np.empty((N, R, 2, 3))
    for r in range(R):
        fold = 0.4 * CARD_T[r] * (1.0 - CARD_T[r])
        for c, sg in enumerate((-1.0, 1.0)):
            V[:, r, c, :] = (base + (sg * 0.5 * ratio * L * CARD_W[r])[:, None] * W
                             + (CARD_T[r] * L)[:, None] * D + (fold * L)[:, None] * Nn)
    n = np.arange(N)[:, None]
    rr = np.arange(R - 1)[None, :]
    a = n * R * 2 + rr * 2
    quads = np.stack([a, a + 1, a + 3, a + 2], axis=-1).reshape(-1, 4)
    return V.reshape(-1, 3), quads, N


def _strip_geo(b, t0, n, width_frac, fold_deg=26.0):
    """Open-book strip following branch b from fraction t0 to its tip: n rows of 3 vertices (edge, spine, edge).
    The spine sits on the branch, the two halves tilt up by fold_deg, the width tapers from width_frac of the branch
    length at the inner end to 10% at the tip. Returns verts (3n,3) and the row fraction u (n,)."""
    ts = np.linspace(t0, 1.0, n)
    pos = np.empty((n, 3))
    tan = np.empty((n, 3))
    for i, t in enumerate(ts):
        pos[i], tan[i], _ = _sample(b, t)
    S = np.cross(tan, ZUP)
    bad = np.linalg.norm(S, axis=1) < 1e-6
    S[bad] = np.cross(tan[bad], XUP)
    S = _unit(S)
    N = _unit(np.cross(S, tan))
    N[N[:, 2] < 0] *= -1
    u = np.linspace(0.0, 1.0, n)
    hw = 0.5 * b["total"] * (width_frac * (1.0 - u) + 0.1 * u)
    a = math.radians(fold_deg)
    off_s = (hw * math.cos(a))[:, None] * S
    off_n = (hw * math.sin(a))[:, None] * N
    verts = np.stack([pos - off_s + off_n, pos, pos + off_s + off_n], axis=1)
    return verts.reshape(-1, 3), u


def _side(rng, pos, tg, L, angle_deg, az, grav):
    """A short limb for a strip: leaves pos at angle_deg off tg, turning by az, drooping with grav."""
    D = _spread(tg, math.radians(angle_deg), az)
    pts = _grow(rng, pos, D, np.full(3, L / 3.0), 4.0, grav)
    return _branch(pts, 2, lambda s, p: np.zeros(len(p)))


def _conifer_foliage(rng, branches, trunk, P, H, sparse):
    """Conifer foliage as strips: a strip on each first-level limb from 15% out to the tip, 2-4 side strips per limb,
    and a leader of 3 short strips at the top. Returns verts, quads and a colour value per quad (0 near the trunk,
    1 at the tips)."""
    grav = P["levels"][0].get("grav", 0.0)
    pieces = []

    def strip(b, t0, n, wf):
        pieces.append(_strip_geo(b, t0, n, wf))

    if P.get("tufts"):
        # a flat rosette of 4-7 short strips at every twig end, fanned outward and facing mostly up
        spots = []
        for b in branches:
            if b["level"] == 0 or (sparse and rng.random() > 0.5):
                continue
            spots.append((b["pts"][-1], 1.0))                # every twig end
            if b["level"] in (1, 2):
                for t in (0.45, 0.7):                        # and pads part way along each limb and fork
                    spots.append((_sample(b, t)[0], 0.8))
        for p, scale in spots:
            # a foliage pad: a wide flat rosette with a smaller, raised one turned half a step over it to fill the gaps
            k = int(rng.integers(8, 11))
            L = H * rng.uniform(0.05, 0.065) * scale
            ph = rng.uniform(0, TWO_PI)
            for layer, (lk, ang, lift) in enumerate(((1.0, (74.0, 82.0), 0.0), (0.65, (55.0, 65.0), 0.12))):
                q = p + np.array([0.0, 0.0, lift * L])
                for j in range(k):
                    sb = _side(rng, q, ZUP, L * lk * rng.uniform(0.85, 1.1), rng.uniform(*ang),
                               ph + TWO_PI * (j + 0.5 * layer) / k + rng.normal(0, 0.15), 0.0)
                    strip(sb, 0.0, 3, 0.9)
        branches = []
    for b in branches:
        if b["level"] != 1 or (sparse and rng.random() > 0.4):
            continue
        strip(b, P["strip_t0"], 6, P["width"])
        for _ in range(int(rng.integers(3, 6))):
            p, tg, _ = _sample(b, rng.uniform(0.35, 0.7))
            sb = _side(rng, p, tg, 0.4 * b["total"], rng.uniform(40.0, 60.0), rng.uniform(0, TWO_PI), grav)
            strip(sb, 0.0, 4, 0.4)
    top = trunk["pts"][-1]
    for k in (range(0) if P.get("tufts") else range(3)):
        sb = _side(rng, top, ZUP, 0.08 * H, rng.uniform(12.0, 22.0), k * 2.1, 0.0)
        strip(sb, 0.0, 4, 0.5)
    if not pieces:
        return np.zeros((0, 3)), np.zeros((0, 4), dtype=np.int64), np.zeros(0)
    V, Q, VAL = [], [], []
    base = 0
    for verts, u in pieces:
        n = len(u)
        i = np.arange(n - 1)[:, None]
        c = np.arange(2)[None, :]
        q = np.stack([base + i * 3 + c, base + i * 3 + c + 1, base + (i + 1) * 3 + c + 1, base + (i + 1) * 3 + c],
                     axis=-1).reshape(-1, 4)
        um = np.repeat(0.5 * (u[:-1] + u[1:]), 2)
        VAL.append(np.clip(0.2 + 0.75 * um + rng.normal(0.0, 0.06, len(um)), 0.0, 1.0))
        V.append(verts)
        Q.append(q)
        base += 3 * n
    return np.vstack(V), np.vstack(Q), np.concatenate(VAL)


# ------------------------------------------------------------------------------------------------------------ growth
def _attach(rng, lv, t0, t1, span):
    """(t, azimuth) for each child: whorls at one height, or a spiral (137.5 degrees) spread along the parent."""
    out = []
    if "centres" in lv:                                  # clumps of limbs at a few heights
        for c in lv["centres"]:
            k = int(rng.integers(lv["per"][0], lv["per"][1] + 1))
            ph = rng.uniform(0, TWO_PI)
            for j in range(k):
                out.append((float(c + rng.normal(0, 0.015)), ph + TWO_PI * j / k + rng.normal(0, 0.3)))
        return out
    if "whorl" in lv:
        nw = max(1, int(round(span / lv["whorl"])))
        ts = np.linspace(t0, t1, nw) if nw > 1 else [0.5 * (t0 + t1)]
        for t in ts:
            k = int(rng.integers(lv["wn"][0], lv["wn"][1] + 1))
            ph = rng.uniform(0, TWO_PI)
            for j in range(k):
                out.append((float(t) + rng.normal(0, 0.02), ph + TWO_PI * j / k + rng.normal(0, 0.25)))
        return out
    n = int(rng.integers(lv["n"][0], lv["n"][1] + 1))
    ph = rng.uniform(0, TWO_PI)
    for i in range(n):
        t = t0 + (t1 - t0) * (i + rng.uniform(0.15, 0.85)) / n
        out.append((float(t), ph + i * GOLDEN + rng.normal(0, 0.25)))
    return out


def _sides(ctx, level):
    return int(min(12, max(5, round(SIDES[level] * ctx["ls"]))))


def _grow_branch(ctx, pos, d, L, r0, level, lv):
    if ctx["P"].get("broken") and level >= 1 and ctx["rng"].random() < 0.35:
        L *= ctx["rng"].uniform(0.5, 0.8)            # snapped tip: the limb ends early, the end is left open
    nseg = max(2, int(round(SEGS[level] * ctx["ls"])))
    pts = _grow(ctx["rng"], pos, d, np.full(nseg, L / nseg), lv["curv"], lv["grav"])
    tip = ctx["P"]["tip"]
    b = _branch(pts, level, lambda s, p: r0 * (1.0 - (1.0 - tip) * s ** 0.9))
    ctx["branches"].append(b)
    _children(ctx, b)


def _children(ctx, b):
    P = ctx["P"]
    if not P["levels"] or b["level"] >= len(P["levels"]):
        return
    lv = P["levels"][b["level"]]
    rng, H = ctx["rng"], ctx["H"]
    t0 = P["clear"] if b["level"] == 0 else 0.15
    t1 = 0.97
    for t, az in _attach(rng, lv, t0, t1, (t1 - t0) * b["total"]):
        if P.get("broken") and rng.random() < 0.1:
            continue
        pos, tang, r_par = _sample(b, t)
        u = (pos[2] / H - P["clear"]) / max(1e-6, 1.0 - P["clear"])
        e = _envelope(P["crown"], u)
        L = b["total"] * lv["frac"] * (0.3 + 0.7 * e) * rng.uniform(0.75, 1.2)
        d = _spread(tang, math.radians(rng.uniform(*lv["down"])), az)
        r0 = r_par * min(0.9, max(0.3, (L / b["total"]) ** 1.3))   # pipe model: thinner than the parent where it leaves
        if r0 < ctx["rmin"]:
            continue
        _grow_branch(ctx, pos, d, L, r0, b["level"] + 1, lv)


def _leaf_sites(P, branches):
    """Attachment points for leaf clumps: branch tips and the outer part of the last level, as positions and tangents."""
    pos, tan = [], []
    for b in branches:
        if P.get("dense") and b["level"] >= 2:
            m = max(1, int(b["total"] / 0.5))
            ts = list((np.arange(m) + 0.5) / m)                 # clumps all along the inner twigs
        elif b["level"] == 0:
            ts = [1.0]
        elif b["level"] == 1:
            ts = [0.2, 0.4, 0.6, 0.8, 0.95]
        elif b["level"] == 2:
            ts = [0.3, 0.5, 0.7, 0.9, 1.0] if b["kids"] else [0.4, 0.7, 1.0]
        else:
            ts = [0.4, 0.7, 1.0] if P.get("needle") else [0.35, 0.6, 0.85, 1.0]
        for t in ts:
            p, d, _ = _sample(b, t)
            pos.append(p)
            tan.append(d)
    return np.array(pos).reshape(-1, 3), np.array(tan).reshape(-1, 3)


# ------------------------------------------------------------------------------------------------------------ materials
def _ramp(nodes, stops):
    """A colour ramp with stops [(position, sRGB 0-1 colour), ...] (linear in the node)."""
    node = nodes.new("ShaderNodeValToRGB")
    els = node.color_ramp.elements
    els[0].position = stops[0][0]
    els[0].color = core.to_linear(list(stops[0][1]) + [1.0])
    els[1].position = stops[1][0]
    els[1].color = core.to_linear(list(stops[1][1]) + [1.0])
    for pos, col in stops[2:]:
        e = els.new(pos)
        e.color = core.to_linear(list(col) + [1.0])
    return node


def _pair(base, dark, light):
    return (tuple(min(1.0, c * dark) for c in base), tuple(min(1.0, c * light) for c in base))


def _bark_material(name, P, override, marks, H):
    mat = bpy.data.materials.new(name)
    checkpoints.note_new("materials", mat.name)
    mat.use_nodes = True
    nt = mat.node_tree
    nodes, links = nt.nodes, nt.links
    bsdf = next(n for n in nodes if n.type == "BSDF_PRINCIPLED")
    if override is not None:
        dark, light = _pair(override, 0.55, 1.2)
    else:
        dark = tuple(c / 255.0 for c in P["bark"][0])
        light = tuple(c / 255.0 for c in P["bark"][1])
    tc = nodes.new("ShaderNodeTexCoord")
    mp = nodes.new("ShaderNodeMapping")
    nz = nodes.new("ShaderNodeTexNoise")
    warm = P.get("warm_top") and override is None
    if marks:                                  # birch: pale bark with dark horizontal lenticels
        mp.inputs["Scale"].default_value = (2.0, 2.0, 12.0)
        ramp = _ramp(nodes, [(0.0, light), (0.5, light), (0.54, dark), (1.0, light)])
    else:
        mp.inputs["Scale"].default_value = (3.0, 3.0, 1.2)
        ramp = _ramp(nodes, [(0.0, dark), (1.0, light)])
    nz.inputs["Scale"].default_value = 1.0
    nz.inputs["Detail"].default_value = 8.0
    links.new(tc.outputs["Object"], mp.inputs["Vector"])
    links.new(mp.outputs["Vector"], nz.inputs["Vector"])
    links.new(nz.outputs["Fac"], ramp.inputs["Fac"])
    if warm:
        # the upper trunk (above 40% of the height) shifts to a warm orange-brown
        sep = nodes.new("ShaderNodeSeparateXYZ")
        links.new(tc.outputs["Object"], sep.inputs["Vector"])
        mr = nodes.new("ShaderNodeMapRange")
        mr.inputs["From Min"].default_value = 0.4 * H
        mr.inputs["From Max"].default_value = 0.9 * H
        mr.inputs["To Min"].default_value = 0.0
        mr.inputs["To Max"].default_value = 1.0
        links.new(sep.outputs["Z"], mr.inputs["Value"])
        mix = nodes.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        floats = [i for i in mix.inputs if i.type == "VALUE"]
        cols = [i for i in mix.inputs if i.type == "RGBA"]
        out = next(o for o in mix.outputs if o.type == "RGBA")
        warm_rgb = core.to_linear([0.62, 0.36, 0.20, 1.0])
        links.new(mr.outputs["Result"], floats[0])
        links.new(ramp.outputs["Color"], cols[0])
        cols[1].default_value = warm_rgb
        links.new(out, bsdf.inputs["Base Color"])
    else:
        links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.9
    return mat


def _leaf_colours(P, override):
    """Dark and light sRGB ends of the foliage ramp. Conifers: their own dark-to-light pair. Broadleaf: about +-15%
    around the mean colour with a slight hue shift."""
    if P.get("needle"):
        return (tuple(c / 255.0 for c in P["leaf"][0]), tuple(c / 255.0 for c in P["leaf"][1]))
    if override is not None:
        base = np.array(override, dtype=np.float64)
    else:
        base = (np.array(P["leaf"][0], dtype=np.float64) + np.array(P["leaf"][1], dtype=np.float64)) / 510.0
    dark = tuple(float(c) for c in np.clip(base * np.array([0.85, 0.90, 0.85]), 0, 1))
    light = tuple(float(c) for c in np.clip(base * np.array([1.15, 1.08, 1.15]), 0, 1))
    return dark, light


def _leaf_material(name, dark, light):
    mat = bpy.data.materials.new(name)
    checkpoints.note_new("materials", mat.name)
    mat.use_nodes = True
    nt = mat.node_tree
    nodes, links = nt.nodes, nt.links
    bsdf = next(n for n in nodes if n.type == "BSDF_PRINCIPLED")
    attr = nodes.new("ShaderNodeAttribute")
    attr.attribute_type = "GEOMETRY"
    attr.attribute_name = "mf_leaf"            # per-card value 0..1: each card a little lighter or darker
    ramp = _ramp(nodes, [(0.0, dark), (1.0, light)])
    links.new(attr.outputs["Fac"], ramp.inputs["Fac"])
    links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.55
    mat.use_backface_culling = False
    return mat


def _mesh_object(name, verts, quads, tris, coll, loc, smooth=False, card_vals=None, mat=None):
    me = bpy.data.meshes.new(name)
    faces = [tuple(f) for f in np.asarray(quads).tolist()] + [tuple(f) for f in np.asarray(tris).tolist()]
    me.from_pydata(np.asarray(verts, dtype=np.float64).reshape(-1, 3).tolist(), [], faces)
    me.update()
    if smooth and len(me.polygons):
        me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    if card_vals is not None and len(card_vals):
        att = me.attributes.new("mf_leaf", "FLOAT", "FACE")
        att.data.foreach_set("value", [float(x) for x in card_vals])
    if mat is not None:
        me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    coll.objects.link(ob)
    ob.location = loc
    return ob


# ------------------------------------------------------------------------------------------------------------ tool
def _srgb_color(a, key):
    col = a.get(key)
    if col is None:
        return None
    if len(col) not in (3, 4) or any(not 0.0 <= float(c) <= 1.0 for c in col):
        raise ToolError("BAD_ARGUMENT", "%s must be [r, g, b] in sRGB, 0 to 1" % key)
    return [float(c) for c in col[:3]]


@tool("create_tree")
def create_tree(a):
    species = a.get("species") or "oak"
    P = SPECIES.get(species)
    if P is None:
        raise ToolError("BAD_ARGUMENT", "Unknown species %r" % species, hint="One of: %s" % ", ".join(SPECIES))
    H = float(a["height"]) if a.get("height") is not None else P["height"]
    if not (0.3 <= H <= 80.0):
        raise ToolError("BAD_ARGUMENT", "height must be 0.3 to 80 m, got %r" % H,
                        hint="Typical heights: oak 9, birch 12, pine 16, spruce 14, palm 8, bush 1.6, dead 7 m.")
    seed = int(a.get("seed") or 0)
    name = a.get("name") or "Tree"
    leaves_mode = a.get("leaves") or "full"
    if species == "dead" or P.get("leaf") is None:
        leaves_mode = "none"
    lod = a.get("lod") or "medium"
    if lod not in LOD:
        raise ToolError("BAD_ARGUMENT", "lod must be low, medium or high, got %r" % lod)
    ls, _, ll = LOD[lod]
    loc = [float(x) for x in (a.get("location") or [0.0, 0.0, 0.0])]
    bark_override = _srgb_color(a, "bark_color")
    leaf_override = _srgb_color(a, "leaf_color")

    rng = np.random.default_rng(seed)
    palm = bool(P.get("palm"))
    ctx = dict(P=P, H=H, rng=rng, ls=ls, rmin=max(0.0012, 0.00024 * H), branches=[])

    # ---- trunk: a curved path, root flare and taper (palm: ring bands, no side branches)
    NT = max(6, int(round(SEGS[0] * ls)))
    frac = (np.arange(NT + 1) / NT) ** 1.4          # short segments at the root
    lengths = np.diff(frac) * H
    if palm:
        bend = _unit(rng.normal(size=3) * np.array([1.0, 1.0, 0.0]))
        d0 = _unit(ZUP + bend * math.sin(math.radians(P["lean"])))
    else:
        az = rng.uniform(0, TWO_PI)
        lean = math.radians(P["lean"] * rng.uniform(0.3, 1.0))
        d0 = np.array([math.sin(lean) * math.cos(az), math.sin(lean) * math.sin(az), math.cos(lean)])
        bend = None
    pts = _grow(rng, (0.0, 0.0, 0.0), d0, lengths, P["curv"], 0.0, bend=bend)
    R0 = P["ratio"] * H
    F = P["flare"]

    def trunk_rad(s, p):
        r = R0 * (1.0 - P["taper"] * s ** 1.2)
        if palm:
            return r * (1.0 + 0.07 * (0.5 + 0.5 * np.cos(TWO_PI * p[:, 2] / 0.42)) ** 10)
        z = np.clip(p[:, 2] / H, 0.0, None)
        return r * (1.0 + (F - 1.0) * np.clip(1.0 - z / 0.04, 0.0, 1.0) ** 2)

    trunk = _branch(pts, 0, trunk_rad)
    ctx["branches"].append(trunk)
    _children(ctx, trunk)
    if palm:
        nf = int(rng.integers(P["fronds"][0], P["fronds"][1] + 1))
        top = trunk["pts"][-1]
        for k in range(nf):
            az = TWO_PI * k / nf + rng.normal(0, 0.15)
            el = math.radians(rng.uniform(15.0, 40.0))
            d = np.array([math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el)])
            _grow_branch(ctx, top, d, H * 0.45 * rng.uniform(0.9, 1.1), 0.012, 1, dict(curv=8.0, grav=0.5))
    branches = ctx["branches"]

    # ---- branch tubes, one joined mesh
    tv, tq, tt = [], [], []
    off = 0
    for b in branches:
        is_trunk = b is trunk
        sides = _sides(ctx, 0) if is_trunk else _sides(ctx, min(3, b["level"]))
        lobe = (P["lobes"], P["lobe_amp"]) if (is_trunk and P["lobes"]) else None
        v, q, t = _tube(b, sides, rng.uniform(0, TWO_PI), off, lobe=lobe, cap_base=is_trunk)
        tv.append(v)
        tq.append(q)
        tt.append(t)
        off += len(v)
    trunk_v = np.vstack(tv)
    trunk_q = np.vstack(tq)
    trunk_t = np.vstack(tt)
    tri_total = 2 * len(trunk_q) + len(trunk_t)

    # ---- leaves: clumps of cards, one mesh
    leaf_v = np.zeros((0, 3))
    leaf_q = np.zeros((0, 4), dtype=np.int64)
    card_vals = None
    n_cards = 0
    if leaves_mode != "none" and P.get("needle"):
        leaf_v, leaf_q, card_vals = _conifer_foliage(rng, branches, trunk, P, H, leaves_mode == "sparse")
        n_cards = len(leaf_q)
    elif leaves_mode != "none":
        chunks = []                                  # (base, direction, length, width ratio) per card
        if palm:
            for f in [b for b in branches if b["level"] == 1]:
                for t in np.linspace(0.12, 0.98, 15):
                    p, tg, _ = _sample(f, t)
                    sd = np.cross(tg, ZUP)
                    if np.linalg.norm(sd) < 1e-6:
                        sd = np.cross(tg, XUP)
                    sd = _unit(sd)
                    for sg in (1.0, -1.0):
                        D = _unit(tg * 0.5 + sg * sd * 0.8 - ZUP * 0.35)
                        L = H * 0.13 * (1.0 - 0.5 * t) * rng.uniform(0.9, 1.1)
                        chunks.append((p[None, :], D[None, :], np.array([L]), np.array([P["width"]]), np.array([rng.uniform(0, 1)])))
        else:
            site_pos, site_tan = _leaf_sites(P, branches)
            S = len(site_pos)
            site_val = rng.uniform(0.0, 1.0, S)
            if S and P["cards"]:
                keep = np.ones(S, dtype=bool) if leaves_mode == "full" else rng.random(S) < 0.4
                counts = np.maximum(2, np.round((P["cards"] + rng.integers(-2, 4, size=S)) * ll)).astype(int)
                counts = np.where(keep, counts, 0)
                idx = np.repeat(np.arange(S), counts)
                N = len(idx)
                if N:
                    T = site_tan[idx]
                    droop = 0.3 if P.get("needle") else 0.15
                    D = _unit(_unit(T + P["spread"] * rng.normal(size=(N, 3))) + np.array([0.0, 0.0, -droop]))
                    L = P["card"] * H * rng.uniform(0.8, 1.2, N)
                    base = site_pos[idx] + rng.normal(size=(N, 3)) * (P["card"] * H * 0.3)
                    vals = np.clip(site_val[idx] + rng.normal(0.0, 0.08, N), 0.0, 1.0)
                    chunks.append((base, D, L, np.full(N, P["width"]), vals))
        if chunks:
            base = np.vstack([c[0] for c in chunks])
            D = np.vstack([c[1] for c in chunks])
            L = np.concatenate([c[2] for c in chunks])
            ratio = np.concatenate([c[3] for c in chunks])
            vals = np.concatenate([c[4] for c in chunks])
            leaf_v, leaf_q, n_cards = _cards(base, D, L, ratio, rng.normal(size=(len(base), 3)))
            card_vals = np.repeat(vals, len(CARD_T) - 1)
    leaf_tris = 2 * len(leaf_q)
    tri_total += leaf_tris

    # height is the overall top of the tree, crown included: scale the finished tree uniformly onto it
    # the root rings tilt with the lean, so the lowest point can dip below the ground: stand the tree on z = 0 first
    zs = [trunk_v[:, 2], leaf_v[:, 2]] if n_cards else [trunk_v[:, 2]]
    lo = min(float(z.min()) for z in zs)
    hi = max(float(z.max()) for z in zs)
    if hi - lo > 1e-9:
        f = H / (hi - lo)
        trunk_v = (trunk_v - [0.0, 0.0, lo]) * f
        leaf_v = (leaf_v - [0.0, 0.0, lo]) * f

    # ---- objects in a collection named after the tree
    coll = geo.kit_collection(name)
    trunk_mat = leaf_mat = None
    if a.get("material", True):
        trunk_mat = _bark_material(name + "_Bark", P, bark_override, P.get("marks", False), H)
        if n_cards:
            leaf_mat = _leaf_material(name + "_Leaves_Mat", *_leaf_colours(P, leaf_override))
    trunk_obj = _mesh_object(name + "_Trunk", trunk_v, trunk_q, trunk_t, coll, loc, smooth=True, mat=trunk_mat)
    leaves_obj = _mesh_object(name + "_Leaves", leaf_v, leaf_q, np.zeros((0, 3), dtype=np.int64), coll, loc,
                              card_vals=card_vals, mat=leaf_mat)

    allv = np.vstack([trunk_v, leaf_v]) if n_cards else trunk_v
    dims = allv.max(axis=0) - allv.min(axis=0)
    return {
        "objects": [trunk_obj.name, leaves_obj.name],
        "collection": coll.name,
        "dimensions": rnd(dims, 3),
        "triangles": int(tri_total),
        "branch_count": len(branches) - 1,
        "leaf_count": int(n_cards),
        "species": species,
        "height": rnd(H, 3),
        "seed": seed,
        "lod": lod,
        "leaves": leaves_mode,
        "location": rnd(loc, 3),
    }
