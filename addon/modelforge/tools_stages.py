"""Build in stages and verify each one before going on: plan, blockout, forms, details, surface, finish.

This is the order every tutorial teaches (reference first; big shapes only; then supporting forms; then bevels and small
parts; then materials; then presentation), with a gate between stages. A gate is measured checks plus a contact sheet the
caller must look at and describe. Silhouettes are kept when a stage is passed, so later stages are checked against them:
adding detail must not change the form that was already approved.
"""
import hashlib
import json
import os
import time

import bpy
import numpy as np

from . import core
from . import tools_eye as eye
from .core import ToolError, rnd, tool

ORDER = ["plan", "blockout", "forms", "details", "surface", "finish"]
KEY = "mf_stage"
SNAP_VIEWS = ("front", "right", "top")
BUDGET = {"game": 15000, "render": None, "print": None, "animation": 40000}

INFO = {
    "plan": {
        "goal": "Know exactly what you are making before any geometry: real size, parts, colours, style, and where it will be used.",
        "do": ["requirements action=set: one item per size, part, colour and style word in the request; give sizes a dimension check",
               "reference_load and subject_facts if there is a picture or a real object to match; otherwise picture the front, side and top",
               "list the parts as primary (the big masses), secondary (supporting shapes) and tertiary (small details) in your notes",
               "guide topic=kits: if a kit covers the subject, the blockout is one kit call"],
        "avoid": ["creating geometry before the plan exists"],
        "look_for": ["Is every size, colour and part in the request written down as a requirement?"],
    },
    "blockout": {
        "goal": "Primary forms only: the big masses at real size, so the silhouette and proportions read from every side.",
        "do": ["a kit when one fits (create_housing, create_vehicle, create_character, create_creature, create_furniture, create_container)",
               "otherwise one object per part: create_primitive, create_profile_mesh (true outlines), blob_blockout (organic), "
               "shape_along_axis (tapers, bulges, bends)", "name every part now (rename_object), apply scale (apply_transforms)",
               "parts must touch or sink into what holds them"],
        "avoid": ["bevels, panel lines, fasteners, small parts, materials and textures: they hide proportion errors and make changes costly"],
        "look_for": ["Squint at the sheet: is the subject recognisable from its silhouette alone?",
                     "Front, side and top: are the proportions right against the brief (height vs width, part sizes relative to each other)?",
                     "Does anything float, or is a big mass missing?"],
    },
    "forms": {
        "goal": "Secondary forms: how parts meet and the supporting shapes: tapers, bulges, cut-ins, joints, thickness, symmetry.",
        "do": ["shape_section (real cross-sections), shape_along_axis, edit tools, snap_to_surface for joints",
               "symmetry_check for anything that should be mirrored", "smooth transitions where parts meet"],
        "avoid": ["tiny details; changing the approved silhouette a lot (go back to blockout if the form was wrong)"],
        "look_for": ["Do the transitions between parts look intentional (no gaps, no blobs stuck together)?",
                     "Are the forms you expect from the subject there (a taper, a lip, a recess)?"],
    },
    "details": {
        "goal": "Tertiary detail on every side: bevels that catch light, panel lines, holes, fasteners, trim, small parts.",
        "do": ["bevel_hard_edges, or edge_analysis mark=bevel_weight / crease with add_modifiers=true",
               "cut_details (windows, panels, holes), surface_pattern (fine repeating texture), mounting kits (create_knob, create_grille, create_handle, surface_panel)",
               "detail the back and sides too", "surface_scan and fix what it finds"],
        "avoid": ["changing the big forms: the gate compares the silhouette with the one you approved"],
        "look_for": ["Do edges catch a highlight instead of being knife sharp?", "Is there detail on the back and sides, not only the front?",
                     "Any dents, pinches or dark smears?"],
    },
    "surface": {
        "goal": "Materials: 3-4 main colours plus accents, real roughness, subtle variation; nothing flat or plastic.",
        "do": ["material_preset (finished looks) or material_create; special parts (glass, metal, rubber) get their own",
               "auto_uv before any image texture; pbr_create / texture_fill / texture_paint for painted detail",
               "subtle wear: roughness variation and bump, stronger on edges and where hands touch"],
        "avoid": ["more than about 6 distinct colours (busy), one plain colour over everything, mirror-sharp reflections on everything"],
        "look_for": ["Do the parts separate by colour and material?", "Does each material read as what it is (metal, wood, rubber, fabric)?",
                     "Is anything too glossy or too uniform?"],
    },
    "finish": {
        "goal": "Deliver: no measurable flaws, every requirement met, a well-lit picture, saved and exported.",
        "do": ["critique and fix every issue", "requirements action=check, then mark what only a render shows",
               "finalize_asset until finished=true", "studio_shot for the picture", "save_blend / export_model"],
        "avoid": ["claiming it looks right without opening the picture"],
        "look_for": ["Would you accept this picture as the finished model the user asked for?"],
    },
}

