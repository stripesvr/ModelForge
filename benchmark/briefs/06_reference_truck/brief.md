# Model built from front, side and top reference images

Build the toy truck shown in the three reference images (front.png, right.png, top.png in this folder). It is 0.21 m tall and 0.30 m long. Match the silhouettes in all three views. Give it at least two colours (body and wheels).

## Requirements

1. Silhouette matches each view (IoU at least 0.85)
2. 0.21 m tall
3. 0.30 m long
4. Reads as a toy truck with a cab, a cargo bed and wheels
5. At least two colours: body and wheels
6. Clean mesh with applied transforms

## Deliver

- The finished model in the scene, named sensibly, sitting on the ground (lowest point at z = 0), Z up, +Y is the back.
- A beauty shot: a lit, framed render saved as `beauty.png` in the run folder.
