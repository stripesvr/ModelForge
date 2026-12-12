"""Install the built add-on zip into a clean Blender user folder and check it works.

    python -m unittest tests/test_install.py      (system Python is enough)
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import ROOT, find_blender, free_port, gui_unavailable_reason  # noqa: E402

ART = os.path.join(ROOT, "tests", "_artifacts")
CHECK = os.path.join(ROOT, "tests", "blender_install_check.py")


def run_blender(gui, extra):
    # a short path: Blender unpacks the zip with plain zipfile, which stops at Windows' 260 character limit
    user = tempfile.mkdtemp(prefix="mf_")
    os.makedirs(os.path.join(user, "scripts", "addons"))   # as in any Blender user folder that has been used once
    home = os.path.join(user, "modelforge_home")
    env = dict(os.environ, BLENDER_USER_RESOURCES=user, MODELFORGE_HOME=home)
    for k in ("MODELFORGE_TOKEN", "MODELFORGE_SCHEMA", "MODELFORGE_PORT"):
        env.pop(k, None)
    subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "build.py")], check=True, stdout=subprocess.DEVNULL)
    zips = sorted(f for f in os.listdir(os.path.join(ROOT, "dist")) if f.endswith(".zip"))
    out = os.path.join(user, "result.json")
    cmd = [find_blender()] + ([] if gui else ["-b"]) + ["--factory-startup"]
    if gui:
        cmd += ["--window-geometry", "60", "60", "1280", "800"]
    cmd += ["--python", CHECK, "--", os.path.join(ROOT, "dist", zips[-1]), out, "--port", str(free_port())] + extra
    with open(os.path.join(ART, "install_%s.log" % ("gui" if gui else "bg")), "w") as log:
        subprocess.run(cmd, env=env, stdout=log, stderr=subprocess.STDOUT, timeout=180)
    try:
        with open(out, "r", encoding="utf-8") as fh:
            return json.load(fh), user
    finally:
        shutil.rmtree(user, ignore_errors=True)


class Install(unittest.TestCase):
    def test_zip_installs_and_runs_headless(self):
        info, user = run_blender(False, [])
        self.assertNotIn("error", info, info.get("traceback"))
        self.assertTrue(os.path.normcase(info["module_file"]).startswith(os.path.normcase(user)), info["module_file"])
        self.assertTrue(info["schema"].endswith(os.path.join("modelforge", "tools.json")))   # the copy inside the zip
        self.assertGreaterEqual(info["tools"], 61)
        self.assertEqual(info["missing_handlers"], [])
        self.assertTrue(info["cube_ok"] and info["running"] and info["panel"])
        self.assertEqual(info["token_len"], 48)                     # generated on first run, stored in preferences
        self.assertTrue(info["token_file"] and info["token_matches_file"])

    @unittest.skipIf(gui_unavailable_reason(), gui_unavailable_reason() or "")
    def test_sidebar_panel_screenshot(self):
        shot = os.path.join(ART, "npanel.png")
        if os.path.exists(shot):
            os.remove(shot)
        info, _user = run_blender(True, ["--panel", shot])
        self.assertNotIn("error", info, info.get("traceback"))
        self.assertNotIn("category_error", info)
        self.assertTrue(info.get("screenshot"), info.get("screenshot_error"))
        self.assertGreater(os.path.getsize(shot), 20000)


if __name__ == "__main__":
    unittest.main(verbosity=2)