TOOL_STAGE = {}
for _t in ("bevel_hard_edges", "cut_details", "surface_pattern", "edit_bevel", "create_knob", "create_grille", "create_handle",
           "surface_panel", "edge_analysis"):
    TOOL_STAGE[_t] = "details"
for _t in ("material_preset", "material_create", "material_assign", "material_procedural", "material_set_texture", "auto_uv", "uv_unwrap",
           "pbr_create", "pbr_generate", "texture_create", "texture_fill", "texture_paint", "texture_project", "texture_bake"):
    TOOL_STAGE[_t] = "surface"
for _t in ("studio_shot", "render_final", "export_model", "finalize_asset"):
    TOOL_STAGE[_t] = "finish"


def state():
    raw = core.scene().get(KEY)
    return json.loads(raw) if raw else None


def save(d):
    core.scene()[KEY] = json.dumps(d)


_BUILD_TOOLS = ("create_primitive", "create_profile_mesh", "blob_blockout", "shape_section", "create_housing",
                "create_container", "create_furniture", "create_vehicle", "create_character", "create_creature")


def _start_reminder(tool_name):
    """Before any staged build exists, the first few modelling calls say how to start one."""
    if tool_name not in _BUILD_TOOLS:
        return None
    sc = bpy.context.scene
    n = int(sc.get("mf_stage_reminders", 0))
    if n >= 3:
        return None
    sc["mf_stage_reminders"] = n + 1
    return ("No staged build yet. build_stage action=start subject=... kind=... then action=check at the end of each "
            "stage (blockout, forms, details, surface, finish): it measures the model, renders it for you to look at, "
            "and keeps the approved shape from drifting.")


def note_for(tool_name):
    """One line added to a tool's result when it belongs to a later stage than the current one."""
    want = TOOL_STAGE.get(tool_name)
    if not want:
        return None
    try:
        d = state()
    except Exception:
        return None
    if not d or d.get("stage") not in ORDER:
        return _start_reminder(tool_name)
    cur = d["stage"]
    if ORDER.index(want) > ORDER.index(cur):
        return ("Stage is %s, and %s belongs to the %s stage. Settle the %s first (build_stage action=check), unless this is a kit "
                "part you need now." % (cur, tool_name, want, cur))
    return None


def _objs(a):
    from .tools_craft import subjects
    try:
        return [o for o in subjects(a.get("objects")) if o.type == "MESH"]
    except ToolError:
        return []


def fingerprint(objs):
    h = hashlib.sha1()
    for o in sorted(objs, key=lambda x: x.name):
        me = o.data
        h.update(("%s|%d|%d|%s|%s|%s" % (o.name, len(me.vertices), len(me.polygons), rnd(o.matrix_world.translation, 4), rnd(o.dimensions, 4),
                                         [s.material.name if s.material else "" for s in o.material_slots])).encode())
        h.update(("|".join("%s%d" % (m.type, m.show_render) for m in o.modifiers)).encode())
    return h.hexdigest()[:16]


def _snapshot(objs, tag):
    """Silhouettes from front, right and top with the cameras kept, so later shapes are compared in the same frame."""
    out = {}
    d = os.path.join(core.out_dir(), "stages")
    os.makedirs(d, exist_ok=True)
    for v in SNAP_VIEWS:
        cs = eye.camera_setup(v, objs, 1.9, True)
        long_side = max(cs["width"], cs["height"])
        res = (max(16, int(round(320 * cs["width"] / long_side))), max(16, int(round(320 * cs["height"] / long_side))))
        path = os.path.join(d, "sil_%s_%s.png" % (tag, v))
        eye.render_to_file(path, cs["matrix"], cs["ortho_scale"], res, "silhouette", "auto", objs, True)
        out[v] = {"matrix": [list(r) for r in cs["matrix"]], "ortho": cs["ortho_scale"], "res": list(res), "file": path}
    return out


