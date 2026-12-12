"""Helpers for tests that run outside Blender."""
import os
import shutil
import socket
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "bridge"))


def find_blender():
    cand = os.environ.get("BLENDER") or shutil.which("blender")
    if cand:
        return cand
    roots = [r"C:\Program Files\Blender Foundation", "/Applications"]
    for root in roots:
        if os.path.isdir(root):
            for name in sorted(os.listdir(root), reverse=True):
                for exe in (os.path.join(root, name, "blender.exe"),
                            os.path.join(root, name, "Contents", "MacOS", "Blender")):
                    if os.path.isfile(exe):
                        return exe
    raise RuntimeError("Blender not found. Put it on PATH or set the BLENDER environment variable.")


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


class BlenderServer:
    """A Blender process running the add-on's socket server from the source tree."""

    def __init__(self, gui=False, empty=True, python=False, extra_env=None):
        self.port = free_port()
        self.token = "test-token-%d" % self.port
        self.env = dict(os.environ, MODELFORGE_PORT=str(self.port), MODELFORGE_TOKEN=self.token,
                        MODELFORGE_OUT=os.path.join(ROOT, "tests", "_artifacts"),
                        MODELFORGE_HOME=os.path.join(ROOT, "tests", "_artifacts", "home"))
        if python:
            self.env["MODELFORGE_ENABLE_PYTHON"] = "1"
        self.env.update(extra_env or {})
        cmd = [find_blender()]
        if not gui:
            cmd.append("-b")
        else:
            cmd += ["--window-geometry", "60", "60", "1100", "760", "--no-window-focus"]
        cmd += ["--factory-startup", "--python", os.path.join(ROOT, "scripts", "blender_boot.py"), "--", "--serve"]
        if empty:
            cmd.append("--empty")
        self.log = open(os.path.join(ROOT, "tests", "_artifacts", "blender_%d.log" % self.port), "w")
        self.proc = subprocess.Popen(cmd, env=self.env, stdout=self.log, stderr=subprocess.STDOUT)
        self._wait()

    def _wait(self, timeout=90):
        from modelforge_bridge.client import BlenderClient, BlenderUnavailable
        end = time.time() + timeout
        while time.time() < end:
            if self.proc.poll() is not None:
                raise RuntimeError("Blender exited early with code %s; see %s" % (self.proc.returncode, self.log.name))
            try:
                c = BlenderClient(port=self.port, token=self.token, timeout=20)
                r = c.call("__ping__")
                c.close()
                if r.get("ok"):
                    return
            except BlenderUnavailable:
                time.sleep(0.3)
        raise RuntimeError("Blender server did not come up within %d s" % timeout)

    def client(self):
        from modelforge_bridge.client import BlenderClient
        return BlenderClient(port=self.port, token=self.token)

    def stop(self):
        try:
            c = self.client()
            c.call("__quit__")
            c.close()
        except Exception:
            pass
        try:
            self.proc.wait(timeout=15)
        except subprocess.TimeoutExpired:
            self.proc.kill()
        self.log.close()


def gui_unavailable_reason():
    """Why a windowed Blender cannot be started here, or None when it can."""
    if os.environ.get("MODELFORGE_SKIP_GUI") == "1":
        return "MODELFORGE_SKIP_GUI=1 is set"
    if sys.platform.startswith("linux") and not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        return "no display: run under xvfb-run to include the native sculpt tests"
    return None
