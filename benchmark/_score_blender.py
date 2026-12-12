"""Runs inside Blender on a finished result:  blender -b result.blend --python benchmark/_score_blender.py -- <run_dir> <brief_dir>

Writes <run_dir>/score/: four standard views, an animation strip when the scene is animated, stats.json with the
automated rubric and the checklist items that can be checked from scene data. The scoring harness is not bound by
the typed tools: it reads the scene directly so it measures the result, not the tools.
"""
import json
import os
import re
import sys

import bpy
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "addon"))
import modelforge  # noqa: E402

modelforge.register()
from modelforge import core  # noqa: E402

argv = sys.argv[sys.argv.index("--") + 1:]
RUN, BRIEF = os.path.abspath(argv[0]), os.path.abspath(argv[1])
OUT = os.path.join(RUN, "score")
os.makedirs(OUT, exist_ok=True)
os.environ["MODELFORGE_OUT"] = OUT
with open(os.path.join(BRIEF, "checklist.json"), "r", encoding="utf-8") as fh:
    brief = json.load(fh)

DEFAULT_NAME = re.compile(r"^(Cube|Sphere|Cylinder|Plane|Cone|Torus|Circle|Icosphere|Suzanne|Mesh|Object|Grid|Curve|Text)(\.\d+)?$", re.I)
STAGE = re.compile(r"(ground|floor|backdrop|background|shadow|stage|cyclorama|studio)", re.I)


def call(tool, **args):
    r = core.call(tool, args)
    return r["result"] if r["ok"] else {"_error": r["error"]["code"], "_message": r["error"]["message"][:200]}


sc = bpy.context.scene
sc.frame_set(sc.frame_start if sc.frame_start <= sc.frame_current <= sc.frame_end else sc.frame_current)
meshes = [o for o in sc.objects if o.type == "MESH" and not o.hide_render and not o.get("mf_ref") and len(o.data.polygons)]


def bbox(objs):
    pts = [o.matrix_world @ __import__("mathutils").Vector(c) for o in objs for c in o.bound_box]
    a = np.array([list(p) for p in pts]) if pts else np.zeros((1, 3))
    return a.min(axis=0), a.max(axis=0)


# the subject is everything except stage dressing (ground planes, backdrops) made for the beauty shot
named_stage = [o for o in meshes if STAGE.search(o.name)]
rest = [o for o in meshes if o not in named_stage] or meshes
lo, hi = bbox(rest)
size = float(max(hi - lo)) or 1.0
subject = [o for o in rest if not (len(o.data.polygons) <= 6 and max(o.dimensions) > 2.5 * size)] or rest
names = [o.name for o in subject]
lo, hi = bbox(subject)
dims = [round(float(x), 4) for x in (hi - lo)]

stats = {"objects": names, "stage_objects": [o.name for o in meshes if o not in subject], "dimensions": dims, "bbox": {"min": lo.round(4).tolist(), "max": hi.round(4).tolist()}}
dg = bpy.context.evaluated_depsgraph_get()
tris = 0
for o in subject:
    me = o.evaluated_get(dg).to_mesh()
    tris += sum(len(p.vertices) - 2 for p in me.polygons)
    o.evaluated_get(dg).to_mesh_clear()
stats["triangles"] = tris

# ---- rubric
rub = {}
val = {}
for o in subject:
    v = call("validate_mesh", object=o.name, max_report=1)
    if "_error" not in v:
        val[o.name] = {"score": v["score"], "problems": {k: p["count"] for k, p in v["problems"].items() if p["count"]}, "ngons": v["stats"]["ngons"]}
rub["mesh"] = round(float(np.mean([v["score"] for v in val.values()])) / 100.0, 4) if val else 0.0
stats["validate"] = val
unapplied = [o.name for o in subject if any(abs(s - 1.0) > 1e-4 for s in o.scale)]
rub["transforms"] = round(1.0 - len(unapplied) / max(1, len(subject)), 4)
stats["unapplied_scale"] = unapplied
defaults = [o.name for o in subject if DEFAULT_NAME.match(o.name)]
rub["naming"] = round(1.0 - len(defaults) / max(1, len(subject)), 4)
stats["default_names"] = defaults
no_mat = [o.name for o in subject if not any(m is not None for m in o.data.materials)]
rub["materials"] = round(1.0 - len(no_mat) / max(1, len(subject)), 4)
stats["no_material"] = no_mat

