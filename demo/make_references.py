"""Make the three synthetic reference images for the demo.

No reference art was supplied with the project, so the references are orthographic silhouettes of a
known test mesh (a toy truck) built here and thrown away. run_demo.py never sees this file's numbers:
it only gets the three PNGs plus two stated dimensions (overall height 0.21 m, overall length 0.30 m).

    python demo/make_references.py        (system Python; starts its own headless Blender)
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tests"))
sys.path.insert(0, os.path.join(ROOT, "bridge"))
from common import BlenderServer  # noqa: E402

OUT = os.path.join(ROOT, "demo", "references")
FLATTEN = """
import numpy as np
from modelforge import tools_eye as eye
px = eye.read_png(%r)
a = px[..., 3:4]
out = np.concatenate([(1.0 - a) + a * 0.12, np.ones_like(a)], axis=2).repeat([3, 1], axis=2)[..., [0, 1, 2, 3]]
eye.write_png(%r, out.astype(np.float32))
"""


def build_truck(call):
    """Front of the truck faces -Y, so the front view shows the cab and the right view the side profile."""
    call("create_primitive", type="cube", name="T_chassis", dimensions=[0.10, 0.30, 0.03], location=[0, 0, 0.03])
    call("create_profile_mesh", method="extrude", view="right", name="T_cab", depth=0.11,
         points=[[-0.15, 0.06], [-0.06, 0.06], [-0.06, 0.15], [-0.12, 0.15], [-0.15, 0.105]])   # sloped windshield
    call("create_primitive", type="cube", name="T_cargo", dimensions=[0.12, 0.18, 0.10], location=[0, 0.05, 0.06])
    call("create_primitive", type="cylinder", name="T_stack", dimensions=[0.016, 0.016, 0.06], location=[0.04, -0.05, 0.15])
    for i, (x, y) in enumerate([(-0.06, -0.10), (0.06, -0.10), (-0.06, 0.09), (0.06, 0.09)]):
        call("create_primitive", type="cylinder", name="T_wheel%d" % i, dimensions=[0.06, 0.06, 0.025], origin="center",
             location=[x, y, 0.03], rotation_deg=[0, 90, 0], segments=32)


def main():
    os.makedirs(OUT, exist_ok=True)
    server = BlenderServer(python=True)   # the escape hatch is used once, to repaint the PNGs
    client = server.client()

    def call(tool, **args):
        r = client.call(tool, args)
        if not r["ok"]:
            raise SystemExit("%s failed: %s" % (tool, r["error"]))
        return r["result"]

    try:
        build_truck(call)
        for view in ("front", "right", "top"):
            r = call("render_view", view=view, mode="silhouette", resolution=768)
            # turn the white-on-transparent render into what a reference usually is: a dark shape on white
            call("execute_python", code=FLATTEN % (r["filepath"], os.path.join(OUT, view + ".png")))
            print(view, r["resolution"], "coverage", r["coverage"])
    finally:
        client.close()
        server.stop()


if __name__ == "__main__":
    main()
