"""File, render and platform checks (0.17.0), from a Blender mastery handbook.

file_check is the audit a lead runs on a file before it goes to a farm, a client or an archive: missing and absolute
paths, packed weight, orphan data, actions that vanish on save, scripts that run on load, caches that never baked and
settings that travel with the file (a 10% resolution, a capped Simplify, a compositor that outputs black).
render_plan reads the render settings the way the "why a frame takes 40 minutes" chapter does: adaptive sampling off,
bounces beyond the scene, denoising twice, an animation written straight to a movie file, subdivision that multiplies the
render mesh, hair and volume cost, and can time a small test frame to estimate the whole job.
scene_budget counts what a game engine pays per frame (triangles, draw calls, texture memory, shadow lights) against
the handbook's platform tables. roundtrip_check exports, imports the file into a scratch scene and diffs the result.
"""
import hashlib
import math
import os
import re
import shutil
import tempfile
import time

import bpy
import numpy as np
from mathutils import Vector

from . import core
from .core import ToolError, rnd, tool
from .tools_audit import _finish, _issues

DATA_KINDS = ("meshes", "materials", "images", "node_groups", "actions", "textures", "curves", "armatures", "lights", "cameras")


def _abs(path, lib=None):
    try:
        return os.path.normpath(bpy.path.abspath(path, library=lib))
    except Exception:
        return path


def _comp_tree(s):
    t = getattr(s, "compositing_node_group", None)
    if t is None and getattr(s, "use_nodes", False):
        t = getattr(s, "node_tree", None)
    return t if (t is not None and s.render.use_compositing) else None


def _caches():
    """(owner, kind, point_cache) for every cache in the scene."""
    out = []
    s = core.scene()
    rw = s.rigidbody_world
    if rw and rw.enabled and rw.collection and len(rw.collection.objects):
        out.append(("Scene", "rigid_body", rw.point_cache))
    for o in core.scene_objects():
        for m in o.modifiers:
            if m.type in ("CLOTH", "SOFT_BODY") and m.show_render:
                out.append((o.name, m.type.lower(), m.point_cache))
            elif m.type == "DYNAMIC_PAINT" and m.canvas_settings:
                for surf in m.canvas_settings.canvas_surfaces:
                    out.append((o.name, "dynamic_paint", surf.point_cache))
        for ps in getattr(o, "particle_systems", []):
            if ps.settings.type == "EMITTER" or ps.settings.use_hair_dynamics:
                out.append((o.name, "particles", ps.point_cache))
    return out


def _fluid_domains():
    out = []
    for o in core.scene_objects():
        for m in o.modifiers:
            if m.type == "FLUID" and m.fluid_type == "DOMAIN":
                out.append((o, m.domain_settings))
    return out


