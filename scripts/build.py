"""Build the deliverables from the single schema file.

    python scripts/build.py           # sync schema copies, write docs/tools.md, build dist/modelforge-<ver>.zip
    python scripts/build.py --check   # exit 1 if a generated file is out of date (used by the tests and CI)

Needs only the Python standard library.
"""
import argparse
import json
import os
import re
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCHEMA = os.path.join(ROOT, "schema", "tools.json")
BRIDGE_COPY = os.path.join(ROOT, "bridge", "modelforge_bridge", "tools.json")
ADDON = os.path.join(ROOT, "addon", "modelforge")
DOCS = os.path.join(ROOT, "docs", "tools.md")
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import gen_docs  # noqa: E402

GUIDE_DOC = os.path.join(ROOT, "docs", "guide.md")
FUNCTIONS = os.path.join(ROOT, "docs", "function_tools.json")


def guide_text():
    """docs/guide.md: the built-in guide (the guide tool's text), read from the add-on source without importing Blender."""
    import ast
    tree = ast.parse(read(os.path.join(ADDON, "tools_quality.py")))
    guides = next(ast.literal_eval(n.value) for n in tree.body
                  if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "GUIDES")
    out = ["# ModelForge guide", "",
           "This is the text the `guide` tool returns, one section per topic. It is written for any AI model that drives",
           "the tools: paste the sections you need into a system prompt if your client does not show tool results well.",
           "Generated from `addon/modelforge/tools_quality.py` by `scripts/build.py`; edit it there.", ""]
    for topic, text in guides.items():
        out += ["## %s" % topic, "", "```text", text, "```", ""]
    return "\n".join(out)


def function_tools(schema):
    """docs/function_tools.json: every tool as a JSON-Schema function definition, the format that function-calling
    chat APIs accept, for AI clients that do not speak MCP."""
    defs = schema["defs"]

    def resolve(node):
        if isinstance(node, dict):
            if "$ref" in node:
                merged = dict(defs[node["$ref"]])
                merged.update({k: v for k, v in node.items() if k != "$ref"})
                return resolve(merged)
            return {k: resolve(v) for k, v in node.items()}
        if isinstance(node, list):
            return [resolve(v) for v in node]
        return node

    out = []
    for t in schema["tools"]:
        if t.get("escape_hatch"):
            continue
        out.append({"type": "function", "function": {
            "name": t["name"], "description": t["description"] + " Returns: " + t["returns"],
            "parameters": {"type": "object", "properties": resolve(t["args"]), "required": list(t.get("required", [])),
                           "additionalProperties": False}}})
    return json.dumps(out, indent=1, ensure_ascii=False) + "\n"


def read(path):
    with open(path, "r", encoding="utf-8") as fh:
        return fh.read()


def addon_version():
    m = re.search(r'"version":\s*\((\d+),\s*(\d+),\s*(\d+)\)', read(os.path.join(ADDON, "__init__.py")))
    return ".".join(m.groups())


def zip_path():
    return os.path.join(ROOT, "dist", "modelforge-%s.zip" % addon_version())


def build_zip():
    """The add-on zip: the modelforge package with the schema placed inside it."""
    os.makedirs(os.path.join(ROOT, "dist"), exist_ok=True)
    out = zip_path()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name in sorted(os.listdir(ADDON)):
            if name.endswith(".py"):
                z.write(os.path.join(ADDON, name), "modelforge/" + name)
        z.write(SCHEMA, "modelforge/tools.json")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    schema_text = read(SCHEMA)
    json.loads(schema_text)
    wanted = {BRIDGE_COPY: schema_text, DOCS: gen_docs.render(json.loads(schema_text)),
              GUIDE_DOC: guide_text(), FUNCTIONS: function_tools(json.loads(schema_text))}
    stale = [p for p, text in wanted.items() if not os.path.isfile(p) or read(p) != text]
    if args.check:
        for p in stale:
            print("out of date: %s (run python scripts/build.py)" % os.path.relpath(p, ROOT))
        return 1 if stale else 0
    for p in stale:
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(wanted[p])
        print("wrote", os.path.relpath(p, ROOT))
    print("built", os.path.relpath(build_zip(), ROOT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
