"""Reach all of Blender through typed, checked calls: any operator, any property, any node graph.

Nothing here evaluates text as code. Paths are parsed into property and index steps and walked through
Blender's own property definitions, values are converted against each property's declared type, and
operators are called by id with arguments checked against their definitions. Anything that could carry
or run a script, change preferences, or read and write files is refused.

Units match the rest of the tools: angles are degrees and colours are as seen on screen (sRGB).
"""
import difflib
import math
import re

import bpy
from mathutils import Color, Euler, Matrix, Quaternion, Vector

from . import core, checkpoints
from .core import ToolError, tool

BLOCKED_ROOTS = {"texts", "window_managers", "screens", "workspaces", "libraries"}
BLOCKED_OP_MODULES = {"script", "text", "wm", "preferences", "file", "console", "info", "extensions", "screen", "ed",
                      "workspace", "render", "outliner", "buttons", "uilist", "ui", "asset", "assetbrowser", "bl_pkg",
                      "spreadsheet", "userpref", "safe_areas", "cycles", "sound", "cachefile"}
BLOCKED_OP_PROPS = {"filepath", "directory", "files", "filename"}
_ID_COLLECTIONS = ("objects", "materials", "images", "collections", "meshes", "node_groups", "actions", "textures", "worlds",
                   "curves", "armatures", "cameras", "lights", "scenes", "fonts", "grease_pencils", "lattices", "metaballs",
                   "movieclips", "sounds", "particles", "shape_keys", "volumes", "pointclouds", "hair_curves", "masks")
_TOKEN = re.compile(r"""\s*(?:\.?([A-Za-z_][A-Za-z0-9_]*)|\[\s*"((?:[^"\\]|\\.)*)"\s*\]|\[\s*'((?:[^'\\]|\\.)*)'\s*\]|\[\s*(-?\d+)\s*\])""")


# --------------------------------------------------------------------------- values

def _is_struct(v):
    return isinstance(v, bpy.types.bpy_struct)


def _is_coll(v):
    return isinstance(v, bpy.types.bpy_prop_collection)


def ser(v, depth=0):
    """Any Blender value as plain JSON data."""
    if v is None or isinstance(v, (bool, int, str)):
        return v
    if isinstance(v, float):
        return round(v, 6)
    if isinstance(v, (Vector, Color, Euler, Quaternion)):
        return [round(x, 6) for x in v]
    if isinstance(v, Matrix):
        return [[round(x, 6) for x in row] for row in v]
    if isinstance(v, (set, frozenset)):
        return sorted(v)
    if isinstance(v, bpy.types.ID):
        return {"datablock": type(v).__name__, "name": v.name}
    if _is_struct(v):
        out = {"struct": type(v).__name__}
        if hasattr(v, "name"):
            out["name"] = v.name
        return out
    if _is_coll(v):
        return {"collection": len(v), "items": [getattr(x, "name", str(i)) for i, x in enumerate(v[:20] if len(v) > 20 else v)]}
    if hasattr(v, "__len__") and hasattr(v, "__getitem__"):
        if depth > 3:
            return str(v)
        return [ser(x, depth + 1) for x in v]
    return str(v)


def val_out(prop, v):
    """A property value for the caller: angles in degrees, colours as seen."""
    if prop is not None and prop.type == "FLOAT" and v is not None:
        if getattr(prop, "unit", "NONE") == "ROTATION":
            return ser([math.degrees(x) for x in v] if hasattr(v, "__len__") else math.degrees(v))
        if prop.subtype == "COLOR" and hasattr(v, "__len__"):
            return ser(core.to_srgb(list(v)))
    return ser(v)


def find_id(fixed_type, name):
    cls = getattr(bpy.types, fixed_type.identifier, None)
    for coll in _ID_COLLECTIONS:
        c = getattr(bpy.data, coll, None)
        item = c.get(name) if c is not None else None
        if item is not None and (cls is None or isinstance(item, cls)):
            return item
    return None