@tool("file_check")
def file_check(a):
    target = a["target"]
    s = core.scene()
    issues, add = _issues()
    saved = bool(bpy.data.filepath)
    out = {"file": os.path.basename(bpy.data.filepath) if saved else None, "saved": saved, "target": target,
           "blender": bpy.app.version_string}
    portable = target in ("farm", "archive", "share")

    # images and fonts
    img = {"total": 0, "packed": 0, "packed_mb": 0.0, "missing": [], "absolute": [], "generated_unsaved": []}
    for im in bpy.data.images:
        if im.users == 0 or im.type in ("RENDER_RESULT", "COMPOSITING"):
            continue
        img["total"] += 1
        if im.packed_file:
            img["packed"] += 1
            img["packed_mb"] += im.packed_file.size / 1048576.0
            continue
        if im.source == "GENERATED":
            if im.is_dirty:
                img["generated_unsaved"].append(im.name)
            continue
        if im.source not in ("FILE", "SEQUENCE", "TILED", "MOVIE"):
            continue
        p = _abs(im.filepath, im.library)
        if im.source == "TILED":
            p = p.replace("<UDIM>", "1001")
        if not im.filepath or not os.path.exists(p):
            img["missing"].append(im.name)
        elif not im.filepath.startswith("//") and portable:
            img["absolute"].append(im.name)
    img["packed_mb"] = rnd(img["packed_mb"], 1)
    out["images"] = img
    if img["missing"]:
        add("high", "%d image(s) point at files that do not exist: %s" % (len(img["missing"]), ", ".join(img["missing"][:6])),
            img["missing"], "Find them (File > External Data > Find Missing Files) or re-link each image, then pack them.",
            "A missing texture renders pink on a farm and black in an engine; nobody notices until the frames are back.")
    if img["absolute"]:
        add("medium" if target in ("farm", "archive") else "low",
            "%d image(s) use absolute paths: %s" % (len(img["absolute"]), ", ".join(img["absolute"][:6])), img["absolute"],
            "Make paths relative (File > External Data > Make Paths Relative) or pack resources before sending the file.",
            "An absolute path only exists on this machine; the handbook's rule for shared files is no absolute paths.")
    if img["generated_unsaved"]:
        add("medium", "%d painted or generated image(s) were never saved: %s" % (len(img["generated_unsaved"]), ", ".join(img["generated_unsaved"][:6])),
            img["generated_unsaved"], "Save them with texture_save, or pack them, before closing the file.",
            "Unsaved image data is thrown away when the file closes; the paint work is gone.")
    if img["packed_mb"] > 512:
        add("low", "%.0f MB of images packed into the file" % img["packed_mb"], [],
            "Over about 2 GB keep textures beside the file with relative paths instead of packing.",
            "An 8K texture is 256 MB uncompressed; packed files get slow to save and to send.")
    fonts = [f for f in bpy.data.fonts if f.users and f.filepath != "<builtin>" and not f.packed_file]
    bad_fonts = [f.name for f in fonts if not os.path.exists(_abs(f.filepath, f.library)) or (portable and not f.filepath.startswith("//"))]
    out["fonts_not_packed"] = [f.name for f in fonts]
    if bad_fonts:
        add("medium", "Text uses fonts that are not packed: %s" % ", ".join(bad_fonts[:6]), bad_fonts,
            "Pack the font (File > External Data > Pack Resources).",
            "On another machine a missing font silently falls back to Blender's default typeface.")
    empty_nodes = []
    for m in bpy.data.materials:
        if m.users and m.use_nodes and m.node_tree:
            for n in m.node_tree.nodes:
                if n.type == "TEX_IMAGE" and n.image is None and any(l.is_linked for l in n.outputs):
                    empty_nodes.append(m.name)
                    break
    if empty_nodes:
        add("medium", "Image Texture nodes with no image in %d material(s): %s" % (len(empty_nodes), ", ".join(empty_nodes[:6])),
            empty_nodes, "Load the image into the node or delete the node.",
            "An empty image node renders pink (Cycles) or black and is the most common 'broken material' in inherited files.")

    # libraries
    libs = []
    for lib in bpy.data.libraries:
        p = _abs(lib.filepath)
        libs.append({"name": lib.name, "found": os.path.exists(p), "relative": lib.filepath.startswith("//")})
    out["libraries"] = libs
    missing_libs = [l["name"] for l in libs if not l["found"]]
    if missing_libs:
        add("high", "Linked library file(s) missing: %s" % ", ".join(missing_libs), missing_libs,
            "Relocate the library (Outliner > Blender File > right-click the library > Relocate).",
            "Everything linked from a missing library vanishes or shows as a magenta placeholder.")
    elif libs and target in ("farm", "archive"):
        add("low", "%d linked librar%s" % (len(libs), "y" if len(libs) == 1 else "ies"), [l["name"] for l in libs],
            "Send the library files along with relative paths, or make the data local for an archive.",
            "A farm or an archive needs every linked file, at the same relative place.")

    # orphan and fragile data
    orphans = {}
    for k in DATA_KINDS:
        n = sum(1 for d in getattr(bpy.data, k) if d.users == 0 and not d.use_fake_user)
        if n:
            orphans[k] = n
    out["orphans"] = orphans
    lost_actions = [ac.name for ac in bpy.data.actions if ac.users == 0 and not ac.use_fake_user]
    if lost_actions:
        add("medium", "%d action(s) have no user and no fake user and will be deleted on save: %s" % (len(lost_actions), ", ".join(lost_actions[:6])),
            lost_actions, "Turn on the fake user (the shield) for every clip you keep, or push it to an NLA track.",
            "Blender removes data with zero users when the file is saved and reopened; unassigned clips vanish.")
    other = sum(v for k, v in orphans.items() if k != "actions")
    if other >= 10:
        add("low", "%d orphan data-blocks (%s)" % (other, ", ".join("%d %s" % (v, k) for k, v in orphans.items() if k != "actions")), [],
            "Purge them (File > Clean Up > Purge Unused Data) before handing the file over.",
            "Orphans bloat the file and confuse whoever opens it next; the handbook's hand-off rule is zero orphans.")
    run_on_load = [t.name for t in bpy.data.texts if t.use_module]
    out["scripts_run_on_load"] = run_on_load
    if run_on_load:
        add("medium", "Text block(s) set to run when the file opens: %s" % ", ".join(run_on_load), run_on_load,
            "Read the script; untick Text > Register unless the file truly needs it.",
            "Registered scripts execute on load when auto-run is on: a security risk in a file from someone else.")

    # drivers
    drv_total, drv_python, drv_invalid = 0, [], []
    for idb in list(bpy.data.objects) + list(bpy.data.shape_keys) + list(bpy.data.materials) + list(bpy.data.armatures):
        ad = getattr(idb, "animation_data", None)
        if not ad:
            continue
        for fc in ad.drivers:
            drv_total += 1
            d = fc.driver
            label = "%s:%s" % (idb.name, fc.data_path)
            if d.type == "SCRIPTED" and not d.is_simple_expression:
                drv_python.append(label)            # invalid too when auto-run is off: report the cause
            elif not d.is_valid:
                drv_invalid.append(label)
    out["drivers"] = {"total": drv_total, "need_python": len(drv_python), "invalid": len(drv_invalid)}
    if drv_invalid:
        add("high", "%d driver(s) are invalid (missing target or bad expression): %s" % (len(drv_invalid), ", ".join(drv_invalid[:5])),
            [l.split(":")[0] for l in drv_invalid], "Open the Drivers editor and fix or delete the red drivers.",
            "An invalid driver silently stops updating the property it drives.")
    if drv_python:
        add("medium", "%d driver(s) use Python expressions that need Auto Run: %s" % (len(drv_python), ", ".join(drv_python[:5])),
            [l.split(":")[0] for l in drv_python],
            "Rewrite them as simple expressions (arithmetic on variables) or as Averaged/Sum drivers, or bake them to keys.",
            "With auto-run off (the safe default on farms and other machines) these drivers stop and their values reset.")

    # caches and simulations
    caches = []
    for owner, kind, pc in _caches():
        info = {"owner": owner, "kind": kind, "baked": pc.is_baked, "disk": pc.use_disk_cache,
                "frames": [pc.frame_start, pc.frame_end]}
        caches.append(info)
        if pc.frame_end < s.frame_end:
            add("medium", "%s %s cache ends at frame %d but the scene runs to %d" % (owner, kind, pc.frame_end, s.frame_end), [owner],
                "Set the cache end frame to the scene end and re-bake.",
                "Past the cache range the simulation freezes on its last frame.")
        if not pc.is_baked and target in ("farm", "archive"):
            add("high" if target == "farm" else "medium", "%s %s simulation is not baked" % (owner, kind), [owner],
                "Bake it to disk (Physics > Cache > Bake) before sending, or bake it to keyframes.",
                "Unbaked simulations are recomputed by each render node, in a different way on each, or not at all.")
    for o, dset in _fluid_domains():
        cdir = dset.cache_directory
        caches.append({"owner": o.name, "kind": "fluid", "directory": cdir, "resolution": dset.resolution_max, "type": dset.cache_type})
        if cdir and not cdir.startswith("//") and portable:
            add("medium", "Fluid domain %s caches to an absolute folder" % o.name, [o.name],
                "Set the cache directory to a relative path such as //cache_fluid.",
                "An absolute cache folder only exists on this machine.")
        if dset.cache_type == "ALL" and dset.resolution_max >= 192:
            add("low", "Fluid domain %s bakes everything at once at resolution %d" % (o.name, dset.resolution_max), [o.name],
                "Use the Modular cache so data, mesh and particles bake (and re-bake) separately.",
                "At resolution 256 a liquid bake is 4-20 GB per 250 frames; one failed step should not lose all of it.")
    out["caches"] = caches
    if caches and saved:
        try:
            free_gb = shutil.disk_usage(os.path.dirname(bpy.data.filepath)).free / 1e9
            out["free_disk_gb"] = rnd(free_gb, 1)
        except OSError:
            pass

    # settings that travel with the file
    r = s.render
    settings = {"resolution": [r.resolution_x, r.resolution_y], "resolution_percentage": r.resolution_percentage,
                "simplify": r.use_simplify, "exposure": rnd(s.view_settings.exposure, 2),
                "view_transform": s.view_settings.view_transform, "output": r.filepath}
    out["settings"] = settings
    if r.resolution_percentage < 100:
        add("medium" if r.resolution_percentage <= 50 else "low",
            "Render resolution is at %d%%" % r.resolution_percentage, [], "Set it to 100% for final frames.",
            "A test value left in the file renders every frame at a fraction of the size; at 10% a farm job looks broken.")
    if r.use_simplify and (r.simplify_subdivision_render < 3 or r.simplify_child_particles_render < 1.0):
        add("medium", "Simplify is on for renders (max subdivision %d, child particles %.0f%%)" % (r.simplify_subdivision_render, r.simplify_child_particles_render * 100),
            [], "Turn Simplify off for the final, or raise its render limits.",
            "A viewport-speed setting left on caps every subdivision surface and hair system in the final frames.")
    if abs(s.view_settings.exposure) >= 2:
        add("low", "Colour management exposure is %+.1f stops" % s.view_settings.exposure, [],
            "Set exposure back to 0 and light the scene instead.",
            "An exposure left from a test makes every render far too dark or bright, and hides that the lights are wrong.")
    tree = _comp_tree(s)
    if tree is not None:
        types = {n.type for n in tree.nodes}
        if "R_LAYERS" not in types:
            add("high", "The compositor is on but has no Render Layers node", [],
                "Add a Render Layers node and connect it to the Group Output, or turn compositing off.",
                "With compositing on and no Render Layers input the final image is empty or black.")
    w = s.world
    if w is None:
        add("low", "The scene has no world", [], "Add one with world_set.", "No world means no ambient light and a black background.")
    else:
        strength = None
        if w.use_nodes and w.node_tree:
            for n in w.node_tree.nodes:
                if n.type == "BACKGROUND":
                    strength = n.inputs["Strength"].default_value
        if strength is not None and strength == 0 and not any(o.type == "LIGHT" for o in core.scene_objects()):
            add("medium", "World strength is 0 and there are no lights", [], "Add lights (lighting_preset) or raise the world strength.",
                "The render will be black.")
    cams = [o for o in core.scene_objects() if o.type == "CAMERA"]
    if s.camera is None:
        add("medium" if cams else "low", "No active scene camera", [c.name for c in cams],
            "Set one with camera_create or data_set scene.camera.", "Rendering from the command line fails without an active camera.")
    if len(bpy.data.scenes) > 1 and target == "farm":
        add("low", "%d scenes in the file" % len(bpy.data.scenes), [sc.name for sc in bpy.data.scenes],
            "Name the scene to render on the farm command line (-S <scene>).", "A farm renders the scene that was active on save.")
    if r.filepath.startswith(("/tmp", "\\tmp")) or (not r.filepath.startswith("//") and target == "farm"):
        add("low", "Render output goes to %s" % (r.filepath or "(empty)"), [],
            "Use a relative output such as //render/shot_####.exr.",
            "Output to /tmp or an absolute folder is lost or invalid on another machine.")

    # mesh data that should be shared
    seen = {}
    for o in core.scene_objects():
        if o.type != "MESH" or o.data.users > 1 or len(o.data.vertices) < 50:
            continue
        me = o.data
        co = np.empty(len(me.vertices) * 3, dtype=np.float32)
        me.vertices.foreach_get("co", co)
        h = hashlib.md5(np.round(co, 4).tobytes()).hexdigest()
        seen.setdefault(h, []).append(o.name)
    dup = [v for v in seen.values() if len(v) > 1]
    out["duplicated_meshes"] = dup[:10]
    wasted = sum(len(v) - 1 for v in dup)
    if wasted >= 3:
        add("low", "%d objects carry their own copy of identical mesh data (%d groups)" % (wasted, len(dup)), [n for g in dup for n in g[:2]],
            "Link the data (Ctrl+L > Link Object Data) or use instances, so one mesh is stored once.",
            "Identical copies multiply file size and memory; linked duplicates cost one mesh.")
    if not saved and target in ("farm", "archive", "share"):
        add("low", "The file has never been saved", [], "Save it with save_blend so relative paths have a base.",
            "Relative paths and disk caches need a saved file to resolve against.")
    return _finish(issues, **out)


