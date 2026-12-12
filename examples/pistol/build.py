"""HK USP Compact from one side picture, built the way the reference guide says: facts, block-out part by part,
cross-sections, silhouette check, secondary cuts, tertiary detail in the normal map. ModelForge tools only.
usage: build.py [stage]   stages: blockout, detail, finish (default all). MF_PORT / MF_TOKEN pick the Blender."""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), "bridge"))
from modelforge_bridge.client import BlenderClient
c = BlenderClient(port=int(os.environ.get("MF_PORT", "9876")), token=os.environ.get("MF_TOKEN"))
OUT = HERE.replace("\\", "/")
bad, missed = [], []
stage = sys.argv[1] if len(sys.argv) > 1 else "all"


def call(tool, **a):
    r = c.call(tool, a)
    if not r.get("ok"):
        print("FAILED", tool, json.dumps(r.get("error"))[:500]); bad.append(tool); return {}
    res = r["result"]
    if tool == "cut_details":
        n = [s["shape"] for s in res["shapes"] if not s["cut"]]
        if n: missed.append((a["object"], a["view"], n)); print("  cut MISSED", a["object"], a["view"], n)
    if res.get("warning"): print("  warning", tool, a.get("object", ""), str(res["warning"])[:200])
    return res


# ---- 1. facts, reference, scale
if stage in ("all", "blockout"):
    for o in call("scene_summary").get("objects", []):
        if o.get("type") == "MESH":
            call("delete_object", object=o["name"])
    if not any(r["reference"] == "Ref_right" for r in call("reference_list").get("references", [])):
        call("reference_load", filepath=OUT + "/ref.png", axis="right")
    f = call("subject_facts", action="set", name="Heckler & Koch USP Compact 9 mm", depth=0.173, height=0.127, width=0.035,
             source="maker's figures 6.81 x 5.00 x 1.38 in (length x height x width over the controls)",
             notes="Slide width about 29 mm and frame/grip thickness are estimates; only the left side is pictured, "
                   "the right side is assumed to mirror it without the levers.")
CAL = os.path.join(HERE, "calibration.json")
if stage in ("all", "blockout"):                 # recalibrating resets the comparison log, so it happens once
    cal = call("reference_calibrate", reference="Ref_right", target_length=0.173, measure_axis="horizontal", subject_px=[44, 6, 264, 170])
    json.dump(cal, open(CAL, "w"))
else:
    cal = json.load(open(CAL))
x0, y0, x1, y1 = cal["subject_px"]
M = cal["meters_per_pixel"]
print("subject_px", cal["subject_px"], "aspect", cal["subject_aspect"], "mpp", M)


def P(px, py):
    return [round((px - (x0 + x1) / 2.0) * M, 5), round((y1 - py) * M, 5)]


def PP(*pts):
    return [P(x, y) for x, y in pts]


def prof(name, pts, depth, **kw):
    return call("create_profile_mesh", method="extrude", view="right", name=name, points=pts, depth=depth, **kw)


def box(pa, pb, x=1.0):
    (ya, za), (yb, zb) = P(*pa), P(*pb)
    return {"box_min": [-x, min(ya, yb), min(za, zb)], "box_max": [x, max(ya, yb), max(za, zb)]}


ALL = ["Slide", "Frame", "TriggerGuard", "Trigger", "MagBase", "Hammer", "SlideRelease", "Safety", "FrontSight", "RearSight",
       "PivotPin", "Barrel", "GuideRod"]