def _form_drift(objs, snap):
    from mathutils import Matrix
    res = {}
    tmp = os.path.join(core.out_dir(), "stages", "_now.png")
    for v, s in snap.items():
        if not os.path.exists(s["file"]):
            continue
        eye.render_to_file(tmp, Matrix(s["matrix"]), s["ortho"], tuple(s["res"]), "silhouette", "auto", objs, True)
        a = eye.read_png(s["file"])[..., 3] > 0.5
        b = eye.read_png(tmp)[..., 3] > 0.5
        if a.shape != b.shape:
            continue
        union = np.logical_or(a, b).sum()
        iou = float(np.logical_and(a, b).sum() / union) if union else 1.0
        res[v] = {"iou": round(iou, 3), "grew": round(float((b & ~a).sum() / max(1, a.sum())), 3), "shrank": round(float((a & ~b).sum() / max(1, a.sum())), 3)}
    if os.path.exists(tmp):
        os.remove(tmp)
    return res


def _sheet(objs, stage):
    path = os.path.join(core.out_dir(), "stages", "stage_%s.png" % stage)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if stage == "finish":
        r = core.run("studio_shot", filepath=path, objects=[o.name for o in objs])
        return r.get("filepath", path)
    mode = "shaded" if stage == "surface" else "clay"
    views = ["front", "right", "top", "three_quarter"] if stage in ("blockout", "forms") else ["three_quarter", "front", "back", "right"]
    r = core.run("render_contact_sheet", objects=[o.name for o in objs], views=views, mode=mode, tile_resolution=320, filepath=path)
    return r["filepath"]