# ---------------------------------------------------------------- render_plan
BOUNCES = {          # total, diffuse, glossy, transmission  (handbook render chapter)
    "exterior": (4, 2, 2, 4), "interior": (8, 4, 3, 8), "studio": (6, 2, 4, 4), "glass": (16, 4, 8, 16)}
SAMPLES = {"final": 512, "animation": 128, "preview": 64}
THRESH = {"final": 0.01, "animation": 0.02, "preview": 0.05}


def _transmissive(mat):
    if not (mat and mat.use_nodes and mat.node_tree):
        return False
    for n in mat.node_tree.nodes:
        if n.type == "BSDF_PRINCIPLED":
            i = n.inputs.get("Transmission Weight") or n.inputs.get("Transmission")
            if i and not i.is_linked and i.default_value > 0.5:
                return True
        if n.type in ("BSDF_GLASS", "BSDF_REFRACTION"):
            return True
    return False


def _volume_density(tree):
    best = 0.0
    if tree:
        for n in tree.nodes:
            if n.type in ("PRINCIPLED_VOLUME", "VOLUME_SCATTER", "VOLUME_ABSORPTION"):
                i = n.inputs.get("Density")
                if i and not i.is_linked:
                    best = max(best, i.default_value)
    return best


def _render_faces(o):
    """Faces at render time: base faces times 4 per subdivision render level (multires too)."""
    if o.type != "MESH":
        return 0
    f = len(o.data.polygons)
    for m in o.modifiers:
        if not m.show_render:
            continue
        if m.type == "SUBSURF":
            f *= 4 ** m.render_levels
        elif m.type == "MULTIRES":
            f *= 4 ** m.render_levels
        elif m.type == "ARRAY" and m.fit_type == "FIXED_COUNT":
            f *= m.count
        elif m.type == "MIRROR":
            f *= 2 ** sum(m.use_axis)
    return f


