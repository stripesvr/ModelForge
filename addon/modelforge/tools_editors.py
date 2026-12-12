"""The rest of Blender: video editing, animation curves, the NLA, motion tracking, grease pencil, hair, fluids,
add-ons and preferences. Everything here works in a background Blender through data access; nothing runs text as code.
"""
import math
import os

import bpy
import numpy as np
from mathutils import Vector

from . import core
from . import tools_anim as anim
from . import tools_eye as eye
from . import tools_general as general
from .core import ToolError, tool, rnd


def _file(path, what="file"):
    full = os.path.abspath(bpy.path.abspath(path))
    if not os.path.isfile(full):
        raise ToolError("FILE_NOT_FOUND", "No %s at %s" % (what, full))
    return full


# =========================================================================== video sequencer

def _strips(create=False):
    sc = core.scene()
    se = sc.sequence_editor or (sc.sequence_editor_create() if create else None)
    if se is None:
        return None, []
    col = se.strips if hasattr(se, "strips") else se.sequences
    return col, list(col)


def _strip(name):
    col, items = _strips()
    s = next((x for x in items if x.name == name), None)
    if s is None:
        raise ToolError("STRIP_NOT_FOUND", "No strip named %r in the video sequencer" % name, hint="Strips: %s" % [x.name for x in items])
    return col, s


def _strip_info(s):
    d = {"name": s.name, "type": s.type, "channel": s.channel, "start": int(s.frame_final_start), "end": int(s.frame_final_end),
         "duration": int(s.frame_final_duration), "muted": bool(s.mute)}
    if s.type == "SOUND":
        d["volume"] = round(s.volume, 4)
    else:
        d["opacity"] = round(s.blend_alpha, 4)
        d["blend"] = s.blend_type
    if s.type == "TEXT":
        d["text"] = s.text
    if s.type == "COLOR":
        d["color"] = rnd(core.to_srgb(list(s.color)), 4)
    for attr in ("filepath",):
        if hasattr(s, attr):
            d[attr] = bpy.path.abspath(getattr(s, attr))
    if s.type == "IMAGE" and s.elements:
        d["filepath"] = os.path.join(bpy.path.abspath(s.directory), s.elements[0].filename)
    if s.type == "SOUND" and s.sound:
        d["filepath"] = bpy.path.abspath(s.sound.filepath)
    return d


def _drop_strip_curves(name):
    """Remove the keyframes (fades) that belong to a strip, so they do not outlive it."""
    sc = core.scene()
    for coll, fcs in anim.fcurve_sets(sc):
        for fc in fcs:
            if '["%s"]' % name in fc.data_path and ("strips_all" in fc.data_path or "sequences_all" in fc.data_path):
                coll.remove(fc)


def _free_channel(items, start, end):
    ch = 1
    while any(x.channel == ch and x.frame_final_start < end and x.frame_final_end > start for x in items):
        ch += 1
    return ch


def _cover_range():
    sc = core.scene()
    _col, items = _strips()
    if items:
        sc.frame_start = min(int(x.frame_final_start) for x in items)
        sc.frame_end = max(int(x.frame_final_end) for x in items) - 1


@tool("sequence_add")
def sequence_add(a):
    col, items = _strips(create=True)
    kind = a["type"]
    start = int(a["frame_start"])
    length = int(a["length"]) if a.get("length") else None
    name = a.get("name") or kind.title()
    ch = a.get("channel") or _free_channel(items, start, start + (length or 100000))
    made = []
    if kind in ("movie", "image", "sound"):
        if not a.get("filepath"):
            raise ToolError("MISSING_ARGUMENT", "type=%s needs filepath" % kind)
        path = _file(a["filepath"], kind)
        try:
            if kind == "movie":
                s = col.new_movie(name=name, filepath=path, channel=ch, frame_start=start)
                if a["with_sound"]:
                    try:
                        snd = col.new_sound(name=name + "_Audio", filepath=path, channel=_free_channel(list(col), start, start + s.frame_final_duration), frame_start=start)
                        made.append(snd)
                    except RuntimeError:
                        pass          # the file has no audio track
            elif kind == "image":
                s = col.new_image(name=name, filepath=path, channel=ch, frame_start=start)
                s.frame_final_duration = length or 50
            else:
                s = col.new_sound(name=name, filepath=path, channel=ch, frame_start=start)
        except RuntimeError as e:
            raise ToolError("CANNOT_LOAD", "Blender could not load %s: %s" % (path, str(e).strip()[:200]))
        if length and kind != "image":
            s.frame_final_duration = min(length, int(s.frame_final_duration))
    elif kind == "scene":
        src = bpy.data.scenes.get(a.get("scene") or "")
        if src is None:
            raise ToolError("NOT_FOUND", "No scene named %r" % a.get("scene"), hint="Scenes: %s" % [x.name for x in bpy.data.scenes])
        s = col.new_scene(name=name, scene=src, channel=ch, frame_start=start)
        if length:
            s.frame_final_duration = length
    else:
        s = col.new_effect(name=name, type={"color": "COLOR", "text": "TEXT", "adjustment": "ADJUSTMENT"}[kind], channel=ch, frame_start=start, length=length or 50)
        if kind == "color":
            s.color = core.to_linear(list(a["color"][:3]))
        if kind == "text":
            s.text = a.get("text") or "Text"
            s.font_size = a["font_size"]
            s.color = core.to_linear(list(a["color"][:3])) + [1.0]
    made.insert(0, s)
    if a.get("properties"):
        for path, value in a["properties"].items():
            general.assign(path, value, base=s)
    if a["set_scene_range"]:
        _cover_range()
    sc = core.scene()
    return {"strip": _strip_info(s), "also_added": [_strip_info(x) for x in made[1:]], "scene_range": [sc.frame_start, sc.frame_end], "fps": sc.render.fps,
            "note": "While the sequencer has strips, render_final renders the edit instead of the 3D scene. sequence_info preview_frames shows frames of the edit."}


