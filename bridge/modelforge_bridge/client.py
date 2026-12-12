"""Socket client for the add-on's localhost server."""
import json
import os
import socket

DEFAULT_PORT = 9876


class BlenderUnavailable(Exception):
    pass


def config_dir():
    return os.environ.get("MODELFORGE_HOME") or os.path.join(os.path.expanduser("~"), ".modelforge")


def read_token():
    tok = os.environ.get("MODELFORGE_TOKEN")
    if tok:
        return tok
    path = os.path.join(config_dir(), "token")
    if os.path.isfile(path):
        with open(path, "r", encoding="utf-8") as fh:
            return fh.read().strip()
    return ""


class BlenderClient:
    def __init__(self, host="127.0.0.1", port=None, token=None, timeout=900.0):
        self.host = host
        self.port = int(port or os.environ.get("MODELFORGE_PORT") or DEFAULT_PORT)
        self._token = token
        self.timeout = timeout
        self._sock = None
        self._file = None
        self._id = 0

    def close(self):
        for h in (self._file, self._sock):
            try:
                if h:
                    h.close()
            except OSError:
                pass
        self._sock = self._file = None

    def _connect(self):
        try:
            s = socket.create_connection((self.host, self.port), timeout=5.0)
        except OSError as e:
            raise BlenderUnavailable(
                "Cannot reach Blender on %s:%d (%s). Start Blender with the ModelForge add-on enabled; "
                "its sidebar tab should say 'Listening on 127.0.0.1:%d'. If the add-on uses another port, "
                "set MODELFORGE_PORT for the bridge." % (self.host, self.port, e, self.port))
        s.settimeout(self.timeout)
        self._sock, self._file = s, s.makefile("rwb")

    def call(self, tool, args=None):
        """Send one request and return the add-on's response dict."""
        last = None
        for attempt in (0, 1):
            if self._sock is None:
                self._connect()
            self._id += 1
            req = {"id": self._id, "token": self._token if self._token is not None else read_token(),
                   "tool": tool, "args": args or {}}
            try:
                self._file.write(json.dumps(req).encode("utf-8") + b"\n")
                self._file.flush()
                line = self._file.readline()
                if not line:
                    raise ConnectionError("Blender closed the connection")
                return json.loads(line.decode("utf-8"))
            except socket.timeout:
                self.close()
                raise BlenderUnavailable("Blender did not answer within %d s; it may be busy or frozen." % self.timeout)
            except (OSError, ConnectionError) as e:
                last = e
                self.close()
                if attempt:
                    break
        raise BlenderUnavailable("Lost the connection to Blender: %s" % last)
