"""Phase 9: the parts of Blender that had no tool or no test: video editing, animation curves, the NLA, commands that
live in other editors, motion tracking, grease pencil, hair, smoke and liquid, add-ons, preferences, GPU rendering."""
import os
import shutil
import struct
import wave

import bpy
import numpy as np

from helpers import ToolCase, ART
from modelforge import core, tools_eye as eye, tools_texture as tex


def write_wav(path, seconds=1.0, rate=8000):
    t = np.arange(int(seconds * rate)) / rate
    data = (np.sin(2 * np.pi * 440 * t) * 12000).astype(np.int16)
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(struct.pack("<%dh" % len(data), *data))


class Case(ToolCase):
    def setUp(self):
        super().setUp()
        sc = bpy.context.scene
        if sc.sequence_editor:
            sc.sequence_editor_clear()
        sc.animation_data_clear()
        for clip in list(bpy.data.movieclips):
            bpy.data.movieclips.remove(clip)
        self.ok("render_settings", engine="eevee", resolution=[160, 90], samples=4, fps=24, frame_start=1, frame_end=48, view_transform="Standard")


class Video(Case):
    def two_colours(self):
        self.ok("sequence_add", type="color", name="Red", color=[1, 0, 0], frame_start=1, length=24, channel=1)
        return self.ok("sequence_add", type="color", name="Blue", color=[0, 0, 1], frame_start=25, length=24, channel=1)

    def frame_colour(self, frame):
        r = self.ok("sequence_info", preview_frames=[frame], tile=64, filepath=os.path.join(ART, "seq_frame.png"))
        return np.array(r["frame_mean_color"][str(frame)] if str(frame) in r["frame_mean_color"] else r["frame_mean_color"][frame])

    def test_strips_show_in_the_rendered_edit(self):
        r = self.two_colours()
        self.assertEqual(r["scene_range"], [1, 48])
        self.assertEqual(r["strip"]["start"], 25)
        self.assertEqual(r["strip"]["end"], 49)
        red, blue = self.frame_colour(5), self.frame_colour(30)
        self.assertTrue(red[0] > 0.9 and red[2] < 0.1, red)
        self.assertTrue(blue[2] > 0.9 and blue[0] < 0.1, blue)
        info = self.ok("sequence_info")
        self.assertEqual([s["name"] for s in info["strips"]], ["Red", "Blue"])
        self.assertEqual(info["gaps"], [])
        self.assertAlmostEqual(info["seconds"], 2.0)

    def test_split_trim_move_delete_and_gaps(self):
        self.two_colours()
        r = self.ok("sequence_edit", strip="Red", action="split", frame=13)
        self.assertEqual(r["strip"]["end"], 13)
        self.assertEqual(r["new_strip"]["start"], 13)
        right = r["new_strip"]["name"]
        self.ok("sequence_edit", strip=right, action="delete")
        info = self.ok("sequence_info")
        self.assertEqual(info["gaps"], [[13, 24]])
        self.assertTrue(self.frame_colour(18).max() < 0.05, "the gap is black")
        r = self.ok("sequence_edit", strip="Blue", action="move", frame_start=13)
        self.assertEqual(r["strip"]["start"], 13)
        self.assertEqual(self.ok("sequence_info")["gaps"], [])
        r = self.ok("sequence_edit", strip="Blue", action="trim", frame_end=30)
        self.assertEqual(r["strip"]["end"], 30)
        self.assertEqual(self.ok("sequence_info")["scene_range"], [1, 29])
        self.fails("sequence_edit", "STRIP_NOT_FOUND", strip="Nope", action="delete")
        self.fails("sequence_edit", "BAD_ARGUMENT", strip="Blue", action="split", frame=500)

    def test_crossfade_and_fade(self):
        self.two_colours()
        self.fails("sequence_edit", "NO_OVERLAP", strip="Red", action="crossfade", strip_b="Blue")
        self.ok("sequence_edit", strip="Blue", action="move", frame_start=13, channel=2)
        r = self.ok("sequence_edit", strip="Red", action="crossfade", strip_b="Blue")
        self.assertEqual((r["new_strip"]["start"], r["new_strip"]["end"]), (13, 25))
        mid = self.frame_colour(19)
        self.assertTrue(0.2 < mid[0] < 0.8 and 0.2 < mid[2] < 0.8, "half way through the fade both colours show: %s" % mid)
        self.assertGreater(self.frame_colour(14)[0], self.frame_colour(23)[0], "red fades out")
        r = self.ok("sequence_edit", strip="Red", action="fade", fade_in=10)
        self.assertEqual(r["keyed"], "blend_alpha")
        self.assertLess(self.frame_colour(2)[0], 0.4)
        self.assertGreater(self.frame_colour(11)[0], 0.9)

    def test_text_image_sound_and_properties(self):
        white = np.ones((36, 64, 4), dtype=np.float32)
        white[..., :3] = (0.0, 1.0, 0.0)
        img_path = os.path.join(ART, "seq_green.png")
        eye.write_png(img_path, white)
        r = self.ok("sequence_add", type="image", filepath=img_path, name="Still", frame_start=1, length=20)
        self.assertEqual(r["strip"]["duration"], 20)
        g = self.ok("sequence_info", preview_frames=[5], tile=64)["frame_mean_color"]
        g = np.array(list(g.values())[0])
        self.assertGreater(g[1], g[0] + 0.3, "the image shows")
        t = self.ok("sequence_add", type="text", text="Hello", frame_start=1, length=20, font_size=120, color=[1, 0, 1])
        self.assertEqual(t["strip"]["text"], "Hello")
        self.assertGreater(t["strip"]["channel"], r["strip"]["channel"], "a free channel above was chosen")
        withtext = np.array(list(self.ok("sequence_info", preview_frames=[5], tile=64)["frame_mean_color"].values())[0])
        self.assertGreater(withtext[0], g[0] + 0.01, "magenta text adds red over the green image")
        self.ok("sequence_edit", strip=t["strip"]["name"], action="set", properties={"mute": True})
        muted = np.array(list(self.ok("sequence_info", preview_frames=[5], tile=64)["frame_mean_color"].values())[0])
        self.assertLess(abs(muted[0] - g[0]), 0.01)
        wav = os.path.join(ART, "seq_tone.wav")
        write_wav(wav)
        s = self.ok("sequence_add", type="sound", filepath=wav, name="Tone", frame_start=1)
        self.assertEqual(s["strip"]["type"], "SOUND")
        self.assertAlmostEqual(s["strip"]["duration"], 24, delta=1)
        r = self.ok("sequence_edit", strip="Tone", action="set", properties={"volume": 0.25})
        self.assertAlmostEqual(r["strip"]["volume"], 0.25)
        r = self.ok("sequence_edit", strip="Tone", action="fade", fade_out=6)
        self.assertEqual(r["keyed"], "volume")
        fx = self.ok("sequence_edit", strip="Still", action="effect", effect="GAUSSIAN_BLUR", properties={"size_x": 12, "size_y": 12})
        self.assertEqual(fx["new_strip"]["type"], "GAUSSIAN_BLUR")
        self.fails("sequence_add", "FILE_NOT_FOUND", type="movie", filepath=os.path.join(ART, "nope.mp4"))

    def test_a_rendered_movie_comes_back_as_a_strip_and_the_edit_renders_to_a_file(self):
        self.two_colours()
        movie = os.path.join(ART, "seq_edit.mp4")
        r = self.ok("render_final", filepath=movie, animation=True, frame_start=1, frame_end=48)
        self.assertTrue(os.path.isfile(movie) and os.path.getsize(movie) > 500, r)
        bpy.context.scene.sequence_editor_clear()
        s = self.ok("sequence_add", type="movie", filepath=movie, name="Clip", frame_start=1)
        self.assertEqual(s["strip"]["type"], "MOVIE")
        self.assertAlmostEqual(s["strip"]["duration"], 48, delta=1)
        a = np.array(list(self.ok("sequence_info", preview_frames=[5], tile=64)["frame_mean_color"].values())[0])
        b = np.array(list(self.ok("sequence_info", preview_frames=[40], tile=64)["frame_mean_color"].values())[0])
        self.assertTrue(a[0] > 0.6 and a[2] < 0.3, "start of the movie is red: %s" % a)
        self.assertTrue(b[2] > 0.6 and b[0] < 0.3, "end of the movie is blue: %s" % b)