def to_rna(prop, value, where):
    """Convert a JSON value to what this property accepts, or raise BAD_ARGUMENT saying what it wants."""
    t = prop.type
    n = getattr(prop, "array_length", 0) if t in ("BOOLEAN", "INT", "FLOAT") else 0

    def bad(msg):
        return ToolError("BAD_ARGUMENT", "%s %s, got %r" % (where, msg, value))

    if t in ("INT", "FLOAT"):
        seq = list(value) if isinstance(value, (list, tuple)) else None
        if n and seq is None:
            raise bad("needs a list of %d numbers" % n)
        if not n and seq is not None:
            raise bad("needs one number")
        vals = seq if seq is not None else [value]
        if any(isinstance(x, bool) or not isinstance(x, (int, float)) for x in vals):
            raise bad("needs numbers")
        if t == "FLOAT" and prop.subtype == "COLOR" and seq is not None:
            if len(vals) == n - 1:
                vals = vals + [1.0]
            vals = core.to_linear(vals)
        if n and len(vals) != n:
            raise bad("needs %d numbers" % n)
        if t == "FLOAT" and getattr(prop, "unit", "NONE") == "ROTATION":
            vals = [math.radians(x) for x in vals]
        else:
            for x in vals:
                if x < prop.hard_min - 1e-9 or x > prop.hard_max + 1e-9:
                    raise bad("must be between %g and %g" % (prop.hard_min, prop.hard_max))
        if t == "INT":
            if any(float(x) != int(x) for x in vals):
                raise bad("needs whole numbers")
            vals = [int(x) for x in vals]
        return vals if n else vals[0]
    if t == "BOOLEAN":
        if n:
            if not isinstance(value, (list, tuple)) or len(value) != n:
                raise bad("needs a list of %d true/false values" % n)
            return [bool(x) for x in value]
        if not isinstance(value, bool):
            raise bad("needs true or false")
        return value
    if t == "STRING":
        if not isinstance(value, str):
            raise bad("needs text")
        return value
    if t == "ENUM":
        ids = [e.identifier for e in prop.enum_items]
        if prop.is_enum_flag:
            vals = list(value) if isinstance(value, (list, tuple)) else [value]
            for x in vals:
                if ids and x not in ids:
                    raise ToolError("BAD_ARGUMENT", "%s: %r is not one of %s" % (where, x, ids))
            return set(vals)
        if not isinstance(value, str):
            raise bad("needs one of %s" % ids)
        if ids and value not in ids:
            raise ToolError("BAD_ARGUMENT", "%s must be one of %s, got %r" % (where, ids, value),
                            hint="Closest: %s" % difflib.get_close_matches(value.upper(), ids, 3))
        return value
    if t == "POINTER":
        if value is None:
            return None
        if not isinstance(value, str):
            raise bad("needs the name or path of a %s" % prop.fixed_type.identifier)
        target = find_id(prop.fixed_type, value)
        if target is None:
            try:
                target = resolve(value)["value"]
            except ToolError:
                target = None
        cls = getattr(bpy.types, prop.fixed_type.identifier, None)
        if target is None or (cls is not None and not isinstance(target, cls)):
            raise ToolError("NOT_FOUND", "%s: no %s named %r" % (where, prop.fixed_type.identifier, value))
        return target
    raise ToolError("READ_ONLY", "%s is a collection and cannot be assigned" % where,
                    hint="Change its items one by one, or use the tool or operator that adds items.")


def _blocked_struct(v):
    if isinstance(v, (bpy.types.Text, bpy.types.Preferences, bpy.types.WindowManager)):
        return True
    return "Script" in type(v).__name__ and isinstance(v, bpy.types.Node)


def _blocked_prop(owner, name):
    if isinstance(owner, bpy.types.Driver) and name == "expression":
        return True
    return name in ("use_scripts_auto_execute", "bytecode") or _blocked_struct(owner)


# --------------------------------------------------------------------------- paths