@tool("render_plan")
def render_plan(a):
    s = core.scene()
    r = s.render
    issues, add = _issues()
    frames = s.frame_end - s.frame_start + 1
    purpose = a["purpose"]
    if purpose == "auto":
        purpose = "animation" if frames > 1 and (any(o.animation_data and o.animation_data.action for o in core.scene_objects())) else "final"
    vis = [o for o in core.scene_objects() if not o.hide_render]
    mats = {sl.material for o in vis if o.type == "MESH" for sl in o.material_slots if sl.material}
    glass = [m.name for m in mats if _transmissive(m)]
    vol_world = _volume_density(s.world.node_tree if s.world and s.world.use_nodes else None)
    vol_mats = max([_volume_density(m.node_tree) for m in mats if m.use_nodes] + [0.0])
    has_volume = vol_world > 0 or vol_mats > 0 or any(o.type == "VOLUME" for o in vis)
    stype = a["scene_type"]
    if stype == "auto":
        if len(glass) >= 3:
            stype = "glass"
        elif any(o.type == "LIGHT" and o.data.type == "SUN" for o in vis):
            stype = "exterior"
        else:
            walls = 0
            cam = s.camera
            if cam:
                dg = bpy.context.evaluated_depsgraph_get()
                p = cam.matrix_world.translation
                for d in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1)):
                    hit = s.ray_cast(dg, p, Vector(d), distance=60)[0]
                    walls += bool(hit)
            stype = "interior" if walls >= 4 else "studio"
    out = {"engine": r.engine, "purpose": purpose, "scene_type": stype, "frames": frames,
           "resolution": [r.resolution_x, r.resolution_y, r.resolution_percentage]}
    rec_b = BOUNCES[stype]
    eng = r.engine
    if eng == "CYCLES":
        c = s.cycles
        out["cycles"] = {"samples": c.samples, "adaptive": c.use_adaptive_sampling, "noise_threshold": rnd(c.adaptive_threshold, 4),
                         "denoise": c.use_denoising, "bounces": {"total": c.max_bounces, "diffuse": c.diffuse_bounces, "glossy": c.glossy_bounces,
                                                                 "transmission": c.transmission_bounces, "volume": c.volume_bounces,
                                                                 "transparent": c.transparent_max_bounces},
                         "clamp_indirect": rnd(c.sample_clamp_indirect, 2), "caustics": [c.caustics_reflective, c.caustics_refractive]}
        out["recommended"] = {"samples": SAMPLES[purpose], "noise_threshold": THRESH[purpose],
                              "bounces": dict(zip(("total", "diffuse", "glossy", "transmission"), rec_b)),
                              "volume_bounces": 1 if has_volume else 0, "clamp_indirect": 10}
        if not c.use_adaptive_sampling or c.adaptive_threshold <= 0:
            add("medium", "Adaptive sampling is off: every pixel takes all %d samples" % c.samples, [],
                "Turn on Noise Threshold at %.3f (%s)." % (THRESH[purpose], purpose),
                "Adaptive sampling stops clean pixels early; sky and flat walls clear in a fraction of the samples.")
        elif c.adaptive_threshold > THRESH[purpose] * 2.5 and purpose == "final":
            add("low", "Noise threshold %.3f is loose for a final" % c.adaptive_threshold, [], "Use 0.01 (0.005 for a 4K final).",
                "Above about 0.02 the denoiser has too little to work with and smears detail.")
        cap = SAMPLES[purpose] * (4 if purpose == "final" else 2)
        if c.use_denoising and c.samples > cap:
            add("low", "%d samples with the denoiser on (%s needs about %d)" % (c.samples, purpose, SAMPLES[purpose]), [],
                "Lower max samples to about %d; the denoiser cleans the rest." % SAMPLES[purpose],
                "Past this point extra samples cost time and the denoised result looks the same (the handbook's 512 vs 256 at 4K test).")
        if not c.use_denoising and c.samples < 256 and purpose != "preview":
            add("medium", "Denoising is off at %d samples" % c.samples, [], "Turn on denoising (OpenImageDenoise) or raise samples.",
                "Below a few hundred samples an undenoised Cycles frame shows visible grain.")
        if glass and c.transmission_bounces < 8:
            add("medium", "%d glass/transmissive material(s) but only %d transmission bounces" % (len(glass), c.transmission_bounces), glass[:6],
                "Raise transmission bounces to 12 or more (total 16) for stacked glass.",
                "Each glass surface uses a bounce; with too few, glass behind glass renders black.")
        if c.max_bounces > rec_b[0] * 2 and not glass:
            add("low", "Total bounces %d for a %s scene (about %d is enough)" % (c.max_bounces, stype, rec_b[0]), [],
                "Lower bounces to total %d, diffuse %d, glossy %d, transmission %d." % rec_b,
                "Light paths past the useful count add render time, mostly in dark corners nobody sees.")
        if c.volume_bounces > 0 and not has_volume:
            add("low", "Volume bounces %d with no volume in the scene" % c.volume_bounces, [], "Set volume bounces to 0.",
                "Harmless but a sign the settings were copied from another scene.")
        if c.sample_clamp_indirect == 0:
            add("low", "Indirect light is not clamped", [], "Set Clamp Indirect to 10.",
                "Unclamped indirect paths produce fireflies the denoiser turns into blotches.")
        elif c.sample_clamp_indirect < 1:
            add("medium", "Clamp Indirect is %.2f" % c.sample_clamp_indirect, [], "Use 10 (1-3 only for stubborn interiors).",
                "Clamping that low throws away most bounce light and flattens the image.")
        if c.caustics_reflective or c.caustics_refractive:
            if not glass:
                add("low", "Caustics are on with no glass in the scene", [], "Turn off reflective and refractive caustics.",
                    "Caustic paths are the main source of fireflies and rarely visible.")
        tree = _comp_tree(s)
        if c.use_denoising and tree and any(n.type == "DENOISE" for n in tree.nodes):
            add("medium", "Denoising runs twice: in the render settings and in a compositor Denoise node", [],
                "Keep one: the render denoiser, or the Denoise node fed by the Denoising Albedo and Normal passes.",
                "Denoising a denoised image smears texture detail into plastic.")
    elif "EEVEE" in eng:
        e = s.eevee
        out["eevee"] = {"samples": e.taa_render_samples}
        if e.taa_render_samples > 64:
            add("low", "Eevee renders %d samples" % e.taa_render_samples, [], "32-64 is enough for most shots.",
                "Past 32-64 Eevee samples the image stops changing; the time does not.")
        emitters = [m.name for m in mats if m.use_nodes and any(n.type == "EMISSION" or (n.type == "BSDF_PRINCIPLED" and n.inputs["Emission Strength"].default_value > 1)
                                                                for n in m.node_tree.nodes)]
        if emitters and not any(o.type == "LIGHT" for o in vis):
            add("medium", "Emissive materials but no lights in an Eevee scene", emitters[:6],
                "Add a real light near each glowing surface (a point or area light with the same colour).",
                "In Eevee a glowing mesh lights nothing around it; only lamps and the world cast light.")

    # cost drivers in the scene
    heavy = sorted(((o.name, _render_faces(o)) for o in vis if o.type == "MESH"), key=lambda x: -x[1])
    total_faces = sum(f for _, f in heavy)
    out["render_faces"] = total_faces
    out["heaviest"] = [{"object": n, "faces": f} for n, f in heavy[:6] if f]
    for n, f in heavy:
        if f >= 2_000_000:
            o = bpy.data.objects[n]
            lv = max([m.render_levels for m in o.modifiers if m.type in ("SUBSURF", "MULTIRES")] + [0])
            add("medium", "%s renders %s faces" % (n, "{:,}".format(f)), [n],
                "Render subdivision level 2 and bake the finer detail to a normal map%s." % (" (it is at %d)" % lv if lv else ""),
                "Each subdivision level multiplies faces by 4: level 3 on 2,000 faces is 128,000, level 4 is 512,000.")
    strands = 0
    for o in vis:
        for ps in getattr(o, "particle_systems", []):
            st = ps.settings
            if st.type == "HAIR":
                kids = st.rendered_child_count if st.child_type != "NONE" else 0
                strands += st.count * (1 + kids)
    out["hair_strands"] = strands
    if strands > 500_000:
        add("medium" if strands > 1_000_000 else "low", "%s hair strands at render time" % "{:,}".format(strands), [],
            "Cut parents or children; 30k-80k strands read for a medium shot, 100k-300k only for a hero close-up.",
            "Strands = parents x (1 + children); the handbook's worked case went from 840k to 105k strands and 38 to 6 minutes.")
    dens = max(vol_world, vol_mats)
    out["volume_density"] = rnd(dens, 4)
    if dens > 0.05:
        add("medium", "Volume density %.3f" % dens, [], "Use 0.001-0.01 for atmosphere (0.01-0.03 in a corridor).",
            "Above 0.05 the fog reads as a smoke machine, kills contrast and multiplies render time.")
    shadow_lights = [o.name for o in vis if o.type == "LIGHT" and o.data.use_shadow]
    out["shadow_lights"] = len(shadow_lights)
    if len(shadow_lights) > 6:
        add("low", "%d lights cast shadows" % len(shadow_lights), shadow_lights[:8],
            "Turn shadows off on fills and practicals that do not need them; three well-placed lights beat twelve.",
            "Every shadow-casting light adds rays to every sample.")
    # output
    ims = r.image_settings
    out["output"] = {"format": ims.file_format, "depth": ims.color_depth, "path": r.filepath}
    if frames > 1 and purpose == "animation" and ims.file_format == "FFMPEG":
        add("medium", "The animation renders straight to a movie file", [],
            "Render an image sequence (EXR or PNG) and encode the movie afterwards with sequence_add.",
            "One crash or one bad frame in a movie file means re-rendering everything; a sequence resumes where it stopped.")
    passes = [p for p in ("use_pass_z", "use_pass_normal", "use_pass_mist", "use_pass_diffuse_color", "use_pass_glossy_direct",
                          "use_pass_emit", "use_pass_ambient_occlusion", "use_pass_vector", "use_pass_cryptomatte_object")
              if getattr(s.view_layers[0], p, False)]
    if passes and ims.file_format in ("PNG", "JPEG", "FFMPEG") and _comp_tree(s) is None:
        add("medium", "%d render passes are on but the output is %s" % (len(passes), ims.file_format), [],
            "Write OpenEXR MultiLayer so the passes are saved, or turn the passes off.",
            "Only the combined image reaches a PNG; the passes cost render memory and are thrown away.")
    if frames > 1 and purpose == "animation" and eng == "CYCLES" and not r.use_persistent_data:
        add("low", "Persistent Data is off for an animation", [], "Turn on Render > Performance > Persistent Data.",
            "It keeps the scene in memory between frames, saving the scene sync time on every frame.")
    if purpose == "animation" and r.use_motion_blur and abs(r.motion_blur_shutter - 0.5) > 0.2:
        add("low", "Motion blur shutter %.2f" % r.motion_blur_shutter, [], "Use 0.5 (a 180-degree shutter).",
            "0.5 matches film; much longer smears, much shorter strobes.")
    if r.resolution_percentage < 100 and purpose == "final":
        add("medium", "Resolution percentage is %d%% for a final" % r.resolution_percentage, [], "Set 100%.", "The final would render small.")
    cam = s.camera
    if cam and cam.type == "CAMERA":
        p = cam.matrix_world.translation
        far = 0.0
        for o in vis:
            if o.type == "MESH":
                for c in o.bound_box:
                    far = max(far, (o.matrix_world @ Vector(c) - p).length)
        out["camera_clip"] = [rnd(cam.data.clip_start, 3), rnd(cam.data.clip_end, 1), rnd(far, 1)]
        if far > cam.data.clip_end:
            add("medium", "Camera clip end %.0f m is shorter than the farthest object (%.0f m)" % (cam.data.clip_end, far), [cam.name],
                "Raise the camera's clip end past %.0f m." % (far * 1.1), "Everything past the clip end is cut out of the render.")
    # estimate
    if a["estimate"]:
        out["estimate"] = _estimate(s, frames)
    return _finish(issues, **out)