@tool("sequence_edit")
def sequence_edit(a):
    col, s = _strip(a["strip"])
    act = a["action"]
    out = {"action": act}
    if act == "move":
        if a.get("channel"):
            s.channel = int(a["channel"])
        if a.get("frame_start") is not None:
            s.frame_start += int(a["frame_start"]) - int(s.frame_final_start)
    elif act == "trim":
        if a.get("frame_start") is not None:
            s.frame_final_start = int(a["frame_start"])
        if a.get("frame_end") is not None:
            s.frame_final_end = int(a["frame_end"])
    elif act == "split":
        f = a.get("frame")
        if f is None or not s.frame_final_start < f < s.frame_final_end:
            raise ToolError("BAD_ARGUMENT", "frame must be inside the strip (%d..%d)" % (s.frame_final_start, s.frame_final_end))
        right = s.split(frame=int(f), split_method="SOFT")
        out["new_strip"] = _strip_info(right) if right is not None else None
    elif act == "delete":
        name = s.name
        _drop_strip_curves(name)
        col.remove(s)
        out["deleted"] = name
        s = None
    elif act == "set":
        if not a.get("properties"):
            raise ToolError("MISSING_ARGUMENT", "action=set needs properties", hint="e.g. {\"volume\": 0.5}, {\"blend_alpha\": 0.8}, {\"transform.offset_x\": 100}, {\"text\": \"Title\"}, {\"mute\": true}")
        for path, value in a["properties"].items():
            general.assign(path, value, base=s)
    elif act == "crossfade":
        _c, b = _strip(a.get("strip_b") or "")
        first, second = (s, b) if s.frame_final_start <= b.frame_final_start else (b, s)
        overlap = int(first.frame_final_end - second.frame_final_start)
        if overlap <= 0:
            raise ToolError("NO_OVERLAP", "%r ends at %d and %r starts at %d: they must overlap in time for a crossfade"
                            % (first.name, first.frame_final_end, second.name, second.frame_final_start),
                            hint="Move the second strip earlier with action=move, on a different channel.")
        if first.type == "SOUND" or second.type == "SOUND":
            for strip, v0, v1 in ((first, first.volume, 0.0), (second, 0.0, second.volume)):
                strip.volume = v0
                strip.keyframe_insert("volume", frame=second.frame_final_start)
                strip.volume = v1
                strip.keyframe_insert("volume", frame=first.frame_final_end)
            out["faded"] = [first.name, second.name]
        else:
            ch = max(first.channel, second.channel) + 1
            while any(x.channel == ch and x.frame_final_start < first.frame_final_end and x.frame_final_end > second.frame_final_start for x in col):
                ch += 1
            fx = col.new_effect(name="Cross_%s_%s" % (first.name, second.name), type="CROSS", channel=ch, frame_start=int(second.frame_final_start),
                                length=overlap, input1=first, input2=second)
            out["new_strip"] = _strip_info(fx)
    elif act == "fade":
        prop = "volume" if s.type == "SOUND" else "blend_alpha"
        full = getattr(s, prop)
        fi, fo = int(a.get("fade_in") or 0), int(a.get("fade_out") or 0)
        if not fi and not fo:
            raise ToolError("MISSING_ARGUMENT", "action=fade needs fade_in and/or fade_out (frames)")
        if prop == "blend_alpha" and s.blend_type == "REPLACE":
            s.blend_type = "ALPHA_OVER"          # opacity has no effect on a strip that replaces what is below it
        if fi:
            setattr(s, prop, 0.0)
            s.keyframe_insert(prop, frame=s.frame_final_start)
            setattr(s, prop, full)
            s.keyframe_insert(prop, frame=s.frame_final_start + fi)
        if fo:
            setattr(s, prop, full)
            s.keyframe_insert(prop, frame=s.frame_final_end - fo)
            setattr(s, prop, 0.0)
            s.keyframe_insert(prop, frame=s.frame_final_end - 1)
            setattr(s, prop, full)
        out["keyed"] = prop
    elif act == "effect":
        kind = a.get("effect")
        if not kind:
            raise ToolError("MISSING_ARGUMENT", "action=effect needs effect", hint="e.g. GAUSSIAN_BLUR, GLOW, SPEED")
        fx = col.new_effect(name="%s_%s" % (kind.title(), s.name), type=kind, channel=s.channel + 1, frame_start=int(s.frame_final_start),
                            length=int(s.frame_final_duration), input1=s)
        for path, value in (a.get("properties") or {}).items():
            general.assign(path, value, base=fx)
        out["new_strip"] = _strip_info(fx)
    if a["set_scene_range"]:
        _cover_range()
    out["strip"] = _strip_info(s) if s is not None else None
    out["strips"] = [_strip_info(x) for x in sorted(_strips()[1], key=lambda x: (x.frame_final_start, x.channel))]
    return out


