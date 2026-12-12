"""Tool registry, argument validation and the dispatcher every tool call goes through.

All functions here must be called on Blender's main thread.
"""
import collections
import copy
import difflib
import json
import math
import os
import re
import sys
import tempfile
import time
import traceback
from contextlib import contextmanager

import bpy
import bmesh
from mathutils import Vector

PKG_DIR = os.path.dirname(os.path.abspath(__file__))
SNAP_PREFIX = ".mfck"
MAX_LOG = 200


# --------------------------------------------------------------------------- errors

class ToolError(Exception):
    """An expected failure with a machine-readable code and a hint for fixing the call."""

    def __init__(self, code, message, hint=None, **details):
        super().__init__(message)
        self.code = code
        self.message = message
        self.hint = hint
        self.details = details


# --------------------------------------------------------------------------- schema

def schema_path():
    for cand in (os.environ.get("MODELFORGE_SCHEMA"),
                 os.path.join(PKG_DIR, "..", "..", "schema", "tools.json"),  # source tree
                 os.path.join(PKG_DIR, "tools.json")):                        # installed zip
        if cand and os.path.isfile(cand):
            return os.path.abspath(cand)
    raise FileNotFoundError("tools.json not found next to the add-on")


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


def load_schema():
    with open(schema_path(), "r", encoding="utf-8") as fh:
        raw = json.load(fh)
    defs = raw.get("defs", {})
    tools = collections.OrderedDict()
    for t in raw["tools"]:
        t = dict(t)
        t["args"] = _resolve(t.get("args", {}), defs)
        t.setdefault("required", [])
        tools[t["name"]] = t
    return raw["version"], tools


SCHEMA_VERSION, TOOLS = load_schema()
HANDLERS = {}


def tool(name):
    """Register the handler for a schema tool. A name missing from the schema is an error."""
    if name not in TOOLS:
        raise KeyError("handler registered for %r, which is not in tools.json" % name)

    def deco(fn):
        HANDLERS[name] = fn
        return fn
    return deco


def missing_handlers():
    return [n for n in TOOLS if n not in HANDLERS]


_TYPES = {"string": str, "boolean": bool, "array": (list, tuple), "object": dict}


def _check(name, spec, value):
    t = spec.get("type")
    if t == "number":
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ToolError("BAD_ARGUMENT", "%s must be a number, got %r" % (name, value))
        if not math.isfinite(value):
            raise ToolError("BAD_ARGUMENT", "%s must be finite, got %r" % (name, value))
    elif t == "integer":
        if isinstance(value, float) and value.is_integer():
            value = int(value)
        if isinstance(value, bool) or not isinstance(value, int):
            raise ToolError("BAD_ARGUMENT", "%s must be an integer, got %r" % (name, value))
    elif t in _TYPES:
        if not isinstance(value, _TYPES[t]):
            raise ToolError("BAD_ARGUMENT", "%s must be of type %s, got %r" % (name, t, value))
    if "enum" in spec and value not in spec["enum"] and isinstance(value, str):
        # "X" for "x", "Three Quarter" for "three_quarter": the meaning is clear, so accept it
        norm = value.strip().lower().replace(" ", "_").replace("-", "_")
        for e in spec["enum"]:
            if isinstance(e, str) and e.lower() == norm:
                value = e
                break
    if "enum" in spec and value not in spec["enum"]:
        raise ToolError("BAD_ARGUMENT", "%s must be one of %s, got %r" % (name, spec["enum"], value),
                        hint="Closest: %s" % difflib.get_close_matches(str(value), [str(e) for e in spec["enum"]], 3))
    if t in ("number", "integer"):
        if "minimum" in spec and value < spec["minimum"]:
            raise ToolError("BAD_ARGUMENT", "%s must be >= %s, got %r" % (name, spec["minimum"], value))
        if "maximum" in spec and value > spec["maximum"]:
            raise ToolError("BAD_ARGUMENT", "%s must be <= %s, got %r" % (name, spec["maximum"], value))
    if t == "array":
        n = len(value)
        if "minItems" in spec and n < spec["minItems"] or "maxItems" in spec and n > spec["maxItems"]:
            raise ToolError("BAD_ARGUMENT", "%s must have %s to %s items, got %d" % (
                name, spec.get("minItems", 0), spec.get("maxItems", "any number of"), n))
        if "items" in spec:
            value = [_check("%s[%d]" % (name, i), spec["items"], v) for i, v in enumerate(value)]
    return value


