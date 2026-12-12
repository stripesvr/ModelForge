"""Command-line access to the same tools, for debugging and scripted runs.

  python -m modelforge_bridge.cli ping
  python -m modelforge_bridge.cli list
  python -m modelforge_bridge.cli call scene_summary
  python -m modelforge_bridge.cli call create_primitive '{"type": "cube", "name": "Box"}'
  python -m modelforge_bridge.cli call render_view @args.json
"""
import json
import sys

from . import schema
from .client import BlenderClient, BlenderUnavailable


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    cmd = argv[0]
    if cmd == "list":
        _version, tools = schema.load()
        for t in tools:
            print("%-24s %s" % (t["name"], t["description"].split(". ")[0]))
        return 0
    client = BlenderClient()
    try:
        if cmd == "ping":
            resp = client.call("__ping__")
        elif cmd == "quit":
            resp = client.call("__quit__")
        elif cmd == "call" and len(argv) >= 2:
            raw = argv[2] if len(argv) > 2 else "{}"
            if raw.startswith("@"):
                with open(raw[1:], "r", encoding="utf-8") as fh:
                    raw = fh.read()
            resp = client.call(argv[1], json.loads(raw))
        else:
            print(__doc__)
            return 2
    except BlenderUnavailable as e:
        print(json.dumps({"ok": False, "error": {"code": "BLENDER_UNAVAILABLE", "message": str(e)}}, indent=2))
        return 1
    finally:
        client.close()
    print(json.dumps(resp, indent=2))
    return 0 if resp.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