def resolve(path, base=None):
    """Walk a data path. Returns {value, owner, prop (RNA property or None), index (array index or None)}."""
    text = path.strip()
    for prefix in ("bpy.data.", "bpy.context.", "data."):
        if base is None and text.startswith(prefix):
            text = text[len(prefix):]
    cur = base if base is not None else bpy.data
    owner, prop, index = None, None, None
    pos, first = 0, True
    while pos < len(text):
        m = _TOKEN.match(text, pos)
        if not m or m.end() == pos:
            raise ToolError("BAD_PATH", "Cannot read the path %r at %r" % (path, text[pos:pos + 20]),
                            hint='Paths look like objects["Cube"].modifiers["Bevel"].width or scene.render.resolution_x')
        pos = m.end()
        ident, dq, sq, num = m.groups()
        if ident is not None:
            if first and base is None and ident in ("scene", "world", "view_layer"):
                cur = {"scene": core.scene(), "world": core.scene().world, "view_layer": core.view_layer()}[ident]
                if cur is None:
                    raise ToolError("NOT_FOUND", "The scene has no world yet", hint="Call world_set first.")
                owner, prop, index, first = None, None, None, False
                continue
            if first and base is None and ident in BLOCKED_ROOTS:
                raise ToolError("REFUSED", "bpy.data.%s is not reachable through these tools" % ident)
            if not _is_struct(cur):
                raise ToolError("BAD_PATH", "%r: cannot take .%s of a %s" % (path, ident, type(cur).__name__),
                                hint="Index a collection first, e.g. [\"Name\"] or [0].")
            p = cur.bl_rna.properties.get(ident)
            if p is None:
                names = [x.identifier for x in cur.bl_rna.properties if x.identifier != "rna_type"]
                raise ToolError("NO_SUCH_PROPERTY", "%s has no property %r" % (type(cur).__name__, ident),
                                hint="Closest: %s. data_describe lists them all." % difflib.get_close_matches(ident, names, 5))
            if _blocked_prop(cur, ident):
                raise ToolError("REFUSED", "%s.%s can carry a script and is not reachable through these tools" % (type(cur).__name__, ident))
            owner, prop, index = cur, p, None
            cur = getattr(cur, ident)
        else:
            key = int(num) if num is not None else (dq if dq is not None else sq).replace('\\"', '"').replace("\\'", "'")
            if _is_coll(cur):
                item = cur.get(key) if isinstance(key, str) else (cur[key] if -len(cur) <= key < len(cur) else None)
                if item is None:
                    raise ToolError("NOT_FOUND", "%r: no item %r" % (path, key),
                                    hint="Items: %s" % [getattr(x, "name", i) for i, x in enumerate(cur)][:40])
                owner, prop, index = None, None, None
                cur = item
            elif isinstance(key, int) and prop is not None and getattr(prop, "array_length", 0):
                if not 0 <= key < prop.array_length:
                    raise ToolError("BAD_PATH", "%r: index %d is outside 0..%d" % (path, key, prop.array_length - 1))
                index = key
                cur = cur[key]
            elif isinstance(key, str) and _is_struct(cur):
                try:
                    have = list(cur.keys())
                except (TypeError, AttributeError):
                    have = []
                if key not in have:
                    raise ToolError("NOT_FOUND", "%r: no custom property %r" % (path, key), hint="Custom properties: %s" % have)
                owner, prop, index = cur, None, key
                cur = cur[key]
            else:
                raise ToolError("BAD_PATH", "%r: cannot index a %s with %r" % (path, type(cur).__name__, key))
        if _blocked_struct(cur):
            raise ToolError("REFUSED", "%s is not reachable through these tools" % type(cur).__name__)
        first = False
    return {"value": cur, "owner": owner, "prop": prop, "index": index}


def read(path, base=None):
    r = resolve(path, base)
    v = r["value"]
    if r["prop"] is not None and r["index"] is None:
        return val_out(r["prop"], v)
    if r["prop"] is not None and isinstance(r["index"], int) and isinstance(v, float):
        if getattr(r["prop"], "unit", "NONE") == "ROTATION":
            return round(math.degrees(v), 6)
    return ser(v)


def assign(path, value, base=None):
    """Set the property at path. Returns (previous, new) as plain data."""
    r = resolve(path, base)
    owner, prop, index = r["owner"], r["prop"], r["index"]
    if owner is None:
        raise ToolError("READ_ONLY", "%r is an item, not a property; set one of its properties" % path,
                        hint="data_describe shows what it has.")
    before = read(path, base)
    if prop is None:                      # custom property
        if not isinstance(value, (bool, int, float, str, list)):
            raise ToolError("BAD_ARGUMENT", "A custom property takes a number, text or a list")
        owner[index] = value
        return before, read(path, base)
    if prop.is_readonly:
        raise ToolError("READ_ONLY", "%s.%s is read-only" % (type(owner).__name__, prop.identifier))
    where = "%s.%s" % (type(owner).__name__, prop.identifier)
    try:
        if isinstance(index, int):
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ToolError("BAD_ARGUMENT", "%s[%d] needs one number, got %r" % (where, index, value))
            arr = getattr(owner, prop.identifier)
            arr[index] = math.radians(value) if getattr(prop, "unit", "NONE") == "ROTATION" else value
        else:
            setattr(owner, prop.identifier, to_rna(prop, value, where))
    except (TypeError, AttributeError, RuntimeError) as e:
        raise ToolError("BAD_ARGUMENT", "Blender refused %s = %r: %s" % (where, value, str(e).strip()[:200]))
    return before, read(path, base)