# other words callers reach for, tried in order when the tool has no argument of that name
_SYNONYMS = {"name": ("label", "name_prefix"), "path": ("filepath",), "file": ("filepath",), "filename": ("filepath",),
             "output": ("filepath",), "colour": ("color",), "base_colour": ("base_color",), "size": ("dimensions",),
             "position": ("location",), "rotation": ("rotation_deg",), "target": ("look_at",), "frames": ("cycle_frames",),
             "prefix": ("name_prefix",), "res": ("resolution",)}


def validate(spec, args):
    """Check args against a tool spec and return a copy with defaults filled in."""
    props = spec["args"]
    if not isinstance(args, dict):
        raise ToolError("BAD_ARGUMENT", "arguments must be an object")
    out = {}
    for key, value in args.items():
        if key not in props:
            # the commonest slips: object for objects (and the reverse), name for object
            if key == "object" and "objects" in props and "objects" not in args and isinstance(value, str):
                key, value = "objects", [value]
            elif key == "objects" and "object" in props and "object" not in args and isinstance(value, (list, tuple)) and len(value) == 1:
                key, value = "object", value[0]
            elif key == "name" and "object" in props and "object" not in args and "name" not in props:
                key = "object"
            elif key.lower() in props and key.lower() not in args:
                key = key.lower()
            elif any(s in props and s not in args for s in _SYNONYMS.get(key.lower(), ())):
                key = next(s for s in _SYNONYMS[key.lower()] if s in props and s not in args)
            else:
                close = difflib.get_close_matches(key, list(props), 3)
                raise ToolError("UNKNOWN_ARGUMENT", "%s has no argument %r" % (spec["name"], key),
                                hint="%sValid arguments: %s" % ("Did you mean %s? " % close[0] if close else "", sorted(props)), closest=close)
        if value is None:
            continue
        if key in ("filepath", "hdri") and isinstance(value, str) and os.name == "nt" and re.match(r"^/[a-zA-Z]/", value):
            value = value[1].upper() + ":" + value[2:]          # a Git Bash style path: /c/Users/... is C:/Users/...
        out[key] = _check(key, props[key], value)
    for key in spec.get("required", []):
        if key not in out:
            raise ToolError("MISSING_ARGUMENT", "%s requires argument %r" % (spec["name"], key),
                            hint=props[key].get("description"))
    for key, p in props.items():
        if key not in out and "default" in p:
            out[key] = copy.deepcopy(p["default"])
    return out


# --------------------------------------------------------------------------- context helpers

def gui_context():
    """Window, area and region of the first 3D view, or None when Blender has no usable window."""
    if bpy.app.background:
        return None
    for win in bpy.context.window_manager.windows:
        scr = win.screen
        if not scr:
            continue
        for area in scr.areas:
            if area.type == "VIEW_3D":
                for region in area.regions:
                    if region.type == "WINDOW":
                        return {"window": win, "screen": scr, "area": area, "region": region}
    return None


def has_gui():
    return gui_context() is not None


@contextmanager
def gui_override():
    ctx = gui_context()
    if ctx is None:
        yield None
    else:
        with bpy.context.temp_override(**ctx):
            yield ctx


EDITORS = {"view3d": "VIEW_3D", "image": "IMAGE_EDITOR", "uv": "UV", "node_shader": "ShaderNodeTree", "node_geometry": "GeometryNodeTree",
           "node_compositor": "CompositorNodeTree", "graph": "FCURVES", "dopesheet": "DOPESHEET", "nla": "NLA_EDITOR",
           "sequencer": "SEQUENCE_EDITOR", "clip": "CLIP_EDITOR", "outliner": "OUTLINER", "properties": "PROPERTIES"}