def _gate(stage, d, objs, a):
    """[(name, status pass|warn|fail, detail, fix)]"""
    out = []

    def add(name, status, detail, fix=None):
        out.append({"check": name, "status": status, "detail": detail, "fix": fix})
    from .tools_craft import _reqs, _measure, DEFAULT_NAME
    reqs = _reqs()
    if stage == "plan":
        n = len(reqs["items"])
        add("requirements written", "pass" if n >= 3 else "warn" if n else "fail",
            "%d requirements recorded" % n, None if n >= 3 else {"tool": "requirements", "args": {"action": "set", "items": ["<size>", "<parts>", "<colours>", "<style>"]}})
        dims = [x for x in reqs["items"] if (x.get("check") or {}).get("type") == "dimension"]
        add("real size known", "pass" if dims else "warn", "%d requirements carry a dimension check" % len(dims),
            None if dims else {"note": "give the overall size a check: {\"type\": \"dimension\", \"axis\": \"z\", \"value\": 0.3}"})
        refs = [o for o in core.scene_objects() if o.get("mf_ref") or (o.type == "CAMERA" and o.get("mf_photo"))]
        add("reference", "pass" if refs else "warn", "%d reference images loaded" % len(refs) if refs else "no reference image: fine without one, but picture the front, side and top")
        return out
    if not objs:
        add("geometry exists", "fail", "no visible mesh", {"note": "build the %s first" % stage})
        return out
    lo, hi = core.world_bbox(objs)
    size = hi - lo
    # sizes from the brief, from blockout on
    for it in reqs["items"]:
        c = it.get("check") or {}
        if c.get("type") == "dimension":
            st, ev = _measure(it, objs)
            add("size: %s" % it["text"], "pass" if st == "met" else "fail", ev, None if st == "met" else {"tool": "set_transform", "note": "scale the whole model to the brief"})
    tris = 0
    dg = bpy.context.evaluated_depsgraph_get()
    for o in objs:
        me = o.evaluated_get(dg).to_mesh()
        tris += sum(len(p.vertices) - 2 for p in me.polygons)
        o.evaluated_get(dg).to_mesh_clear()
    crit = core.run("critique", objects=[o.name for o in objs], check_camera=False)
    floating = [i for i in crit["issues"] if "float" in i["problem"]]
    if stage in ("blockout", "forms", "details", "surface", "finish"):
        add("parts connect", "fail" if floating else "pass", floating[0]["problem"] if floating else "every part touches the rest",
            floating[0]["fix"] if floating else None)
        ground = [i for i in crit["issues"] if "ground" in i["problem"] or "floats" in i["problem"] and "above" in i["problem"] or "sinks" in i["problem"]]
        add("on the ground", "warn" if ground else "pass", ground[0]["problem"] if ground else "lowest point at z = 0",
            ground[0]["fix"] if ground else None)
    if stage == "blockout":
        unscaled = [o.name for o in objs if any(abs(s - 1) > 1e-4 for s in o.scale) and not any(m.type == "ARMATURE" for m in o.modifiers)]
        add("scale applied", "warn" if unscaled else "pass", "unapplied scale on %s (bevels and UVs come out uneven)" % unscaled[:6] if unscaled else "all scales are 1",
            {"tool": "apply_transforms", "args": {"object": unscaled[0]}} if unscaled else None)
        named = [o.name for o in objs if DEFAULT_NAME.match(o.name)]
        add("parts named", "warn" if named else "pass", "default names: %s" % named[:8] if named else "every part has a name",
            {"tool": "rename_object", "args": {"object": named[0], "name": "<what it is>"}} if named else None)
        early = [o.name for o in objs if any(m.type == "BEVEL" for m in o.modifiers)]
        add("no detail yet", "warn" if early else "pass",
            "bevels already on %s: fine for a kit, otherwise settle proportions first" % early[:6] if early else "primary forms only")
    if stage in ("blockout", "forms"):
        _reference_gate(a, stage, objs, add)
    drift_from = {"forms": ("blockout", 0.75, 0.6), "details": ("forms", 0.9, 0.85), "surface": ("details", 0.95, 0.9), "finish": ("details", 0.95, 0.9)}
    if stage in drift_from:
        src, good, bad = drift_from[stage]
        snap = (d.get("snapshots") or {}).get(src)
        if snap:
            dr = _form_drift(objs, snap)
            if dr:
                worst = min(dr.items(), key=lambda kv: kv[1]["iou"])
                v, w = worst
                st = "pass" if w["iou"] >= good else "warn" if w["iou"] >= bad else "fail"
                add("form kept since %s" % src, st, "silhouette overlap with the approved %s: %s (worst %s: %.0f%% grew, %.0f%% shrank)" % (
                    src, ", ".join("%s %.2f" % (k, x["iou"]) for k, x in dr.items()), v, w["grew"] * 100, w["shrank"] * 100),
                    None if st == "pass" else {"note": "the %s view changed: restore it, or build_stage action=back stage=%s if the earlier form was wrong" % (v, src)})
    sym = a.get("symmetric")
    if sym is None:
        sym = d.get("symmetric", True)
    if stage in ("forms", "details", "surface", "finish") and sym:
        sy = core.run("symmetry_check", objects=[o.name for o in objs])
        st = "pass" if sy["symmetric"] else "warn"     # one-sided parts are often deliberate: the picture decides
        add("symmetry", st, "%.1f%% of the surface has no mirror match (max %.4g m)" % (sy["fraction_off"] * 100, sy["max_deviation"]),
            None if st == "pass" else {"tool": "symmetry_check", "args": {"fix": "snap"}, "note": "one-sided parts on purpose are fine: pass symmetric=false"})
    if stage in ("details", "surface", "finish"):
        raw = [i for i in crit["issues"] if "raw primitive" in i["problem"]]
        add("edges catch light", "fail" if raw else "pass", raw[0]["problem"] if raw else "no knife-sharp raw primitives", raw[0]["fix"] if raw else None)
        scan = core.run("surface_scan", objects=[o.name for o in objs])
        bad = [i for i in scan["issues"] if i["severity"] in ("high", "medium")]
        add("clean shading", "fail" if any(i["severity"] == "high" for i in bad) else "warn" if bad else "pass",
            "; ".join(i["problem"] for i in bad[:3]) if bad else "surface_scan found no shading artifacts", bad[0]["fix"] if bad else None)
        faceted = [i for i in crit["issues"] if "flat shaded" in i["problem"]]
        if faceted:
            add("smooth curves", "warn", faceted[0]["problem"], faceted[0]["fix"])
        names = [o.name for o in objs]
        bv = core.run("bevel_audit", objects=names)
        worst = [i for i in bv["issues"] if i["severity"] in ("high", "medium")]
        add("bevels sized right", "fail" if any(i["severity"] == "high" for i in worst) else "warn" if worst else "pass",
            "; ".join(i["problem"] for i in worst[:3]) if worst else "bevel_audit: widths and segments fit the parts",
            {"tool": "bevel_audit", "note": worst[0]["fix"]} if worst else None)
        dh = core.run("detail_hierarchy", objects=names)
        add("big, medium and small forms", "warn" if dh["issues"] else "pass",
            "; ".join(i["problem"] for i in dh["issues"][:2]) if dh["issues"] else "parts in three sizes: %s" % dh["counts"],
            {"tool": "detail_hierarchy", "note": dh["issues"][0]["fix"]} if dh["issues"] else None)
        pr = core.run("part_read_check", objects=names)
        bad = [i for i in pr["issues"] if i["severity"] in ("high", "medium")]
        add("each part reads as what it is", "warn" if bad else "pass",
            "; ".join(i["problem"] for i in bad[:3]) if bad else "no hidden, block-shaped or undersized functional parts",
            {"tool": "part_read_check", "note": bad[0]["fix"]} if bad else None)
        smooth = [o.name for o in objs if any(m.type == "SUBSURF" for m in o.modifiers)]
        if smooth:
            tp = core.run("topology_report", objects=smooth, purpose="subdivision")
            bad = [i for i in tp["issues"] if i["severity"] in ("high", "medium")]
            add("topology under subdivision", "warn" if bad else "pass",
                "; ".join(i["problem"] for i in bad[:2]) if bad else "quads and poles fit the subdivided parts",
                {"tool": "topology_report", "note": bad[0]["fix"]} if bad else None)
        budget = BUDGET.get(d.get("destination"))
        if budget:
            add("triangle budget", "pass" if tris <= budget else "warn", "%d triangles (budget for %s about %d)" % (tris, d["destination"], budget),
                None if tris <= budget else {"tool": "retopologize", "note": "or lower kit max_tris"})
    if stage in ("surface", "finish"):
        nomat = [i for i in crit["issues"] if "no material" in i["problem"]]
        add("every surface has a material", "fail" if nomat else "pass", nomat[0]["problem"] if nomat else "all surfaces have materials",
            nomat[0]["fix"] if nomat else None)
        flat = [i for i in crit["issues"] if "flat colour-only" in i["problem"] or "One material" in i["problem"]]
        add("materials read as real", "warn" if flat else "pass", "; ".join(i["problem"] for i in flat) if flat else "materials have surface detail",
            flat[0]["fix"] if flat else None)
        from .tools_craft import scene_colours
        fams = scene_colours(objs)
        n = len(fams)
        add("colour count", "pass" if 2 <= n <= 6 else "warn", "%d colour families: %s (aim for 3-4 main colours plus accents)" % (n, sorted(fams)))
        need_uv = [o.name for o in objs if any(n_.type == "TEX_IMAGE" for s in o.material_slots if s.material and s.material.use_nodes
                                                for n_ in s.material.node_tree.nodes) and not o.data.uv_layers]
        if need_uv:
            add("UVs for image textures", "fail", "image textures without UVs on %s" % need_uv[:6], {"tool": "auto_uv", "args": {"objects": need_uv}})
        ma = core.run("material_audit", objects=[o.name for o in objs])
        bad = [i for i in ma["issues"] if i["severity"] in ("high", "medium")]
        add("material values physically plausible", "warn" if bad else "pass",
            "; ".join(i["problem"] for i in bad[:3]) if bad else "albedo, metallic and roughness in real ranges",
            {"tool": "material_audit", "args": {"fix": "safe"}, "note": bad[0]["fix"]} if bad else None)
    if stage == "finish":
        if bpy.context.scene.camera:
            try:
                ra = core.run("render_audit", objects=[o.name for o in objs], max_size=360)
                must = [i for i in ra["issues"] if i["severity"] == "high" or "fills only" in i["problem"]]
                rest = [i for i in ra["issues"] if i["severity"] == "medium" and i not in must]
                add("beauty shot reads", "fail" if must else "warn" if rest else "pass",
                    "; ".join(i["problem"] for i in (must + rest)[:3]) if must or rest else
                    "subject fills %s of the frame, exposure and outline fine" % ra.get("subject_fill"),
                    {"tool": "render_audit", "note": (must + rest)[0]["fix"]} if must or rest else None)
            except ToolError as e:
                add("beauty shot reads", "warn", "could not render: %s" % e.message)
        else:
            add("beauty shot reads", "warn", "no camera yet", {"tool": "camera_frame"})
        high = [i for i in crit["issues"] if i["severity"] == "high"]
        add("critique", "fail" if high else "pass" if crit["score"] >= 85 else "warn", "score %d, %d high issues" % (crit["score"], len(high)),
            {"tool": "critique"} if high or crit["score"] < 85 else None)
        open_r = [x for x in reqs["items"] if x.get("status") != "met"]
        add("requirements met", "fail" if open_r else "pass" if reqs["items"] else "warn",
            "%d of %d not met or not yet judged: %s" % (len(open_r), len(reqs["items"]), "; ".join(x["id"] for x in open_r[:8])) if open_r else "%d met" % len(reqs["items"]),
            {"tool": "requirements", "args": {"action": "check"}, "then": "action=mark what you can only see"} if open_r else None)
        if d.get("destination") == "print":
            bad = []
            for o in objs:
                v = core.run("validate_mesh", object=o.name, max_report=1)
                if v["problems"].get("non_manifold_edges", {}).get("count"):
                    bad.append(o.name)
            add("watertight for printing", "fail" if bad else "pass", "open or non-manifold: %s" % bad if bad else "closed solids",
                {"tool": "voxel_remesh", "args": {"object": bad[0]}} if bad else None)
    return out