class Curves(Case):
    def moving_cube(self):
        self.cube("Box", 1.0)
        self.ok("keyframe_insert", object="Box", property="location", keys=[{"frame": 1, "value": [0, 0, 0]}, {"frame": 21, "value": [10, 0, 0]}])

    def x_at(self, frames, **kw):
        r = self.ok("fcurve_edit", object="Box", property="location", index=0, action="info", sample_frames=frames, **kw)
        return [r["curves"][0]["samples"][str(f)] if str(f) in r["curves"][0]["samples"] else r["curves"][0]["samples"][f] for f in frames]

    def test_interpolation_extrapolation_and_modifiers(self):
        self.moving_cube()
        r = self.ok("fcurve_edit", object="Box", property="location", action="interpolation", interpolation="LINEAR")
        self.assertEqual(len(r["curves"]), 3)
        self.assertAlmostEqual(self.x_at([11])[0], 5.0, places=3)
        self.ok("fcurve_edit", object="Box", property="location", action="interpolation", interpolation="CONSTANT")
        self.assertAlmostEqual(self.x_at([20])[0], 0.0, places=3)
        self.ok("fcurve_edit", object="Box", property="location", action="interpolation", interpolation="BOUNCE", easing="EASE_OUT")
        self.assertNotAlmostEqual(self.x_at([11])[0], 5.0, places=1)
        self.ok("fcurve_edit", object="Box", property="location", action="interpolation", interpolation="LINEAR")
        self.assertAlmostEqual(self.x_at([31])[0], 10.0, places=3)
        self.ok("fcurve_edit", object="Box", property="location", index=0, action="extrapolation", extrapolation="LINEAR")
        self.assertAlmostEqual(self.x_at([31])[0], 15.0, places=3)
        self.ok("fcurve_edit", object="Box", property="location", index=0, action="extrapolation", extrapolation="CONSTANT")
        r = self.ok("fcurve_edit", object="Box", property="location", index=0, action="add_modifier", modifier="CYCLES")
        self.assertEqual(r["curves"][0]["modifiers"], ["CYCLES"])
        self.assertAlmostEqual(self.x_at([31])[0], 5.0, places=2)
        self.ok("frame_set", frame=31)
        self.assertAlmostEqual(bpy.data.objects["Box"].matrix_world.translation.x, 5.0, places=2)
        self.ok("fcurve_edit", object="Box", property="location", index=0, action="remove_modifiers")
        self.ok("fcurve_edit", object="Box", property="location", index=0, action="add_modifier", modifier="NOISE", properties={"strength": 2.0, "scale": 3.0})
        vals = self.x_at([5, 6, 7, 8])
        self.assertGreater(np.abs(np.diff(np.array(vals) - np.array([2.0, 2.5, 3.0, 3.5]))).max(), 0.01, "noise shakes the motion")
        self.fails("fcurve_edit", "NO_CURVES", object="Box", property="scale", action="info")

    def test_timing_bake_decimate_and_smooth(self):
        self.moving_cube()
        self.ok("fcurve_edit", object="Box", property="location", action="interpolation", interpolation="LINEAR")
        r = self.ok("fcurve_edit", object="Box", property="location", index=0, action="shift", offset=10)
        self.assertEqual(r["curves"][0]["frames"], [11.0, 31.0])
        r = self.ok("fcurve_edit", object="Box", property="location", index=0, action="scale_time", factor=2.0)
        self.assertEqual(r["curves"][0]["frames"], [11.0, 51.0])
        self.assertAlmostEqual(self.x_at([31])[0], 5.0, places=3)
        r = self.ok("fcurve_edit", object="Box", property="location", index=0, action="bake", step=2)
        self.assertEqual(r["curves"][0]["keys"], 21)
        self.assertAlmostEqual(self.x_at([31])[0], 5.0, places=2)
        r = self.ok("fcurve_edit", object="Box", property="location", index=0, action="decimate", tolerance=0.01)
        self.assertEqual(r["curves"][0]["keys"], 2, "a straight line needs only its two ends")
        self.ok("keyframe_insert", object="Box", property="location", keys=[{"frame": 31, "value": [9, 0, 0]}])
        before = self.x_at([31])[0]
        self.ok("fcurve_edit", object="Box", property="location", index=0, action="smooth", iterations=2)
        after = self.x_at([31])[0]
        self.assertLess(abs(after - 5.0), abs(before - 5.0), "the spike is pulled toward its neighbours")

    def test_nla_layers_and_repeats_an_animation(self):
        self.moving_cube()
        self.ok("fcurve_edit", object="Box", property="location", action="interpolation", interpolation="LINEAR")
        r = self.ok("nla_edit", object="Box", action="push", name="Slide")
        self.assertIsNone(r["active_action"])
        self.assertEqual(r["tracks"][0]["strips"][0]["name"], "Slide")
        self.ok("frame_set", frame=11)
        self.assertAlmostEqual(bpy.data.objects["Box"].matrix_world.translation.x, 5.0, places=2)
        r = self.ok("nla_edit", object="Box", action="set", name="Slide", properties={"repeat": 2.0})
        self.assertAlmostEqual(r["tracks"][0]["strips"][0]["end"], 41.0, delta=0.5)
        self.ok("frame_set", frame=31)
        self.assertAlmostEqual(bpy.data.objects["Box"].matrix_world.translation.x, 5.0, places=1)
        action = r["tracks"][0]["strips"][0]["action"]
        r = self.ok("nla_edit", object="Box", action="add_strip", clip=action, track="Second", frame_start=60, name="Again")
        self.assertEqual(len(r["tracks"]), 2)
        self.ok("frame_set", frame=70)
        self.assertAlmostEqual(bpy.data.objects["Box"].matrix_world.translation.x, 5.0, places=1)
        r = self.ok("nla_edit", object="Box", action="remove_track", track="Second")
        self.assertEqual(len(r["tracks"]), 1)
        self.fails("nla_edit", "NOT_FOUND", object="Box", action="add_strip", clip="Nope")