def describe_prop(owner, p, with_value=True):
    d = {"name": p.identifier, "type": p.type.lower()}
    n = getattr(p, "array_length", 0) if p.type in ("BOOLEAN", "INT", "FLOAT") else 0
    if n:
        d["type"] += "[%d]" % n
    if p.type == "ENUM":
        d["choices"] = [e.identifier for e in p.enum_items][:60]
        if p.is_enum_flag:
            d["type"] = "set of choices"
    if p.type in ("INT", "FLOAT"):
        if getattr(p, "unit", "NONE") == "ROTATION":
            d["unit"] = "degrees"
        else:
            if p.hard_min > -1e30:
                d["min"] = round(p.hard_min, 6)
            if p.hard_max < 1e30:
                d["max"] = round(p.hard_max, 6)
        if p.type == "FLOAT" and p.subtype == "COLOR":
            d["unit"] = "colour as seen (sRGB 0-1)"
    if p.type in ("POINTER", "COLLECTION") and p.fixed_type is not None:
        d["of"] = p.fixed_type.identifier
    if p.is_readonly and p.type != "COLLECTION":
        d["readonly"] = True
    if with_value and owner is not None:
        try:
            d["value"] = val_out(p, getattr(owner, p.identifier))
        except Exception:  # noqa: BLE001 - some properties cannot be read in every state
            d["value"] = None
    if p.description:
        d["description"] = p.description[:140]
    return d


# --------------------------------------------------------------------------- tools: data

@tool("data_describe")
def data_describe(a):
    path = a["path"].strip()
    flt = (a.get("filter") or "").lower()
    if path in ("", "data", "bpy.data"):
        items = [p.identifier for p in bpy.data.bl_rna.properties if p.type == "COLLECTION" and p.identifier not in BLOCKED_ROOTS]
        return {"path": "", "type": "BlendData", "count": len(items),
                "items": [{"name": n, "count": len(getattr(bpy.data, n))} for n in items if flt in n],
                "also": ["scene", "world", "view_layer"]}
    v = resolve(path)["value"]
    if _is_coll(v):
        names = [getattr(x, "name", str(i)) for i, x in enumerate(v)]
        shown = [n for n in names if flt in n.lower()][:a["limit"]]
        return {"path": path, "type": "collection", "count": len(names), "items": shown,
                "note": 'Index with ["name"] or [number].'}
    if not _is_struct(v):
        r = resolve(path)
        return {"path": path, "type": type(v).__name__, "value": read(path),
                "property": describe_prop(None, r["prop"], False) if r["prop"] is not None else None}
    props = [p for p in v.bl_rna.properties if p.identifier != "rna_type" and flt in p.identifier.lower() and not _blocked_prop(v, p.identifier)]
    out = {"path": path, "type": type(v).__name__, "count": len(props),
           "properties": [describe_prop(v, p) for p in props[:a["limit"]]]}
    try:
        custom = list(v.keys())[:40]
    except (TypeError, AttributeError):
        custom = []
    if custom:
        out["custom_properties"] = custom
    return out


@tool("data_get")
def data_get(a):
    return {"values": {p: read(p) for p in a["paths"]}}


@tool("data_set")
def data_set(a):
    if not a["values"]:
        raise ToolError("MISSING_ARGUMENT", "values is empty")
    done = {}
    for path, value in a["values"].items():
        r = resolve(path)
        root = r["owner"].id_data if _is_struct(r["owner"]) else None
        if isinstance(root, bpy.types.Material):
            checkpoints.save_material(root)
        elif isinstance(root, bpy.types.ShaderNodeTree):
            for m in bpy.data.materials:
                if m.node_tree is root:
                    checkpoints.save_material(m)
        before, after = assign(path, value)
        done[path] = {"previous": before, "value": after}
    return {"set": done}


# --------------------------------------------------------------------------- tools: operators

def _op(name):
    parts = name.replace("bpy.ops.", "").strip().split(".")
    if len(parts) != 2 or not all(re.fullmatch(r"[a-z0-9_]+", p) for p in parts):
        raise ToolError("BAD_ARGUMENT", "An operator id looks like mesh.subdivide, got %r" % name)
    mod, fn = parts
    if mod not in dir(bpy.ops) or fn not in dir(getattr(bpy.ops, mod)):
        close = difflib.get_close_matches("%s.%s" % (mod, fn), [x["name"] for x in _catalog()["operators"]], 5)
        raise ToolError("UNKNOWN_OPERATOR", "Blender has no operator %s.%s" % (mod, fn), hint="Closest: %s. blender_search finds operators by keyword." % close)
    op = getattr(getattr(bpy.ops, mod), fn)
    return mod, fn, op, op.get_rna_type()


def _op_refusal(mod, rna):
    if mod in BLOCKED_OP_MODULES or mod.startswith(("import_", "export_")):
        return "operators in '%s' run scripts, change the app, or read and write files" % mod
    if any(p.identifier in BLOCKED_OP_PROPS for p in rna.properties):
        return "it reads or writes files"
    return None


