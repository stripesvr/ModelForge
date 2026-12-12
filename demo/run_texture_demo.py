"""Texturing, lighting and animation demo: a painted wooden crate, start to finish, through the bridge.

    python demo/run_texture_demo.py     (system Python; starts its own background Blender, about a minute)

Only typed tools are used. Outputs go to demo/output_textured/: the texture, a lit final render, an unlit
contact sheet, a drop animation contact sheet, the quality report, and crate.blend / crate.glb.
"""
import json
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tests"))
sys.path.insert(0, os.path.join(ROOT, "bridge"))
from common import BlenderServer  # noqa: E402

OUT = os.path.join(ROOT, "demo", "output_textured")
WOOD, DARK, LIGHT, IRON = [0.56, 0.39, 0.22], [0.30, 0.19, 0.10], [0.66, 0.49, 0.30], [0.55, 0.56, 0.58]
S, H = 0.3, 0.6          # half width, height of the crate in meters


def main():
    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    os.makedirs(OUT)
    server = BlenderServer()
    client = server.client()
    log = []

    def call(tool, **args):
        r = client.call(tool, args)
        if not r["ok"]:
            raise SystemExit("%s failed: %s" % (tool, json.dumps(r["error"], indent=1)[:1500]))
        log.append(tool)
        return r["result"]

    try:
        # ---- model
        call("create_primitive", type="cube", name="Crate", dimensions=[2 * S, 2 * S, H])
        call("select_elements", object="Crate", domain="EDGE", by="sharp_edges", angle_deg=30)
        call("edit_bevel", object="Crate", width=0.008, segments=2)
        call("shade", object="Crate", mode="auto", angle_deg=30, weighted_normals=True)

        # ---- UVs and a texture
        call("uv_unwrap", object="Crate", method="smart_project")
        tex = call("texture_create", name="Crate_Color", width=512, object="Crate", color=WOOD)
        uv = call("texture_inspect", object="Crate", filepath=os.path.join(OUT, "uv_layout.png"))["uv"]
        print("UVs: overlap %.3f, stretch %.2f, texel %.1f mm" % (uv["overlap_fraction"], uv["stretch_ratio"], tex["texel_size_m"] * 1000))

        # ---- paint: base wood with variation, a darker frame, plank gaps, iron bolts
        call("texture_fill", object="Crate", color=WOOD, noise=0.22, noise_scale=0.04)
        call("texture_fill", object="Crate", color=LIGHT, where="normal_direction", direction=[0, 0, 1], angle_deg=20, noise=0.18, noise_scale=0.04)
        call("texture_fill", object="Crate", color=DARK, where="box", box_min=[-1, -1, -1], box_max=[1, 1, 0.07], noise=0.2, noise_scale=0.03)
        call("texture_fill", object="Crate", color=DARK, where="box", box_min=[-1, -1, H - 0.07], box_max=[1, 1, H - 0.004], noise=0.2, noise_scale=0.03)
        sides = [((-S, -S), (S, -S)), ((S, -S), (S, S)), ((S, S), (-S, S)), ((-S, S), (-S, -S))]
        for (x0, y0), (x1, y1) in sides:
            for z in (0.2, 0.3, 0.4):                # gaps between planks
                call("texture_paint", object="Crate", points=[[x0, y0, z], [x1, y1, z]], color=[0.16, 0.10, 0.05], radius=0.005, hardness=0.6)
        for y in (-0.1, 0.1):                        # plank gaps on the lid
            call("texture_paint", object="Crate", points=[[-S, y, H], [S, y, H]], color=[0.2, 0.13, 0.07], radius=0.005, hardness=0.6)
        for sx in (-S, S):
            for sy in (-S, S):                       # corner posts, over the gaps
                call("texture_paint", object="Crate", points=[[sx, sy, 0.0], [sx, sy, H]], color=DARK, radius=0.07, hardness=0.95)
        lid = [[-S, -S, H], [S, -S, H], [S, S, H], [-S, S, H], [-S, -S, H]]
        call("texture_paint", object="Crate", points=lid, color=DARK, radius=0.05, hardness=0.95)
        for (x0, y0), (x1, y1) in sides:             # iron bolts last, on top of the frame
            for t in (0.12, 0.88):
                for z in (0.035, H - 0.035):
                    p = [x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, z]
                    call("texture_paint", object="Crate", points=[p], color=IRON, radius=0.011, hardness=0.9)

        # ---- depth and surface response
        mat = tex["assigned"]["material"]
        call("node_edit", material=mat, operations=[{"op": "set", "node": "Principled BSDF", "inputs": {"Roughness": 0.78}}])
        call("create_primitive", type="plane", name="Ground", dimensions=[6, 6, 0])
        call("material_create", name="Ground", base_color=[0.42, 0.43, 0.45], roughness=0.9, assign_to="Ground")
        ao = call("texture_bake", object="Crate", type="ao", size=512, samples=24)
        call("texture_save", image="Crate_Color", filepath=os.path.join(OUT, "crate_color.png"))
        call("texture_save", image=ao["image"], filepath=os.path.join(OUT, "crate_ao.png"))

        # ---- check
        check = call("asset_check", objects=["Crate"])
        print("asset_check:", check["summary"], "ready" if check["ready"] else "NOT READY")
        call("render_contact_sheet", objects=["Crate"], views=["front", "right", "top", "three_quarter"], mode="albedo",
             tile_resolution=384, filepath=os.path.join(OUT, "albedo_contact_sheet.png"))

        # ---- light, camera, final render
        call("lighting_preset", preset="three_point", objects=["Crate"])
        call("camera_create", name="Shot", view="three_quarter", objects=["Crate"], orthographic=False, lens=70)
        call("render_settings", engine="eevee", resolution=[960, 720], samples=32)
        final = call("render_final", filepath=os.path.join(OUT, "final_render.png"))

        # ---- a little physics: drop it and look at the motion
        call("set_origin", object="Crate", to="center")
        call("set_transform", object="Crate", location=[0, 0, 1.6], rotation_deg=[12, 20, 0])
        call("physics_add", object="Ground", type="rigid_body_passive", collision_shape="MESH")
        call("physics_add", object="Crate", type="rigid_body_active", mass=8, collision_shape="CONVEX_HULL", bounciness=0.2)
        sim = call("simulation_run", frame_start=1, frame_end=60, objects=["Crate"], samples=6)
        call("animation_contact_sheet", frames=[1, 6, 10, 13, 18, 60], objects=["Crate"], view="three_quarter", mode="shaded",
             resolution=320, filepath=os.path.join(OUT, "drop_contact_sheet.png"))
        call("frame_set", frame=1)
        call("save_blend", filepath=os.path.join(OUT, "crate.blend"))
        call("export_model", filepath=os.path.join(OUT, "crate.glb"), objects=["Crate"])
    finally:
        client.close()
        server.stop()

    crate = sim["objects"]["Crate"]
    lines = ["# Textured crate demo", "",
             "Made by `demo/run_texture_demo.py` with %d typed tool calls (%d different tools), no free-form Python." % (len(log), len(set(log))), "",
             "| Check | Result |", "|---|---|",
             "| UV overlap | %.3f |" % uv["overlap_fraction"], "| UV stretch ratio | %.2f |" % uv["stretch_ratio"],
             "| Texel size | %.1f mm |" % (tex["texel_size_m"] * 1000),
             "| asset_check | %s, score %d |" % (check["summary"], check["score"]),
             "| Final render | %dx%d, %s, %.1f s |" % (final["resolution"][0], final["resolution"][1], final["engine"], final["seconds"]),
             "| Drop test | lowest point %.3f m to %.3f m, at rest: %s |" % (crate["path"][0]["lowest_z"], crate["path"][-1]["lowest_z"], crate["at_rest"]),
             "", "Checks reported by asset_check:", ""]
    lines += ["- %s: **%s** %s" % (c["check"], c["status"], c["detail"]) for c in check["checks"]]
    lines += ["", "Tools used: " + ", ".join("`%s`" % t for t in sorted(set(log)))]
    with open(os.path.join(OUT, "report.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print("wrote", OUT)


if __name__ == "__main__":
    main()