uv_rows = {}
for o in subject:
    if o.data.uv_layers:
        t = call("texture_inspect", object=o.name, uv_overlay=False)
        if "_error" not in t and t.get("uv"):
            u = t["uv"]
            uv_rows[o.name] = {"overlap": u["overlap_fraction"], "stretch": u["stretch_ratio"], "out_of_bounds": u["out_of_bounds_loops"],
                               "texel_px_per_m": u["texel_density_px_per_m"], "image": t.get("image"), "flat": t.get("is_flat")}
        else:
            # no image texture: measure the layout alone
            from modelforge import tools_texture as tex
            try:
                tm = tex.texel_map(o, 256, 256)
                st = tex.uv_stats(o, tm, 256, 256)
                uv_rows[o.name] = {"overlap": st.get("overlap_fraction"), "stretch": st.get("stretch_ratio"), "out_of_bounds": st.get("out_of_bounds_loops"), "image": None}
            except Exception as e:  # noqa: BLE001
                uv_rows[o.name] = {"error": str(e)[:80]}
stats["uv"] = uv_rows
if brief.get("needs_uv"):
    if not uv_rows:
        rub["uv"] = 0.0
    else:
        s = []
        for r in uv_rows.values():
            if "error" in r or r.get("overlap") is None:
                s.append(0.0)
                continue
            q = 1.0 - min(1.0, r["overlap"] * 5) * 0.5 - (0.25 if (r.get("stretch") or 1) > 4 else 0.0) - (0.25 if r.get("out_of_bounds") else 0.0)
            s.append(max(0.0, q))
        rub["uv"] = round(float(np.mean(s)) * len(uv_rows) / max(1, len(subject)), 4)
    dens = [r["texel_px_per_m"]["median"] for r in uv_rows.values() if isinstance(r.get("texel_px_per_m"), dict)]
    if len(dens) > 1:
        stats["texel_density_spread"] = round(max(dens) / max(1e-9, min(dens)), 3)
        rub["texel_consistency"] = round(min(1.0, 2.0 / stats["texel_density_spread"]), 4)

arms = [o for o in sc.objects if o.type == "ARMATURE"]
stats["armatures"] = [{"name": a.name, "bones": len(a.data.bones)} for a in arms]
if brief.get("needs_rig"):
    skinned = [o for o in subject if any(m.type == "ARMATURE" and m.object for m in o.modifiers)]
    tot = bad = unnorm = 0
    for o in skinned:
        arm = next(m.object for m in o.modifiers if m.type == "ARMATURE" and m.object)
        deform = {b.name for b in arm.data.bones if b.use_deform}
        idx = {g.index for g in o.vertex_groups if g.name in deform}
        for v in o.data.vertices:
            w = sum(g.weight for g in v.groups if g.group in idx)
            tot += 1
            bad += w < 1e-4
            unnorm += w >= 1e-4 and abs(w - 1.0) > 0.02
    stats["weights"] = {"skinned_objects": [o.name for o in skinned], "vertices": tot, "unweighted": bad, "not_normalized": unnorm}
    rub["weights"] = round((1.0 - (bad + 0.5 * unnorm) / tot) * len(skinned) / max(1, len(subject)), 4) if tot else 0.0


def animated_ids():
    out = []
    for o in sc.objects:
        ad = o.animation_data
        if ad and (ad.action or len(ad.nla_tracks)):
            out.append(o.name)
    return out


stats["animated"] = animated_ids()