# the editor an operator group belongs to, used when the caller does not name one
_EDITOR_FOR = {"sequencer": "sequencer", "graph": "graph", "action": "dopesheet", "nla": "nla", "clip": "clip", "image": "image",
               "uv": "uv", "node": "node_shader", "view3d": "view3d", "marker": "dopesheet"}
# operator groups that take Blender down when there is no window (measured on 5.1: access violation in image.invert, image.flip)
_CRASH_IN_BACKGROUND = {"image": "image-editor commands crash Blender without a window. texture_adjust, texture_fill and texture_paint "
                                 "change image pixels safely; material_set_texture loads image files."}
_REDIRECT = "Use save_blend, export_model, import_model, texture_save, render_final or render_view for files and renders."


@tool("operator_describe")
def operator_describe(a):
    mod, fn, op, rna = _op(a["operator"])
    why = _op_refusal(mod, rna)
    try:
        can = bool(op.poll())
    except Exception:  # noqa: BLE001
        can = False
    return {"operator": "%s.%s" % (mod, fn), "label": rna.name, "description": rna.description,
            "allowed": why is None, "refused_because": why, "can_run_now": can,
            "note": None if can else "It cannot run in the current mode or with the current active object; pass object and mode to operator_call.",
            "arguments": [describe_prop(None, p, False) | {"default": ser(getattr(p, "default_array", None) and list(p.default_array)
                                                                  if getattr(p, "array_length", 0) else getattr(p, "default", None))}
                          for p in rna.properties if p.identifier != "rna_type"]}


@tool("operator_call")
def operator_call(a):
    mod, fn, op, rna = _op(a["operator"])
    why = _op_refusal(mod, rna)
    if why:
        raise ToolError("REFUSED", "%s.%s is refused: %s" % (mod, fn, why), hint=_REDIRECT)
    if bpy.app.background and mod in _CRASH_IN_BACKGROUND:
        raise ToolError("NEEDS_WINDOW", "%s.%s is not run in a background Blender: %s" % (mod, fn, _CRASH_IN_BACKGROUND[mod]),
                        hint="Run Blender with its window for this command.")
    props = {p.identifier: p for p in rna.properties if p.identifier != "rna_type"}
    kwargs = {}
    for k, v in (a.get("args") or {}).items():
        if k not in props:
            raise ToolError("UNKNOWN_ARGUMENT", "%s.%s has no argument %r" % (mod, fn, k),
                            hint="Arguments: %s" % sorted(props), closest=difflib.get_close_matches(k, list(props), 3))
        kwargs[k] = to_rna(props[k], v, "%s.%s(%s)" % (mod, fn, k))
    o = core.get_obj(a) if (a.get("object") or core.active_object() is not None) else None
    sel = [core.get_obj(n) for n in (a.get("objects") or [])]
    if o is not None:
        for x in core.scene_objects():
            x.select_set(False)
        core.set_active(o)
        for x in sel + [o]:
            x.select_set(True)
    mode = a["mode"]
    if mode != "OBJECT":
        if o is None:
            raise ToolError("MISSING_ARGUMENT", "mode=%s needs an object" % mode)
        try:
            bpy.ops.object.mode_set(mode=mode)
        except (RuntimeError, TypeError) as e:
            raise ToolError("BAD_MODE", "%r (%s) cannot enter %s mode: %s" % (o.name, o.type, mode, str(e).strip()[:160]))
        if a["select_all"] and mode == "EDIT":
            sel_op = {"MESH": bpy.ops.mesh.select_all, "CURVE": bpy.ops.curve.select_all, "SURFACE": bpy.ops.curve.select_all,
                      "ARMATURE": bpy.ops.armature.select_all, "LATTICE": bpy.ops.lattice.select_all}.get(o.type)
            if sel_op:
                sel_op(action="SELECT")
    editor = a.get("editor") or _EDITOR_FOR.get(mod)
    image = clip = None
    if a.get("image"):
        image = bpy.data.images.get(a["image"])
        if image is None:
            raise ToolError("NOT_FOUND", "No image named %r" % a["image"], hint="Images: %s" % [i.name for i in bpy.data.images][:40])
    if a.get("clip"):
        clip = bpy.data.movieclips.get(a["clip"])
        if clip is None:
            raise ToolError("NOT_FOUND", "No movie clip named %r" % a["clip"], hint="Clips: %s" % [c.name for c in bpy.data.movieclips])

    def run():
        if not op.poll():
            raise ToolError("CANNOT_RUN", "%s.%s cannot run here (active object %r, mode %s, editor %s)"
                            % (mod, fn, o.name if o else None, core.current_mode(), editor or "none"),
                            hint="It may need another mode, object type, selection or editor (%s); operator_describe explains the operator."
                                 % ", ".join(sorted(core.EDITORS)))
        try:
            return op("EXEC_DEFAULT", **kwargs)
        except RuntimeError as e:
            raise ToolError("OPERATOR_FAILED", "%s.%s reported: %s" % (mod, fn, str(e).strip()[:300]),
                            hint="Tools that are dragged with the mouse have no result without their numbers: pass the value arguments "
                                 "(operator_describe lists them).")
    try:
        if editor:
            with core.editor_override(editor, image=image, clip=clip):
                res = run()
        else:
            res = run()
    finally:
        core.ensure_object_mode()
    return {"operator": "%s.%s" % (mod, fn), "result": sorted(res), "mode_used": mode, "editor_used": editor}


