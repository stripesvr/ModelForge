"""create_vehicle: a finished road vehicle in one call.

The body is lofted from cross-sections along the length (front at -Y), each a rounded rectangle whose upper part leans
in (tumblehome) above the belt line, following a side profile and plan taper chosen by kind. Wheel arches are cut
with booleans, windows are inset and recessed into the body itself so pillars and frames come for free, and wheels,
lights, grille, bumpers, mirrors and door handles are added in place. Wheels touch the ground at z = 0.
"""
import math

import bmesh
import bpy
from mathutils import Matrix, Vector

from . import checkpoints, core, geo
from .core import ToolError, rnd, tool

# Side profiles: (t along the length 0 = front .. 1 = back, top height as a fraction of total height).
# hood/roof/tail break points for each kind; bottom is the sill line above ground clearance.
_PROFILES = {
    "hatchback": dict(top=[(0.0, 0.42), (0.02, 0.52), (0.08, 0.6), (0.24, 0.66), (0.47, 0.985), (0.58, 1.0), (0.86, 0.975), (0.93, 0.85), (0.985, 0.62), (1.0, 0.5)],
                      ws=(0.24, 0.47), rear=(0.86, 0.985), belt=0.64, doors=2, wheelbase=(0.17, 0.83), rw=0.2),
    "sedan": dict(top=[(0.0, 0.44), (0.02, 0.54), (0.08, 0.62), (0.28, 0.68), (0.45, 0.98), (0.55, 1.0), (0.7, 0.98), (0.82, 0.74), (0.97, 0.7), (1.0, 0.56)],
                  ws=(0.28, 0.45), rear=(0.7, 0.82), belt=0.66, doors=4, wheelbase=(0.17, 0.81), rw=0.2),
    "coupe": dict(top=[(0.0, 0.4), (0.02, 0.5), (0.08, 0.57), (0.3, 0.62), (0.5, 0.98), (0.58, 1.0), (0.68, 0.96), (0.86, 0.72), (0.97, 0.66), (1.0, 0.52)],
                  ws=(0.3, 0.5), rear=(0.68, 0.86), belt=0.62, doors=2, wheelbase=(0.18, 0.8), rw=0.21),
    "suv": dict(top=[(0.0, 0.5), (0.02, 0.6), (0.07, 0.66), (0.2, 0.7), (0.36, 0.99), (0.45, 1.0), (0.9, 0.99), (0.96, 0.92), (0.995, 0.7), (1.0, 0.58)],
                ws=(0.2, 0.36), rear=(0.9, 0.995), belt=0.62, doors=4, wheelbase=(0.17, 0.82), rw=0.19),
    "van": dict(top=[(0.0, 0.48), (0.02, 0.58), (0.06, 0.66), (0.12, 0.72), (0.27, 0.99), (0.33, 1.0), (0.97, 1.0), (0.99, 0.94), (1.0, 0.6)],
                ws=(0.12, 0.27), rear=(0.97, 1.0), belt=0.6, doors=2, wheelbase=(0.15, 0.8), rw=0.16),
    "pickup": dict(top=[(0.0, 0.5), (0.02, 0.6), (0.07, 0.66), (0.22, 0.7), (0.34, 0.99), (0.4, 1.0), (0.52, 0.99), (0.55, 0.7), (1.0, 0.7)],
                   ws=(0.22, 0.34), rear=(0.52, 0.55), belt=0.66, doors=2, wheelbase=(0.16, 0.8), rw=0.2, bed=(0.56, 0.99)),
}
_DEFAULT_SIZE = {"hatchback": (3.9, 1.75, 1.48), "sedan": (4.7, 1.82, 1.45), "coupe": (4.4, 1.82, 1.32), "suv": (4.6, 1.9, 1.72),
                 "van": (4.9, 1.95, 1.95), "pickup": (5.3, 1.95, 1.8)}


def _interp(pts, t):
    for (t0, v0), (t1, v1) in zip(pts, pts[1:]):
        if t0 <= t <= t1:
            k = (t - t0) / max(1e-9, t1 - t0)
            k = k * k * (3 - 2 * k) if (t1 - t0) > 0.05 else k
            return v0 + (v1 - v0) * k
    return pts[-1][1] if t > pts[-1][0] else pts[0][1]


