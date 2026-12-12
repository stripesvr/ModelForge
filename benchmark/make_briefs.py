"""Write the fixed benchmark briefs: benchmark/briefs/<id>/brief.md and checklist.json (plus reference images).

    python benchmark/make_briefs.py

The briefs never change between loops. A checklist item with a "check" is answered from scene data by the scorer;
one without is answered by the reviewer from the renders.
"""
import json
import os
import shutil

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def V(text):
    return {"text": text}


def A(text, **check):
    return {"text": text, "check": check}


BRIEFS = {
    "01_radio": {
        "title": "Hard-surface prop: retro tabletop radio",
        "request": "Make a 1950s-style tabletop radio as a clean hard-surface prop. The body is a rounded box about 0.30 m wide, "
                   "0.18 m tall and 0.12 m deep, in cream or teal. The front has a speaker grille with slats, a round tuning dial "
                   "and two knobs. There is a carry handle on top and four small feet underneath. Edges are bevelled so they catch "
                   "the light. Use at least three materials: the painted body, a metal or chrome trim, and a dark grille.",
        "checklist": [
            A("Body about 0.30 m wide", type="dimension", axis="x", min=0.27, max=0.34),
            A("About 0.12 m deep", type="dimension", axis="y", min=0.10, max=0.16),
            A("About 0.18 m tall (handle and feet may add a little)", type="dimension", axis="z", min=0.16, max=0.26),
            V("Speaker grille with visible slats on the front"),
            V("Round tuning dial on the front"),
            V("Two knobs"),
            V("Carry handle on top"),
            V("Four small feet"),
            V("Edges are bevelled or rounded, not razor sharp, and the shading is clean"),
            V("At least three distinct materials: cream or teal body, metal trim, dark grille"),
            A("Clean mesh with applied transforms", type="clean_mesh", min=90),
        ],
    },
    "02_creature": {
        "title": "Organic creature, sculpted",
        "request": "Sculpt a sitting toad-like creature about 0.40 m long. It needs a rounded body, a wide head with brow ridges, "
                   "two bulging eyes, a wide mouth line, four legs with the back legs folded, and a bumpy back. Left and right "
                   "sides match. Skin is green with a lighter belly. It should read as a sculpt: smooth organic forms with "
                   "secondary detail, not joined-up primitives.",
        "checklist": [
            A("About 0.40 m long", type="dimension", axis="max", min=0.32, max=0.50),
            A("Enough geometry to hold sculpted forms (at least 8,000 triangles)", type="triangles_min", min=8000),
            V("Rounded body and a wide head that blend into each other"),
            V("Brow ridges over the eyes"),
            V("Two bulging eyes"),
            V("Wide mouth line"),
            V("Four legs, back legs folded"),
            V("Bumpy back (secondary surface detail)"),
            V("Left and right sides match"),
            A("Green skin", type="colour", families=["green"]),
            V("Lighter belly than back"),
        ],
    },
    "03_character": {
        "title": "Stylized low-poly character, rigged, with a walk cycle",
        "request": "Make a stylized low-poly character 1.0 m tall with a big head, a torso, two arms and two legs, under 3,000 "
                   "triangles, flat-coloured: skin, a blue shirt and brown trousers. Rig it with an armature of at least nine "
                   "bones and skin the mesh to it. Animate a walk cycle in place that loops over 24 frames (frames 1 to 24), with "
                   "the arms swinging opposite to the legs.",
        "needs_rig": True,
        "checklist": [
            A("1.0 m tall", type="dimension", axis="z", min=0.92, max=1.08),
            A("Under 3,000 triangles", type="triangles_max", max=3000),
            V("Reads as a character: big head, torso, two arms, two legs"),
            A("Blue shirt and brown trousers", type="colour", families=["blue", "brown"]),
            A("Armature with at least nine bones", type="armature", min_bones=9),
            A("Every part of the mesh is skinned to the armature", type="skinned"),
            A("The mesh moves over the frame range", type="animated", min_motion=0.05),
            A("Scene range is the 24-frame cycle", type="frame_range", min=24, max=24),
            A("The cycle loops: the pose after the last frame matches the first", type="loops"),
            V("Legs alternate and the arms swing opposite to the legs"),
            V("Limbs bend without the mesh tearing or collapsing"),
        ],
    },
    "04_vehicle": {
        "title": "Vehicle: small city car",
        "request": "Make a small stylized city car (a hatchback) about 3.6 m long, 1.6 m wide and 1.5 m tall, sitting on the "
                   "ground. Red body, four wheels with dark tyres and lighter hubs, wheel arches, dark glass for the windscreen and "
                   "side windows, headlights, tail lights and two side mirrors.",
        "checklist": [
            A("About 3.6 m long", type="dimension", axis="max", min=3.2, max=4.0),
            A("About 1.5 m tall", type="dimension", axis="z", min=1.3, max=1.7),
            V("Reads as a hatchback car: bonnet, cabin, sloped rear"),
            A("Red body", type="colour", families=["red"]),
            V("Four wheels with dark tyres and lighter hubs"),
            V("Wheel arches around the wheels"),
            V("Dark glass windscreen and side windows"),
            V("Headlights and tail lights"),
            V("Two side mirrors"),
            V("Wheels touch the ground and the body does not"),
            A("Clean mesh with applied transforms", type="clean_mesh", min=85),
        ],
    },
    "05_bookcase": {
        "title": "Architectural interior piece: bookcase",
        "request": "Make a classic wooden bookcase 2.0 m tall, 0.9 m wide and 0.3 m deep. It has two sides, a back panel, five "
                   "shelves, a plinth at the base and a crown moulding at the top with a stepped or curved profile. Put at least "
                   "eight books of different colours and sizes on the shelves. The wood is a warm brown.",
        "checklist": [
            A("2.0 m tall", type="dimension", axis="z", min=1.9, max=2.1),
            A("0.9 m wide (moulding may overhang a little)", type="dimension", axis="x", min=0.85, max=1.02),
            A("0.3 m deep", type="dimension", axis="y", min=0.27, max=0.40),
            V("Two sides and a back panel"),
            V("Five shelves"),
            V("Plinth at the base"),
            V("Crown moulding with a stepped or curved profile"),
            V("At least eight books in different colours and sizes"),
            A("Warm brown wood", type="colour", families=["brown"]),
            A("Clean mesh with applied transforms", type="clean_mesh", min=90),
        ],
    },
    "06_reference_truck": {
        "title": "Model built from front, side and top reference images",
        "request": "Build the toy truck shown in the three reference images (front.png, right.png, top.png in this folder). It is "
                   "0.21 m tall and 0.30 m long. Match the silhouettes in all three views. Give it at least two colours (body "
                   "and wheels).",
        "references": [{"file": "front.png", "axis": "front", "length": 0.21}, {"file": "right.png", "axis": "right", "length": 0.21},
                       {"file": "top.png", "axis": "top", "length": 0.30}],
        "checklist": [
            A("Silhouette matches each view (IoU at least 0.85)", type="iou", min=0.85),
            A("0.21 m tall", type="dimension", axis="z", min=0.195, max=0.225),
            A("0.30 m long", type="dimension", axis="max", min=0.28, max=0.32),
            V("Reads as a toy truck with a cab, a cargo bed and wheels"),
            V("At least two colours: body and wheels"),
            A("Clean mesh with applied transforms", type="clean_mesh", min=85),
        ],
    },
    "07_pbr_barrel": {
        "title": "Textured PBR prop with baked normals",
        "request": "Make a game-ready wooden barrel with metal hoops, 0.9 m tall and 0.6 m across, under 2,500 triangles. It "
                   "must be one UV-unwrapped mesh without overlapping UVs, textured with image maps for base colour, roughness, "
                   "metallic and a normal map. Bake the normal map from a high-poly version so the gaps between the planks and "
                   "the raised hoops show on the low-poly mesh. Wood is brown and rough; the hoops are grey metal.",
        "needs_uv": True,
        "checklist": [
            A("0.9 m tall", type="dimension", axis="z", min=0.85, max=0.95),
            A("Under 2,500 triangles", type="triangles_max", max=2500),
            A("UV-unwrapped without overlaps", type="uv", max_overlap=0.02),
            A("Image maps drive base colour, roughness, metallic and normal", type="image_channel", channels=["base_color", "roughness", "metallic", "normal"]),
            V("Plank gaps and raised hoops are visible in the shading (baked detail)"),
            A("Brown wood", type="colour", families=["brown"]),
            V("Grey metal hoops that look metallic next to rough wood"),
            V("Barrel shape: bulging middle, flat top and bottom"),
            A("Clean mesh with applied transforms", type="clean_mesh", min=85),
        ],
    },
    # 0.7.0 held-out briefs: written after the kits, to see whether gains carry over to subjects the kits were not made for
    "08_toaster": {
        "title": "Hard-surface appliance: two-slot toaster",
        "request": "Make a retro two-slot toaster about 0.28 m long (X), 0.16 m deep and 0.19 m tall. Rounded chrome body with "
                   "two bread slots in the top, a push-down lever on one end, a browning-control knob on the front, a crumb tray "
                   "edge at the base and four small black feet. Use at least three materials: chrome, black plastic and a dark "
                   "slot interior.",
        "checklist": [
            A("About 0.28 m long", type="dimension", axis="x", min=0.25, max=0.32),
            A("About 0.16 m deep", type="dimension", axis="y", min=0.13, max=0.20),
            A("About 0.19 m tall", type="dimension", axis="z", min=0.17, max=0.23),
            V("Rounded body, not a plain box"),
            V("Two bread slots in the top that look recessed"),
            V("Push-down lever on one end"),
            V("Browning knob on the front"),
            V("Four small feet"),
            V("At least three materials: chrome, black plastic, dark slot interior"),
            A("Clean mesh with applied transforms", type="clean_mesh", min=85),
        ],
    },
    "09_fox": {
        "title": "Organic animal: standing fox",
        "request": "Make a stylized standing fox about 0.70 m long from nose to rump (tail extra). Orange fur with a white chest "
                   "and muzzle, dark lower legs, tall pointed ears and a big bushy tail with a white tip. Four legs standing on the "
                   "ground, a narrow pointed snout with a black nose, and two eyes. Left and right sides match.",
        "checklist": [
            A("About 0.70 m long (tail may add more)", type="dimension", axis="max", min=0.6, max=1.3),
            A("Orange fur", type="colour", families=["orange"]),
            V("White chest or muzzle"),
            V("Dark lower legs"),
            V("Tall pointed ears"),
            V("Big bushy tail"),
            V("Narrow pointed snout with a black nose"),
            V("Two eyes"),
            V("Four legs standing on the ground"),
            V("Left and right sides match"),
        ],
    },
    "11_cat": {
        "title": "Organic animal: standing tabby cat",
        "request": "Make a stylized standing house cat about 0.45 m long from nose to rump (tail extra). A ginger tabby: orange "
                   "fur with darker stripes across the back, a cream chest, a round head with a short muzzle and a small nose, "
                   "triangular ears with pink insides, green eyes with slit pupils, and a long thin tail held up. Four legs "
                   "standing on the ground. Left and right sides match.",
        "checklist": [
            A("About 0.45 m long (tail may add more)", type="dimension", axis="max", min=0.38, max=0.95),
            A("Orange fur", type="colour", families=["orange"]),
            V("Darker tabby stripes on the back"),
            V("Cream chest"),
            V("Round head with a short muzzle"),
            V("Triangular ears with pink insides"),
            V("Green eyes with slit pupils"),
            V("Long thin tail held up"),
            V("Four legs standing on the ground"),
            V("Left and right sides match"),
        ],
    },
    "10_desk_lamp": {
        "title": "Mechanical prop: articulated desk lamp",
        "request": "Make an articulated desk lamp about 0.45 m tall. A round weighted base, a lower and an upper arm joined by "
                   "visible hinge joints, a spring along each arm, and a conical metal shade with a bulb inside, angled down. "
                   "Painted metal in one colour with darker joints, and a power cable leaving the base.",
        "checklist": [
            A("About 0.45 m tall", type="dimension", axis="z", min=0.35, max=0.6),
            V("Round weighted base"),
            V("Two arm segments"),
            V("Visible hinge joints between base, arms and shade"),
            V("A spring along an arm"),
            V("Conical shade angled down"),
            V("Bulb visible inside the shade"),
            V("Power cable leaving the base"),
            V("Painted metal with darker joints"),
            A("Clean mesh with applied transforms", type="clean_mesh", min=85),
        ],
    },
}