class OtherEditors(Case):
    def test_tools_people_drag_work_by_number(self):
        self.cube("Box", 2.0, origin="center")
        r = self.ok("operator_call", operator="transform.translate", object="Box", args={"value": [1.5, 0, 0]})
        self.assertIn("FINISHED", r["result"])
        self.assertAlmostEqual(bpy.data.objects["Box"].location.x, 1.5, places=4)
        self.ok("operator_call", operator="transform.rotate", object="Box", args={"value": 90, "orient_axis": "Z"})
        self.assertAlmostEqual(abs(bpy.data.objects["Box"].rotation_euler.z), 1.5708, places=3)
        self.ok("operator_call", operator="transform.resize", object="Box", mode="EDIT", select_all=True, args={"value": [0.5, 0.5, 0.5]})
        self.assertAlmostEqual(self.ok("object_info", object="Box")["dimensions"][0], 1.0, places=3)

    def test_uv_editor_command(self):
        self.cube("Box", 2.0, origin="center")
        self.ok("uv_unwrap", object="Box", method="smart_project")
        me = bpy.data.objects["Box"].data
        before = np.array([d.uv[:] for d in me.uv_layers.active.data])
        r = self.ok("operator_call", operator="uv.pack_islands", object="Box", mode="EDIT", select_all=True, args={"margin": 0.2})
        self.assertEqual(r["editor_used"], "uv")
        self.assertIn("FINISHED", r["result"])
        after = np.array([d.uv[:] for d in bpy.data.objects["Box"].data.uv_layers.active.data])
        self.assertGreater(np.abs(after - before).max(), 0.01, "the islands were repacked")

    def test_image_editor_command(self):
        self.ok("texture_create", name="Pic", width=16, color=[1.0, 0.0, 0.0])
        # Blender 5.1 crashes on image-editor pixel commands without a window, so they are refused there instead
        r = self.fails("operator_call", "NEEDS_WINDOW", operator="image.invert", image="Pic", args={"invert_r": True})
        self.assertIn("texture_adjust", r["error"]["message"])
        self.assertTrue(np.allclose(tex.read(bpy.data.images["Pic"])[0, 0, :3], (1.0, 0.0, 0.0), atol=0.02))

    def test_graph_and_sequencer_commands(self):
        self.cube("Box", 1.0)
        self.ok("keyframe_insert", object="Box", property="location",
                keys=[{"frame": f, "value": [f * 0.1, 0, 0]} for f in range(1, 12)])
        d = self.ok("operator_describe", operator="graph.select_all")
        self.assertTrue(d["allowed"])
        r = self.call("operator_call", operator="graph.select_all", object="Box", args={"action": "SELECT"})
        if r["ok"]:
            self.assertEqual(r["result"]["editor_used"], "graph")
        else:
            self.assertEqual(r["error"]["code"], "CANNOT_RUN", r["error"])       # recorded in BLOCKERS.md; fcurve_edit covers it
        self.ok("sequence_add", type="color", name="Red", color=[1, 0, 0], frame_start=1, length=24)
        r = self.call("operator_call", operator="sequencer.select_all", args={"action": "SELECT"})
        if r["ok"]:
            self.assertEqual(r["result"]["editor_used"], "sequencer")
        else:
            self.assertEqual(r["error"]["code"], "CANNOT_RUN", r["error"])
        self.fails("operator_call", "REFUSED", operator="script.python_file_run")
        self.fails("operator_call", "REFUSED", operator="wm.save_userpref")

    def test_node_editor_command(self):
        self.cube("Box", 1.0)
        self.ok("material_create", name="M", base_color=[0.5, 0.5, 0.5], assign_to="Box")
        r = self.call("operator_call", operator="node.select_all", object="Box", args={"action": "SELECT"})
        self.assertTrue(r["ok"], r.get("error"))
        self.assertEqual(r["result"]["editor_used"], "node_shader")