@contextmanager
def editor_override(editor, image=None, clip=None):
    """Run the body as if the mouse were over the given editor. Blender keeps a window layout even in background mode,
    so one area is switched to the editor for the duration and switched back afterwards."""
    win = next((w for w in bpy.context.window_manager.windows if w.screen), None)
    if win is None:
        raise ToolError("NO_WINDOW", "This Blender has no window layout to host the %s editor" % editor)
    want = EDITORS[editor]
    areas = list(win.screen.areas)
    area = next((x for x in areas if x.ui_type == want), None) or max(areas, key=lambda x: x.width * x.height)
    old = area.ui_type
    try:
        if area.ui_type != want:
            area.ui_type = want
        space = area.spaces.active
        if image is not None and hasattr(space, "image"):
            space.image = image
        if clip is not None and hasattr(space, "clip"):
            space.clip = clip
        if editor == "sequencer" and hasattr(win.workspace, "sequencer_scene"):
            try:
                win.workspace.sequencer_scene = bpy.context.scene
            except (AttributeError, TypeError):
                pass
        region = next((r for r in area.regions if r.type == "WINDOW"), area.regions[-1])
        with bpy.context.temp_override(window=win, screen=win.screen, area=area, region=region, space_data=space):
            yield area
    finally:
        try:
            if area.ui_type != old:
                area.ui_type = old
        except (ReferenceError, TypeError):
            pass


def scene():
    return bpy.context.scene


def view_layer():
    return bpy.context.view_layer


def active_object():
    return view_layer().objects.active


def current_mode():
    ao = active_object()
    return ao.mode if ao else "OBJECT"


def ensure_object_mode():
    ao = active_object()
    if ao is not None and ao.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")


def set_active(obj):
    vl = view_layer()
    vl.update()                         # objects linked or removed a moment ago are only listed correctly after this
    for o in vl.objects:
        if o is None:
            continue
        try:
            o.select_set(False)
        except RuntimeError:
            pass
    try:
        obj.select_set(True)
    except RuntimeError:
        raise ToolError("NOT_IN_VIEW_LAYER", "Object %r is hidden or excluded from the view layer" % obj.name,
                        hint="Move it to a visible collection with collection_manage.")
    vl.objects.active = obj


def scene_objects():
    return [o for o in scene().objects if not o.name.startswith(SNAP_PREFIX)]


def get_obj(args, key="object", mesh=False, required=False):
    name = args.get(key) if isinstance(args, dict) else args
    if name:
        obj = scene().objects.get(name)
        if obj is None:
            names = [o.name for o in scene_objects()]
            raise ToolError("OBJECT_NOT_FOUND", "No object named %r in the scene" % name,
                            hint="Existing objects: %s" % names, closest=difflib.get_close_matches(name, names, 3))
    else:
        if required:
            raise ToolError("MISSING_ARGUMENT", "Argument %r is required" % key)
        obj = active_object()
        if obj is None:
            raise ToolError("NO_ACTIVE_OBJECT", "No %s given and there is no active object" % key,
                            hint="Pass the object name. Existing objects: %s" % [o.name for o in scene_objects()])
    if mesh and obj.type != "MESH":
        raise ToolError("NOT_A_MESH", "Object %r is of type %s, not MESH" % (obj.name, obj.type))
    return obj


def run(name, **args):
    """Call another tool's handler from inside a tool: same checks and defaults, no extra checkpoint."""
    ensure_object_mode()
    res = HANDLERS[name](validate(TOOLS[name], args)) or {}
    ensure_object_mode()
    return res


def get_objs(names, default_visible_meshes=True):
    if names:
        return [get_obj(n) for n in names]
    if default_visible_meshes:
        objs = [o for o in scene_objects() if o.type == "MESH" and not o.hide_render and not o.get("mf_ref") and not o.get("mf_stage")]
        if not objs:
            raise ToolError("NO_OBJECTS", "The scene has no visible mesh objects")
        return objs
    return []