def _estimate(s, frames):
    r = s.render
    keep = (r.resolution_percentage, r.filepath, r.use_compositing)
    pct = max(5, min(25, keep[0]))
    path = os.path.join(tempfile.mkdtemp(prefix="mf_est_"), "f.png")
    try:
        r.resolution_percentage = pct
        r.filepath = path
        t0 = time.perf_counter()
        bpy.ops.render.render(write_still=False)
        dt = time.perf_counter() - t0
    finally:
        r.resolution_percentage, r.filepath, r.use_compositing = keep
        shutil.rmtree(os.path.dirname(path), ignore_errors=True)
    scale = (keep[0] / pct) ** 2
    per = dt * scale
    px = r.resolution_x * r.resolution_y * (keep[0] / 100.0) ** 2
    exr_mb = px * 4 * 2 / 1048576.0
    return {"test_percentage": pct, "test_seconds": rnd(dt, 2), "seconds_per_frame": rnd(per, 1),
            "hours_total": rnd(per * frames / 3600.0 * 1.2, 2), "disk_gb_half_float_exr": rnd(exr_mb * frames / 1024.0, 2),
            "formula": "test frame time x (full pixels / test pixels) x frames x 1.2 for retries; scaling by pixels is rough: "
                       "scene sync and shader compile do not scale, so small scenes are overestimated"}


