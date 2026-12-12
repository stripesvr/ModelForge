"""Run every test suite and print one summary.

    python scripts/run_tests.py             # everything that can run on this machine
    python scripts/run_tests.py --no-gui    # skip the suites that open a Blender window

Run it with the Python that has requirements.txt installed (the project's virtual environment).
Blender is found through the BLENDER environment variable, PATH, or the usual install folders.
"""
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tests"))
from common import find_blender  # noqa: E402


def run(cmd, env=None):
    p = subprocess.run(cmd, cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
    return p.returncode, p.stdout


def unittest_suite(module, env):
    code, out = run([sys.executable, "-m", "unittest", "-v", module], env)
    m = re.search(r"Ran (\d+) tests?", out)
    skipped = re.search(r"skipped=(\d+)", out)
    reasons = sorted(set(re.findall(r"skipped '([^']+)'", out)))
    detail = "%s tests" % (m.group(1) if m else "?")
    if skipped:
        detail += ", %s skipped (%s)" % (skipped.group(1), "; ".join(reasons) or "see output")
    return code == 0, detail, out


def main():
    env = dict(os.environ)
    if "--no-gui" in sys.argv:
        env["MODELFORGE_SKIP_GUI"] = "1"
    results = []

    code, out = run([sys.executable, os.path.join("scripts", "build.py"), "--check"])
    results.append(("generated files up to date", code == 0, out.strip() or "schema copy and docs match schema/tools.json", out))

    code, out = run([find_blender(), "-b", "--factory-startup", "--python", os.path.join("tests", "run_in_blender.py")], env)
    m = re.search(r"MODELFORGE_TESTS ran=(\d+) failures=(\d+) errors=(\d+) skipped=(\d+)", out)
    ok = bool(m) and m.group(2) == "0" and m.group(3) == "0"
    results.append(("headless Blender suite", ok, "%s tests, %s skipped" % (m.group(1), m.group(4)) if m else "did not finish", out))

    try:
        import mcp  # noqa: F401
        results.append(("end to end through the MCP bridge",) + unittest_suite("tests.test_e2e", env))
    except ImportError:
        results.append(("end to end through the MCP bridge", False, "the mcp package is missing: pip install -r requirements.txt", ""))
    results.append(("add-on zip install",) + unittest_suite("tests.test_install", env))
    results.append(("native sculpt in a Blender window",) + unittest_suite("tests.test_sculpt_gui", env))

    print()
    failed = False
    for name, ok, detail, out in results:
        print("%-4s %-36s %s" % ("PASS" if ok else "FAIL", name, detail))
        if not ok:
            failed = True
            print("-" * 78)
            print(out[-6000:])
            print("-" * 78)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
