"""Drive ModelForge from a shell, one Blender per run folder. Used by the benchmark so any agent can build a brief.

  python benchmark/mf.py start  <run_dir>                 start a background Blender for this run
  python benchmark/mf.py tools  [name]                    list tools (one line each), or one tool's full arguments
  python benchmark/mf.py call   <run_dir> <tool> [json|@file]   one tool call
  python benchmark/mf.py batch  <run_dir> <calls.json>    many calls: [["tool", {args}], ...]; stops at the first error
  python benchmark/mf.py finish <run_dir>                 save <run_dir>/result.blend and stop Blender

Every call is appended to <run_dir>/calls.jsonl (tool, ok, error code) so tool misuse can be counted afterwards.
Pictures a tool writes are listed under "images"; open them to look at your work.
"""
import json
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tests"))
sys.path.insert(0, os.path.join(ROOT, "bridge"))
from common import find_blender, free_port  # noqa: E402
from modelforge_bridge.client import BlenderClient, BlenderUnavailable  # noqa: E402

LIMIT = 5000


def session(run):
    with open(os.path.join(run, "session.json"), "r", encoding="utf-8") as fh:
        return json.load(fh)


def client(run):
    s = session(run)
    return BlenderClient(port=s["port"], token=s["token"])


def log(run, tool, resp, seconds):
    rec = {"tool": tool, "ok": bool(resp.get("ok")), "seconds": round(seconds, 2)}
    if not resp.get("ok"):
        rec["error"] = (resp.get("error") or {}).get("code")
    with open(os.path.join(run, "calls.jsonl"), "a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec) + "\n")


def show(resp):
    text = json.dumps(resp.get("result") if resp.get("ok") else {"ERROR": resp.get("error")}, ensure_ascii=False)
    if len(text) > LIMIT:
        text = text[:LIMIT] + " ...[cut, %d characters in all]" % len(text)
    return text


def start(run):
    os.makedirs(os.path.join(run, "out"), exist_ok=True)
    port = free_port()
    token = "bench-%d" % port
    env = dict(os.environ, MODELFORGE_PORT=str(port), MODELFORGE_TOKEN=token, MODELFORGE_OUT=os.path.join(run, "out"),
               MODELFORGE_HOME=os.path.join(run, "home"))
    env.pop("MODELFORGE_ENABLE_PYTHON", None)
    cmd = [find_blender(), "-b", "--factory-startup", "--python", os.path.join(ROOT, "scripts", "blender_boot.py"), "--", "--serve", "--empty"]
    flags = 0x00000008 | 0x00000200 if os.name == "nt" else 0          # detached, own process group: outlives this command
    logf = open(os.path.join(run, "blender.log"), "w")
    proc = subprocess.Popen(cmd, env=env, stdout=logf, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, creationflags=flags, close_fds=True)
    with open(os.path.join(run, "session.json"), "w", encoding="utf-8") as fh:
        json.dump({"port": port, "token": token, "pid": proc.pid}, fh)
    end = time.time() + 90
    while time.time() < end:
        try:
            c = BlenderClient(port=port, token=token, timeout=20)
            ok = c.call("__ping__").get("ok")
            c.close()
            if ok:
                print("started: Blender is ready for %s" % run)
                return 0
        except BlenderUnavailable:
            time.sleep(0.4)
    print("Blender did not start; see %s" % os.path.join(run, "blender.log"))
    return 1


def tools(name=None):
    with open(os.path.join(ROOT, "schema", "tools.json"), "r", encoding="utf-8") as fh:
        schema = json.load(fh)
    if name:
        t = next((x for x in schema["tools"] if x["name"] == name), None)
        if t is None:
            print("no tool named %s" % name)
            return 1
        print("%s: %s" % (t["name"], t["description"]))
        for k, v in t["args"].items():
            v = dict(schema["defs"][v["$ref"]], **{a: b for a, b in v.items() if a != "$ref"}) if "$ref" in v else v
            bits = [v.get("type", "any")]
            if "enum" in v:
                bits.append("one of %s" % v["enum"])
            if "default" in v:
                bits.append("default %s" % json.dumps(v["default"]))
            print("  %s%s (%s): %s" % (k, "*" if k in t.get("required", []) else "", ", ".join(bits), v.get("description", "")))
        print("  returns: %s" % t["returns"])
        print("  example: %s" % json.dumps(t.get("example")))
        return 0
    group = None
    for t in schema["tools"]:
        if t.get("escape_hatch"):
            continue
        if t["group"] != group:
            group = t["group"]
            print("[%s]" % group)
        print("  %-26s %s" % (t["name"], t["description"].split(". ")[0][:150]))
    return 0


def call(run, tool, raw="{}"):
    if raw.startswith("@"):
        with open(raw[1:], "r", encoding="utf-8") as fh:
            raw = fh.read()
    c = client(run)
    t0 = time.time()
    try:
        resp = c.call(tool, json.loads(raw))
    finally:
        c.close()
    log(run, tool, resp, time.time() - t0)
    print(show(resp))
    return 0 if resp.get("ok") else 1


def batch(run, path):
    with open(path, "r", encoding="utf-8") as fh:
        calls = json.load(fh)
    c = client(run)
    try:
        for i, (tool, args) in enumerate(calls):
            t0 = time.time()
            resp = c.call(tool, args or {})
            log(run, tool, resp, time.time() - t0)
            text = show(resp)
            print("%d %s -> %s" % (i + 1, tool, text if not resp.get("ok") or len(text) < 700 else text[:700] + " ..."))
            if not resp.get("ok"):
                print("stopped at call %d of %d" % (i + 1, len(calls)))
                return 1
    finally:
        c.close()
    return 0


def finish(run):
    c = client(run)
    try:
        resp = c.call("save_blend", {"filepath": os.path.join(run, "result.blend")})
        log(run, "save_blend", resp, 0)
        print(show(resp))
        c.call("__quit__")
    finally:
        c.close()
    return 0 if resp.get("ok") else 1


def main(argv):
    if len(argv) < 1 or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    cmd = argv[0]
    try:
        if cmd == "tools":
            return tools(argv[1] if len(argv) > 1 else None)
        run = os.path.abspath(argv[1])
        if cmd == "start":
            return start(run)
        if cmd == "call":
            return call(run, argv[2], argv[3] if len(argv) > 3 else "{}")
        if cmd == "batch":
            return batch(run, argv[2])
        if cmd == "finish":
            return finish(run)
    except BlenderUnavailable as e:
        print("Blender is not running for this run folder: %s" % e)
        return 1
    except (IndexError, FileNotFoundError, json.JSONDecodeError) as e:
        print("bad command: %s\n%s" % (e, __doc__))
        return 2
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
