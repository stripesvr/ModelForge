"""Phase 14 (0.6.0): the add-on updates itself from GitHub releases. No test here touches the network."""
import io
import json
import os
import shutil
import tempfile
import time
import unittest
import zipfile

from modelforge import updater

URL = "https://github.com/stripesvr/ModelForge/releases/download/v9.9.9/modelforge-9.9.9.zip"


def make_zip(version=(9, 9, 9), extra=None, drop=()):
    files = {"modelforge/__init__.py": 'bl_info = {\n    "version": (%d, %d, %d),\n}\n' % version,
             "modelforge/core.py": "NEW = True\n", "modelforge/tools.json": '{"version": "%d.%d.%d"}' % version}
    files.update(extra or {})
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for n, body in files.items():
            if n not in drop:
                z.writestr(n, body)
    return buf.getvalue()


def release(name="modelforge-9.9.9.zip", url=URL, **more):
    return dict({"tag_name": "v9.9.9", "assets": [{"name": name, "browser_download_url": url}]}, **more)


class Updater(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.pkg = os.path.join(self.dir, "modelforge")
        os.makedirs(self.pkg)
        for n, body in (("__init__.py", 'bl_info = {"version": (0, 6, 0)}\n'), ("core.py", "NEW = False\n"),
                        ("gone.py", "x = 1\n"), ("tools.json", "{}")):
            with open(os.path.join(self.pkg, n), "w", encoding="utf-8") as fh:
                fh.write(body)
        updater.STATUS.update(state="idle", message="", latest=None)
        updater._PENDING.clear()
        os.environ.pop("MODELFORGE_NO_UPDATE", None)

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def read(self, name):
        with open(os.path.join(self.pkg, name), "r", encoding="utf-8") as fh:
            return fh.read()

    def test_only_this_projects_release_zip_is_accepted(self):
        self.assertEqual(updater.pick_release(release()), ((9, 9, 9), URL))
        self.assertIsNone(updater.pick_release(release(url="https://evil.example/modelforge-9.9.9.zip")))
        self.assertIsNone(updater.pick_release(release(url=URL.replace("stripesvr", "someoneelse"))))
        self.assertIsNone(updater.pick_release(release(name="other.zip")))
        self.assertIsNone(updater.pick_release(release(prerelease=True)))
        self.assertIsNone(updater.pick_release(release(draft=True)))
        self.assertIsNone(updater.pick_release({"message": "rate limited"}))

    def test_a_zip_with_anything_unexpected_is_refused(self):
        self.assertEqual(updater.check_zip(make_zip(), (0, 6, 0)), (9, 9, 9))
        for bad in (make_zip(extra={"../evil.py": "x"}), make_zip(extra={"modelforge/sub/evil.py": "x"}),
                    make_zip(extra={"modelforge/run.exe": "x"}), make_zip(extra={"other/a.py": "x"}),
                    make_zip(drop=("modelforge/tools.json",)), make_zip(version=(0, 6, 0)), make_zip(version=(0, 1, 0))):
            with self.assertRaises(ValueError):
                updater.check_zip(bad, (0, 6, 0))
        with self.assertRaises(Exception):
            updater.check_zip(b"not a zip", (0, 6, 0))

    def test_install_replaces_the_files_and_keeps_the_old_ones(self):
        r = updater.install(make_zip(), self.pkg, backup_root=os.path.join(self.dir, "bk"))
        self.assertEqual(r["version"], (9, 9, 9))
        self.assertEqual(updater.installed_version(self.pkg), (9, 9, 9))
        self.assertEqual(self.read("core.py"), "NEW = True\n")
        self.assertFalse(os.path.exists(os.path.join(self.pkg, "gone.py")))          # dropped by the new version
        self.assertFalse([n for n in os.listdir(self.pkg) if n.endswith(".new")])
        with open(os.path.join(r["backup"], "core.py"), "r", encoding="utf-8") as fh:
            self.assertEqual(fh.read(), "NEW = False\n")
        self.assertTrue(os.path.isfile(os.path.join(r["backup"], "gone.py")))

    def test_a_refused_zip_changes_nothing(self):
        with self.assertRaises(ValueError):
            updater.install(make_zip(extra={"modelforge/sub/evil.py": "x"}), self.pkg, backup_root=os.path.join(self.dir, "bk"))
        self.assertEqual(self.read("core.py"), "NEW = False\n")
        self.assertEqual(updater.installed_version(self.pkg), (0, 6, 0))

    def wait(self):
        end = time.time() + 10
        while updater.STATUS["state"] == "checking" and time.time() < end:
            time.sleep(0.02)
        return updater.STATUS["state"]

    def test_check_downloads_a_newer_release_and_installs_it_on_the_main_thread(self):
        asked = []

        def fetch(url, limit):
            asked.append(url)
            return json.dumps(release()).encode() if url == updater.API else make_zip()

        self.assertTrue(updater.check_async(fetch, self.pkg))
        self.assertEqual(self.wait(), "ready")
        self.assertEqual(asked, [updater.API, URL])
        self.assertEqual(self.read("core.py"), "NEW = False\n")                       # the worker thread wrote nothing
        real_home = updater.home
        updater.home = lambda: os.path.join(self.dir, "home")
        try:
            self.assertEqual(updater.finish_on_main_thread(self.pkg), "installed")
        finally:
            updater.home = real_home
        self.assertEqual(self.read("core.py"), "NEW = True\n")
        self.assertIn("Restart Blender", updater.STATUS["message"])

    def test_nothing_is_downloaded_when_already_current(self):
        asked = []

        def fetch(url, limit):
            asked.append(url)
            r = release(name="modelforge-0.6.0.zip", url=URL.replace("9.9.9", "0.6.0"))
            return json.dumps(r).encode()

        updater.check_async(fetch, self.pkg)
        self.assertEqual(self.wait(), "current")
        self.assertEqual(asked, [updater.API])

    def test_no_network_is_reported_and_harmless(self):
        def fetch(url, limit):
            raise OSError("no route to host")

        updater.check_async(fetch, self.pkg)
        self.assertEqual(self.wait(), "error")
        self.assertEqual(updater.finish_on_main_thread(self.pkg), "error")
        self.assertEqual(self.read("core.py"), "NEW = False\n")

    def test_it_can_be_switched_off_and_never_touches_a_source_checkout(self):
        def fetch(url, limit):
            raise AssertionError("must not go online")

        os.environ["MODELFORGE_NO_UPDATE"] = "1"
        try:
            self.assertFalse(updater.check_async(fetch, self.pkg))
        finally:
            del os.environ["MODELFORGE_NO_UPDATE"]
        os.makedirs(os.path.join(self.dir, ".git"))
        self.assertFalse(updater.check_async(fetch, self.pkg))
        self.assertEqual(updater.STATUS["state"], "off")
        self.assertTrue(updater.is_source_checkout())                                 # the copy under test is this repository
