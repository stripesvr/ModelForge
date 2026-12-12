"""Modifier stack tools."""
import bpy

from . import core
from .core import ToolError, tool
from .tools_inspect import mod_settings

_DEFAULT_NAMES = {"SUBSURF": "Subdivision", "MIRROR": "Mirror", "BOOLEAN": "Boolean", "BEVEL": "Bevel",
                  "SOLIDIFY": "Solidify", "ARRAY": "Array", "REMESH": "Remesh", "DECIMATE": "Decimate",
                  "SHRINKWRAP": "Shrinkwrap", "WEIGHTED_NORMAL": "WeightedNormal", "TRIANGULATE": "Triangulate"}


def get_mod(o, name):
    mod = o.modifiers.get(name)
    if mod is None:
        raise ToolError("MODIFIER_NOT_FOUND", "%r has no modifier named %r" % (o.name, name),
                        hint="Modifiers on this object: %s" % [m.name for m in o.modifiers])
    return mod


def apply_settings(o, mod, settings):
    props = {p.identifier: p for p in mod.bl_rna.properties if p.identifier not in ("rna_type", "name", "type")}
    notes = []
    for key, value in settings.items():
        p = props.get(key)
        if p is None or p.is_readonly:
            raise ToolError("UNKNOWN_SETTING", "%s modifier has no editable setting %r" % (mod.type, key),
                            hint="Editable settings: %s" % sorted(k for k, q in props.items() if not q.is_readonly))
        try:
            if p.type == "POINTER":
                if value in (None, ""):
                    setattr(mod, key, None)
                    continue
                fixed = p.fixed_type.identifier
                if fixed == "Object":
                    target = core.get_obj(value)
                    if target == o:
                        raise ToolError("BAD_ARGUMENT", "A modifier cannot target its own object")
                    setattr(mod, key, target)
                    if mod.type == "BOOLEAN":
                        target.display_type = "WIRE"
                        target.hide_render = True
                        notes.append("Cutter %r is now shown as wire and hidden from renders." % target.name)
                elif fixed == "Collection":
                    col = bpy.data.collections.get(value)
                    if col is None:
                        raise ToolError("COLLECTION_NOT_FOUND", "No collection named %r" % value)
                    setattr(mod, key, col)
                else:
                    raise ToolError("UNSUPPORTED_SETTING", "Setting %r takes a %s, which this tool cannot set" % (key, fixed))
            elif p.type == "ENUM" and p.is_enum_flag:
                setattr(mod, key, set(value))
            else:
                setattr(mod, key, value)
        except ToolError:
            raise
        except (TypeError, ValueError, AttributeError) as e:
            hint = None
            if p.type == "ENUM":
                hint = "Valid values: %s" % [i.identifier for i in p.enum_items]
            elif getattr(p, "array_length", 0):
                hint = "Expects a list of %d values" % p.array_length
            raise ToolError("BAD_SETTING", "Could not set %s.%s = %r: %s" % (mod.type, key, value, e), hint=hint)
    return notes


@tool("modifier_add")
def modifier_add(a):
    o = core.get_obj(a)
    if o.type not in ("MESH", "CURVE", "SURFACE", "FONT"):
        raise ToolError("NOT_A_MESH", "%r (%s) cannot take modifiers" % (o.name, o.type))
    mod = o.modifiers.new(a.get("name") or _DEFAULT_NAMES[a["type"]], a["type"])
    if mod is None:
        raise ToolError("MODIFIER_FAILED", "Blender refused to add a %s modifier to %r" % (a["type"], o.name))
    notes = apply_settings(o, mod, a["settings"])
    out = {"object": o.name, "modifier": mod.name, "type": mod.type, "settings": mod_settings(mod),
           "stack": [m.name for m in o.modifiers]}
    if notes:
        out["notes"] = notes
    return out


@tool("modifier_configure")
def modifier_configure(a):
    o = core.get_obj(a)
    mod = get_mod(o, a["modifier"])
    notes = apply_settings(o, mod, a["settings"])
    out = {"object": o.name, "modifier": mod.name, "settings": mod_settings(mod)}
    if notes:
        out["notes"] = notes
    return out


@tool("modifier_apply")
def modifier_apply(a):
    o = core.get_obj(a, mesh=True)
    names = [m.name for m in o.modifiers] if a["modifier"] == "ALL" else [get_mod(o, a["modifier"]).name]
    if not names:
        return {"object": o.name, "applied": [], "verts": len(o.data.vertices), "faces": len(o.data.polygons)}
    if o.data.users > 1:
        raise ToolError("SHARED_MESH", "%r shares its mesh with other objects; modifiers cannot be applied" % o.name,
                        hint="Use duplicate_object with linked=false first.")
    core.set_active(o)
    applied = []
    for name in names:
        try:
            with bpy.context.temp_override(object=o, active_object=o, selected_objects=[o]):
                bpy.ops.object.modifier_apply(modifier=name)
        except RuntimeError as e:
            raise ToolError("APPLY_FAILED", "Could not apply modifier %r: %s" % (name, str(e).strip()),
                            hint="Disabled modifiers and booleans with a missing object cannot be applied; fix or remove them.",
                            applied_before_failure=applied)
        applied.append(name)
    return {"object": o.name, "applied": applied, "verts": len(o.data.vertices), "faces": len(o.data.polygons),
            "stack": [m.name for m in o.modifiers]}


@tool("modifier_reorder")
def modifier_reorder(a):
    o = core.get_obj(a)
    mod = get_mod(o, a["modifier"])
    n = len(o.modifiers)
    if a["index"] >= n:
        raise ToolError("INDEX_OUT_OF_RANGE", "index %d is out of range; the stack has %d modifiers" % (a["index"], n))
    cur = list(o.modifiers).index(mod)
    o.modifiers.move(cur, a["index"])
    return {"object": o.name, "stack": [m.name for m in o.modifiers]}


@tool("modifier_remove")
def modifier_remove(a):
    o = core.get_obj(a)
    o.modifiers.remove(get_mod(o, a["modifier"]))
    return {"object": o.name, "stack": [m.name for m in o.modifiers]}
