import bpy, numpy as np

N = 2048
H = 0.9
HOOPS = [0.12, 0.24, 0.66, 0.78]
GAP_RAD = 0.03
PLANKS = 24


def make(name, colorspace):
    old = bpy.data.images.get(name)
    if old:
        bpy.data.images.remove(old)
    img = bpy.data.images.new(name, N, N, alpha=True)
    img.colorspace_settings.name = colorspace
    return img


def put(img, rgb):
    arr = np.ones((N, N, 4), dtype=np.float32)
    arr[..., :3] = rgb
    img.pixels.foreach_set(np.ascontiguousarray(arr).ravel())
    img.update()
    img.pack()


rng = np.random.default_rng(7)
c = (np.arange(N) + 0.5) / N
U, V = np.meshgrid(c, c)  # row index = V (bottom-up, as Blender stores pixels)
side = V >= 0.2
z = np.clip((V - 0.2) / 0.8 * H, 0, H)

frac = (U * PLANKS) % 1.0
plank = np.floor(U * PLANKS).astype(int) % PLANKS
d = np.minimum(frac, 1 - frac) * (2 * np.pi / PLANKS)
gap = side & (d < GAP_RAD)

metal = np.zeros(V.shape, dtype=bool)
for zh in HOOPS:
    metal |= side & (np.abs(z - zh) <= 0.018)

tint = rng.uniform(0.85, 1.1, PLANKS)[plank]
grain = 0.5 + 0.5 * np.sin(z * 230 + 3 * np.sin(U * 2 * np.pi * 6 + plank))
fine = 0.5 + 0.5 * np.sin(z * 900 + np.sin(z * 70 + plank * 1.7) * 2)

rgb = np.zeros((N, N, 3))
wood = np.array([0.42, 0.26, 0.13])
wshade = tint * (0.8 + 0.25 * grain) * (0.92 + 0.1 * fine)
rgb[:] = wood[None, None, :] * wshade[..., None]
rgb[gap] *= 0.35
capm = ~side
rgb[capm] = np.array([0.55, 0.40, 0.25])[None, :] * (0.9 + 0.2 * grain[capm])[:, None]
metal_rgb = np.array([0.55, 0.56, 0.58])
rgb[metal] = metal_rgb[None, :] * (0.97 + 0.06 * fine[metal])[:, None]

rough = np.where(metal, 0.32 + 0.05 * fine, np.where(gap, 0.95, 0.72 + 0.15 * grain))
metallic = np.where(metal, 1.0, 0.0)

img_c = make("Barrel_BaseColor", "sRGB")
put(img_c, rgb)
img_r = make("Barrel_Roughness", "Non-Color")
put(img_r, np.repeat(rough[..., None], 3, axis=2))
img_m = make("Barrel_Metallic", "Non-Color")
put(img_m, np.repeat(metallic[..., None], 3, axis=2))
img_n = make("Barrel_Normal", "Non-Color")
put(img_n, np.broadcast_to(np.array([0.5, 0.5, 1.0]), (N, N, 3)))

print("textures made; metal share", round(float(metal.mean()), 3), "gap share", round(float(gap.mean()), 3))