# ---- reference match
ious = {}
for ref in brief.get("references", []):
    r = call("reference_load", filepath=os.path.join(BRIEF, ref["file"]), axis=ref["axis"], name="ScoreRef_" + ref["axis"])
    if "_error" in r:
        ious[ref["axis"]] = None
        continue
    call("reference_calibrate", reference=r["reference"], target_length=ref["length"])
    c = call("silhouette_compare", reference=r["reference"], objects=names, resolution=512, log=False, filepath=os.path.join(OUT, "overlay_%s.png" % ref["axis"]))
    ious[ref["axis"]] = c.get("iou")
    call("reference_remove", reference=r["reference"])
if ious:
    stats["iou"] = ious
    rub["iou"] = round(float(np.mean([v or 0.0 for v in ious.values()])), 4)

ac = call("asset_check", objects=names)
if "_error" not in ac:
    st = [c["status"] for c in ac["checks"]]
    stats["asset_check"] = {"summary": ac["summary"], "fails": [c["check"] + ": " + c["detail"][:90] for c in ac["checks"] if c["status"] == "fail"][:12]}
    rub["asset_check"] = round(1.0 - st.count("fail") / max(1, len(st)), 4)
stats["rubric"] = rub
stats["rubric_score"] = round(100.0 * float(np.mean(list(rub.values()))), 1)


