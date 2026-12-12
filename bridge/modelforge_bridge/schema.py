"""Loads the shared tool schema (the same tools.json the add-on reads)."""
import copy
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))


def schema_path():
    for cand in (os.environ.get("MODELFORGE_SCHEMA"),
                 os.path.join(HERE, "..", "..", "schema", "tools.json"),  # source tree
                 os.path.join(HERE, "tools.json")):                        # installed package
        if cand and os.path.isfile(cand):
            return os.path.abspath(cand)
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