# --------------------------------------------------------------------------- search

_CATALOG = {}


def _catalog():
    if _CATALOG:
        return _CATALOG
    ops = []
    for mod in dir(bpy.ops):
        if mod.startswith("_"):
            continue
        for fn in dir(getattr(bpy.ops, mod)):
            try:
                rna = getattr(getattr(bpy.ops, mod), fn).get_rna_type()
            except Exception:  # noqa: BLE001
                continue
            ops.append({"kind": "operator", "name": "%s.%s" % (mod, fn), "label": rna.name, "description": rna.description[:160]})
    nodes = []
    for nm in dir(bpy.types):
        cls = getattr(bpy.types, nm, None)
        try:
            ok = isinstance(cls, type) and issubclass(cls, bpy.types.Node) and cls is not bpy.types.Node
        except TypeError:
            ok = False
        if ok and nm.startswith(("ShaderNode", "GeometryNode", "CompositorNode", "FunctionNode", "TextureNode", "NodeGroup", "NodeReroute", "NodeFrame")):
            nodes.append({"kind": "node", "name": nm, "label": cls.bl_rna.name, "description": cls.bl_rna.description[:160]})
    mods = [{"kind": "modifier", "name": e.identifier, "label": e.name, "description": e.description[:160]}
            for e in bpy.types.Modifier.bl_rna.properties["type"].enum_items]
    cons = [{"kind": "constraint", "name": e.identifier, "label": e.name, "description": e.description[:160]}
            for e in bpy.types.Constraint.bl_rna.properties["type"].enum_items]
    tools = [{"kind": "tool", "name": n, "label": n.replace("_", " "), "description": t["description"][:160]} for n, t in core.TOOLS.items()]
    _CATALOG.update(operators=ops, nodes=nodes, modifiers=mods, constraints=cons, tools=tools)
    return _CATALOG


@tool("blender_search")
def blender_search(a):
    words = [w for w in re.split(r"[\s_.,]+", a["query"].lower()) if w]
    if not words:
        raise ToolError("MISSING_ARGUMENT", "query is empty")
    cat = _catalog()
    kinds = ["tools", "operators", "nodes", "modifiers", "constraints"] if a["kind"] == "all" else [a["kind"]]
    hits = []
    for k in kinds:
        for idx, e in enumerate(cat[k]):
            name, label, desc = e["name"].lower(), e["label"].lower(), e["description"].lower()
            score = 0
            for w in words:
                if w in name or w in label:
                    score += 3
                elif w in desc:
                    score += 1
                else:
                    score = 0
                    break
            if score:
                if k == "tools":
                    score += 2      # a dedicated tool beats a raw operator
                    # among tools that tie, the older, general one first (texture_paint before blood_paint for "paint")
                    hits.append((-score, idx, e))
                else:
                    hits.append((-score, len(e["name"]), e))
    hits.sort(key=lambda h: h[:2])
    return {"results": [h[2] for h in hits[:a["limit"]]], "total": len(hits)}


# --------------------------------------------------------------------------- node graphs