def _section(cz, hw, hh, n, count):
    """A car cross-section: a squarer lower half (flat floor, near-vertical sides) and a rounder top. The points are
    spaced evenly along the outline (not by angle, which bunches them in the corners and leaves the flat sides
    nearly bare), so creases and the shoulder line have vertices to live on, and every section's point j sits at the
    same place round its outline."""
    dense = []
    m = count * 12
    for j in range(m):
        th = -math.pi / 2 + 2 * math.pi * j / m
        c, s = math.cos(th), math.sin(th)
        e = n * 1.6 if s < 0 else n
        dense.append((hw * math.copysign(abs(c) ** (2.0 / e), c), cz + hh * math.copysign(abs(s) ** (2.0 / e), s)))
    dense.append(dense[0])
    cum = [0.0]
    for (x0, z0), (x1, z1) in zip(dense, dense[1:]):
        cum.append(cum[-1] + math.hypot(x1 - x0, z1 - z0))
    total = cum[-1]
    out, k = [], 0
    for j in range(count):
        target = total * j / count
        while cum[k + 1] < target:
            k += 1
        f = (target - cum[k]) / max(1e-12, cum[k + 1] - cum[k])
        (x0, z0), (x1, z1) = dense[k], dense[k + 1]
        out.append((x0 + (x1 - x0) * f, z0 + (z1 - z0) * f))
    return out