class Tracking(Case):
    def test_footage_is_tracked_solved_and_gives_a_moving_camera(self):
        folder = os.path.join(ART, "trk")
        shutil.rmtree(core.long_path(folder), ignore_errors=True)
        os.makedirs(folder)
        # footage: a textured floor and some boxes, filmed by a camera that slides sideways
        self.ok("create_primitive", type="plane", name="Floor", dimensions=[30, 30, 0])
        self.ok("pbr_generate", pattern="stone", size=512, object="Floor", uv_scale=[6, 6], seed=2)
        rng = np.random.default_rng(1)
        for i in range(14):
            x, y = rng.uniform(-5, 5), rng.uniform(-2, 8)
            self.ok("create_primitive", type="cube", name="B%d" % i, dimensions=[0.6, 0.6, float(rng.uniform(0.4, 2.0))], location=[float(x), float(y), 0])
            self.ok("material_create", name="BM%d" % i, base_color=[float(c) for c in rng.uniform(0.05, 0.95, 3)], assign_to="B%d" % i)
        self.ok("lighting_preset", preset="outdoor_sun", objects=["Floor"])
        self.ok("camera_create", name="Film", location=[-3, -12, 3], look_at=[0, 2, 0.5], lens=35)
        self.ok("keyframe_insert", object="Film", property="location", keys=[{"frame": 1, "value": [-3, -12, 3]}, {"frame": 30, "value": [-0.5, -11.6, 3.3]}])
        self.ok("fcurve_edit", object="Film", property="location", action="interpolation", interpolation="LINEAR")
        self.ok("render_settings", engine="eevee", resolution=[480, 270], samples=8, frame_start=1, frame_end=30)
        self.ok("render_final", filepath=os.path.join(folder, "f.png"), animation=True, frame_start=1, frame_end=30)
        first = os.path.join(folder, "f_0001.png")
        self.assertTrue(os.path.isfile(first))
        for name in ["Film"]:
            self.ok("delete_object", object=name)
        r = self.ok("motion_track", action="load", filepath=first, clip="Shot")
        self.assertEqual(r["size"], [480, 270])
        self.assertEqual(r["frames"], [1, 30])
        r = self.ok("motion_track", action="detect", threshold=0.05, min_distance=24)
        self.assertGreaterEqual(r["new_tracks"], 12, r)
        r = self.ok("motion_track", action="track", min_length=28)
        self.assertGreaterEqual(r["full_length_tracks"], 8, r)
        r = self.ok("motion_track", action="solve", focal_length=35, sensor_width=36)
        self.assertTrue(r["solved"], r)
        self.assertLess(r["solve_error_px"], 5.0, r)       # about 3 px on this small synthetic clip; see BLOCKERS.md
        self.assertGreaterEqual(r["bundles"], 8)
        r = self.ok("motion_track", action="setup", camera="Tracked")
        self.assertEqual(bpy.context.scene.camera.name, "Tracked")
        self.assertGreaterEqual(len(r["points_3d"]), 8)
        path = [np.array(p["location"]) for p in r["camera_path"]]
        self.assertGreater(float(np.linalg.norm(path[-1] - path[0])), 1e-3, "the solved camera moves")
        self.assertEqual(self.ok("motion_track", action="info")["tracks"], r["tracks"])
        self.fails("motion_track", "CLIP_NOT_FOUND", action="info", clip="Nope")


