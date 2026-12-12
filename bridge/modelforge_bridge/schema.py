"""Loads the shared tool schema (the same tools.json the add-on reads)."""
import copy
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))


def _version_of(path):
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return tuple(int(x) for x in json.load(fh)["version"].split("."))
    except (OSError, ValueError, KeyError, AttributeError):
        return None


def _addon_schema():
    """The tool list of the add-on installed in Blender, which notes its place in ~/.modelforge/schema_path."""
    try:
        with open(os.path.join(os.path.expanduser("~"), ".modelforge", "schema_path"), "r", encoding="utf-8") as fh:
            return fh.read().strip() or None
    except OSError:
        return None


def schema_path():
    env = os.environ.get("MODELFORGE_SCHEMA")
    if env and os.path.isfile(env):
        return os.path.abspath(env)
    own = None
    for cand in (os.path.join(HERE, "..", "..", "schema", "tools.json"),  # source tree
                 os.path.join(HERE, "tools.json")):                        # installed package
        if os.path.isfile(cand):
            own = os.path.abspath(cand)
            break
    addon = _addon_schema()                     # an add-on that updated itself may be ahead of this bridge
    if addon and os.path.isfile(addon) and (own is None or (_version_of(addon) or ()) > (_version_of(own) or ())):
        return os.path.abspath(addon)
    if own:
        return own
    raise FileNotFoundError("tools.json not found; reinstall modelforge-bridge or set MODELFORGE_SCHEMA")


def _resolve(node, defs):
    if isinstance(node, dict):
        if "$ref" in node:
            out = copy.deepcopy(defs[node["$ref"]])
            out.update({k: _resolve(v, defs) for k, v in node.items() if k != "$ref"})
            return out
        return {k: _resolve(v, defs) for k, v in node.items()}
    if isinstance(node, list):
        return [_resolve(v, defs) for v in node]
    return node


def load():
    with open(schema_path(), "r", encoding="utf-8") as fh:
        raw = json.load(fh)
    defs = raw.get("defs", {})
    tools = []
    for t in raw["tools"]:
        t = dict(t)
        t["args"] = _resolve(t.get("args", {}), defs)
        t.setdefault("required", [])
        tools.append(t)
    return raw["version"], tools


def input_schema(tool):
    return {"type": "object", "properties": tool["args"], "required": list(tool["required"]), "additionalProperties": False}


def describe(tool):
    text = tool["description"]
    if tool.get("returns"):
        text += "\nReturns: " + tool["returns"]
    text += "\nExample arguments: " + json.dumps(tool.get("example", {}))
    return text