@tool("create_vehicle")
def create_vehicle(a):
    kind = a["kind"]
    P = _PROFILES[kind]
    L, W, H = a.get("size") or _DEFAULT_SIZE[kind]
    swapped = W > L
    if swapped:                      # a car is always longer than it is wide: take the bigger of the two as the length
        L, W = W, L
    name = a["name"]
    base = Vector(a["location"])
    R = a.get("wheel_radius") or H * P["rw"] * (1.0 if kind not in ("suv", "pickup") else 1.1)
    clear = a.get("ground_clearance") or R * 0.42
    sill = clear + R * 0.05
    tumble = a["tumblehome"]
    belt = H * P["belt"]
    coll = geo.kit_collection(name) if a["collection"] else None
    stations = a["detail"] * 2
    ring = 128
    wb = P["wheelbase"]
    axles = [(-L / 2 + L * wb[0]), (-L / 2 + L * wb[1])]

    def top_at(t):
        return H * _interp(P["top"], t)

    def half_w(t):
        # plan taper: rounded nose and tail
        e = min(t, 1 - t)
        k = 1.0 - 0.16 * max(0.0, 1 - e / 0.12) ** 2
        return W / 2 * k

    def bottom_at(t):
        e = min(t, 1 - t)
        return sill + (H * 0.12) * max(0.0, 1 - e / 0.07) ** 2

    loops = []
    ts = [0.5 - 0.5 * math.cos(math.pi * i / (stations - 1)) for i in range(stations)]
    for t in ts:
        y = -L / 2 + L * t
        zt, zb, hw = top_at(t), bottom_at(t), half_w(t)
        cz, hh = (zt + zb) / 2, (zt - zb) / 2
        pts = _section(cz, hw, hh, a["boxiness"], ring)
        loop = []
        crease_z = belt - H * 0.075
        shoulder_z = belt - H * 0.035
        # how much of a cabin this station has: 0 over the hood and boot, 1 under the roof
        ends = min(1.0, min(t, 1 - t) / 0.1)

        def sm(v):
            v = max(0.0, min(1.0, v))
            return v * v * (3 - 2 * v)
        # ramped along the length from the windscreen base to the back of the glasshouse, so the ledge grows in smoothly
        cab = sm((t - P["ws"][0] + 0.01) / 0.12) * sm((P["rear"][1] + 0.005 - t) / 0.08) if zt > belt + H * 0.03 else 0.0
        for x, z in pts:
            if z > belt and zt > belt + 0.02:
                k = (z - belt) / max(1e-6, zt - belt)
                x *= 1.0 - tumble * k ** 1.3
                # the glass sits inboard of the body side: a ledge along the shoulder, as on every real car, so the
                # cabin reads as a separate glasshouse on the body instead of the whole car being one pillow
                x *= 1.0 - 0.075 * cab * sm((z - belt) / (H * 0.035))
            elif z < shoulder_z:
                # below the shoulder the side tucks in towards the sill, so the widest line catches the light
                x *= 1.0 - 0.035 * ends * sm((shoulder_z - z) / max(1e-6, shoulder_z - zb)) ** 1.4
            # a shoulder crease along the side: a sharp highlight line every real car body has
            x += math.copysign(H * 0.009 * math.exp(-((z - crease_z) / (H * 0.014)) ** 2) * ends, x)
            loop.append((x, y, z))
        loops.append(loop)
    bm = bmesh.new()
    geo.loft(bm, loops, mat=0, cap_start=True, cap_end=True)
    body = geo.make_object(name, bm, [], base, smooth_angle=50, collection=coll)

    # pickup bed: cut the open box out of the back
    cutters = []

    def cutter(mk):
        bmc = bmesh.new()
        mk(bmc)
        me = bpy.data.meshes.new(name + "_cut")
        bmc.to_mesh(me)
        bmc.free()
        ob = bpy.data.objects.new(name + "_cut", me)
        core.scene().collection.objects.link(ob)
        ob.location = base
        cutters.append(ob)
        return ob

    if "bed" in P:
        b0, b1 = P["bed"]
        cutter(lambda bmc: geo.rounded_box(bmc, (W * 0.84, L * (b1 - b0), H), radius=0.03, edge_radius=0.0, segments=2,
                                           m=Matrix.Translation((0, -L / 2 + L * (b0 + b1) / 2, H * 0.7 + H / 2 - H * 0.2))))
    # wheel arches
    ar = R * a["arch_ratio"]
    for y in axles:
        cutter(lambda bmc, y=y: geo.lathe(bmc, [(0, -W), (ar, -W), (ar, W), (0, W)], 40,
                                           m=Matrix.Translation((0, y, R)) @ Matrix.Rotation(math.pi / 2, 4, "Y")))
    for c in cutters:
        md = body.modifiers.new("cut", "BOOLEAN")
        md.operation = "DIFFERENCE"
        md.solver = "EXACT"
        md.object = c
    dg = bpy.context.evaluated_depsgraph_get()
    newme = bpy.data.meshes.new_from_object(body.evaluated_get(dg))
    old = body.data
    body.modifiers.clear()
    body.data = newme
    newme.name = name
    newme.materials.clear()
    bpy.data.meshes.remove(old)
    for c in cutters:
        me = c.data
        bpy.data.objects.remove(c, do_unlink=True)
        bpy.data.meshes.remove(me)

    # materials and windows on the body itself
    paint = geo.material(name + "_Paint", a["paint_preset"], a.get("color") or (0.72, 0.06, 0.05), L)
    glass = geo.material(name + "_Glass", "glass", a.get("glass_color") or (0.04, 0.05, 0.06), L)
    trim = geo.flat_material(name + "_Trim", (0.13, 0.13, 0.14), 0.55)      # black plastic trim is about sRGB 35, not 9
    body.data.materials.append(paint)
    for p in body.data.polygons:
        p.use_smooth = True
    try:
        body.data.set_sharp_from_angle(angle=math.radians(50))
    except Exception:
        pass
    made = [body]

    # wheels
    wheels = []
    tw = W / 2 - R * 0.42
    for i, y in enumerate(axles):
        for side, sx in (("L", -1), ("R", 1)):
            wn = "%s_Wheel_%s%s" % (name, "F" if i == 0 else "B", side)
            from .tools_kits import run_tool
            run_tool("create_wheel", {"name": wn, "radius": R, "width": R * 0.62, "location": list(base + Vector((sx * tw, y, R))),
                                      "axis": "x", "facing": "+" if sx > 0 else "-", "style": a["wheel_style"], "spokes": 5})
            w = bpy.data.objects[wn]
            wheels.append(w)
    made += wheels

    # lights, grille, plate, mirrors, handles (all laid on the real surface)
    from .tools_kits import conform_panel
    bvh = geo.bvh_of(body)
    details = bmesh.new()
    # 0 head glass (emissive warm white), 1 tail (red), 2 chrome, 3 dark trim, 4 plate
    fz = top_at(0.03)
    hl_z = min(belt - H * 0.08, fz - H * 0.07)

    def panel(side, u_x, z, w, h, mat, r=0.02, off=0.004, thick=0.006, res=16):
        n = geo.SIDES[side]
        y_edge = (-L / 2 - 1) if side == "front" else (L / 2 + 1)
        if side in ("front", "back"):
            p = Vector((u_x, y_edge, z)) + base
            m = Matrix.Translation(p) @ geo.frame_from_normal(n).to_4x4()
        else:
            p = Vector(((-W if side == "left" else W), u_x, z)) + base
            m = Matrix.Translation(p) @ geo.frame_from_normal(n).to_4x4()
        from .tools_kits import conform_panel
        conform_panel(bvh, m, geo.rounded_rect(w, h, r, 4), off, res, thick, mat, bm=details)

    # windows: clean outlines laid 3 mm proud of the body, following its curves
    glass_bm = bmesh.new()
    ws0, ws1 = P["ws"]
    r0, r1 = P["rear"]
    mg = H * 0.05

    def cab_x(t, z):
        zt = top_at(t)
        k = max(0.0, min(1.0, (z - belt) / max(1e-6, zt - belt)))
        return half_w(t) * (1.0 - tumble * k ** 1.3)

    def lay(world_pts, normal, res=48):
        c = sum(world_pts, Vector()) / len(world_pts)
        fr = Matrix.Translation(c) @ geo.frame_from_normal(normal).to_4x4()
        inv = fr.inverted()
        poly = [(inv @ q).to_2d()[:] for q in world_pts]
        area = sum(poly[i][0] * poly[(i + 1) % len(poly)][1] - poly[(i + 1) % len(poly)][0] * poly[i][1] for i in range(len(poly)))
        if area < 0:
            poly.reverse()
        off = max(0.004, H * 0.005)
        conform_panel(bvh, fr, poly, off, res, off * 0.6, 0, bm=glass_bm, min_facing=0.4)     # real glass is 4-5 mm thick

    def Y(t):
        return -L / 2 + L * t

    zb = belt + H * 0.025
    # windscreen
    tb, tt = ws0 + 0.015, ws1 - 0.012
    zb_ws = max(zb, top_at(tb) - H * 0.005)
    zt_ws = top_at(tt) - H * 0.03
    pts = [Vector((-cab_x(tb, zb_ws) * 0.88, Y(tb), zb_ws)), Vector((cab_x(tb, zb_ws) * 0.88, Y(tb), zb_ws)),
           Vector((cab_x(tt, zt_ws) * 0.8, Y(tt), zt_ws)), Vector((-cab_x(tt, zt_ws) * 0.8, Y(tt), zt_ws))]
    nrm = (pts[1] - pts[0]).cross(pts[3] - pts[0]).normalized()
    if nrm.y > 0:
        nrm = -nrm
    lay([p + base for p in pts], nrm)
    # rear window
    if r1 - r0 > 0.01:
        tb, tt = r1 - 0.012, r0 + 0.01
        zb_r = max(zb + H * 0.04, top_at(tb) + H * 0.01) if kind != "van" else belt + H * 0.08
        zb_r = min(zb_r, top_at(tt) - H * 0.12)
        zt_r = top_at(tt) - H * 0.04
        if kind == "van":
            tb = tt = 0.999
        pts = [Vector((cab_x(tb, zb_r) * 0.8, Y(tb), zb_r)), Vector((-cab_x(tb, zb_r) * 0.8, Y(tb), zb_r)),
               Vector((-cab_x(tt, zt_r) * 0.78, Y(tt), zt_r)), Vector((cab_x(tt, zt_r) * 0.78, Y(tt), zt_r))]
        nrm = (pts[1] - pts[0]).cross(pts[3] - pts[0]).normalized()
        if nrm.length < 0.5 or kind == "van":
            nrm = Vector((0, 1, 0))
        if nrm.y < 0:
            nrm = -nrm
        lay([p + base for p in pts], nrm)
    # side windows: front edge follows the A pillar, top follows the roof, rear edge the C pillar
    fa_b = ws0 + 0.55 * (ws1 - ws0)
    fa_t = ws1 + 0.015
    ra_t = r0 - 0.015
    ra_b = {"hatchback": r0 + 0.4 * (r1 - r0), "suv": r0 + 0.45 * (r1 - r0), "sedan": r0 + 0.45 * (r1 - r0), "coupe": r0 + 0.55 * (r1 - r0)}.get(kind, ra_t)
    if kind == "van":
        ra_t = ra_b = 0.62
    zb_s = belt + H * 0.03
    top_pts = []
    steps = 12
    for i in range(steps + 1):
        tt_ = fa_t + (ra_t - fa_t) * i / steps
        top_pts.append((tt_, top_at(tt_) - mg))
    outline_ts = [(fa_b, zb_s)] + top_pts + [(ra_b, zb_s)]
    zb = zb_s
    panes = [outline_ts]
    if P["doors"] == 4:
        mid = (ws1 + r0) / 2 + 0.02
        gap = 0.012
        front = [(tt_, z) for tt_, z in outline_ts if tt_ < mid - gap] + [(mid - gap, top_at(mid - gap) - mg), (mid - gap, zb)]
        back = [(mid + gap, zb), (mid + gap, top_at(mid + gap) - mg)] + [(tt_, z) for tt_, z in outline_ts if tt_ > mid + gap]
        panes = [front, back]
    for sx in (-1, 1):
        for pane in panes:
            pts = [base + Vector((sx * cab_x(tt_, z), Y(tt_), z)) for tt_, z in pane]
            lay(pts, Vector((sx, 0, 0)), res=48)
    glass_ob = geo.make_object(name + "_Glass", glass_bm, [glass], (0, 0, 0), smooth_angle=60, collection=coll)
    glass_faces = len(glass_ob.data.polygons)
    geo.soften(glass_ob, max(0.004, H * 0.005) * 0.1)
    # dark bumpers and side skirts
    for side in ("front", "back"):
        n = geo.SIDES[side]
        p = base + Vector((0, (-L / 2 - 1) if side == "front" else (L / 2 + 1), sill + H * 0.06))
        conform_panel(bvh, Matrix.Translation(p) @ geo.frame_from_normal(n).to_4x4(), geo.rounded_rect(W * 0.86, H * 0.1, H * 0.03, 4), 0.004, 24, 0.008, 3, bm=details)
    for sx in (-1, 1):
        ya, yb = axles[0] + R * 1.25, axles[1] - R * 1.25
        p = base + Vector((sx * W, (ya + yb) / 2, sill + H * 0.035))
        conform_panel(bvh, Matrix.Translation(p) @ geo.frame_from_normal((sx, 0, 0)).to_4x4(), geo.rounded_rect(yb - ya, H * 0.055, H * 0.02, 3), 0.004, 30, 0.006, 3, bm=details)
    hw_front = half_w(0.02)
    for sx in (-1, 1):
        panel("front", sx * hw_front * 0.62, hl_z, W * 0.2, H * 0.085, 0, r=H * 0.03)
        panel("back", sx * half_w(0.98) * 0.7, top_at(0.97) - H * 0.12, W * 0.17, H * 0.07, 1, r=H * 0.02)
    panel("front", 0.0, hl_z - H * 0.08, W * 0.42, H * 0.08, 3, r=H * 0.02, off=0.003)
    panel("back", 0.0, sill + H * 0.13, W * 0.24, H * 0.06, 4, r=0.005)
    panel("front", 0.0, sill + H * 0.07, W * 0.24, H * 0.06, 4, r=0.005)
    # shut lines: the dark gaps round each door, which make a body read as pressed steel panels, not one moulding
    door_edges = [P["ws"][0] + 0.06, (P["ws"][1] + P["rear"][0]) / 2 + (0.02 if P["doors"] == 2 else -0.04)]
    if P["doors"] == 4:
        door_edges.append(P["rear"][0] - 0.02)
    for side in ("left", "right"):
        for te in door_edges:
            yy = -L / 2 + L * te
            if any(abs(yy - ax) < R * a["arch_ratio"] * 1.05 for ax in axles):
                continue
            zt_d = belt + H * 0.01
            zb_d = sill + H * 0.07
            panel(side, yy, (zt_d + zb_d) / 2, max(0.004, L * 0.0012), zt_d - zb_d, 3, r=0.001, off=0.0015, thick=0.0, res=40)
    # handles on each door
    door_ts = [(P["ws"][1] + P["rear"][0]) / 2 - 0.03] if P["doors"] == 2 else [P["ws"][1] + 0.12, (P["ws"][1] + P["rear"][0]) / 2 + 0.1]
    for side in ("left", "right"):
        for dt in door_ts:
            panel(side, -L / 2 + L * dt, belt - H * 0.04, L * 0.05, H * 0.018, 2, r=0.006, off=0.006, thick=0.008)
    # mirrors: a rounded housing on a short stalk at the windscreen base
    my = -L / 2 + L * (P["ws"][0] + 0.04)
    for sx in (-1, 1):
        mz = belt + H * 0.02
        hit, _n, _i, _d = bvh.ray_cast(base + Vector((sx * W * 2, my, mz)), Vector((-sx, 0, 0)), W * 4)
        x0 = (hit - base).x if hit is not None else sx * half_w(P["ws"][0] + 0.04)
        geo.rounded_box(details, (W * 0.075, L * 0.025, H * 0.075), radius=H * 0.02, edge_radius=H * 0.015, segments=3,
                        m=Matrix.Translation(base + Vector((x0 + sx * W * 0.065, my, belt + H * 0.06))), mat=5)
        geo.tube(details, [base + Vector((x0 - sx * 0.01, my + L * 0.004, mz)), base + Vector((x0 + sx * W * 0.04, my, belt + H * 0.05))],
                 H * 0.014, 8, mat=3)
        geo.lathe(details, [(0, 0), (H * 0.03, 0), (H * 0.028, 0.002), (0, 0.003)], 16, mat=2,
                  m=Matrix.Translation(base + Vector((x0 + sx * W * 0.065, my + L * 0.0128, belt + H * 0.06))) @ geo.frame_from_normal((0, 1, 0)).to_4x4())
    # axles: tie each pair of wheels to the body (seen from below, and the body rests on them)
    for y in axles:
        geo.tube(details, [base + Vector((-tw + R * 0.2, y, R)), base + Vector((tw - R * 0.2, y, R))], R * 0.11, 12, mat=3)
        for sx in (-1, 1):
            geo.tube(details, [base + Vector((sx * (tw - R * 0.25), y, R)), base + Vector((sx * (tw - R * 0.9), y, clear + R * 0.25))],
                     R * 0.07, 8, mat=3)
    # lamps as real ones look in daylight: a clear lens over a chrome reflector, and deep red tail lenses; they only
    # glow when light_glow is above 0
    head = geo.flat_material(name + "_Headlight", (0.85, 0.85, 0.86), 0.22, metallic=1.0, emission=a["light_glow"])
    tail = geo.flat_material(name + "_Taillight", (0.55, 0.02, 0.02), 0.05, emission=a["light_glow"] * 0.6)
    for m in (head, tail):
        bb = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        for key, val in (("Coat Weight", 1.0), ("Coat Roughness", 0.02)):
            if key in bb.inputs:
                bb.inputs[key].default_value = val
    dmats = [head, tail,
             geo.material(name + "_Chrome", "chrome", None, 0.5),
             trim, geo.flat_material(name + "_Plate", (0.92, 0.92, 0.88), 0.4), paint]
    det = geo.make_object(name + "_Details", details, dmats, (0, 0, 0), smooth_angle=45, collection=coll)
    geo.soften(det, 0.0)          # weighted normals: lamp and bumper faces shade flat
    made.append(det)
    made.append(glass_ob)
    geo.triangulate_concave(body)
    for o in made[1:]:
        if coll and o.name not in coll.objects:
            for uc in list(o.users_collection):
                uc.objects.unlink(o)
            coll.objects.link(o)
        o.parent = body
        o.matrix_parent_inverse = body.matrix_world.inverted()
    core.view_layer().update()
    lo, hi = core.world_bbox(made)
    body.location.z += base.z - lo.z
    core.view_layer().update()
    lo, hi = core.world_bbox(made)
    blo, _bhi = core.world_bbox([body])
    core.set_active(body)
    return {"objects": [o.name for o in made], "body": body.name, "kind": kind, "dimensions": rnd(hi - lo), "lowest_z": round(lo.z, 4),
            "body_clearance": round(blo.z, 4), "wheel_radius": round(R, 4), "axles_y": rnd(axles), "glass_faces": glass_faces,
            "note": ("size is (length, width, height); the width you gave was larger, so the two were swapped. " if swapped else "")
                    + "Front is -Y. Wheels touch z = 0. Add more with surface_panel (stripes, badges) or create_grille on=%r." % body.name}