class Drawing(Case):
    def test_strokes_are_drawn_seen_and_animated(self):
        r = self.ok("grease_pencil_draw", object="Sketch", frame=1, radius=0.05, strokes=[
            {"points": [[-1, 0, 0], [0, 0, 1], [1, 0, 0]], "color": [0.9, 0.1, 0.1]},
            {"points": [[-0.5, 0, 0.2], [0.5, 0, 0.2], [0, 0, 0.7]], "fill": True, "color": [0.1, 0.2, 0.9]}])
        self.assertEqual((r["strokes_added"], r["points_added"], r["strokes_on_frame"]), (2, 6, 2))
        self.assertEqual(bpy.data.objects["Sketch"].type, "GREASEPENCIL")
        self.assertEqual(r["bbox_world"]["max"][2], 1.0)
        path = os.path.join(ART, "gp.png")
        self.ok("render_view", view="front", objects=["Sketch"], mode="shaded", resolution=128, filepath=path)
        img = eye.read_png(path)
        drawn = img[..., 3] > 0.5
        self.assertGreater(float(drawn.mean()), 0.01, "the drawing shows in a render")
        cols = img[drawn][:, :3]
        self.assertTrue((cols[:, 0] > cols[:, 2] + 0.3).any(), "the red line is there")
        self.assertTrue((cols[:, 2] > cols[:, 0] + 0.3).any(), "the blue filled shape is there")
        r = self.ok("grease_pencil_draw", object="Sketch", frame=10, strokes=[{"points": [[0, 0, 0], [0, 0, 2]]}])
        self.assertEqual(r["frames_on_layer"], [1, 10])
        self.assertEqual(r["strokes_on_frame"], 1)
        r = self.ok("grease_pencil_draw", object="Sketch", frame=1, clear=True, strokes=[{"points": [[0, 0, 0], [1, 0, 0]]}])
        self.assertEqual(r["strokes_on_frame"], 1)
        self.cube("Box", 1.0)
        self.fails("grease_pencil_draw", "WRONG_TYPE", object="Box", strokes=[{"points": [[0, 0, 0], [1, 0, 0]]}])