def render_frames(frames, tile, path):
    """Render scene frames (through the sequencer when it has strips) into one contact sheet."""
    sc = core.scene()
    r = sc.render
    keep = (r.filepath, r.resolution_percentage, r.image_settings.file_format, getattr(r.image_settings, "media_type", None), sc.frame_current, r.use_sequencer)
    aspect = r.resolution_y / max(1, r.resolution_x)
    th = max(8, int(round(tile * aspect)))
    tmp = os.path.join(core.out_dir(), "_seq_frame.png")
    cols = int(math.ceil(math.sqrt(len(frames))))
    rows = int(math.ceil(len(frames) / cols))
    sheet = np.full((rows * th, cols * tile, 3), 0.1, dtype=np.float32)
    means = {}
    try:
        if hasattr(r.image_settings, "media_type"):
            r.image_settings.media_type = "IMAGE"
        r.image_settings.file_format = "PNG"
        r.resolution_percentage = max(1, int(round(100.0 * tile / r.resolution_x)))
        r.use_sequencer = True
        r.filepath = tmp
        for i, f in enumerate(frames):
            sc.frame_set(int(f))
            bpy.ops.render.render(write_still=True)
            img = eye.read_png(tmp)
            img = img[..., :3] * img[..., 3:4] if img.shape[2] == 4 else img[..., :3]      # a faded-out frame is black, as in the final video
            from .tools_texture import _resize
            img = np.asarray(_resize(img, tile, th), dtype=np.float32)
            y0, x0 = (i // cols) * th, (i % cols) * tile
            sheet[y0:y0 + th, x0:x0 + tile] = img
            means[int(f)] = rnd(img.reshape(-1, 3).mean(axis=0), 3)
    finally:
        r.filepath, r.resolution_percentage, r.image_settings.file_format = keep[0], keep[1], keep[2]
        if keep[3] is not None:
            r.image_settings.media_type = keep[3]
        r.use_sequencer = keep[5]
        sc.frame_set(keep[4])
        if os.path.isfile(tmp):
            os.remove(tmp)
    eye.write_png(path, sheet)
    return means


@tool("sequence_info")
def sequence_info(a):
    sc = core.scene()
    _col, items = _strips()
    out = {"strips": [_strip_info(x) for x in sorted(items, key=lambda x: (x.frame_final_start, x.channel))],
           "scene_range": [sc.frame_start, sc.frame_end], "fps": sc.render.fps, "resolution": [sc.render.resolution_x, sc.render.resolution_y],
           "seconds": round((sc.frame_end - sc.frame_start + 1) / max(1, sc.render.fps), 3)}
    gaps = []
    cur = sc.frame_start
    for x in sorted((x for x in items if x.type != "SOUND"), key=lambda x: x.frame_final_start):
        if x.frame_final_start > cur:
            gaps.append([int(cur), int(x.frame_final_start) - 1])
        cur = max(cur, x.frame_final_end)
    out["gaps"] = gaps
    if a.get("preview_frames"):
        path = core.out_path(a.get("filepath"), "sequence_preview")
        out["frame_mean_color"] = render_frames(a["preview_frames"], int(a["tile"]), path)
        out["filepath"], out["images"] = path, [path]
    return out


# =========================================================================== animation curves and the NLA

def _curves(a):
    o = core.get_obj(a)
    idb = o
    if a.get("target") == "data":
        idb = o.data
    elif a.get("target") == "shape_keys":
        idb = getattr(o.data, "shape_keys", None)
    elif a.get("target") == "material":
        idb = next((m for m in o.data.materials if m is not None), None) if hasattr(o.data, "materials") else None
    sets = anim.fcurve_sets(idb) if idb is not None else []
    out = []
    for _coll, fcs in sets:
        for fc in fcs:
            if a.get("property") and a["property"] not in fc.data_path:
                continue
            if a.get("index") is not None and fc.array_index != a["index"]:
                continue
            out.append(fc)
    if not out:
        raise ToolError("NO_CURVES", "%r has no animation curves%s" % (o.name, " matching %r" % a["property"] if a.get("property") else ""),
                        hint="Add keys with keyframe_insert first. animation_info lists what is animated.")
    return o, out


def _curve_info(fc, samples=None):
    kp = fc.keyframe_points
    d = {"data_path": fc.data_path, "index": fc.array_index, "keys": len(kp),
         "frames": [round(kp[0].co[0], 3), round(kp[-1].co[0], 3)] if len(kp) else None,
         "values": [round(min(k.co[1] for k in kp), 5), round(max(k.co[1] for k in kp), 5)] if len(kp) else None,
         "interpolation": sorted({k.interpolation for k in kp}), "extrapolation": fc.extrapolation,
         "modifiers": [m.type for m in fc.modifiers]}
    if samples:
        d["samples"] = {int(f): round(fc.evaluate(f), 5) for f in samples}
    return d


@tool("fcurve_edit")
def fcurve_edit(a):
    o, fcs = _curves(a)
    act = a["action"]
    for fc in fcs:
        kp = fc.keyframe_points
        if act == "interpolation":
            for k in kp:
                k.interpolation = a["interpolation"]
                if a.get("easing"):
                    k.easing = a["easing"]
        elif act == "handles":
            for k in kp:
                k.handle_left_type = k.handle_right_type = a["handle_type"]
        elif act == "extrapolation":
            fc.extrapolation = a["extrapolation"]
        elif act == "add_modifier":
            if not a.get("modifier"):
                raise ToolError("MISSING_ARGUMENT", "action=add_modifier needs modifier", hint="CYCLES repeats the motion, NOISE adds shake, STEPPED holds frames.")
            m = fc.modifiers.new(a["modifier"])
            for path, value in (a.get("properties") or {}).items():
                general.assign(path, value, base=m)
        elif act == "remove_modifiers":
            for m in list(fc.modifiers):
                fc.modifiers.remove(m)
        elif act == "shift":
            for k in kp:
                k.co[0] += a["offset"]
                k.handle_left[0] += a["offset"]
                k.handle_right[0] += a["offset"]
        elif act == "scale_time":
            piv = a.get("pivot") if a.get("pivot") is not None else kp[0].co[0]
            for k in kp:
                for h in (k.co, k.handle_left, k.handle_right):
                    h[0] = piv + (h[0] - piv) * a["factor"]
        elif act == "smooth":
            for _ in range(int(a["iterations"])):
                vals = [k.co[1] for k in kp]
                for i in range(1, len(kp) - 1):
                    new = (vals[i - 1] + 2 * vals[i] + vals[i + 1]) / 4.0
                    d = new - kp[i].co[1]
                    kp[i].co[1] = new
                    kp[i].handle_left[1] += d
                    kp[i].handle_right[1] += d
        elif act == "decimate":
            tol = float(a["tolerance"])
            i = 1
            while i < len(kp) - 1:
                p0, p1, p2 = kp[i - 1].co, kp[i].co, kp[i + 1].co
                t = (p1[0] - p0[0]) / max(1e-9, p2[0] - p0[0])
                if abs(p1[1] - (p0[1] + (p2[1] - p0[1]) * t)) <= tol:
                    kp.remove(kp[i])
                else:
                    i += 1
        elif act == "bake":
            f0 = int(a["frame_start"]) if a.get("frame_start") is not None else int(kp[0].co[0])
            f1 = int(a["frame_end"]) if a.get("frame_end") is not None else int(kp[-1].co[0])
            step = max(1, int(a["step"]))
            vals = [(f, fc.evaluate(f)) for f in range(f0, f1 + 1, step)]
            for m in list(fc.modifiers):
                fc.modifiers.remove(m)
            while len(kp):
                kp.remove(kp[0], fast=True)
            for f, v in vals:
                kp.insert(f, v, options={"FAST"})
        fc.update()
    core.scene().frame_set(core.scene().frame_current)
    return {"object": o.name, "action": act, "curves": [_curve_info(fc, a.get("sample_frames")) for fc in fcs]}


def _nla_info(o):
    ad = o.animation_data
    return [{"track": t.name, "muted": t.mute, "strips": [{"name": s.name, "action": s.action.name if s.action else None,
             "start": round(s.frame_start, 2), "end": round(s.frame_end, 2), "repeat": round(s.repeat, 3), "scale": round(s.scale, 3),
             "blend_type": s.blend_type, "influence": round(s.influence, 3)} for s in t.strips]} for t in (ad.nla_tracks if ad else [])]


@tool("nla_edit")
def nla_edit(a):
    o = core.get_obj(a)
    act = a["action"]
    ad = o.animation_data or (o.animation_data_create() if act != "info" else None)
    if act == "push":
        if ad.action is None:
            raise ToolError("NO_ACTION", "%r has no active animation to push down" % o.name, hint="Key something with keyframe_insert first.")
        action = ad.action
        start = int(action.frame_range[0])
        track = ad.nla_tracks.new()
        track.name = a.get("track") or action.name
        strip = track.strips.new(a.get("name") or action.name, start, action)
        slot = getattr(ad, "action_slot", None)
        if slot is not None and hasattr(strip, "action_slot"):
            strip.action_slot = slot
        ad.action = None
    elif act == "add_strip":
        action = bpy.data.actions.get(a.get("clip") or "")
        if action is None:
            raise ToolError("NOT_FOUND", "No action named %r" % a.get("clip"), hint="Actions: %s" % [x.name for x in bpy.data.actions])
        track = ad.nla_tracks.get(a.get("track") or "") or ad.nla_tracks.new()
        if a.get("track"):
            track.name = a["track"]
        try:
            strip = track.strips.new(a.get("name") or action.name, int(a["frame_start"]), action)
        except RuntimeError as e:
            raise ToolError("NO_ROOM", "The strip does not fit on track %r at frame %d: %s" % (track.name, a["frame_start"], str(e).strip()[:120]),
                            hint="Use another track name or a later frame_start.")
        if hasattr(strip, "action_slot") and strip.action_slot is None and getattr(action, "slots", None):
            strip.action_slot = action.slots[0]
    elif act == "set":
        strip = next((s for t in ad.nla_tracks for s in t.strips if s.name == a.get("name")), None)
        if strip is None:
            raise ToolError("NOT_FOUND", "No NLA strip named %r on %r" % (a.get("name"), o.name), hint="Strips: %s" % [s.name for t in ad.nla_tracks for s in t.strips])
        for path, value in (a.get("properties") or {}).items():
            general.assign(path, value, base=strip)
    elif act == "remove_track":
        track = ad.nla_tracks.get(a.get("track") or "")
        if track is None:
            raise ToolError("NOT_FOUND", "No NLA track named %r" % a.get("track"), hint="Tracks: %s" % [t.name for t in ad.nla_tracks])
        ad.nla_tracks.remove(track)
    core.scene().frame_set(core.scene().frame_current)
    return {"object": o.name, "action": act, "tracks": _nla_info(o), "active_action": ad.action.name if ad and ad.action else None}


# =========================================================================== motion tracking

def _clip(a):
    name = a.get("clip")
    clip = bpy.data.movieclips.get(name) if name else (bpy.data.movieclips[0] if len(bpy.data.movieclips) == 1 else None)
    if clip is None:
        raise ToolError("CLIP_NOT_FOUND", "No movie clip named %r" % name, hint="Clips: %s. Load one with motion_track action=load." % [c.name for c in bpy.data.movieclips])
    return clip


def _track_info(clip):
    tr = clip.tracking
    tracks = tr.objects.active.tracks if tr.objects.active else tr.tracks
    lens = [sum(1 for m in t.markers if not m.mute) for t in tracks]
    rec = tr.objects.active.reconstruction if tr.objects.active else tr.reconstruction
    return {"clip": clip.name, "size": list(clip.size), "frames": [clip.frame_start, clip.frame_start + clip.frame_duration - 1],
            "tracks": len(tracks), "track_length_mean": round(float(np.mean(lens)), 1) if lens else 0, "track_length_max": max(lens) if lens else 0,
            "full_length_tracks": sum(1 for n in lens if n >= clip.frame_duration - 1),
            "solved": bool(rec.is_valid), "solve_error_px": round(rec.average_error, 4) if rec.is_valid else None,
            "bundles": sum(1 for t in tracks if t.has_bundle)}


@tool("motion_track")
def motion_track(a):
    act = a["action"]
    sc = core.scene()
    if act == "load":
        if not a.get("filepath"):
            raise ToolError("MISSING_ARGUMENT", "action=load needs filepath (a movie file, or the first image of a numbered sequence)")
        clip = bpy.data.movieclips.load(_file(a["filepath"], "footage"))
        if a.get("clip"):
            clip.name = a["clip"]
        sc.active_clip = clip
        return dict(_track_info(clip), action=act, fps=round(clip.fps, 3) if clip.fps else sc.render.fps)
    clip = _clip(a)
    if act == "info":
        return dict(_track_info(clip), action=act)
    tr = clip.tracking
    tracks = tr.objects.active.tracks
    out = {"action": act}
    with core.editor_override("clip", clip=clip):
        if act == "detect":
            sc.frame_set(int(a.get("frame") or clip.frame_start))
            before = len(tracks)
            st = tr.settings          # a wider search area than Blender's default keeps features through faster camera moves
            st.default_pattern_size = int(a["pattern_size"])
            st.default_search_size = int(a["search_size"])
            st.default_motion_model = "Loc"
            st.use_default_brute = True
            st.use_default_normalization = True
            bpy.ops.clip.detect_features(threshold=a["threshold"], min_distance=int(a["min_distance"]), margin=int(a["margin"]), placement="FRAME")
            out["new_tracks"] = len(tracks) - before
            if out["new_tracks"] == 0:
                out["note"] = "No features found: lower threshold or min_distance. Footage needs visible texture and contrast."
        elif act == "track":
            if not len(tracks):
                raise ToolError("NO_TRACKS", "The clip has no tracks yet", hint="Run action=detect first.")
            for t in tracks:
                t.select = True
            sc.frame_set(int(a.get("frame") or clip.frame_start))
            bpy.ops.clip.track_markers(backwards=False, sequence=True)
            if a["both_directions"]:
                bpy.ops.clip.track_markers(backwards=True, sequence=True)
            if a.get("min_length"):
                for t in list(tracks):
                    if sum(1 for m in t.markers if not m.mute) < a["min_length"]:
                        t.select = True
                    else:
                        t.select = False
                bpy.ops.clip.delete_track()
        elif act == "solve":
            obj = tr.objects.active
            # Blender's automatic keyframe choice gave a far worse solve in testing (40 px against 3 px), so the two frames
            # default to the ends of the shot
            tr.settings.use_keyframe_selection = False
            tr.settings.refine_intrinsics_focal_length = a.get("focal_length") is None
            last = clip.frame_start + clip.frame_duration - 1
            obj.keyframe_a = int(a["keyframe_a"]) if a.get("keyframe_a") is not None else clip.frame_start
            obj.keyframe_b = int(a["keyframe_b"]) if a.get("keyframe_b") is not None else last
            if a.get("focal_length") is not None:
                tr.camera.focal_length = a["focal_length"]
            if a.get("sensor_width") is not None:
                tr.camera.sensor_width = a["sensor_width"]
            res = bpy.ops.clip.solve_camera()
            out["result"] = sorted(res)
            if not tr.objects.active.reconstruction.is_valid:
                out["note"] = ("The solve failed. It needs at least 8 tracks that last across keyframe_a and keyframe_b, and those two "
                               "frames must show the scene from clearly different positions.")
        elif act == "setup":
            if not tr.objects.active.reconstruction.is_valid:
                raise ToolError("NOT_SOLVED", "The camera is not solved yet", hint="Run action=solve first.")
            cam_data = bpy.data.cameras.new(a.get("camera") or "TrackedCamera")
            cam = bpy.data.objects.new(a.get("camera") or "TrackedCamera", cam_data)
            sc.collection.objects.link(cam)
            con = cam.constraints.new("CAMERA_SOLVER")
            con.use_active_clip = False
            con.clip = clip
            cam_data.lens = tr.camera.focal_length
            cam_data.sensor_width = tr.camera.sensor_width
            sc.camera = cam
            sc.active_clip = clip
            sc.render.resolution_x, sc.render.resolution_y = clip.size
            sc.frame_start, sc.frame_end = clip.frame_start, clip.frame_start + clip.frame_duration - 1
            out["camera"] = cam.name
            pts = [list(t.bundle) for t in tracks if t.has_bundle]
            out["points_3d"] = [rnd(pt, 4) for pt in pts[:200]]
            path = []
            keep = sc.frame_current
            for f in sorted({sc.frame_start, (sc.frame_start + sc.frame_end) // 2, sc.frame_end}):
                sc.frame_set(f)
                path.append({"frame": f, "location": rnd(cam.matrix_world.translation, 4)})
            sc.frame_set(keep)
            out["camera_path"] = path
    out.update(_track_info(clip))
    return out


# =========================================================================== grease pencil

def _gp_material(o, color, fill):
    key = "GP_%02x%02x%02x%s" % (tuple(int(round(max(0, min(1, c)) * 255)) for c in color[:3]) + ("_fill" if fill else "",))
    mat = bpy.data.materials.get(key)
    if mat is None:
        mat = bpy.data.materials.new(key)
        bpy.data.materials.create_gpencil_data(mat)
        lin = core.to_linear(list(color[:3])) + [1.0]
        mat.grease_pencil.color = lin
        mat.grease_pencil.fill_color = lin
        mat.grease_pencil.show_fill = bool(fill)
    for i, m in enumerate(o.data.materials):
        if m == mat:
            return i
    o.data.materials.append(mat)
    return len(o.data.materials) - 1


@tool("grease_pencil_draw")
def grease_pencil_draw(a):
    sc = core.scene()
    name = a.get("object") or "Drawing"
    o = sc.objects.get(name)
    if o is None:
        gp = bpy.data.grease_pencils.new(name)
        o = bpy.data.objects.new(name, gp)
        sc.collection.objects.link(o)
    elif o.type != "GREASEPENCIL":
        raise ToolError("WRONG_TYPE", "%r is a %s, not a grease pencil object" % (o.name, o.type), hint="Use another object name; it is created for you.")
    gp = o.data
    layer = gp.layers.get(a["layer"]) or gp.layers.new(a["layer"])
    fnum = int(a["frame"]) if a.get("frame") is not None else sc.frame_current
    frame = next((f for f in layer.frames if f.frame_number == fnum), None) or layer.frames.new(fnum)
    d = frame.drawing
    if a["clear"] and len(d.strokes):
        d.remove_strokes()
    strokes = a.get("strokes") or []
    inv = o.matrix_world.inverted()
    start = len(d.strokes)
    if strokes:
        for s in strokes:
            if len(s.get("points") or []) < 1:
                raise ToolError("BAD_ARGUMENT", "Every stroke needs points: [[x, y, z], ...]")
        d.add_strokes([len(s["points"]) for s in strokes])
    total = 0
    lo, hi = None, None
    for i, s in enumerate(strokes):
        st = d.strokes[start + i]
        color = s.get("color") or a["color"]
        st.material_index = _gp_material(o, color, bool(s.get("fill")))
        st.cyclic = bool(s.get("cyclic") or s.get("fill"))
        radius = float(s.get("radius") or a["radius"])
        for j, p in enumerate(s["points"]):
            pt = st.points[j]
            pt.position = inv @ Vector(p[:3])
            pt.radius = radius
            pt.opacity = float(s.get("opacity", 1.0))
        total += len(s["points"])
        arr = np.array([p[:3] for p in s["points"]], dtype=float)
        lo = arr.min(axis=0) if lo is None else np.minimum(lo, arr.min(axis=0))
        hi = arr.max(axis=0) if hi is None else np.maximum(hi, arr.max(axis=0))
    d.tag_positions_changed()
    gp.update_tag()
    return {"object": o.name, "layer": layer.name, "frame": fnum, "strokes_added": len(strokes), "points_added": total,
            "strokes_on_frame": len(d.strokes), "frames_on_layer": sorted(f.frame_number for f in layer.frames),
            "layers": [layer_.name for layer_ in gp.layers],
            "bbox_world": {"min": rnd(lo), "max": rnd(hi)} if lo is not None else None,
            "note": "Draw on another frame number to animate. render_view and render_final show the drawing."}


# =========================================================================== hair

@tool("hair_create")
def hair_create(a):
    o = core.get_obj(a, mesh=True)
    name = a.get("name") or "Hair"
    ps = o.particle_systems.get(name)
    if a["remove"]:
        if ps is None:
            raise ToolError("NOT_FOUND", "%r has no hair system named %r" % (o.name, name), hint="Systems: %s" % [p.name for p in o.particle_systems])
        mod = next(m for m in o.modifiers if m.type == "PARTICLE_SYSTEM" and m.particle_system == ps)
        o.modifiers.remove(mod)
        return {"object": o.name, "removed": name, "systems": [p.name for p in o.particle_systems]}
    if ps is None:
        mod = o.modifiers.new(name, "PARTICLE_SYSTEM")
        ps = mod.particle_system
        ps.name = name
        ps.settings.name = name
    st = ps.settings
    st.type = "HAIR"
    st.count = int(a["count"])
    st.hair_length = float(a["length"])
    st.hair_step = int(a["segments"])
    st.display_step = st.render_step = 3
    st.root_radius, st.tip_radius, st.radius_scale = a["root_radius"], a["tip_radius"], 1.0
    kids = int(a["children"])
    st.child_type = "INTERPOLATED" if kids else "NONE"
    if kids:
        st.child_percent = st.rendered_child_count = kids
    if a.get("density_group"):
        if a["density_group"] not in o.vertex_groups:
            raise ToolError("NOT_FOUND", "%r has no vertex group %r" % (o.name, a["density_group"]), hint="Groups: %s. vertex_group makes one." % [g.name for g in o.vertex_groups])
        ps.vertex_group_density = a["density_group"]
    if a.get("color"):
        mat = bpy.data.materials.get(name + "_Mat") or bpy.data.materials.new(name + "_Mat")
        mat.use_nodes = True
        bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        bsdf.inputs["Base Color"].default_value = core.to_linear(list(a["color"][:3])) + [1.0]
        bsdf.inputs["Roughness"].default_value = 0.4
        mat.diffuse_color = core.to_linear(list(a["color"][:3])) + [1.0]
        if not o.data.materials:
            base = bpy.data.materials.new(o.name + "_Mat")
            base.use_nodes = True
            o.data.materials.append(base)
        idx = next((i for i, m in enumerate(o.data.materials) if m == mat), None)
        if idx is None:
            o.data.materials.append(mat)
            idx = len(o.data.materials) - 1
        st.material = idx + 1
    for path, value in (a.get("properties") or {}).items():
        general.assign(path, value, base=st)
    core.scene().render.hair_type = "STRIP"
    dg = bpy.context.evaluated_depsgraph_get()
    dg.update()
    eps = next(p for p in o.evaluated_get(dg).particle_systems if p.name == ps.name)
    lens, tips = [], []
    for p in list(eps.particles)[:2000]:
        ks = p.hair_keys
        if len(ks) >= 2:
            lens.append(sum((ks[i + 1].co - ks[i].co).length for i in range(len(ks) - 1)))
            tips.append(o.matrix_world @ ks[-1].co)
    tips = np.array([list(t) for t in tips]) if tips else np.zeros((0, 3))
    return {"object": o.name, "system": ps.name, "strands": len(eps.particles), "children_per_strand": kids,
            "rendered_strands": len(eps.particles) * max(1, kids), "mean_length": round(float(np.mean(lens)), 4) if lens else 0.0,
            "tips_bbox_world": {"min": rnd(tips.min(axis=0)), "max": rnd(tips.max(axis=0))} if len(tips) else None,
            "note": "Hair grows along the surface normals. It shows in render_final; restyle with properties (e.g. clump_factor, kink, roughness_1) "
                    "or limit where it grows with density_group."}


# =========================================================================== fluids (smoke, fire, liquid)

def _fluid_mod(o, kind):
    m = next((x for x in o.modifiers if x.type == "FLUID"), None) or o.modifiers.new("Fluid", "FLUID")
    m.fluid_type = kind
    return m


def fluid_measure(dom, frames):
    """Step the simulation frame by frame and measure it at the given frames."""
    sc = core.scene()
    ds = next(x for x in dom.modifiers if x.type == "FLUID").domain_settings
    want = sorted({int(f) for f in frames})
    out = []
    keep = sc.frame_current
    for f in range(ds.cache_frame_start, want[-1] + 1):
        sc.frame_set(f)
        if f not in want:
            continue
        dg = bpy.context.evaluated_depsgraph_get()
        eo = dom.evaluated_get(dg)
        eds = next(x for x in eo.modifiers if x.type == "FLUID").domain_settings
        rec = {"frame": f}
        if ds.domain_type == "GAS":
            res = list(eds.domain_resolution)
            g = np.array(eds.density_grid, dtype=np.float32)
            if len(g) == res[0] * res[1] * res[2] and len(g):
                g = g.reshape(res[2], res[1], res[0])
                filled = g > 0.01
                rec.update(smoke_amount=round(float(g.sum()), 3), filled_fraction=round(float(filled.mean()), 5))
                if filled.any():
                    lo, hi = core.world_bbox([dom])
                    zs = np.nonzero(filled.any(axis=(1, 2)))[0]
                    cell = (hi[2] - lo[2]) / res[2]
                    rec["smoke_z_range"] = [round(float(lo[2] + zs[0] * cell), 4), round(float(lo[2] + (zs[-1] + 1) * cell), 4)]
                try:
                    fl = np.array(eds.flame_grid, dtype=np.float32)
                    rec["fire_amount"] = round(float(fl.sum()), 3)
                except (AttributeError, TypeError, ValueError):
                    pass
            else:
                rec.update(smoke_amount=0.0, filled_fraction=0.0)
        else:
            n, zlo, zhi = 0, None, None
            for ps in eo.particle_systems:
                pts = ps.particles
                n += len(pts)
                if len(pts):
                    co = np.empty(len(pts) * 3, dtype=np.float32)
                    pts.foreach_get("location", co)
                    z = co[2::3]
                    zlo = float(z.min()) if zlo is None else min(zlo, float(z.min()))
                    zhi = float(z.max()) if zhi is None else max(zhi, float(z.max()))
            rec.update(liquid_particles=n, liquid_z_range=[round(zlo, 4), round(zhi, 4)] if n else None)
        out.append(rec)
    sc.frame_set(keep)
    return out


@tool("fluid_setup")
def fluid_setup(a):
    dom = core.get_obj(a["domain"], mesh=True)
    kind = a["type"]
    m = _fluid_mod(dom, "DOMAIN")
    ds = m.domain_settings
    ds.domain_type = "GAS" if kind == "gas" else "LIQUID"
    ds.resolution_max = int(a["resolution"])
    ds.cache_type = "REPLAY"
    ds.cache_directory = os.path.join(core.out_dir(), "fluid_cache_%s" % dom.name)
    sc = core.scene()
    ds.cache_frame_start = sc.frame_start
    ds.cache_frame_end = max(sc.frame_end, sc.frame_start + 1)
    for path, value in (a.get("properties") or {}).items():
        general.assign(path, value, base=ds)
    flows = []
    for f in a.get("flows") or []:
        fo = core.get_obj(f.get("object"), mesh=True)
        fs = _fluid_mod(fo, "FLOW").flow_settings
        ftype = (f.get("flow_type") or ("smoke" if kind == "gas" else "liquid")).upper()
        if (kind == "gas") == (ftype == "LIQUID"):
            raise ToolError("BAD_ARGUMENT", "flow_type %s does not match a %s domain" % (ftype.lower(), kind), hint="gas: smoke, fire or both. liquid: liquid.")
        fs.flow_type = ftype
        fs.flow_behavior = (f.get("behavior") or ("inflow" if kind == "gas" else "geometry")).upper()
        fo.display_type = "WIRE" if kind == "gas" else fo.display_type
        if kind == "gas":
            fo.hide_render = True
        flows.append({"object": fo.name, "flow_type": fs.flow_type, "behavior": fs.flow_behavior})
    obstacles = []
    for n in a.get("obstacles") or []:
        ob = core.get_obj(n, mesh=True)
        es = _fluid_mod(ob, "EFFECTOR").effector_settings
        es.effector_type = "COLLISION"
        obstacles.append(ob.name)
    if kind == "gas":
        mat = bpy.data.materials.get(dom.name + "_Smoke") or bpy.data.materials.new(dom.name + "_Smoke")
        mat.use_nodes = True
        nt = mat.node_tree
        nt.nodes.clear()
        outn = nt.nodes.new("ShaderNodeOutputMaterial")
        vol = nt.nodes.new("ShaderNodeVolumePrincipled")
        vol.inputs["Density"].default_value = float(a["smoke_density"])
        if a.get("smoke_color"):
            vol.inputs["Color"].default_value = core.to_linear(list(a["smoke_color"][:3])) + [1.0]
        nt.links.new(vol.outputs["Volume"], outn.inputs["Volume"])
        dom.data.materials.clear()
        dom.data.materials.append(mat)
    else:
        ds.use_mesh = True
    lo, hi = core.world_bbox([dom])
    out = {"domain": dom.name, "type": kind, "resolution": ds.resolution_max, "flows": flows, "obstacles": obstacles,
           "domain_bbox_world": {"min": rnd(lo), "max": rnd(hi)}, "frames": [ds.cache_frame_start, ds.cache_frame_end]}
    inside = [f["object"] for f in flows if all(lo[i] <= core.get_obj(f["object"]).matrix_world.translation[i] <= hi[i] for i in range(3))]
    if len(inside) < len(flows):
        out["warning"] = "These flow objects are outside the domain box and will emit nothing: %s" % [f["object"] for f in flows if f["object"] not in inside]
    if not flows:
        out["warning"] = "No flows: nothing will be emitted. Pass flows=[{object, flow_type}]."
    if a.get("measure_frames"):
        out["measured"] = fluid_measure(dom, a["measure_frames"])
    else:
        out["note"] = "Pass measure_frames to run the simulation and get numbers, then render_final to see it."
    return out


# =========================================================================== add-ons and preferences

def _addon_rows():
    import addon_utils
    enabled = set(bpy.context.preferences.addons.keys())
    rows = []
    for mod in addon_utils.modules():
        info = addon_utils.module_bl_info(mod)
        rows.append({"module": mod.__name__, "name": info.get("name") or mod.__name__, "category": info.get("category"),
                     "enabled": mod.__name__ in enabled, "description": (info.get("description") or "")[:160]})
    return sorted(rows, key=lambda r: r["name"].lower())


@tool("addon_manage")
def addon_manage(a):
    import addon_utils
    rows = _addon_rows()
    act = a["action"]
    if act == "list":
        flt = (a.get("filter") or "").lower()
        rows = [r for r in rows if flt in r["name"].lower() or flt in r["module"].lower()]
        return {"action": act, "count": len(rows), "addons": rows}
    row = next((r for r in rows if r["module"] == a.get("module") or r["name"] == a.get("module")), None)
    if row is None:
        import difflib
        raise ToolError("ADDON_NOT_FOUND", "No installed add-on %r" % a.get("module"),
                        hint="Only add-ons already installed in this Blender can be switched on or off; installing new ones is left to the user. "
                             "Closest: %s" % difflib.get_close_matches(a.get("module") or "", [r["module"] for r in rows] + [r["name"] for r in rows], 5))
    before = set(dir(bpy.ops))
    n_ops = {m: len(dir(getattr(bpy.ops, m))) for m in before}
    try:
        if act == "enable":
            addon_utils.enable(row["module"], default_set=True)
        else:
            addon_utils.disable(row["module"], default_set=True)
    except Exception as e:  # noqa: BLE001
        raise ToolError("ADDON_FAILED", "%s could not be %sd: %s" % (row["module"], act, str(e)[:200]))
    on = row["module"] in bpy.context.preferences.addons.keys()
    if act == "enable" and not on:
        raise ToolError("ADDON_FAILED", "%s did not start; Blender printed the reason to its console" % row["module"])
    general._CATALOG.clear()
    changed = sorted(m for m in dir(bpy.ops) if m not in before or len(dir(getattr(bpy.ops, m))) != n_ops.get(m))
    return {"action": act, "module": row["module"], "name": row["name"], "enabled": on, "operator_groups_changed": changed,
            "note": "This lasts for the session; Blender's saved preferences are not written. blender_search finds the add-on's new operators."}


PREF_SECTIONS = ("view", "edit", "system", "inputs", "experimental")


@tool("preferences")
def preferences(a):
    prefs = bpy.context.preferences
    sec = getattr(prefs, a["section"])
    act = a["action"]
    if act == "list" or not a.get("path"):
        props = [p for p in sec.bl_rna.properties if p.identifier != "rna_type" and p.type != "POINTER" and p.type != "COLLECTION"]
        flt = (a.get("path") or "").lower()
        return {"section": a["section"], "settings": [{"path": p.identifier, "value": general.ser(getattr(sec, p.identifier)), "type": p.type,
                                                       "description": p.description[:120]} for p in props if flt in p.identifier]}
    r = general.resolve(a["path"], base=sec)
    prop = r["prop"]
    if prop is None:
        raise ToolError("BAD_PATH", "%r is not a setting in preferences.%s" % (a["path"], a["section"]), hint="action=list shows them.")
    if getattr(prop, "subtype", "") in ("FILE_PATH", "DIR_PATH") or any(w in prop.identifier for w in ("script", "autoexec", "python")):
        raise ToolError("REFUSED", "preferences.%s.%s is a path or script setting and is not changed through these tools" % (a["section"], prop.identifier))
    old = general.ser(r["value"])
    if act == "get":
        return {"section": a["section"], "path": a["path"], "value": old}
    if "value" not in a or a["value"] is None:
        raise ToolError("MISSING_ARGUMENT", "action=set needs value")
    general.assign(a["path"], a["value"], base=sec)
    return {"section": a["section"], "path": a["path"], "previous": old, "value": general.ser(general.resolve(a["path"], base=sec)["value"]),
            "note": "Changed for this session. Blender's saved preferences are not written."}


def set_cycles_device(want):
    """Switch Cycles between CPU and GPU. Returns what is in use."""
    sc = core.scene()
    addon = bpy.context.preferences.addons.get("cycles")
    if addon is None:
        raise ToolError("NO_CYCLES", "The Cycles add-on is not enabled", hint="addon_manage action=enable module=cycles")
    cp = addon.preferences
    if want == "cpu":
        sc.cycles.device = "CPU"
        return {"device": "CPU", "backend": None, "gpus": []}
    for backend in ("OPTIX", "CUDA", "HIP", "ONEAPI", "METAL"):
        try:
            cp.compute_device_type = backend
        except TypeError:
            continue
        if hasattr(cp, "refresh_devices"):
            cp.refresh_devices()
        else:
            cp.get_devices()
        gpus = [d for d in cp.devices if d.type == backend]
        if gpus:
            for d in cp.devices:
                d.use = d.type == backend
            sc.cycles.device = "GPU"
            return {"device": "GPU", "backend": backend, "gpus": [d.name for d in gpus]}
    try:
        cp.compute_device_type = "NONE"
    except TypeError:
        pass
    raise ToolError("NO_GPU", "Blender found no graphics card that Cycles can render with", hint="Keep device=cpu.")
