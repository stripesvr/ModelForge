"""Reference-driven modeling demo: three orthographic images in, a validated model and an IoU log out.

    python demo/run_demo.py            (system Python; starts its own headless Blender, takes ~20 s)

Inputs: demo/references/{front,right,top}.png and two stated dimensions (height 0.21 m, length 0.30 m).
Every number used after the block-out comes from a tool result of an earlier step (silhouette bounds,
mismatch regions, extent deltas), noted in each step's "why". Outputs go to demo/output/.
"""
import json
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tests"))
sys.path.insert(0, os.path.join(ROOT, "bridge"))
from common import BlenderServer  # noqa: E402

REFS = os.path.join(ROOT, "demo", "references")
OUT = os.path.join(ROOT, "demo", "output")
VIEWS = ("front", "right", "top")
VERBOSE = "--verbose" in sys.argv


class Demo:
    def __init__(self):
        self.server = BlenderServer()
        self.client = self.server.client()
        self.rows = []       # one per iteration: label, why, IoU per view
        self.calls = 0

    def call(self, tool, **args):
        r = self.client.call(tool, args)
        self.calls += 1
        if not r["ok"]:
            raise SystemExit("%s failed: %s" % (tool, json.dumps(r["error"], indent=1)[:1500]))
        return r["result"]

    def compare(self, label, why):
        """The loop's eye: IoU, extent deltas and mismatch regions for every view."""
        row = {"iteration": len(self.rows) + 1, "label": label, "why": why, "iou": {}, "worst": {}}
        for view in VIEWS:
            r = self.call("silhouette_compare", reference="Ref_" + view, label=label, resolution=768,
                          filepath=os.path.join(OUT, "overlay_%02d_%s.png" % (row["iteration"], view)))
            row["iou"][view] = r["iou"]
            row["done_" + view] = r["done"]
            if r["regions"]:
                top = r["regions"][0]
                row["worst"][view] = "%s near %s: %s" % (top["kind"], top["center_world"], top["fix"])
            if VERBOSE:
                print("  %-5s IoU %.4f  delta %s" % (view, r["iou"], r["extents"]["delta"]))
                for reg in r["regions"]:
                    print("      %-14s %5.1f%%  bbox %s..%s" % (reg["kind"], reg["area_fraction"] * 100,
                                                                 reg["bbox_world"]["min"], reg["bbox_world"]["max"]))
        row["mean"] = round(sum(row["iou"].values()) / len(VIEWS), 4)
        self.rows.append(row)
        print("iteration %d  %-34s front %.3f  right %.3f  top %.3f  mean %.3f" % (
            row["iteration"], label, row["iou"]["front"], row["iou"]["right"], row["iou"]["top"], row["mean"]))
        return row

    def close(self):
        self.client.close()
        self.server.stop()


def main():
    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    os.makedirs(OUT)
    d = Demo()
    call = d.call
    try:
        steps(d, call)
    finally:
        d.close()