class HairAndFluids(Case):
    def test_hair_grows_where_asked_and_shows(self):
        self.ok("create_primitive", type="uv_sphere", name="Head", dimensions=[1, 1, 1], origin="center")
        before = self.ok("render_view", view="front", objects=["Head"], mode="silhouette", resolution=128, filepath=os.path.join(ART, "hair0.png"))["coverage"]
        r = self.ok("hair_create", object="Head", count=400, length=0.3, children=4, color=[0.3, 0.2, 0.1])
        self.assertEqual(r["strands"], 400)
        self.assertEqual(r["rendered_strands"], 1600)
        self.assertAlmostEqual(r["mean_length"], 0.3, delta=0.03)
        self.assertGreater(r["tips_bbox_world"]["max"][2], 0.7, "tips reach beyond the 0.5 m sphere")
        path = os.path.join(ART, "hair1.png")
        self.ok("lighting_preset", preset="studio_soft", objects=["Head"])
        self.ok("camera_create", name="Cam", view="front", objects=["Head"], orthographic=True)
        self.ok("render_settings", engine="eevee", resolution=[160, 160], samples=8)
        self.ok("render_final", filepath=path)
        img = eye.read_png(path)[..., :3]
        ring = img[4:20, 60:100]                                   # above the sphere, where only hair can be
        self.assertGreater(float(ring.std()), 0.01, "hair is visible outside the sphere")
        r = self.ok("hair_create", object="Head", count=50, length=0.1)
        self.assertEqual(r["strands"], 50)
        self.assertEqual(len(bpy.data.objects["Head"].particle_systems), 1, "the same system was updated")
        r = self.ok("hair_create", object="Head", remove=True)
        self.assertEqual(r["systems"], [])
        self.fails("hair_create", "NOT_FOUND", object="Head", density_group="Nope")
        self.assertGreater(before, 0.1)

    def test_smoke_rises_and_can_be_measured(self):
        self.ok("create_primitive", type="cube", name="Box", dimensions=[2, 2, 3], location=[0, 0, 0])
        self.ok("create_primitive", type="uv_sphere", name="Emit", dimensions=[0.5, 0.5, 0.5], location=[0, 0, 0.3])
        r = self.ok("fluid_setup", domain="Box", type="gas", resolution=24, flows=[{"object": "Emit", "flow_type": "smoke"}], measure_frames=[4, 12, 24])
        m = r["measured"]
        self.assertEqual([x["frame"] for x in m], [4, 12, 24])
        self.assertGreater(m[1]["smoke_amount"], m[0]["smoke_amount"])
        self.assertGreater(m[2]["smoke_amount"], m[1]["smoke_amount"])
        self.assertGreater(m[2]["smoke_z_range"][1], m[0]["smoke_z_range"][1] + 0.3, "the smoke rises")
        self.assertNotIn("warning", r)
        self.ok("create_primitive", type="cube", name="Far", dimensions=[0.3, 0.3, 0.3], location=[20, 0, 0])
        r = self.ok("fluid_setup", domain="Box", type="gas", flows=[{"object": "Far"}])
        self.assertIn("Far", r["warning"])
        self.fails("fluid_setup", "BAD_ARGUMENT", domain="Box", type="gas", flows=[{"object": "Emit", "flow_type": "liquid"}])

    def test_liquid_falls(self):
        self.ok("create_primitive", type="cube", name="Tank", dimensions=[2, 2, 2], location=[0, 0, 0])
        self.ok("create_primitive", type="uv_sphere", name="Blob", dimensions=[0.7, 0.7, 0.7], location=[0, 0, 1.2])
        r = self.ok("fluid_setup", domain="Tank", type="liquid", resolution=20, flows=[{"object": "Blob", "flow_type": "liquid", "behavior": "geometry"}],
                    measure_frames=[2, 20])
        m = r["measured"]
        self.assertGreater(m[0]["liquid_particles"], 50, m)
        self.assertLess(m[1]["liquid_z_range"][0], m[0]["liquid_z_range"][0] - 0.3, "the liquid drops toward the floor: %s" % m)