@tool("build_stage")
def build_stage(a):
    act = a["action"]
    d = state()
    now = time.strftime("%H:%M:%S")
    if act == "start":
        sym = a.get("symmetric")
        d = {"subject": a.get("subject") or "", "kind": a["kind"], "destination": a["destination"], "stage": "plan",
             "symmetric": (a["kind"] in ("hard_surface", "vehicle", "character", "creature", "furniture")) if sym is None else bool(sym),
             "history": [{"stage": "plan", "event": "start", "time": now}], "snapshots": {}, "last_check": None}
        save(d)
        return {"stage": "plan", "subject": d["subject"], "destination": d["destination"],
                "stages": [{"stage": s, "goal": INFO[s]["goal"]} for s in ORDER],
                "now": INFO["plan"], "rule": "Each stage ends with build_stage action=check (measured checks plus a picture). Open the picture, "
                "then build_stage action=advance looked=true notes=\"what you saw\". A failed check blocks advancing until fixed.",
                "next": "Do the plan stage, then build_stage action=check."}
    if d is None:
        raise ToolError("NOT_STARTED", "No staged build is running", hint="build_stage action=start subject=\"<what you are making>\" first.")
    objs = _objs(a)
    cur = d["stage"]
    if act == "status":
        lc = d.get("last_check")
        return {"stage": cur, "subject": d["subject"], "destination": d["destination"], "now": INFO[cur],
                "last_check": lc, "changed_since_check": bool(lc) and lc.get("fingerprint") != fingerprint(objs),
                "history": d["history"][-12:], "remaining": ORDER[ORDER.index(cur) + 1:]}
    if act == "check":
        checks = _gate(cur, d, objs, a)
        image = _sheet(objs, cur) if cur != "plan" and objs else None
        fails = [c for c in checks if c["status"] == "fail"]
        warns = [c for c in checks if c["status"] == "warn"]
        d["last_check"] = {"stage": cur, "passed": not fails, "fingerprint": fingerprint(objs), "time": now, "image": image,
                           "fails": len(fails), "warns": len(warns)}
        d["history"].append({"stage": cur, "event": "check", "time": now, "passed": not fails, "fails": [c["check"] for c in fails]})
        save(d)
        res = {"stage": cur, "passed": not fails, "checks": checks, "image": image, "images": [image] if image else [],
               "look_for": INFO[cur]["look_for"]}
        if fails:
            res["next"] = "Fix the failed checks (each has a fix), then check again. %d warnings are worth fixing too." % len(warns)
        elif cur == "finish":
            res["next"] = "Open the picture. If it is right: build_stage action=advance looked=true notes=... to close the build."
        else:
            res["next"] = ("Open %s and judge it against look_for. Then build_stage action=advance looked=true notes=\"<what you saw>\". "
                           "If it is not right yet, keep working on %s and check again." % (image or "the result", cur))
        return res
    if act == "advance":
        lc = d.get("last_check")
        if not a["force"]:
            if not lc or lc.get("stage") != cur:
                raise ToolError("NOT_CHECKED", "The %s stage has not been checked" % cur, hint="build_stage action=check first.")
            if not lc["passed"]:
                raise ToolError("GATE_FAILED", "The last %s check failed %d checks" % (cur, lc["fails"]),
                                hint="Fix them and check again; force=true with notes explaining why skips the gate and is recorded.")
            if lc["fingerprint"] != fingerprint(objs):
                raise ToolError("CHANGED_SINCE_CHECK", "The model changed after the last check", hint="build_stage action=check again, then advance.")
            if cur != "plan" and not a["looked"]:
                raise ToolError("NOT_LOOKED", "Advancing needs looked=true: open %s first" % lc.get("image"),
                                hint="Look at the picture against look_for, then advance with looked=true and notes saying what you saw.")
        notes = (a.get("notes") or "").strip()
        if len(notes) < 12:
            raise ToolError("NO_NOTES", "notes must say what you saw (or, with force, why the gate is skipped)",
                            hint="For example notes=\"front and side match the brief; tail reads clearly; no floating parts\".")
        if cur == "finish":
            d["history"].append({"stage": cur, "event": "done", "time": now, "notes": notes, "forced": a["force"]})
            d["stage"] = "done"
            save(d)
            return {"stage": "done", "history": d["history"], "next": "save_blend and export_model if not done yet. Report to the user."}
        if cur in ("blockout", "forms", "details") and objs:
            d.setdefault("snapshots", {})[cur] = _snapshot(objs, cur)
        nxt = ORDER[ORDER.index(cur) + 1]
        d["history"].append({"stage": cur, "event": "passed", "time": now, "notes": notes, "forced": a["force"]})
        d["stage"] = nxt
        d["last_check"] = None
        save(d)
        return {"stage": nxt, "now": INFO[nxt], "kept": "silhouettes of the %s stage; later checks compare against them" % cur if cur in ("blockout", "forms", "details") else None,
                "next": "Work on %s, then build_stage action=check." % nxt}
    if act == "back":
        to = a.get("stage")
        if to not in ORDER or (cur != "done" and ORDER.index(to) >= ORDER.index(cur)):
            raise ToolError("BAD_ARGUMENT", "stage must be an earlier stage than %s" % cur, hint="Stages: %s" % ORDER)
        for s in ORDER[ORDER.index(to):]:
            (d.get("snapshots") or {}).pop(s, None)
        d["history"].append({"stage": to, "event": "back from %s" % cur, "time": now, "notes": a.get("notes") or ""})
        d["stage"] = to
        d["last_check"] = None
        save(d)
        return {"stage": to, "now": INFO[to], "next": "Rework the %s, then check again." % to}
    if act == "reset":
        if KEY in core.scene():
            del core.scene()[KEY]
        return {"stage": None, "next": "build_stage action=start to begin again."}
    raise ToolError("BAD_ARGUMENT", "Unknown action %r" % act)