def main():
    for bid, b in BRIEFS.items():
        d = os.path.join(HERE, "briefs", bid)
        os.makedirs(d, exist_ok=True)
        items = [dict(it, id="%s-%02d" % (bid[:2], i + 1)) for i, it in enumerate(b["checklist"])]
        with open(os.path.join(d, "checklist.json"), "w", encoding="utf-8", newline="\n") as fh:
            json.dump({"id": bid, "title": b["title"], "needs_uv": b.get("needs_uv", False), "needs_rig": b.get("needs_rig", False),
                       "references": b.get("references", []), "checklist": items}, fh, indent=1)
        lines = ["# %s" % b["title"], "", b["request"], "", "## Requirements", ""]
        lines += ["%d. %s" % (i + 1, it["text"]) for i, it in enumerate(items)]
        lines += ["", "## Deliver", "",
                  "- The finished model in the scene, named sensibly, sitting on the ground (lowest point at z = 0), Z up, +Y is the back.",
                  "- A beauty shot: a lit, framed render saved as `beauty.png` in the run folder.", ""]
        with open(os.path.join(d, "brief.md"), "w", encoding="utf-8", newline="\n") as fh:
            fh.write("\n".join(lines))
        for r in b.get("references", []):
            shutil.copyfile(os.path.join(ROOT, "demo", "references", r["file"]), os.path.join(d, r["file"]))
    print("wrote %d briefs" % len(BRIEFS))


if __name__ == "__main__":
    main()