@contextmanager
def edit_bm(obj, write=True):
    """BMesh for an object's base mesh. Written back on normal exit, discarded on error."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bm.verts.ensure_lookup_table()
    bm.edges.ensure_lookup_table()
    bm.faces.ensure_lookup_table()
    try:
        yield bm
        if write:
            bm.normal_update()
            bm.to_mesh(obj.data)
            obj.data.update()
    finally:
        bm.free()


def to_linear(c):
    """Colour as seen on screen (sRGB, like a hex code) to the linear value shader nodes use. Alpha is kept."""
    out = []
    for i, v in enumerate(c):
        v = float(v)
        out.append(v if i == 3 else (v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4))
    return out


def to_srgb(c):
    """Linear shader colour to the colour as seen on screen. Alpha is kept."""
    out = []
    for i, v in enumerate(c):
        v = float(v)
        out.append(v if i == 3 else (v * 12.92 if v <= 0.0031308 else 1.055 * max(v, 0.0) ** (1 / 2.4) - 0.055))
    return out


def rnd(v, n=5):
    if isinstance(v, (int, float)):
        return round(float(v), n)
    return [round(float(x), n) for x in v]


def sel_counts(bm):
    return {"verts": sum(1 for v in bm.verts if v.select),
            "edges": sum(1 for e in bm.edges if e.select),
            "faces": sum(1 for f in bm.faces if f.select)}


def world_bbox(objs, evaluated=True):
    """World-space bounds (min, max Vector) of objects, using evaluated meshes when asked."""
    import numpy as np
    mins, maxs = [], []
    dg = bpy.context.evaluated_depsgraph_get() if evaluated else None
    for o in objs:
        pts = None
        if o.type == "MESH":
            src = o.evaluated_get(dg) if dg else o
            me = src.to_mesh() if dg else o.data
            n = len(me.vertices)
            if n:
                co = np.empty(n * 3, dtype=np.float32)
                me.vertices.foreach_get("co", co)
                m = np.array(o.matrix_world, dtype=np.float64)
                pts = co.reshape(-1, 3).astype(np.float64) @ m[:3, :3].T + m[:3, 3]
            if dg:
                src.to_mesh_clear()
        if pts is None:
            pts = np.array([list(o.matrix_world @ Vector(c)) for c in o.bound_box]) if o.type != "EMPTY" \
                else np.array([list(o.matrix_world.translation)])
        mins.append(pts.min(axis=0))
        maxs.append(pts.max(axis=0))
    if not mins:
        raise ToolError("NO_OBJECTS", "Nothing to measure")
    return Vector(np.min(mins, axis=0)), Vector(np.max(maxs, axis=0))


def bbox_dict(objs, evaluated=True):
    lo, hi = world_bbox(objs, evaluated)
    return {"min": rnd(lo), "max": rnd(hi), "center": rnd((lo + hi) / 2), "dimensions": rnd(hi - lo)}


def out_dir():
    d = os.environ.get("MODELFORGE_OUT") or os.path.join(tempfile.gettempdir(), "modelforge_out")
    os.makedirs(d, exist_ok=True)
    return d


def out_path(filepath, stem):
    if filepath:
        filepath = os.path.abspath(bpy.path.abspath(filepath))
        os.makedirs(long_path(os.path.dirname(filepath)), exist_ok=True)
        return filepath
    STATE["file_seq"] += 1
    os.makedirs(long_path(out_dir()), exist_ok=True)
    return os.path.join(out_dir(), "%04d_%s.png" % (STATE["file_seq"], stem))


def long_path(p):
    """Windows refuses paths over 260 characters unless they carry this prefix."""
    p = os.path.abspath(p)
    if os.name == "nt" and len(p) >= 240 and not p.startswith("\\\\"):
        return "\\\\?\\" + p
    return p


def render_target(path):
    """Where Blender should write so that `path` ends up holding the file: Blender cannot write past Windows'
    260-character limit, so a long path gets a short temporary file that land_file() moves into place."""
    if os.name == "nt" and len(os.path.abspath(path)) >= 240:
        import tempfile
        return os.path.join(tempfile.gettempdir(), "mf_%d_%s" % (os.getpid(), os.path.basename(path)[-40:]))
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    return path


def land_file(written, path):
    if written != path and os.path.isfile(written):
        import shutil
        os.makedirs(long_path(os.path.dirname(os.path.abspath(path))), exist_ok=True)
        shutil.move(written, long_path(path))
    return os.path.isfile(long_path(path))


def backup_existing(filepath):
    """Copy an existing file into backups/ next to it before it is overwritten."""
    import shutil
    if not os.path.isfile(filepath):
        return None
    bdir = os.environ.get("MODELFORGE_BACKUPS") or os.path.join(os.path.dirname(filepath), "backups")
    os.makedirs(long_path(bdir), exist_ok=True)
    base, ext = os.path.splitext(os.path.basename(filepath))
    dst = os.path.join(bdir, "%s_%s%s" % (base, time.strftime("%Y%m%d_%H%M%S"), ext))
    n = 1
    while os.path.exists(long_path(dst)):
        dst = os.path.join(bdir, "%s_%s_%d%s" % (base, time.strftime("%Y%m%d_%H%M%S"), n, ext))
        n += 1
    shutil.copy2(long_path(filepath), long_path(dst))
    return dst


# --------------------------------------------------------------------------- state, capture, diff

STATE = {"log": collections.deque(maxlen=MAX_LOG), "file_seq": 0, "calls": 0, "listeners": []}


class Capture:
    """Redirect the process-level stdout and stderr to files for the length of one call."""

    def __init__(self):
        self.out = self.err = ""
        self._saved = None

    def __enter__(self):
        try:
            sys.stdout.flush()
            sys.stderr.flush()
            self._files = [tempfile.TemporaryFile(mode="w+b"), tempfile.TemporaryFile(mode="w+b")]
            self._saved = [os.dup(1), os.dup(2)]
            os.dup2(self._files[0].fileno(), 1)
            os.dup2(self._files[1].fileno(), 2)
        except Exception:
            self._saved = None
        return self

    def __exit__(self, *exc):
        if self._saved is None:
            return False
        try:
            sys.stdout.flush()
            sys.stderr.flush()
        except Exception:
            pass
        texts = []
        for fd, saved, fh in zip((1, 2), self._saved, self._files):
            os.dup2(saved, fd)
            os.close(saved)
            fh.seek(0)
            texts.append(fh.read().decode("utf-8", "replace").replace("\r\n", "\n"))
            fh.close()
        self.out, self.err = texts
        return False


_REPORT_RE = re.compile(r"\b(Info|Warning|Error): (.+)")


def parse_reports(*texts):
    reports = []
    for text in texts:
        for line in text.splitlines():
            m = _REPORT_RE.search(line)
            if m:
                reports.append({"type": m.group(1).upper(), "message": m.group(2).strip()})
    return reports


def scene_state():
    state = {}
    for o in scene_objects():
        entry = {"type": o.type, "location": rnd(o.location, 4), "rotation_deg": rnd([math.degrees(a) for a in o.rotation_euler], 3),
                 "scale": rnd(o.scale, 4), "modifiers": [m.name for m in o.modifiers],
                 "parent": o.parent.name if o.parent else None}
        if o.type == "MESH":
            me = o.data
            entry.update(verts=len(me.vertices), edges=len(me.edges), faces=len(me.polygons),
                         materials=[s.name if s else None for s in me.materials])
        state[o.name] = entry
    return state


def state_diff(before, after):
    diff = {}
    added = [n for n in after if n not in before]
    removed = [n for n in before if n not in after]
    if added:
        diff["added"] = {n: {k: after[n][k] for k in ("type", "verts", "faces") if k in after[n]} for n in added}
    if removed:
        diff["removed"] = removed
    changed = {}
    for name, b in before.items():
        a = after.get(name)
        if a is None:
            continue
        delta = {k: [b.get(k), a.get(k)] for k in a if a.get(k) != b.get(k)}
        if delta:
            changed[name] = delta
    if changed:
        diff["changed"] = changed
    return diff


def _log(entry):
    STATE["log"].append(entry)
    STATE["calls"] += 1
    for fn in list(STATE["listeners"]):
        try:
            fn(entry)
        except Exception:
            pass


def _error(code, message, hint=None, details=None, tb=None, exc_type=None):
    err = {"code": code, "type": exc_type or "ToolError", "message": message}
    from . import hints
    err["hint"] = hint or hints.for_error(code)
    if details:
        err["details"] = details
    if tb:
        err["traceback"] = tb
    return err


def call(tool_name, args=None):
    """Run one tool. Always returns a JSON-serializable response; never raises."""
    from . import checkpoints
    t0 = time.time()
    args = args or {}
    resp = {"tool": tool_name, "ok": False}
    cap = Capture()
    ckpt = None
    spec = TOOLS.get(tool_name)
    try:
        if spec is None:
            raise ToolError("UNKNOWN_TOOL", "No tool named %r" % tool_name,
                            hint="Closest: %s" % difflib.get_close_matches(str(tool_name), list(TOOLS), 5))
        handler = HANDLERS.get(tool_name)
        if handler is None:
            raise ToolError("NOT_IMPLEMENTED", "Tool %r has no handler in this build" % tool_name)
        if spec.get("escape_hatch") and os.environ.get("MODELFORGE_ENABLE_PYTHON") != "1":
            raise ToolError("DISABLED", "execute_python is disabled",
                            hint="Set MODELFORGE_ENABLE_PYTHON=1 in Blender's environment and the bridge's to enable it.")
        clean = validate(spec, args)
        with cap, gui_override():
            view_layer().update()
            if spec.get("mutates"):
                ensure_object_mode()
                before = scene_state()
                names = [clean[k] for k in ("object", "parent", "reference") if isinstance(clean.get(k), str) and clean.get(k)]
                names += [n for n in (clean.get("objects") or []) if isinstance(n, str)]
                if not clean.get("object") and "object" in spec["args"] and active_object() is not None:
                    names.append(active_object().name)
                ckpt = checkpoints.create(tool_name, names=names, auto=True)
                try:
                    result = handler(clean) or {}
                except Exception:
                    try:
                        ensure_object_mode()
                        checkpoints.restore(ckpt["id"])
                        checkpoints.drop(ckpt["id"])
                        resp["rolled_back"] = True
                    except Exception as rb:
                        resp["rolled_back"] = False
                        resp["rollback_error"] = repr(rb)
                    ckpt = None
                    raise
                view_layer().update()
                resp["diff"] = state_diff(before, scene_state())
                resp["checkpoint_id"] = ckpt["id"]
            else:
                result = handler(clean) or {}
        resp["ok"] = True
        if isinstance(result, dict) and "next" not in result:
            from . import hints
            nxt = hints.for_result(tool_name, spec, result)
            if nxt:
                result["next"] = nxt
        if isinstance(result, dict) and spec.get("mutates"):
            try:
                from . import tools_stages
                sn = tools_stages.note_for(tool_name)
                if sn:
                    result["stage_note"] = sn
            except Exception:  # noqa: BLE001 - a note must never break a tool
                pass
        resp["result"] = result
    except ToolError as e:
        resp["error"] = _error(e.code, e.message, e.hint, e.details)
    except Exception as e:  # noqa: BLE001 - every failure must reach the caller as data
        resp["error"] = _error("EXCEPTION", str(e) or repr(e), tb=traceback.format_exc(), exc_type=type(e).__name__)
        m = re.search(r"Operator bpy\.ops\.(\S+)\.poll\(\) failed", str(e))
        if m:
            resp["error"]["hint"] = "Try a typed tool for this instead, or pass editor= to operator_call. Blender operator %s could not run in the current context/mode." % m.group(1)
    if not resp["ok"]:
        resp["error"]["arguments"] = args
    resp["stdout"] = cap.out[-4000:]
    resp["stderr"] = cap.err[-4000:]
    resp["reports"] = parse_reports(cap.out, cap.err)
    try:
        resp["mode"] = current_mode()
        ao = active_object()
        resp["active_object"] = ao.name if ao else None
    except Exception:
        resp["mode"] = "UNKNOWN"
    resp["duration_ms"] = int((time.time() - t0) * 1000)
    _log({"tool": tool_name, "args": args, "ok": resp["ok"],
          "error": None if resp["ok"] else "%s: %s" % (resp["error"]["code"], resp["error"]["message"]),
          "duration_ms": resp["duration_ms"], "time": time.strftime("%H:%M:%S")})
    return resp
