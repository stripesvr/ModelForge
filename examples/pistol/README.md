# Example: a pistol from one side picture

A compact pistol (HK USP Compact) built from a single side-view picture, using ModelForge tools only.

![Three-quarter view](shot_34.png)

| Side | Front | Other side |
|---|---|---|
| ![](shot_side.png) | ![](shot_front.png) | ![](shot_other.png) |

## The request

> Make this model in Blender using ModelForge. (one side-view picture attached)

## What was done

| Stage | Result |
|---|---|
| Facts | Identified the subject; recorded the maker's size, 173 x 127 x 35 mm, with `subject_facts` |
| Scale | The object is 216 px long in the picture; proportions agree with the real size to within 1% |
| Block-out | 13 separate parts: slide, frame, trigger guard, trigger, magazine base, hammer, levers, sights, pin, barrel, guide rod |
| Sections | Chamfered slide top, rounded grip, tapered dust cover (`shape_section`) |
| Check | Outline score 0.916 against the picture |
| Details | Slide flats, 9 serrations per side, rail slots, ejection port, bore, sight notch (`cut_details`) |
| Fine texture | Grip checkering (1.6 mm pitch), strap ribs, lever ribs in the normal map (`surface_pattern`) |
| Finish | `finalize_asset` passed; size within 3% of the real figures on every axis |

Block-out, before any detail (clay render from six sides):

![Block-out](blockout.png)

## Files

- `build.py`: every tool call, in order. Read it to see how the tools are used together.
- `pistol.glb`: the finished model with its textures.
- The `.png` files: renders made by the tools.

The reference picture is not included because it is not ours to share. To run `build.py` you need your own
side view saved as `ref.png` in this folder; the pixel coordinates in the script were measured on a 335 x 182
picture, so they will need changing for another one.

```
python examples/pistol/build.py            (Blender open, add-on listening on 9876)
```

Set `MF_PORT` if your add-on uses another port.

## What is not right

- The outline score stops at 0.92: the trigger guard is so dark in the picture that it is missing from the
  measured outline.
- The trigger guard and other curves are made of straight segments and look angular.
- Slide width (29 mm), frame thickness and the whole far side are estimates. One side view cannot show them.
- The barrel and guide rod are separate parts, because cutting a bore into the slide's front face failed
  after the top was chamfered. See BLOCKERS.md.