# ---------------------------------------------------------------- scene_budget
PLATFORMS = {   # triangles, draw calls, texture MB, shadow lights, materials (None = no rule)
    "mobile_low": (150_000, 120, 250, 1, 8), "mobile": (350_000, 250, 500, 1, 8), "mobile_high": (800_000, 400, 900, 2, None),
    "vr_standalone": (200_000, 200, 300, 1, 8), "pc_vr": (1_500_000, 1000, 2000, 2, None),
    "pc": (900_000, 900, 4000, 4, None), "console": (900_000, 900, 4000, 6, None)}


def _in_view(cam, pts, s):
    from bpy_extras.object_utils import world_to_camera_view
    for p in pts:
        v = world_to_camera_view(s, cam, p)
        if -0.05 <= v.x <= 1.05 and -0.05 <= v.y <= 1.05 and v.z > 0:
            return True
    return False


@tool("scene_budget")
def scene_budget(a):
    s = core.scene()
    plat = a["platform"]
    tri_b, dc_b, tex_b, sh_b, mat_b = PLATFORMS[plat]
    if a.get("max_triangles"):
        tri_b = int(a["max_triangles"])
    issues, add = _issues()
    cam = s.camera if a["in_view"] else None
    dg = bpy.context.evaluated_depsgraph_get()
    tris = 0
    calls = 0
    meshes_seen = set()
    per = {}
    images = set()
    materials = set()
    blended = set()
    skinned = 0
    instances = 0
    for inst in dg.object_instances:
        ob = inst.object
        if ob.type != "MESH" or ob.name.startswith(core.SNAP_PREFIX):
            continue
        orig = ob.original
        if orig.hide_render or orig.get("mf_ref") or orig.get("mf_stage") or orig.display_type in ("WIRE", "BOUNDS"):
            continue
        if cam is not None:
            M = inst.matrix_world
            if not _in_view(cam, [M @ Vector(c) for c in ob.bound_box] + [M.translation], s):
                continue
        me = ob.data
        try:
            t = sum(len(p.vertices) - 2 for p in me.polygons)
        except Exception:
            t = 0
        tris += t
        if inst.is_instance:
            instances += 1
        slots = [sl.material for sl in orig.material_slots if sl.material] or [None]
        calls += max(1, len(set(slots)))
        rec = per.setdefault(orig.name, {"object": orig.name, "triangles": 0, "draw_calls": 0, "copies": 0})
        rec["triangles"] += t
        rec["draw_calls"] += max(1, len(set(slots)))
        rec["copies"] += 1
        meshes_seen.add(me.name)
        if any(m.type == "ARMATURE" for m in orig.modifiers):
            skinned += 1
        for m in slots:
            if not m:
                continue
            materials.add(m.name)
            if getattr(m, "surface_render_method", "DITHERED") == "BLENDED" or getattr(m, "blend_method", "OPAQUE") == "BLEND":
                blended.add(m.name)
            if m.use_nodes and m.node_tree:
                for n in m.node_tree.nodes:
                    if n.type == "TEX_IMAGE" and n.image:
                        images.add(n.image.name)
    tex_mb_raw = tex_mb = 0.0
    tex_rows = []
    for name in images:
        im = bpy.data.images[name]
        w, h = im.size[:]
        if not w:
            continue
        raw = w * h * 4 * 1.333 / 1048576.0
        comp = w * h * 1.0 * 1.333 / 1048576.0        # BC7/ASTC-class: about 1 byte per pixel with mips
        tex_mb_raw += raw
        tex_mb += comp
        tex_rows.append({"image": name, "size": [w, h], "mb_compressed": rnd(comp, 1)})
    lights = [o for o in core.scene_objects() if o.type == "LIGHT" and not o.hide_render]
    shadows = [o.name for o in lights if o.data.use_shadow]
    out = {"platform": plat, "camera": cam.name if cam else None,
           "triangles": tris, "draw_calls_est": calls, "materials": len(materials), "unique_meshes": len(meshes_seen),
           "instances": instances, "texture_mb_compressed": rnd(tex_mb, 1), "texture_mb_uncompressed": rnd(tex_mb_raw, 1),
           "shadow_lights": len(shadows), "skinned_meshes": skinned, "blended_materials": sorted(blended),
           "budget": {"triangles": tri_b, "draw_calls": dc_b, "texture_mb": tex_b, "shadow_lights": sh_b, "materials": mat_b},
           "heaviest": sorted(per.values(), key=lambda d: -d["triangles"])[:8],
           "largest_textures": sorted(tex_rows, key=lambda d: -d["mb_compressed"])[:6],
           "method": "triangles and draw calls from the evaluated scene%s; one draw call per material per object or instance (no batching); "
                     "texture memory at about 1 byte per pixel with mips (BC7/ASTC class)" % (" inside the camera view" if cam else "")}

    def over(val, lim, what, fix, why, objs=(), cap="high"):
        if lim is None or val <= lim:
            if lim and val > 0.8 * lim:
                add("low", "%s at %d%% of the %s budget" % (what, round(100 * val / lim), plat), list(objs),
                    "Leave headroom; budgets are for the whole frame including effects and UI.", why)
            return
        add(cap if val > 1.25 * lim else "medium", "%s over the %s budget: %s vs %s" % (what, plat, "{:,}".format(int(val)), "{:,}".format(int(lim))),
            list(objs), fix, why)

    top = [d["object"] for d in out["heaviest"][:4]]
    over(tris, tri_b, "Triangles", "Add LODs (lod_generate), decimate background meshes, bake detail to normal maps.",
         "Handbook frame budgets: mobile 80-150k low tier up to 500-800k high tier, standalone VR 100-200k, PC about 900k on screen.", top)
    over(calls, dc_b, "Draw calls", "Merge static props that share a material, atlas textures so props share one material, instance repeats.",
         "Each object-material pair is a draw call; mobile and standalone VR choke on CPU submission long before triangles.",
         [d["object"] for d in sorted(per.values(), key=lambda d: -d["draw_calls"])[:4]])
    over(tex_mb, tex_b, "Texture memory (MB)", "Lower texture resolution for props seen small, share atlases, use texture_budget per asset.",
         "Texture memory is the first thing to run out on mobile and standalone VR.")
    over(len(shadows), sh_b, "Shadow-casting lights", "Keep one realtime shadow light; bake the rest into lightmaps.",
         "Each realtime shadow light re-renders the scene's depth; VR and mobile afford one.", shadows)
    if mat_b:
        over(len(materials), mat_b, "Materials", "Atlas textures and share materials across props.",
             "Every material is a shader switch and at least one draw call (a guideline; draw calls and memory are the hard limits).", cap="medium")
    if blended and plat in ("mobile_low", "mobile", "vr_standalone"):
        add("medium", "%d alpha-blended material(s) on %s" % (len(blended), plat), sorted(blended)[:6],
            "Use alpha clip (cutout) for foliage, hair and decals; keep blending for a few effects.",
            "Blended surfaces overdraw: tile GPUs on phones and headsets pay for every layer.")
    return _finish(issues, **out)