if stage in ("all", "blockout"):
    for row in call("subject_facts").get("pictures", []):
        print("picture check", row)
    # ---- 2. block-out: one object per real part
    prof("Slide", PP((47, 15), (49, 13), (250, 13), (256, 40), (47, 40)), 0.029)
    prof("Frame", PP((48, 40), (256, 40), (258, 46), (250, 52), (239, 62), (238, 70), (245, 86), (252, 102), (259, 130), (262, 150), (262, 156),
                     (202, 156), (200, 130), (196, 110), (190, 92), (184, 72), (181, 60), (176, 57), (120, 57), (112, 52), (48, 52)), 0.031)
    prof("TriggerGuard", PP((113, 51), (114, 65), (122, 85), (129, 90), (171, 90), (188, 81), (188, 76), (184, 77), (170, 86), (131, 86),
                            (126, 82), (119, 64), (119, 51)), 0.013)
    prof("Trigger", PP((156, 56), (164, 56), (164, 66), (161, 76), (154, 83), (151, 82), (157, 74), (159, 66)), 0.007)
    prof("MagBase", PP((200, 156), (258, 156), (260, 161), (257, 168), (203, 168), (199, 163)), 0.032)
    prof("Hammer", PP((250, 21), (258, 19), (263, 23), (261, 28), (254, 31)), 0.008)
    prof("SlideRelease", PP((150, 44.5), (196, 44.5), (201, 47.5), (196, 50), (150, 50)), 0.0035, location=[0.01725, 0, 0])
    prof("Safety", PP((212, 46), (240, 45.5), (246, 49), (240, 52), (212, 51)), 0.004, location=[0.017, 0, 0])
    y, z = P(56, 13); call("create_primitive", type="cube", name="FrontSight", dimensions=[0.0035, 0.008, 0.004], location=[0, y, z - 0.0003])
    y, z = P(235.5, 13); call("create_primitive", type="cube", name="RearSight", dimensions=[0.016, 0.009, 0.0042], location=[0, y, z - 0.0003])
    y, z = P(148, 49); call("create_primitive", type="cylinder", name="PivotPin", dimensions=[0.007, 0.007, 0.0345], location=[0.00025, y, z], rotation_deg=[0, 90, 0], origin="center", segments=24)
    yb, zb = P(47, 25.5)
    call("create_primitive", type="cylinder", name="Barrel", dimensions=[0.0118, 0.0118, 0.012], location=[0, yb + 0.0052, zb], rotation_deg=[90, 0, 0], origin="center", segments=32)
    call("create_primitive", type="cylinder", name="GuideRod", dimensions=[0.0052, 0.0052, 0.006], location=[0, yb + 0.0026, zb - 0.0092], rotation_deg=[90, 0, 0], origin="center", segments=20)
    for o in ("PivotPin", "Barrel", "GuideRod"):
        call("apply_transforms", object=o, location=False, rotation=True, scale=True)

    # ---- 3. cross-sections: no part stays a square-edged slab
    call("shape_section", object="Slide", shape="chamfer", width=0.0045, sides=["top"])                 # angled top flats
    call("shape_section", object="Slide", shape="round", width=0.0012, segments=2, sides=["bottom"])
    call("shape_section", object="Frame", shape="round", width=0.0105, segments=5, sides=["front", "back"],
         taper_axis="y", taper_start=0.9, taper_end=1.0, **box((176, 58), (270, 175)))                 # oval grip; dust cover narrower
    call("shape_section", object="Frame", shape="round", width=0.004, segments=3, sides=["bottom"], **box((176, 140), (270, 175)))
    call("shape_section", object="Frame", shape="chamfer", width=0.003, sides=["bottom", "front"], **box((40, 38), (175.5, 60)))
    call("shape_section", object="Frame", shape="round", width=0.003, segments=3, sides=["back", "top"], **box((236, 38), (270, 57.5)))
    call("shape_section", object="TriggerGuard", shape="round", width=0.003, segments=3)
    call("shape_section", object="Trigger", shape="round", width=0.002, segments=3)
    call("shape_section", object="MagBase", shape="round", width=0.004, segments=3)
    call("shape_section", object="Hammer", shape="chamfer", width=0.001)
    call("shape_section", object="SlideRelease", shape="chamfer", width=0.001, face="plus")
    call("shape_section", object="Safety", shape="chamfer", width=0.0012, face="plus")
    for o in ("FrontSight", "RearSight", "PivotPin"):
        call("bevel_hard_edges", objects=[o], width=0.0004, segments=1)

    # ---- 4. check the block-out before any detail
    cmp_ = call("silhouette_compare", reference="Ref_right", objects=ALL, label="block-out", filepath=OUT + "/compare_blockout.png")
    print("block-out IoU", cmp_.get("iou"), "extents delta", cmp_.get("extents", {}).get("delta"))
    for r in cmp_.get("regions", [])[:4]:
        print("  region", r["kind"], r["center_world"], r["size_m"])
    chk = call("subject_facts", action="check", objects=ALL)
    print("size check", [(r["dimension"], r["model"], r.get("error")) for r in chk.get("model_check", [])])
    call("render_contact_sheet", filepath=OUT + "/blockout.png", mode="clay")

def mat(name, rgb, rough, metal=0.0):
    call("material_create", name=name, base_color=list(rgb) + [1.0], roughness=rough, metallic=metal)


