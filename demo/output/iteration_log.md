# Demo iteration log

Written by `demo/run_demo.py`. Model: a toy truck built from `demo/references/{front,right,top}.png`.
Scale: stated height 0.21 m and length 0.30 m. Done threshold: IoU 0.92 in every view.

| # | Step | Front | Right | Top | Mean | Why this step |
|---|---|---|---|---|---|---|
| 1 | block-out: bounding box | 0.6129 | 0.6051 | 0.8752 | 0.6977 | Primary volume first. Size taken from the calibrated silhouette bounds. |
| 2 | wheels + ground clearance | 0.6757 | 0.6711 | 0.8752 | 0.7407 | Front and right views showed empty space under the body between the wheels. |
| 3 | primary volumes: chassis, cab, cargo | 0.8495 | 0.9552 | 0.9297 | 0.9115 | Right view showed three separate masses with different heights. |
| 4 | secondary: widths, windshield slope | 0.9571 | 0.9718 | 1.0000 | 0.9763 | Regions named 1 cm strips beside cargo and cab and a wedge in front of the cab. |
| 5 | tertiary: exhaust stack | 1.0000 | 0.9965 | 1.0000 | 0.9988 | The largest remaining region in every view was a thin post behind the cab. |
| 6 | finish: bevels, shading | 0.9997 | 0.9963 | 0.9997 | 0.9986 | Hard edges get a 2 mm bevel and 30 degree auto smooth; checked for regressions. |

Result: every view is above the 0.92 threshold after 6 iterations and 86 tool calls.

## Verdict per view (from compare_history)

- Ref_front: best IoU 1.0000, reached threshold: True, flattened: False
- Ref_right: best IoU 0.9965, reached threshold: True, flattened: False
- Ref_top: best IoU 1.0000, reached threshold: True, flattened: False

## Validation

| Object | OK | Watertight | Score | Verts | Faces | Quads | N-gons | Problems |
|---|---|---|---|---|---|---|---|---|
| Truck | True | True | 100.0 | 56 | 54 | 54 | 0 | none |
| Cab | True | True | 100.0 | 76 | 74 | 74 | 0 | none |
| Cargo | True | True | 100.0 | 56 | 54 | 54 | 0 | none |
| Stack | True | True | 98.3 | 32 | 18 | 16 | 2 | {'ngons': 2} |
| Wheel0 | True | True | 99.1 | 64 | 34 | 32 | 2 | {'ngons': 2} |
| Wheel1 | True | True | 99.1 | 64 | 34 | 32 | 2 | {'ngons': 2} |
| Wheel2 | True | True | 99.1 | 64 | 34 | 32 | 2 | {'ngons': 2} |
| Wheel3 | True | True | 99.1 | 64 | 34 | 32 | 2 | {'ngons': 2} |

Overall size against the stated dimensions: {"y": {"actual": 0.3, "target": 0.3, "error": 0.0, "ratio": 1.0, "scale_to_fix": 1.0}, "z": {"actual": 0.21, "target": 0.21, "error": 0.0, "ratio": 1.0, "scale_to_fix": 1.0}}

Files: `overlay_NN_<view>.png` (green = match, red = model only, blue = reference only), `final_contact_sheet.png`, `final_three_quarter.png`, `truck.blend`, `truck.glb`.