# ---------------------------------------------------------------- roundtrip_check
def _snapshot(objs):
    rows = {}
    for o in objs:
        r = {"type": o.type}
        if o.type == "MESH":
            me = o.data
            r["triangles"] = sum(len(p.vertices) - 2 for p in me.polygons)
            r["materials"] = [sl.material.name if sl.material else None for sl in o.material_slots]
            r["uv_layers"] = len(me.uv_layers)
            r["shape_keys"] = [k.name for k in me.shape_keys.key_blocks] if me.shape_keys else []
            r["colors"] = len(getattr(me, "color_attributes", []))
        elif o.type == "ARMATURE":
            r["bones"] = len(o.data.bones)
            r["bone_names"] = sorted(b.name for b in o.data.bones)
        rows[o.name] = r
    return rows


@tool("roundtrip_check")
def roundtrip_check(a):
    fmt = a["format"]
    src = core.get_objs(a.get("objects"))
    extra = []
    for o in src:                                              # export the rig with its skinned meshes
        for m in o.modifiers:
            if m.type == "ARMATURE" and m.object and m.object not in src and m.object not in extra:
                extra.append(m.object)
    objs = src + extra
    core.ensure_object_mode()
    s0 = core.scene()
    before = {k: set(getattr(bpy.data, k)) for k in DATA_KINDS + ("objects", "collections", "shape_keys")}
    lo, hi = core.world_bbox([o for o in objs if o.type == "MESH"] or objs, evaluated=a["apply_modifiers"])
    dims0 = hi - lo
    base = _snapshot(objs)
    if a["apply_modifiers"]:
        dg = bpy.context.evaluated_depsgraph_get()
        for o in objs:
            if o.type == "MESH" and any(m.show_viewport for m in o.modifiers if m.type != "ARMATURE"):
                me = o.evaluated_get(dg).to_mesh()
                base[o.name]["triangles"] = sum(len(p.vertices) - 2 for p in me.polygons)
                o.evaluated_get(dg).to_mesh_clear()
    actions0 = sorted(ac.name for ac in bpy.data.actions if ac.users or ac.use_fake_user)
    tmp = tempfile.mkdtemp(prefix="mf_rt_")
    path = os.path.join(tmp, "roundtrip." + fmt)
    scratch = None
    issues, add = _issues()
    try:
        core.set_active(objs[0])
        for o in objs:
            o.select_set(True)
        if fmt == "glb":
            bpy.ops.export_scene.gltf(filepath=path, export_format="GLB", use_selection=True, export_apply=a["apply_modifiers"])
        elif fmt == "fbx":
            bpy.ops.export_scene.fbx(filepath=path, use_selection=True, use_mesh_modifiers=a["apply_modifiers"],
                                     add_leaf_bones=False, bake_anim=True)
        else:
            bpy.ops.wm.obj_export(filepath=path, export_selected_objects=True, apply_modifiers=a["apply_modifiers"])
        size = os.path.getsize(path)
        scratch = bpy.data.scenes.new("mf_roundtrip")
        win = bpy.context.window
        prev = win.scene if win else None
        if win:
            win.scene = scratch
        try:
            with bpy.context.temp_override(scene=scratch, view_layer=scratch.view_layers[0]):
                if fmt == "glb":
                    bpy.ops.import_scene.gltf(filepath=path)
                elif fmt == "fbx":
                    bpy.ops.import_scene.fbx(filepath=path)
                else:
                    bpy.ops.wm.obj_import(filepath=path)
        finally:
            if win and prev:
                win.scene = prev
        new = [o for o in scratch.objects]
        got = _snapshot(new)
        src_names = {o.name for o in objs if o.type == "MESH"}
        stem = lambda n: re.sub(r"\.\d{3}$", "", n)  # noqa: E731
        new_mesh = [o for o in new if o.type == "MESH" and stem(o.name) in src_names] or \
            [o for o in new if o.type == "MESH" and not o.users_collection == () and not any(
                getattr(pb, "custom_shape", None) == o for arm in new if arm.type == "ARMATURE" for pb in arm.pose.bones)]
        if new_mesh:                                      # only what was exported: importers add bone-shape meshes
            dg = bpy.context.evaluated_depsgraph_get()
            pts = []
            for o in new_mesh:
                for c in o.bound_box:
                    pts.append(o.matrix_world @ Vector(c))
            arr = np.array([list(p) for p in pts])
            dims1 = Vector(arr.max(axis=0) - arr.min(axis=0))
        else:
            dims1 = Vector((0, 0, 0))
        actions1 = sorted(ac.name for ac in bpy.data.actions if ac not in before["actions"])
        out = {"format": fmt, "size_bytes": size, "objects_out": len(objs), "objects_back": len(new),
               "dimensions_before": rnd(dims0, 4), "dimensions_after": rnd(dims1, 4)}
        # size and axes
        if dims0.length > 0:
            ratio = dims1.length / dims0.length if dims0.length else 0
            out["scale_ratio"] = rnd(ratio, 4)
            if abs(ratio - 1) > 0.02:
                add("high", "Size changed on the way back: x%.3f" % ratio, [o.name for o in src],
                    "Apply scale (apply_transforms) and export with scale 1.0; for FBX set Apply Scalings to FBX Units Scale.",
                    "The handbook's round-trip test: a 1.8 m object must measure 1.8 m after import.")
            else:
                order0 = sorted(range(3), key=lambda i: dims0[i])
                order1 = sorted(range(3), key=lambda i: dims1[i])
                if order0 != order1 and max(dims0) > 1.2 * sorted(dims0)[1]:
                    add("high", "The axes turned on the way back (longest side was %s, now %s)" % ("XYZ"[order0[2]], "XYZ"[order1[2]]),
                        [o.name for o in src], "Apply rotation before export and use the exporter's forward/up settings (-Z forward, Y up).",
                        "An object that lies down in the engine was exported with an unapplied or doubled axis conversion.")
        # per object compare by name, falling back to order
        rows = []
        by_name = {o.name.split(".")[0]: o for o in new}
        for name, b in base.items():
            g = got.get(name)
            if g is None:
                o2 = by_name.get(name.split(".")[0])
                g = got.get(o2.name) if o2 else None
            row = {"object": name, "found": g is not None}
            if g is None:
                rows.append(row)
                if b["type"] in ("MESH", "ARMATURE"):
                    add("medium", "%s did not come back under its name" % name, [name],
                        "Remove dots and special characters from names; check the object was selected for export.",
                        "Engines and pipelines find assets by name; a renamed or merged object breaks the reference.")
                continue
            if b["type"] == "MESH":
                row["triangles"] = [b["triangles"], g.get("triangles")]
                row["materials"] = [len(b["materials"]), len(g.get("materials", []))]
                row["uv_layers"] = [b["uv_layers"], g.get("uv_layers")]
                row["shape_keys"] = [len(b["shape_keys"]), len(g.get("shape_keys", []))]
                if g.get("triangles") and abs(g["triangles"] - b["triangles"]) > max(2, 0.01 * b["triangles"]):
                    add("medium", "%s: %d triangles out, %d back" % (name, b["triangles"], g["triangles"]), [name],
                        "Apply or remove modifiers before export, or pass apply_modifiers to match what the engine gets.",
                        "The engine gets a different mesh from the one you checked.")
                if len(g.get("materials", [])) < len([m for m in b["materials"] if m]):
                    add("medium", "%s: %d material slots out, %d back" % (name, len(b["materials"]), len(g.get("materials", []))), [name],
                        "Remove empty slots and give each material a unique name.",
                        "Duplicate material names merge on import and empty slots are dropped, shifting every material index.")
                if g.get("uv_layers", 0) < b["uv_layers"]:
                    add("medium", "%s: %d UV maps out, %d back" % (name, b["uv_layers"], g.get("uv_layers", 0)), [name],
                        "Check the exporter keeps every UV map; name them UVMap and Lightmap.", "A lost lightmap UV breaks baked lighting in the engine.")
                bk, gk = [k for k in b["shape_keys"] if k != "Basis"], [k for k in g.get("shape_keys", []) if k not in ("Basis",)]
                if bk and bk != gk[:len(bk)]:
                    add("high" if len(gk) < len(bk) else "medium", "%s: shape keys changed (%d out, %d back%s)" % (name, len(bk), len(gk), "" if len(gk) < len(bk) else ", order differs"),
                        [name], "Keep shape keys in a fixed order and do not apply modifiers that drop them (export_apply removes shape keys in glTF).",
                        "Engines address morph targets by index; a changed order drives the wrong face shape.")
            elif b["type"] == "ARMATURE":
                row["bones"] = [b["bones"], g.get("bones")]
                extra_b = sorted(set(g.get("bone_names", [])) - set(b["bone_names"]))
                if extra_b:
                    add("medium", "%s came back with %d extra bones (%s)" % (name, len(extra_b), ", ".join(extra_b[:4])), [name],
                        "Export FBX with Add Leaf Bones off.", "Leaf '_end' bones clutter the engine skeleton and break retargeting maps.")
                elif g.get("bones") and g["bones"] < b["bones"]:
                    add("medium", "%s: %d bones out, %d back" % (name, b["bones"], g["bones"]), [name],
                        "Check Only Deform Bones and that every deform bone is exported.", "Missing bones leave vertices unskinned.")
            rows.append(row)
        out["objects"] = rows
        out["actions_before"] = actions0[:20]
        out["actions_back"] = actions1[:20]
        taken = {d.name for k in DATA_KINDS + ("objects",) for d in before[k]}
        dotted = [n for n in actions0 if re.search(r"\.\d{3}$", n)] + \
                 [n for n in actions1 if re.search(r"\.\d{3}$", n) and stem(n) not in taken
                  and not any(stem(n).endswith("|" + t) or stem(n) == t for t in actions0)]
        if dotted:
            add("low", "Imported clips carry .001-style names: %s" % ", ".join(dotted[:4]), [],
                "Give each action a unique, final name before export.", "A clip named Action.001 in the engine means a name clash at export.")
        if any(b["type"] == "ARMATURE" for b in base.values()) and actions0 and not actions1:
            add("medium", "Actions existed but no animation came back", [],
                "Export with animation baked (NLA strips or actions with fake users) and check the clip range.",
                "The engine gets a rig with no clips.")
        return _finish(issues, **out)
    finally:
        if scratch is not None:
            for o in list(scratch.objects):
                bpy.data.objects.remove(o, do_unlink=True)
            bpy.data.scenes.remove(scratch)
        for k in DATA_KINDS + ("collections", "shape_keys"):
            coll = getattr(bpy.data, k)
            for d in list(coll):
                if d not in before[k] and (d.users == 0 or k in ("actions", "armatures", "meshes", "materials", "images")):
                    try:
                        coll.remove(d)
                    except Exception:
                        pass
        shutil.rmtree(tmp, ignore_errors=True)
        for o in objs:
            try:
                o.select_set(False)
            except RuntimeError:
                pass
