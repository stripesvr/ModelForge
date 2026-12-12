"""The usual Blender MCP way of working, for the head-to-head benchmark: the AI writes free Python that runs in
Blender, and can ask for a screenshot and a scene summary. No ModelForge tools are involved.

  python benchmark/plain.py start  <run>                 a new, default Blender scene
  python benchmark/plain.py exec   <run> <script.py>     run Python in the scene (bpy available); the scene is kept
  python benchmark/plain.py look   <run> [view]          a screenshot: three_quarter (default), front, right, back, top
  python benchmark/plain.py info   <run>                 the objects in the scene
  python benchmark/plain.py finish <run>                 save the result
"""
import json
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tests"))
from common import find_blender  # noqa: E402

INNER = os.path.join(HERE, "_plain_blender.py")


def blender(run, mode, arg=""):
    scene = os.path.join(run, "scene.blend")
    cmd = [find_blender(), "-b", "--factory-startup"] + ([scene] if os.path.exists(scene) else []) + ["--python", INNER, "--", mode, run, arg]
    t = time.time()
    p = subprocess.run(cmd, capture_output=True, text=True, errors="replace")
    out = p.stdout
    a, b = out.find("<<<PLAIN"), out.find("PLAIN>>>")
    body = out[a + 8:b].strip() if a >= 0 and b > a else "Blender did not finish:\n" + (out[-1500:] + p.stderr[-1500:])
    ok = a >= 0 and "Traceback (most recent call last)" not in body
    with open(os.path.join(run, "calls.jsonl"), "a", encoding="utf-8") as f:
        f.write(json.dumps({"tool": {"exec": "execute_blender_code", "look": "get_viewport_screenshot", "info": "get_scene_info", "start": "start"}[mode],
                            "ok": ok, "seconds": round(time.time() - t, 2)}) + "\n")
    print(body[:6000])
    return 0 if ok else 1


def main(a):
    if len(a) < 2:
        print(__doc__)
        return 2
    cmd, run = a[0], os.path.abspath(a[1])
    os.makedirs(run, exist_ok=True)
    if cmd == "start":
        return blender(run, "start")
    if cmd == "exec":
        return blender(run, "exec", os.path.abspath(a[2]))
    if cmd == "look":
        return blender(run, "look", a[2] if len(a) > 2 else "three_quarter")
    if cmd == "info":
        return blender(run, "info")
    if cmd == "finish":
        shutil.copyfile(os.path.join(run, "scene.blend"), os.path.join(run, "result.blend"))
        print("saved result.blend")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