if stage in ("all", "detail"):
    # ---- 5. secondary forms as geometry
    mat("Gunmetal", [0.3, 0.305, 0.315], 0.38, 1.0)
    mat("Polymer", [0.11, 0.11, 0.115], 0.55)
    mat("SteelDark", [0.16, 0.16, 0.165], 0.42, 1.0)
    mat("Bore", [0.015, 0.015, 0.015], 0.8)
    for o, m in (("Slide", "Gunmetal"), ("Barrel", "Gunmetal"), ("Frame", "Polymer"), ("TriggerGuard", "Polymer"), ("MagBase", "Polymer"),
                 ("Trigger", "SteelDark"), ("Hammer", "SteelDark"), ("SlideRelease", "SteelDark"), ("Safety", "SteelDark"),
                 ("FrontSight", "SteelDark"), ("RearSight", "SteelDark"), ("PivotPin", "SteelDark"), ("GuideRod", "SteelDark")):
        call("material_assign", object=o, material=m)
    yb, zb = P(47, 25.5)
    for side in ("right", "left"):
        call("cut_details", object="Slide", view=side, shapes=[{"kind": "recess", "points": PP((50, 21), (163, 21), (167, 25), (167, 30), (163, 34), (50, 34)), "depth": 0.001}])
        call("cut_details", object="Slide", view=side, shapes=[
            {"kind": "recess", "points": PP((x, 22.5), (x + 2.3, 22.5), (x + 6.3, 38), (x + 4, 38)), "depth": 0.001} for x in [203 + 5 * i for i in range(9)]])
        call("cut_details", object="Frame", view=side, shapes=[{"kind": "recess", "points": PP((60, 45.5), (124, 45.5), (124, 49), (60, 49)), "depth": 0.0018}])
    (ya, za), (yc, zc) = P(132, 22), P(164, 19.5)
    call("cut_details", object="Slide", view="right", shapes=[{"kind": "recess", "rect": [ya, za, yc, zc + 0.006], "depth": 0.0055, "material": "SteelDark"}])
    call("cut_details", object="Barrel", view="front", shapes=[{"kind": "recess", "circle": [0, zb, 0.0044], "depth": 0.008, "material": "Bore"}])
    zs = P(0, 13)[1]
    call("cut_details", object="RearSight", view="back", shapes=[{"kind": "recess", "rect": [-0.0018, zs + 0.0015, 0.0018, zs + 0.006], "depth": 0.02}])
    call("cut_details", object="Hammer", view="right", shapes=[{"kind": "hole", "circle": P(256.5, 24.5) + [0.0013]}])
    call("cut_details", object="Frame", view="bottom", shapes=[{"kind": "recess", "rect": [-0.005, P(x, 0)[0], 0.005, P(x + 4, 0)[0]], "depth": 0.0015} for x in (60, 74, 88)])

if stage in ("all", "finish"):
    # ---- 6. tertiary detail in the normal map
    panel = PP((200, 95), (217, 82), (233, 77), (240, 81), (246, 96), (252, 115), (256, 138), (254, 143), (249, 129), (213, 129), (206, 123), (201, 106))
    for side in ("right", "left"):
        r = call("surface_pattern", object="Frame", view=side, pattern="diamond", pitch=0.0016, depth=0.0006, angle_deg=45, points=panel, size=2048)
        print("checkering", side, r.get("texels"), "texels/pitch", r.get("texels_per_pitch"), r.get("warning"))
    (_, zt), (_, zb2) = P(0, 66), P(0, 150)
    for view in ("front", "back"):
        r = call("surface_pattern", object="Frame", view=view, pattern="ribs", pitch=0.003, depth=0.0008, angle_deg=90,
                 rect=[-0.009, zb2, 0.009, zt], facing=0.5)
        print("strap ribs", view, r.get("texels"), r.get("warning"))
    for o, pts in (("Safety", PP((214, 46.5), (232, 46.5), (232, 51), (214, 51))), ("SlideRelease", PP((176, 45), (196, 45), (196, 49.5), (176, 49.5)))):
        call("surface_pattern", object=o, view="right", pattern="ribs", pitch=0.0018, depth=0.0003, darken=0.1, points=pts, size=1024)
    r = call("silhouette_compare", reference="Ref_right", objects=ALL, label="finished", filepath=OUT + "/compare_final.png")
    print("final IoU", r.get("iou"))
if stage in ("all", "finish"):
    fin = call("finalize_asset", objects=ALL)
    print("finalize", {k: fin.get(k) for k in ("finished", "score", "fixes")})
    for az, nm in ((62, "shot_34"), (90, "shot_side"), (-55, "shot_other"), (25, "shot_front")):
        r = call("studio_shot", objects=ALL, filepath=OUT + "/%s.png" % nm, azimuth_deg=az, elevation_deg=4 if az == 90 else 14, engine="cycles")
    call("render_contact_sheet", objects=ALL, filepath=OUT + "/final_sheet.png", mode="clay")
print("done; failed:", bad, "missed:", missed)
