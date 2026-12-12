"""Render docs/tools.md from schema/tools.json. Run through scripts/build.py."""
import json

GROUP_TITLES = [
    ("workflow", "Building in stages (start here)"), ("craft", "One-call good practice"),
    ("analysis", "Checks Blender does not have"), ("generate", "Generators: terrain, rocks, trees, buildings, cables"),
    ("inspect", "Inspection"), ("create", "Creating objects"), ("object", "Objects, transforms and hierarchy"),
    ("edit", "Edit-mode geometry"), ("modifier", "Modifiers"), ("surface", "UVs and materials"),
    ("texture", "Textures"), ("curves", "Curves and text"), ("sculpt", "Sculpting"), ("reference", "Reference images"), ("eye", "Rendering and comparison"),
    ("scene", "Lights, cameras and world"), ("animation", "Animation"), ("rigging", "Rigging"), ("physics", "Physics"),
    ("video", "Video editing"), ("tracking", "Motion tracking"), ("drawing", "Grease pencil"), ("app", "Add-ons and preferences"),
    ("anything", "Anything else in Blender"), ("history", "Checkpoints and log"), ("file", "Files"), ("escape_hatch", "Escape hatch"),
]


def resolve(node, defs):
    if isinstance(node, dict):
        if "$ref" in node:
            out = dict(defs[node["$ref"]])
            out.update({k: resolve(v, defs) for k, v in node.items() if k != "$ref"})
            return out
        return {k: resolve(v, defs) for k, v in node.items()}
    if isinstance(node, list):
        return [resolve(v, defs) for v in node]
    return node


def type_text(a):
    if "enum" in a:
        return "one of " + ", ".join("`%s`" % e for e in a["enum"])
    t = a.get("type", "any")
    if t == "array":
        it = a.get("items", {})
        inner = it.get("type", "any")
        if "enum" in it:
            inner = "/".join(it["enum"])
        if inner == "array":
            inner = "[%s]" % ", ".join([it.get("items", {}).get("type", "number")] * (it.get("minItems") or 2))
        if a.get("minItems") and a.get("minItems") == a.get("maxItems"):
            return "[%s]" % ", ".join([inner] * a["minItems"])
        return "list of %s" % inner
    return t


def cell(text):
    return str(text).replace("|", "\\|").replace("\n", " ")


def render(raw):
    defs = raw.get("defs", {})
    tools = [dict(t, args=resolve(t.get("args", {}), defs)) for t in raw["tools"]]
    groups = []
    for t in tools:
        if t["group"] not in groups:
            groups.append(t["group"])
    titles = dict(GROUP_TITLES)
    out = ["# ModelForge tool reference", "",
           "Generated from `schema/tools.json` (schema version %s) by `python scripts/build.py`. Do not edit by hand." % raw["version"], "",
           "%d tools. Lengths are meters, angles are degrees, coordinates are world space unless an argument says otherwise." % len(tools), "",
           "## Every response", "",
           "Each call returns one JSON object:", "",
           "| Field | Meaning |", "|---|---|",
           "| `ok` | `true` or `false` |",
           "| `result` | The tool's own return value (when `ok`) |",
           "| `error` | `code`, `type`, `message`, `hint`, `details`, `traceback`, `arguments` (when not `ok`) |",
           "| `diff` | For tools that change the scene: objects added, removed and changed, with before and after counts, bounds and transforms |",
           "| `checkpoint_id` | The automatic checkpoint taken before a change; pass it to `restore` to undo the call |",
           "| `rolled_back` | `true` when a failed change was undone automatically |",
           "| `reports` | Blender's own info, warning and error reports raised during the call |",
           "| `stdout`, `stderr` | Anything Blender printed during the call |",
           "| `mode`, `active_object` | Blender's mode and active object after the call |",
           "| `duration_ms` | Time spent inside Blender |", "",
           "Tools that render also list the PNG paths in `result.images`; the MCP bridge attaches those images to the reply.", "",
           "## Contents", ""]
    for g in groups:
        names = ", ".join("[`%s`](#%s)" % (t["name"], t["name"]) for t in tools if t["group"] == g)
        out.append("- **%s**: %s" % (titles.get(g, g.title()), names))
    out.append("")
    for g in groups:
        out += ["## %s" % titles.get(g, g.title()), ""]
        for t in tools:
            if t["group"] != g:
                continue
            flags = []
            if t.get("mutates"):
                flags.append("changes the scene (checkpointed)")
            else:
                flags.append("read-only")
            if t.get("escape_hatch"):
                flags.append("escape hatch: off unless `MODELFORGE_ENABLE_PYTHON=1`, every call logged")
            out += ["### %s" % t["name"], "", t["description"], "", "*%s*" % "; ".join(flags), ""]
            if t["args"]:
                out += ["| Argument | Type | Required | Default | Description |", "|---|---|---|---|---|"]
                for name, a in t["args"].items():
                    req = "yes" if name in t.get("required", []) else ""
                    default = "`%s`" % json.dumps(a["default"]) if "default" in a else ""
                    out.append("| `%s` | %s | %s | %s | %s |" % (name, cell(type_text(a)), req, cell(default), cell(a.get("description", ""))))
                out.append("")
            else:
                out += ["No arguments.", ""]
            out += ["**Returns:** %s" % t["returns"], "", "**Example:**", "", "```json",
                    json.dumps({"tool": t["name"], "args": t.get("example", {})}), "```", ""]
    return "\n".join(out).rstrip() + "\n"
