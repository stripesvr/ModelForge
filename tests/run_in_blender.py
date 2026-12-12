"""Run the in-Blender unit tests:  blender -b --factory-startup --python tests/run_in_blender.py -- [pattern]"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "addon"))
sys.path.insert(0, os.path.join(HERE, "blender"))

import modelforge  # noqa: E402

modelforge.register()

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
pattern = argv[0] if argv else "test_*.py"
loader = unittest.TestLoader()
if len(argv) > 1:            # optional second argument: only tests whose id contains this text
    loader.testNamePatterns = ["*%s*" % argv[1]]
suite = loader.discover(os.path.join(HERE, "blender"), pattern=pattern)
result = unittest.TextTestRunner(verbosity=2, stream=sys.stderr).run(suite)
print("MODELFORGE_TESTS ran=%d failures=%d errors=%d skipped=%d" % (
    result.testsRun, len(result.failures), len(result.errors), len(result.skipped)), flush=True)
for test, reason in result.skipped:
    print("MODELFORGE_SKIP %s: %s" % (test.id(), reason), flush=True)
sys.stdout.flush()
sys.stderr.flush()
os._exit(0 if result.wasSuccessful() else 1)