def steps(d, call):
    # ---- 1. inventory and scale ------------------------------------------------------------------
    for view in VIEWS:
        call("reference_load", filepath=os.path.join(REFS, view + ".png"), axis=view)
    inventory = call("reference_list")
    print("inventory:", "; ".join(inventory["notes"]))
    sil = {}
    sil["right"] = call("reference_calibrate", reference="Ref_right", target_length=0.21)["silhouette_world"]
    sil["front"] = call("reference_calibrate", reference="Ref_front", target_length=0.21)["silhouette_world"]
    sil["top"] = call("reference_calibrate", reference="Ref_top", target_length=0.30)["silhouette_world"]
    width = sil["front"]["max"][0] - sil["front"]["min"][0]
    length = sil["right"]["max"][1] - sil["right"]["min"][1]
    height = sil["right"]["max"][2]
    print("calibrated: width %.3f  length %.3f  height %.3f m" % (width, length, height))

    # ---- 2. block-out: one box filling the calibrated bounds ----------------------------------------
    call("create_primitive", type="cube", name="Body", dimensions=[width, length, height],
         location=[0, (sil["right"]["min"][1] + sil["right"]["max"][1]) / 2, 0])
    d.compare("block-out: bounding box", "Primary volume first. Size taken from the calibrated silhouette bounds.")

    # ---- 3. wheels and ground clearance ------------------------------------------------------------
    # Iteration 1, front view: model_only strip z 0..0.030 between x -0.047 and 0.047 (clearance under the body),
    # so the wheels are the outer 0.025 m on each side. Right view: model_only gaps under the body between
    # y -0.099 and 0.089 and outside them, so the wheels touch the ground at y = -0.10 and 0.09, radius 0.03.
    call("select_elements", object="Body", by="normal_direction", direction=[0, 0, -1], angle_deg=5)
    call("edit_transform", object="Body", translate=[0, 0, 0.03])
    for i, (x, y) in enumerate([(-0.06, -0.10), (0.06, -0.10), (-0.06, 0.09), (0.06, 0.09)]):
        call("create_primitive", type="cylinder", name="Wheel%d" % i, dimensions=[0.06, 0.06, 0.025], origin="center",
             location=[x, y, 0.03], rotation_deg=[0, 90, 0], segments=32)
    d.compare("wheels + ground clearance", "Front and right views showed empty space under the body between the wheels.")

    # ---- 4. primary volumes: chassis, cab, cargo box -------------------------------------------------
    # overlay_02_right.png (2227 px per meter) shows three masses instead of one block: a slab up to z 0.06,
    # a cab from y -0.15 to -0.06 that is 0.15 tall, and a box from y -0.04 to 0.14 that is 0.16 tall.
    # Width is not visible from the side; start at 0.10 (the top view's model_only strips begin at |x| 0.05).
    call("delete_object", object="Body")
    call("create_primitive", type="cube", name="Chassis", dimensions=[0.10, 0.30, 0.03], location=[0, 0, 0.03])
    call("create_primitive", type="cube", name="Cab", dimensions=[0.10, 0.09, 0.09], location=[0, -0.105, 0.06])
    call("create_primitive", type="cube", name="Cargo", dimensions=[0.10, 0.18, 0.10], location=[0, 0.05, 0.06])
    d.compare("primary volumes: chassis, cab, cargo", "Right view showed three separate masses with different heights.")

    # ---- 5. secondary forms: widths and the windshield slope -------------------------------------------
    # Iteration 3 regions: reference_only strips x 0.050..0.060 beside the cargo box in the front and top views
    # (cargo is 0.12 wide); reference_only x 0.050..0.055 beside the cab in the top view (cab is 0.11 wide);
    # model_only triangle y -0.150..-0.120, z 0.105..0.150 in the right view (the cab front slopes back).
    call("set_transform", object="Cargo", dimensions=[0.12, 0.18, 0.10])
    call("set_transform", object="Cab", dimensions=[0.11, 0.09, 0.09])
    for name in ("Cargo", "Cab"):
        call("apply_transforms", object=name, location=False, rotation=False, scale=True)
    edge = call("select_elements", object="Cab", domain="EDGE", by="box", box_min=[0.05, -0.16, 0.05], box_max=[0.06, -0.14, 0.16])
    call("edit_loop_cut", object="Cab", edge=edge["indices"][0], fraction=0.5, toward=[0, 0, 1])   # ring at z 0.105
    call("select_elements", object="Cab", domain="VERT", by="box", box_min=[-0.06, -0.16, 0.14], box_max=[0.06, -0.14, 0.16])
    call("edit_transform", object="Cab", translate=[0, 0.03, 0])
    d.compare("secondary: widths, windshield slope", "Regions named 1 cm strips beside cargo and cab and a wedge in front of the cab.")

    # ---- 6. tertiary detail: the exhaust stack -----------------------------------------------------------
    # Iteration 3/4 regions: reference_only x 0.032..0.048, y -0.058..-0.042, z 0.150..0.210 in all three views.
    call("create_primitive", type="cylinder", name="Stack", dimensions=[0.016, 0.016, 0.06], location=[0.04, -0.05, 0.15], segments=16)
    d.compare("tertiary: exhaust stack", "The largest remaining region in every view was a thin post behind the cab.")

    # ---- 7. finish to the quality bar, then confirm nothing regressed -------------------------------------
    for name in ("Chassis", "Cab", "Cargo"):
        call("select_elements", object=name, by="sharp_edges", angle_deg=30)
        call("edit_bevel", object=name, width=0.002, segments=2)
        call("shade", object=name, mode="auto", angle_deg=30, weighted_normals=True)
    for name in ["Stack"] + ["Wheel%d" % i for i in range(4)]:
        call("apply_transforms", object=name, location=False, rotation=True, scale=True)
        call("shade", object=name, mode="auto", angle_deg=30, weighted_normals=True)
    final = d.compare("finish: bevels, shading", "Hard edges get a 2 mm bevel and 30 degree auto smooth; checked for regressions.")

    # ---- 8. validate, record, save ------------------------------------------------------------------------
    parts = ["Chassis", "Cab", "Cargo", "Stack"] + ["Wheel%d" % i for i in range(4)]
    for name in parts[1:]:
        call("set_parent", object=name, parent="Chassis")
    call("rename_object", object="Chassis", name="Truck")
    parts[0] = "Truck"
    validation = {}
    for name in parts:
        v = call("validate_mesh", object=name)
        validation[name] = {"ok": v["ok"], "watertight": v["watertight"], "score": v["score"], "stats": v["stats"],
                            "problems": {k: p["count"] for k, p in v["problems"].items() if p["count"]}}
    bounds = call("measure", kind="bounds_vs_target", objects=parts, target_dimensions={"y": 0.30, "z": 0.21})
    history = call("compare_history")
    sheet = call("render_contact_sheet", objects=parts, views=["front", "right", "top", "three_quarter"], tile_resolution=512,
                 filepath=os.path.join(OUT, "final_contact_sheet.png"))
    call("render_view", view="three_quarter", mode="shaded", resolution=1024, filepath=os.path.join(OUT, "final_three_quarter.png"))
    call("save_blend", filepath=os.path.join(OUT, "truck.blend"))
    call("export_model", filepath=os.path.join(OUT, "truck.glb"), objects=parts)
    write_log(d, validation, bounds, history, final)