# ---- checklist items that scene data can answer
def colours():
    """Mean colours in use: material base colours and image textures, sRGB."""
    out = []
    for o in subject:
        for m in o.data.materials:
            if m is None:
                continue
            c = None
            if m.use_nodes:
                b = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
                if b is not None:
                    link = b.inputs["Base Color"].links
                    c = core.to_srgb(list(b.inputs["Base Color"].default_value)[:3]) if not link else None
                for n in m.node_tree.nodes:
                    if n.type == "TEX_IMAGE" and n.image and n.image.colorspace_settings.name == "sRGB" and n.image.size[0]:
                        px = np.array(n.image.pixels[:], dtype=np.float32).reshape(-1, 4)[:, :3]
                        out.append(px.mean(axis=0).tolist())
                        q = (px * 7.99).astype(int)
                        keys, counts = np.unique(q[::max(1, len(q) // 20000)], axis=0, return_counts=True)
                        for k in keys[np.argsort(-counts)][:6]:
                            out.append(((k + 0.5) / 8.0).tolist())
            procedural = m.use_nodes and not any(n.type == "TEX_IMAGE" and n.image for n in m.node_tree.nodes)
            if c is None and (not m.use_nodes or procedural):
                # a procedural material has no single base colour; its main colour is kept as the viewport colour
                c = core.to_srgb(list(m.diffuse_color)[:3])
            if c is not None:
                out.append(c)
    return out


def hue_family(c):
    import colorsys
    h, s, v = colorsys.rgb_to_hsv(*[max(0.0, min(1.0, x)) for x in c[:3]])
    if v < 0.15:
        return "black"
    if s < 0.18:
        return "white" if v > 0.75 else "grey"
    h *= 360
    if h < 20 or h >= 335:
        return "red"
    if h < 45:
        return "brown" if v < 0.6 else "orange"
    if h < 70:
        return "yellow" if v > 0.55 else "brown"
    if h < 170:
        return "green"
    if h < 265:
        return "blue"
    return "purple"


cols = colours()
families = sorted({hue_family(c) for c in cols})
stats["colour_families"] = families
img_channels = set()
for o in subject:
    for m in o.data.materials:
        if m is not None and m.use_nodes:
            b = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
            if b is None:
                continue
            for sock, ch in (("Base Color", "base_color"), ("Roughness", "roughness"), ("Metallic", "metallic"), ("Normal", "normal")):
                seen, todo = set(), [l.from_node for l in b.inputs[sock].links]
                while todo:
                    n = todo.pop()
                    if n in seen:
                        continue
                    seen.add(n)
                    if n.type == "TEX_IMAGE" and n.image is not None:
                        img_channels.add(ch)
                        if ch == "normal":
                            px = np.array(n.image.pixels[:], dtype=np.float32).reshape(-1, 4)[:, :3]
                            stats["normal_map_detail"] = round(float(px.std(axis=0).mean()), 5)
                    todo += [l.from_node for i in n.inputs for l in i.links]
stats["image_channels"] = sorted(img_channels)


def frames_moving():
    if not stats["animated"]:
        return 0.0
    keep = sc.frame_current
    f0, f1 = sc.frame_start, sc.frame_end
    pos = []
    for f in sorted({f0, (f0 * 3 + f1) // 4, (f0 + f1) // 2, (f0 + f1 * 3) // 4}):
        sc.frame_set(f)
        d = bpy.context.evaluated_depsgraph_get()
        p = []
        for o in subject[:8]:
            me = o.evaluated_get(d).to_mesh()
            co = np.empty(len(me.vertices) * 3, dtype=np.float32)
            me.vertices.foreach_get("co", co)
            p.append(co.reshape(-1, 3)[:: max(1, len(me.vertices) // 300)].copy())
            o.evaluated_get(d).to_mesh_clear()
        pos.append(p)
    sc.frame_set(keep)
    return float(max(np.abs(a - b).max() for q in pos[1:] for a, b in zip(q, pos[0]) if a.shape == b.shape) if len(pos) > 1 else 0.0)


def loops():
    """Does the pose at the first frame match the pose one cycle later (the frame after the last)?"""
    keep = sc.frame_current
    out = []
    for f in (sc.frame_start, sc.frame_end + 1):
        sc.frame_set(f)
        d = bpy.context.evaluated_depsgraph_get()
        p = []
        for o in subject[:8]:
            me = o.evaluated_get(d).to_mesh()
            co = np.empty(len(me.vertices) * 3, dtype=np.float32)
            me.vertices.foreach_get("co", co)
            p.append(co.reshape(-1, 3).copy())
            o.evaluated_get(d).to_mesh_clear()
        out.append(p)
    sc.frame_set(keep)
    return float(max(np.abs(a - b).max() for a, b in zip(*out) if a.shape == b.shape)) if out[0] else 0.0


stats["deform_motion"] = round(frames_moving(), 4)
results = []
for item in brief["checklist"]:
    c = item.get("check") or {"type": "visual"}
    t = c["type"]
    verdict, ev = None, ""
    if t == "dimension":
        v = dims["xyz".index(c["axis"])] if c["axis"] in "xyz" else max(dims)
        ev = "%s extent %.3f m (wanted %.3g-%.3g)" % (c["axis"], v, c["min"], c["max"])
        slack = (c["max"] - c["min"]) * 0.5 + 0.1 * c["max"]
        verdict = "met" if c["min"] <= v <= c["max"] else "partly" if c["min"] - slack <= v <= c["max"] + slack else "not met"
    elif t == "triangles_max":
        ev = "%d triangles (limit %d)" % (tris, c["max"])
        verdict = "met" if tris <= c["max"] else "partly" if tris <= c["max"] * 1.25 else "not met"
    elif t == "triangles_min":
        ev = "%d triangles (at least %d)" % (tris, c["min"])
        verdict = "met" if tris >= c["min"] else "not met"
    elif t == "colour":
        hit = [f for f in c["families"] if f in families]
        ev = "colour families in materials and textures: %s" % families
        verdict = "met" if len(hit) == len(c["families"]) else "partly" if hit else "not met"
    elif t == "armature":
        n = max([a["bones"] for a in stats["armatures"]] or [0])
        ev = "armature bones: %d (at least %d)" % (n, c.get("min_bones", 1))
        verdict = "met" if n >= c.get("min_bones", 1) else "partly" if n else "not met"
    elif t == "skinned":
        w = stats.get("weights") or {}
        ev = "skinned objects %s, %s of %s vertices unweighted" % (w.get("skinned_objects"), w.get("unweighted"), w.get("vertices"))
        verdict = "met" if w.get("vertices") and w["unweighted"] <= 0.01 * w["vertices"] and len(w["skinned_objects"]) == len(subject) \
            else "partly" if w.get("vertices") else "not met"
    elif t == "animated":
        ev = "animated: %s; largest vertex movement over the range %.3f m; frames %d-%d" % (stats["animated"], stats["deform_motion"], sc.frame_start, sc.frame_end)
        verdict = "met" if stats["deform_motion"] > c.get("min_motion", 0.02) else "partly" if stats["animated"] else "not met"
    elif t == "loops":
        if stats["deform_motion"] <= 0.02:
            verdict, ev = "not met", "nothing moves"
        else:
            gap = loops()
            ev = "pose difference between the first frame and one cycle later: %.4f m (movement %.3f m)" % (gap, stats["deform_motion"])
            verdict = "met" if gap < 0.03 * max(1e-6, stats["deform_motion"]) + 0.002 else "partly" if gap < 0.25 * stats["deform_motion"] else "not met"
    elif t == "frame_range":
        n = sc.frame_end - sc.frame_start + 1
        ev = "scene range is %d frames (wanted %d-%d)" % (n, c["min"], c["max"])
        verdict = "met" if c["min"] <= n <= c["max"] else "not met"
    elif t == "uv":
        have = [n for n in names if n in uv_rows and "error" not in uv_rows[n]]
        worst = max([uv_rows[n].get("overlap") or 0 for n in have] or [1.0])
        ev = "%d of %d objects have UVs; worst overlap %.3f" % (len(have), len(names), worst)
        verdict = "met" if len(have) == len(names) and worst <= c.get("max_overlap", 0.02) else "partly" if have else "not met"
    elif t == "image_channel":
        ev = "image textures drive: %s" % sorted(img_channels)
        need = c["channels"]
        hit = [x for x in need if x in img_channels]
        verdict = "met" if len(hit) == len(need) else "partly" if hit else "not met"
        if "normal" in need and "normal" in img_channels and stats.get("normal_map_detail", 0) < 0.002:
            verdict, ev = "partly", ev + "; the normal map is flat (no detail baked)"
    elif t == "iou":
        vals = [v or 0.0 for v in ious.values()]
        ev = "silhouette IoU per view: %s (wanted %.2f)" % (ious, c["min"])
        verdict = "met" if vals and min(vals) >= c["min"] else "partly" if vals and min(vals) >= c["min"] - 0.12 else "not met"
    elif t == "object_count":
        pat = re.compile(c["pattern"], re.I)
        n = sum(1 for o in subject if pat.search(o.name))
        ev = "%d objects named like /%s/ (at least %d)" % (n, c["pattern"], c["min"])
        verdict = "met" if n >= c["min"] else None          # parts may be joined or named differently: leave it to the eye
    elif t == "clean_mesh":
        worst = min([v["score"] for v in val.values()] or [0])
        ev = "lowest validate_mesh score %s; unapplied scale on %s" % (worst, unapplied)
        verdict = "met" if worst >= c.get("min", 90) and not unapplied else "partly" if worst >= 70 else "not met"
    results.append({"id": item["id"], "requirement": item["text"], "type": t, "verdict": verdict, "evidence": ev})
stats["checklist"] = results

# ---- pictures: four standard views under the same neutral light for every run
for o in list(sc.objects):
    if o.type == "LIGHT":
        o.hide_render = True
views = {}
for v in ("front", "right", "back", "three_quarter"):
    r = call("render_view", view=v, objects=names, isolate=True, mode="shaded", resolution=640, filepath=os.path.join(OUT, "view_%s.png" % v))
    views[v] = "_error" not in r
stats["views"] = views
if stats["deform_motion"] > 0.02:
    f0, f1 = sc.frame_start, sc.frame_end
    frames = sorted({int(round(f0 + (f1 - f0) * i / 5.0)) for i in range(6)})
    r = call("animation_contact_sheet", frames=frames, objects=names, view="right", mode="shaded", resolution=320, filepath=os.path.join(OUT, "animation.png"))
    stats["animation_sheet"] = "_error" not in r
stats["beauty"] = os.path.isfile(os.path.join(RUN, "beauty.png"))
with open(os.path.join(OUT, "stats.json"), "w", encoding="utf-8") as fh:
    json.dump(stats, fh, indent=1)
print("SCORED rubric=%s" % stats["rubric_score"], flush=True)
