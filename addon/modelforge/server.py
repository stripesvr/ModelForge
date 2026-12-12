"""Localhost socket server. Network threads only move bytes; every tool runs on the main thread.

Protocol: one JSON object per line, UTF-8.
  request  {"id": 1, "token": "...", "tool": "scene_summary", "args": {}}
  response {"id": 1, "ok": true, "result": {...}, ...}
"""
import hmac
import json
import os
import queue
import secrets
import socket
import threading
import time

import bpy

from . import core

HOST = "127.0.0.1"
DEFAULT_PORT = 9876
CALL_TIMEOUT = 900.0

_jobs = queue.Queue()
_server = None


def config_dir():
    d = os.environ.get("MODELFORGE_HOME") or os.path.join(os.path.expanduser("~"), ".modelforge")
    os.makedirs(d, exist_ok=True)
    return d


def token_file():
    return os.path.join(config_dir(), "token")


def load_token(pref_token=None):
    """Shared secret: environment, then add-on preferences, then the token file, else a new one."""
    tok = os.environ.get("MODELFORGE_TOKEN") or pref_token
    if not tok and os.path.isfile(token_file()):
        with open(token_file(), "r", encoding="utf-8") as fh:
            tok = fh.read().strip()
    if not tok:
        tok = secrets.token_hex(24)
    if not os.environ.get("MODELFORGE_TOKEN"):
        try:
            with open(token_file(), "w", encoding="utf-8") as fh:
                fh.write(tok)
            os.chmod(token_file(), 0o600)
        except OSError:
            pass
    return tok


class _Job:
    def __init__(self, tool, args):
        self.tool, self.args = tool, args
        self.done = threading.Event()
        self.response = None


class Server:
    def __init__(self, port, token):
        self.port, self.token = port, token
        self.sock = None
        self.running = False
        self.clients = 0
        self.error = None

    def start(self):
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        if os.name != "nt":
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        else:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        s.bind((HOST, self.port))
        s.listen(8)
        s.settimeout(0.5)
        self.sock = s
        self.running = True
        threading.Thread(target=self._accept, name="modelforge-accept", daemon=True).start()

    def stop(self):
        self.running = False
        try:
            if self.sock:
                self.sock.close()
        except OSError:
            pass

    def _accept(self):
        while self.running:
            try:
                conn, _addr = self.sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            threading.Thread(target=self._client, args=(conn,), name="modelforge-client", daemon=True).start()

    def _client(self, conn):
        self.clients += 1
        try:
            conn.settimeout(None)
            fh = conn.makefile("rwb")
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                resp = self._handle(line)
                fh.write(json.dumps(resp, default=str).encode("utf-8") + b"\n")
                fh.flush()
        except (OSError, ValueError):
            pass
        finally:
            self.clients -= 1
            try:
                conn.close()
            except OSError:
                pass

    def _handle(self, line):
        rid = None
        try:
            req = json.loads(line.decode("utf-8"))
            rid = req.get("id")
            if not hmac.compare_digest(str(req.get("token", "")), self.token):
                return {"id": rid, "ok": False, "error": {"code": "UNAUTHORIZED", "type": "ToolError",
                        "message": "Missing or wrong token",
                        "hint": "The bridge reads the token from MODELFORGE_TOKEN or %s" % token_file()}}
            job = _Job(req.get("tool"), req.get("args") or {})
            _jobs.put(job)
            if not job.done.wait(CALL_TIMEOUT):
                return {"id": rid, "ok": False, "error": {"code": "TIMEOUT", "type": "ToolError",
                        "message": "Blender did not finish the call within %d s" % CALL_TIMEOUT}}
            resp = job.response
            resp["id"] = rid
            return resp
        except Exception as e:  # noqa: BLE001
            return {"id": rid, "ok": False, "error": {"code": "BAD_REQUEST", "type": type(e).__name__, "message": str(e)}}


def _ping():
    return {"tool": "__ping__", "ok": True, "result": {
        "server": "modelforge", "schema_version": core.SCHEMA_VERSION, "tools": len(core.TOOLS),
        "blender": ".".join(map(str, bpy.app.version)), "background": bpy.app.background, "gui": core.has_gui(),
        "python_enabled": os.environ.get("MODELFORGE_ENABLE_PYTHON") == "1", "pid": os.getpid()}}


def pump(max_jobs=8):
    """Run queued tool calls. Must be called on the main thread."""
    n = 0
    while n < max_jobs:
        try:
            job = _jobs.get_nowait()
        except queue.Empty:
            break
        try:
            if job.tool == "__ping__":
                job.response = _ping()
            elif job.tool == "__quit__":
                job.response = {"tool": "__quit__", "ok": True, "result": {}}
                core.STATE["quit"] = True
            else:
                job.response = core.call(job.tool, job.args)
        except Exception as e:  # noqa: BLE001
            job.response = {"ok": False, "error": {"code": "DISPATCH_FAILED", "type": type(e).__name__, "message": str(e)}}
        job.done.set()
        n += 1
    return n


def _timer():
    if _server is None or not _server.running:
        return None
    pump()
    return 0.02


def start(port=None, token=None):
    global _server
    if _server is not None and _server.running:
        return _server
    port = int(port or os.environ.get("MODELFORGE_PORT") or DEFAULT_PORT)
    srv = Server(port, token or load_token())
    srv.start()
    _server = srv
    if not bpy.app.background and not bpy.app.timers.is_registered(_timer):
        bpy.app.timers.register(_timer, persistent=True)
    return srv


def stop():
    global _server
    if _server is not None:
        _server.stop()
        _server = None
    if bpy.app.timers.is_registered(_timer):
        bpy.app.timers.unregister(_timer)


def status():
    if _server is None or not _server.running:
        return {"running": False}
    return {"running": True, "port": _server.port, "clients": _server.clients, "calls": core.STATE["calls"]}


def serve_forever():
    """Blocking main-thread loop for background mode (blender -b), where timers never fire."""
    core.STATE["quit"] = False
    while _server is not None and _server.running and not core.STATE.get("quit"):
        if not pump():
            time.sleep(0.005)
    stop()