def write_log(d, validation, bounds, history, final):
    lines = ["# Demo iteration log", "",
             "Written by `demo/run_demo.py`. Model: a toy truck built from `demo/references/{front,right,top}.png`.",
             "Scale: stated height 0.21 m and length 0.30 m. Done threshold: IoU 0.92 in every view.", "",
             "| # | Step | Front | Right | Top | Mean | Why this step |", "|---|---|---|---|---|---|---|"]
    for r in d.rows:
        lines.append("| %d | %s | %.4f | %.4f | %.4f | %.4f | %s |" % (
            r["iteration"], r["label"], r["iou"]["front"], r["iou"]["right"], r["iou"]["top"], r["mean"], r["why"]))
    reached = all(final["iou"][v] >= 0.92 for v in VIEWS)
    lines += ["", "Result: %s after %d iterations and %d tool calls." % (
        "every view is above the 0.92 threshold" if reached else "stopped below the threshold", len(d.rows), d.calls), "",
        "## Verdict per view (from compare_history)", ""]
    for ref, v in sorted(history["verdict"].items()):
        lines.append("- %s: best IoU %.4f, reached threshold: %s, flattened: %s" % (ref, v["best"], v["reached_threshold"], v["flattened"]))
    lines += ["", "## Validation", "", "| Object | OK | Watertight | Score | Verts | Faces | Quads | N-gons | Problems |", "|---|---|---|---|---|---|---|---|---|"]
    for name, v in validation.items():
        st = v["stats"]
        lines.append("| %s | %s | %s | %s | %d | %d | %d | %d | %s |" % (
            name, v["ok"], v["watertight"], v["score"], st["verts"], st["faces"], st["quads"], st["ngons"], v["problems"] or "none"))
    lines += ["", "Overall size against the stated dimensions: %s" % json.dumps(bounds["axes"]), "",
              "Files: `overlay_NN_<view>.png` (green = match, red = model only, blue = reference only), "
              "`final_contact_sheet.png`, `final_three_quarter.png`, `truck.blend`, `truck.glb`.", ""]
    with open(os.path.join(OUT, "iteration_log.md"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(lines))
    with open(os.path.join(OUT, "iteration_log.json"), "w", encoding="utf-8") as fh:
        json.dump({"iterations": d.rows, "validation": validation, "bounds": bounds}, fh, indent=1)
    print("log written to demo/output/iteration_log.md; threshold reached in every view: %s" % reached)


if __name__ == "__main__":
    main()