def _reference_gate(a, stage, objs, add):
    """Every loaded reference drawing and photo must match the model's outline: 0.8 at block-out, 0.85 for forms
    (photos 0.05 lower: a perspective outline from a solved camera is never pixel-exact)."""
    names = [a["reference"]] if a.get("reference") else \
        [o.name for o in core.scene_objects() if o.get("mf_ref") or (o.type == "CAMERA" and o.get("mf_photo"))]
    want = {"blockout": 0.8, "forms": 0.85}[stage]
    for name in names[:6]:
        o = core.scene().objects.get(name)
        photo = o is not None and o.type == "CAMERA" and o.get("mf_photo")
        need = want - (0.05 if photo else 0.0)
        if photo and not o.get("mf_solved"):
            add("matches %s" % name, "fail", "the photo's camera is not solved yet",
                {"tool": "photo_match_camera", "args": {"photo": name}})
            continue
        try:
            sc = core.run("silhouette_compare", reference=name, objects=[x.name for x in objs], log=False)
            iou = sc.get("iou")
            ok = iou is not None and iou >= need
            add("matches %s" % name, "pass" if ok else "fail", "outline IoU %s (want %.2f at %s)" % (iou, need, stage),
                None if ok else {"tool": "photo_compare" if photo else "silhouette_compare", "args": {"photo" if photo else "reference": name}})
        except ToolError as e:
            add("matches %s" % name, "warn", "could not compare: %s" % e.message)
