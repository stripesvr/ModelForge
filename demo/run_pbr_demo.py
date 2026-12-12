"""PBR demo: every generated material on a sphere, then a steel crate painted across colour, roughness, metallic and height.

    python demo/run_pbr_demo.py     (system Python; starts its own background Blender, about two minutes)

Only typed tools are used. Outputs go to demo/output_pbr/.
"""
import json
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tests"))
sys.path.insert(0, os.path.join(ROOT, "bridge"))
from common import BlenderServer  # noqa: E402

OUT = os.path.join(ROOT, "demo", "output_pbr")
PATTERNS = ["bricks", "tiles", "planks", "stone", "concrete", "metal_plates", "rusty_metal", "fabric"]
PAINT, STEEL, RUST = [0.20, 0.33, 0.22], [0.62, 0.63, 0.65], [0.42, 0.20, 0.09]
S, H = 0.35, 0.5


def main():
    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    os.makedirs(OUT)
    server = BlenderServer()
    client = server.client()
    log, checks = [], {}

    def call(tool, **args):
        r = client.call(tool, args)
        if not r["ok"]:
            raise SystemExit("%s failed: %s" % (tool, json.dumps(r["error"], indent=1)[:1500]))
        log.append(tool)
        return r["result"]

    try:
        # ---- part 1: the generated library, one sphere each
        names = []
        for i, pat in enumerate(PATTERNS):
            name = "Ball_" + pat
            call("create_primitive", type="uv_sphere", name=name, dimensions=[1, 1, 1], segments=64, rings=32,
                 location=[(i % 4) * 1.25, 0, -(i // 4) * 1.25], origin="center")
            call("shade", object=name, mode="smooth")
            call("uv_unwrap", object=name, method="sphere")
            call("pbr_generate", pattern=pat, name=pat, size=512, object=name, uv_scale=[4, 2])
            checks[pat] = call("pbr_inspect", material=pat, tile=128, filepath=os.path.join(OUT, "maps_%s.png" % pat))
            names.append(name)
        call("lighting_preset", preset="studio_soft", objects=names)
        call("camera_create", name="Lib", view="front", objects=names, orthographic=True)
        call("render_settings", engine="eevee", resolution=[1280, 680], samples=32)
        call("render_final", filepath=os.path.join(OUT, "library.png"))
        call("pbr_export", material="bricks", directory=os.path.join(OUT, "bricks_maps"), packing="orm")
        for n in names:
            call("delete_object", object=n)

        # ---- part 2: a painted prop. Material by material: each call writes every channel that material needs.
        call("create_primitive", type="cube", name="Crate", dimensions=[2 * S, 2 * S, H])
        call("select_elements", object="Crate", domain="EDGE", by="sharp_edges", angle_deg=30)
        call("edit_bevel", object="Crate", width=0.01, segments=2)
        call("shade", object="Crate", mode="auto", angle_deg=30, weighted_normals=True)
        call("uv_unwrap", object="Crate", method="smart_project")
        call("pbr_create", object="Crate", size=1024, color=PAINT, roughness=0.5, normal_strength=2.0)
        # painted steel: the paint is not metal
        call("texture_fill", object="Crate", color=PAINT, roughness=0.5, metallic=0.0, height=0.5, noise=0.12, noise_scale=0.05)
        sides = [((-S, -S), (S, -S)), ((S, -S), (S, S)), ((S, S), (-S, S)), ((-S, S), (-S, -S))]
        for (x0, y0), (x1, y1) in sides:
            # a pressed panel: a groove around it
            ins = 0.07
            ax, ay = (x1 - x0) / (2 * S), (y1 - y0) / (2 * S)
            a = [x0 + ax * ins, y0 + ay * ins]
            b = [x1 - ax * ins, y1 - ay * ins]
            loop = [a + [ins], b + [ins], b + [H - ins], a + [H - ins], a + [ins]]
            call("texture_paint", object="Crate", points=loop, color=[0.13, 0.22, 0.15], roughness=0.65, height=0.3, radius=0.008, hardness=0.5)
            # rust creeping up from the bottom
            call("texture_fill", object="Crate", color=RUST, roughness=0.9, metallic=0.0, height=0.56, where="box",
                 box_min=[min(x0, x1) - 0.01, min(y0, y1) - 0.01, -0.01], box_max=[max(x0, x1) + 0.01, max(y0, y1) + 0.01, 0.045],
                 noise=0.35, noise_scale=0.02, opacity=0.9)
            # paint worn off the vertical edge: bare steel, smoother, slightly lower
            call("texture_paint", object="Crate", points=[[x0, y0, 0.05], [x0, y0, H - 0.01]], color=STEEL, roughness=0.32, metallic=1.0,
                 height=0.47, radius=0.014, hardness=0.3, through=True)
            # rivets: raised bare steel
            for t in (0.1, 0.9):
                for z in (0.035, H - 0.035):
                    p = [x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, z]
                    call("texture_paint", object="Crate", points=[p], color=STEEL, roughness=0.3, metallic=1.0, height=0.85, radius=0.011, hardness=0.6)
        lid = [[-S, -S, H], [S, -S, H], [S, S, H], [-S, S, H], [-S, -S, H]]
        call("texture_paint", object="Crate", points=lid, color=STEEL, roughness=0.32, metallic=1.0, height=0.47, radius=0.012, hardness=0.3, through=True)
        # scuffs on the lid: smoother streaks, colour untouched
        for y in (-0.15, 0.02, 0.18):
            call("texture_paint", object="Crate", points=[[-0.2, y, H], [0.22, y + 0.05, H]], roughness=0.22, radius=0.02, hardness=0.1, strength=0.8)
        call("create_primitive", type="plane", name="Ground", dimensions=[6, 6, 0])
        call("material_create", name="Ground", base_color=[0.36, 0.37, 0.39], roughness=0.85, assign_to="Ground")
        call("texture_bake", object="Crate", type="ao", size=1024, samples=24)
        checks["Crate"] = call("pbr_inspect", object="Crate", tile=160, filepath=os.path.join(OUT, "crate_maps.png"))
        asset = call("asset_check", objects=["Crate"])
        call("lighting_preset", preset="three_point", objects=["Crate"])
        call("camera_create", name="Shot", view="three_quarter", objects=["Crate"], orthographic=False, lens=70)
        call("render_settings", engine="eevee", resolution=[960, 720], samples=48)
        call("render_final", filepath=os.path.join(OUT, "crate_render.png"))
        exported = call("pbr_export", object="Crate", directory=os.path.join(OUT, "crate_maps"), prefix="Crate", packing="orm")
        call("save_blend", filepath=os.path.join(OUT, "crate_pbr.blend"))
        call("export_model", filepath=os.path.join(OUT, "crate_pbr.glb"), objects=["Crate"])
    finally:
        client.close()
        server.stop()

    lines = ["# PBR demo", "", "Made by `demo/run_pbr_demo.py` with %d typed tool calls (%d different tools), no free-form Python." % (len(log), len(set(log))), "",
             "| Material | Checks passed | Warnings | Failures | Seam ratio |", "|---|---|---|---|---|"]
    for name, r in checks.items():
        st = [c["status"] for c in r["checks"]]
        lines.append("| %s | %d | %d | %d | %s |" % (name, st.count("pass"), st.count("warn"), st.count("fail"), r["seam_ratio"] if r["seam_ratio"] is not None else "not a tiling texture"))
    lines += ["", "asset_check on the crate: %s" % asset["summary"], "", "Files written by pbr_export for the crate: " + ", ".join(sorted(os.path.basename(p) for p in exported["files"].values())),
              "", "Tools used: " + ", ".join("`%s`" % t for t in sorted(set(log)))]
    with open(os.path.join(OUT, "report.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    for name, r in checks.items():
        bad = ["%s: %s" % (c["check"], c["detail"]) for c in r["checks"] if c["status"] != "pass"]
        print("%-13s %s" % (name, "all checks pass" if not bad else "; ".join(bad)))
    print("asset_check:", asset["summary"])
    print("wrote demo/output_pbr")


if __name__ == "__main__":
    main()