class App(Case):
    def test_addons_can_be_listed_and_switched(self):
        r = self.ok("addon_manage", action="list")
        self.assertGreater(r["count"], 3)
        mods = {a["module"]: a for a in r["addons"]}
        pick = next((m for m in ("io_anim_bvh", "node_wrangler", "pose_library") if m in mods and not mods[m]["enabled"]), None)
        if pick is None:
            self.skipTest("no bundled add-on is switched off in this Blender")
        r = self.ok("addon_manage", action="enable", module=pick)
        self.assertTrue(r["enabled"])
        self.assertTrue(next(a for a in self.ok("addon_manage", action="list", filter=pick)["addons"] if a["module"] == pick)["enabled"])
        r = self.ok("addon_manage", action="disable", module=pick)
        self.assertFalse(r["enabled"])
        self.fails("addon_manage", "ADDON_NOT_FOUND", action="enable", module="definitely_not_installed")

    def test_preferences_for_the_session(self):
        r = self.ok("preferences", action="list", section="edit", path="undo")
        self.assertIn("undo_steps", [s["path"] for s in r["settings"]])
        old = self.ok("preferences", action="get", section="edit", path="undo_steps")["value"]
        r = self.ok("preferences", action="set", section="edit", path="undo_steps", value=41)
        self.assertEqual((r["previous"], r["value"]), (old, 41))
        self.assertEqual(bpy.context.preferences.edit.undo_steps, 41)
        self.ok("preferences", action="set", section="edit", path="undo_steps", value=old)
        self.fails("preferences", "BAD_ARGUMENT", action="list", section="filepaths")
        self.fails("preferences", "NO_SUCH_PROPERTY", action="get", section="edit", path="nope")

    def test_gpu_rendering_when_there_is_a_graphics_card(self):
        self.cube("Box", 1.0)
        r = self.call("render_settings", engine="cycles", device="gpu", samples=4, resolution=[64, 64])
        if not r["ok"]:
            self.assertEqual(r["error"]["code"], "NO_GPU")
            self.skipTest("this machine has no graphics card Cycles can use")
        self.assertEqual(r["result"]["cycles_device"], "GPU")
        self.ok("camera_create", name="Cam", view="three_quarter", objects=["Box"])
        path = os.path.join(ART, "gpu.png")
        self.ok("render_final", filepath=path)
        self.assertGreater(float(eye.read_png(path)[..., :3].std()), 0.01)
        self.assertEqual(self.ok("render_settings", device="cpu")["cycles_device"], "CPU")

    def test_guides_cover_the_new_areas(self):
        for topic, word in (("video", "sequence_add"), ("video", "motion_track"), ("effects", "hair_create"), ("effects", "fluid_setup"),
                            ("effects", "grease_pencil_draw"), ("anything_else", "addon_manage")):
            self.assertIn(word, self.ok("guide", topic=topic)["text"])