def _new_geometry_group(name):
    g = bpy.data.node_groups.new(name, "GeometryNodeTree")
    g.interface.new_socket(name="Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    g.interface.new_socket(name="Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    gi, go = g.nodes.new("NodeGroupInput"), g.nodes.new("NodeGroupOutput")
    gi.location, go.location = (-300, 0), (300, 0)
    g.links.new(gi.outputs[0], go.inputs[0])
    return g


def _tree(a, create):
    owners = [k for k in ("material", "world", "modifier", "compositor", "node_group") if a.get(k)]
    if len(owners) != 1:
        raise ToolError("BAD_ARGUMENT", "Give exactly one of material, world, object+modifier, compositor, node_group (got %s)" % (owners or "none"))
    k = owners[0]
    made = False
    if k == "material":
        mat = bpy.data.materials.get(a["material"])
        if mat is None:
            if not create:
                raise ToolError("MATERIAL_NOT_FOUND", "No material named %r" % a["material"])
            mat = bpy.data.materials.new(a["material"])
            checkpoints.note_new("materials", mat.name)
            made = True
        elif create:
            checkpoints.save_material(mat)
        mat.use_nodes = True
        return mat.node_tree, "material %s" % mat.name, made
    sc = core.scene()
    if k == "world":
        if sc.world is None:
            if not create:
                raise ToolError("NOT_FOUND", "The scene has no world", hint="Call world_set first.")
            sc.world = bpy.data.worlds.new("World")
            made = True
        sc.world.use_nodes = True
        return sc.world.node_tree, "world %s" % sc.world.name, made
    if k == "modifier":
        o = core.get_obj(a, required=True)
        mod = o.modifiers.get(a["modifier"])
        if mod is None:
            if not create:
                raise ToolError("NOT_FOUND", "%r has no modifier %r" % (o.name, a["modifier"]), hint="Modifiers: %s" % [m.name for m in o.modifiers])
            mod = o.modifiers.new(a["modifier"], "NODES")
            made = True
        if mod.type != "NODES":
            raise ToolError("BAD_ARGUMENT", "Modifier %r is a %s modifier, not Geometry Nodes" % (mod.name, mod.type))
        if mod.node_group is None:
            if not create:
                raise ToolError("NOT_FOUND", "Modifier %r has no node group yet" % mod.name)
            mod.node_group = _new_geometry_group(a["modifier"])
            made = True
        return mod.node_group, "geometry nodes %s on %s" % (mod.name, o.name), made
    if k == "compositor":
        if hasattr(sc, "compositing_node_group"):
            g = sc.compositing_node_group
            if g is None:
                if not create:
                    raise ToolError("NOT_FOUND", "The scene has no compositor graph yet")
                g = bpy.data.node_groups.new("Compositor", "CompositorNodeTree")
                g.interface.new_socket(name="Image", in_out="OUTPUT", socket_type="NodeSocketColor")
                rl, go = g.nodes.new("CompositorNodeRLayers"), g.nodes.new("NodeGroupOutput")
                rl.location, go.location = (-300, 0), (300, 0)
                g.links.new(rl.outputs[0], go.inputs[0])
                sc.compositing_node_group = g
                made = True
            return g, "compositor", made
        sc.use_nodes = True
        return sc.node_tree, "compositor", made
    g = bpy.data.node_groups.get(a["node_group"])
    if g is None:
        raise ToolError("NOT_FOUND", "No node group named %r" % a["node_group"], hint="Groups: %s" % [x.name for x in bpy.data.node_groups])
    return g, "node group %s" % g.name, made


def _node(tree, name):
    n = tree.nodes.get(name)
    if n is None:
        n = next((x for x in tree.nodes if x.label == name or x.bl_idname == name), None)
    if n is None:
        raise ToolError("NODE_NOT_FOUND", "No node named %r" % name, hint="Nodes: %s" % [x.name for x in tree.nodes])
    return n


def _sock(node, sockets, key, side):
    if isinstance(key, int) or (isinstance(key, str) and key.isdigit()):
        i = int(key)
        if 0 <= i < len(sockets):
            return sockets[i]
    else:
        live = [s for s in sockets if s.enabled and not s.hide]
        for pool in (live, list(sockets)):
            for s in pool:
                if s.name == key or s.identifier == key:
                    return s
        low = str(key).lower()
        for s in live:
            if s.name.lower() == low:
                return s
    raise ToolError("SOCKET_NOT_FOUND", "Node %r has no %s socket %r" % (node.name, side, key),
                    hint="%s sockets: %s" % (side.capitalize(), ["%d: %s" % (i, s.name) for i, s in enumerate(sockets) if s.enabled]))


def _endpoint(tree, spec, side):
    if isinstance(spec, (list, tuple)) and len(spec) == 2:
        node, key = _node(tree, spec[0]), spec[1]
    elif isinstance(spec, str) and "." in spec:
        left, key = spec.rsplit(".", 1)
        node = _node(tree, left)
    else:
        raise ToolError("BAD_ARGUMENT", "A link end looks like 'Node Name.Socket' or ['Node Name', 'Socket'], got %r" % (spec,))
    return node, _sock(node, node.outputs if side == "output" else node.inputs, key, side)


def _set_node(node, inputs, props):
    for key, value in (inputs or {}).items():
        s = _sock(node, node.inputs, key, "input")
        p = s.bl_rna.properties.get("default_value")
        if p is None:
            raise ToolError("BAD_ARGUMENT", "Input %r of %r takes no value; it can only be linked" % (s.name, node.name))
        try:
            s.default_value = to_rna(p, value, "%s.%s" % (node.name, s.name))
        except (TypeError, RuntimeError) as e:
            raise ToolError("BAD_ARGUMENT", "Blender refused %s.%s = %r: %s" % (node.name, s.name, value, str(e).strip()[:160]))
    for key, value in (props or {}).items():
        p = node.bl_rna.properties.get(key)
        if p is None or _blocked_prop(node, key):
            names = [x.identifier for x in node.bl_rna.properties if not x.is_readonly]
            raise ToolError("NO_SUCH_PROPERTY", "Node %r has no settable property %r" % (node.name, key),
                            hint="Closest: %s" % difflib.get_close_matches(key, names, 6))
        try:
            setattr(node, key, to_rna(p, value, "%s.%s" % (node.name, key)))
        except (TypeError, RuntimeError, AttributeError) as e:
            raise ToolError("BAD_ARGUMENT", "Blender refused %s.%s = %r: %s" % (node.name, key, value, str(e).strip()[:160]))


@tool("node_edit")
def node_edit(a):
    tree, label, made = _tree(a, True)
    applied = 0
    for i, op in enumerate(a["operations"]):
        kind = op.get("op")
        try:
            if kind == "add":
                if "Script" in str(op.get("type")):
                    raise ToolError("REFUSED", "Script nodes are not available through these tools")
                try:
                    node = tree.nodes.new(op["type"])
                except (RuntimeError, KeyError, TypeError):
                    names = [x["name"] for x in _catalog()["nodes"]]
                    raise ToolError("UNKNOWN_NODE_TYPE", "Cannot add a node of type %r to this graph" % op.get("type"),
                                    hint="Closest: %s. blender_search kind=nodes finds node types." % difflib.get_close_matches(str(op.get("type")), names, 5))
                if op.get("name"):
                    node.name = node.label = op["name"]
                if op.get("location"):
                    node.location = op["location"][:2]
                else:
                    node.location = (-250 * (len(tree.nodes) % 6), -220 * (len(tree.nodes) // 6))
                _set_node(node, op.get("inputs"), op.get("props"))
            elif kind == "set":
                _set_node(_node(tree, op["node"]), op.get("inputs"), op.get("props"))
            elif kind == "link":
                n1, s1 = _endpoint(tree, op["from"], "output")
                n2, s2 = _endpoint(tree, op["to"], "input")
                tree.links.new(s1, s2)
            elif kind == "unlink":
                _n, s = _endpoint(tree, op["to"], "input")
                for link in list(s.links):
                    tree.links.remove(link)
            elif kind == "remove":
                tree.nodes.remove(_node(tree, op["node"]))
            elif kind == "clear":
                tree.nodes.clear()
            elif kind == "interface":
                tree.interface.new_socket(name=op["name"], in_out=op.get("in_out", "INPUT"), socket_type=op.get("socket_type", "NodeSocketFloat"))
            else:
                raise ToolError("BAD_ARGUMENT", "Unknown op %r" % kind, hint="Ops: add, set, link, unlink, remove, clear, interface")
        except KeyError as e:
            raise ToolError("MISSING_ARGUMENT", "Operation %d (%s) is missing %s" % (i, kind, e))
        except ToolError as e:
            e.message = "Operation %d (%s): %s" % (i, kind, e.message)
            raise
        applied += 1
    return {"owner": label, "tree": tree.name, "created": made, "applied": applied,
            "nodes": [{"name": n.name, "type": n.bl_idname} for n in tree.nodes], "links": len(tree.links)}


@tool("node_inspect")
def node_inspect(a):
    tree, label, _made = _tree(a, False)
    nodes = []
    for n in tree.nodes:
        ins = []
        for s in n.inputs:
            if not s.enabled:
                continue
            d = {"name": s.name, "type": s.type.lower()}
            if s.is_linked and s.links:
                d["linked_from"] = "%s.%s" % (s.links[0].from_node.name, s.links[0].from_socket.name)
            elif hasattr(s, "default_value"):
                d["value"] = val_out(s.bl_rna.properties.get("default_value"), s.default_value)
            ins.append(d)
        nodes.append({"name": n.name, "type": n.bl_idname, "label": n.label or None, "inputs": ins,
                      "outputs": [s.name for s in n.outputs if s.enabled]})
    return {"owner": label, "tree": tree.name, "nodes": nodes,
            "links": [{"from": "%s.%s" % (k.from_node.name, k.from_socket.name), "to": "%s.%s" % (k.to_node.name, k.to_socket.name)} for k in tree.links]}
