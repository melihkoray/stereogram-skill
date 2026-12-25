"""Where the depth comes from: built-in numpy demos, depth images, or rendered Blender passes."""
import glob
import os
import numpy as np

import engine
from engine import WIDTH, HEIGHT

DEPTH_PX = 706          # how deep the range 0..1 is, in pixels; used only to light a depth map
SHADE_POWER = 0.7
RIM_FLOOR = 0.42
RIM_POWER = 0.5
IMAGE_TYPES = (".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp")

DEMOS = {"knot": "a thick trefoil knot turning above a floor",
         "ball": "a ball bouncing between two pillars"}


# ---------------------------------------------------------------- built-in demo depth
def _floor():
    y = np.arange(HEIGHT, dtype=np.float32)[:, None]
    horizon = 0.80 * HEIGHT
    z = np.where(y > horizon, 0.03 + 0.19 * (y - horizon) / (HEIGHT - horizon), 0.03)
    return np.repeat(z.astype(np.float32), WIDTH, 1)


def _sphere(z, cx, cy, rx, ry, depth, bulge):
    """Ellipsoid seen from the front: nearest value wins."""
    x0, x1 = max(0, int(cx - rx)), min(WIDTH, int(cx + rx) + 2)
    y0, y1 = max(0, int(cy - ry)), min(HEIGHT, int(cy + ry) + 2)
    if x1 <= x0 or y1 <= y0:
        return
    yy, xx = np.ogrid[y0:y1, x0:x1]
    d2 = ((xx - cx) / rx) ** 2 + ((yy - cy) / ry) ** 2
    front = np.where(d2 < 1, depth + bulge * np.sqrt(np.clip(1 - d2, 0, 1)), 0).astype(np.float32)
    np.maximum(z[y0:y1, x0:x1], front, out=z[y0:y1, x0:x1])


def demo_depth(name, t):
    """t in [0, 1) is the loop phase."""
    z = _floor()
    tau = 2 * np.pi
    if name == "knot":
        s = np.linspace(0, tau, 1100, endpoint=False)
        px = np.sin(s) + 2 * np.sin(2 * s)
        py = np.cos(s) - 2 * np.cos(2 * s)
        pz = -np.sin(3 * s)
        a = tau * t / 3                               # the knot has 3-fold symmetry: 1/3 turn loops
        x, y = px * np.cos(a) - py * np.sin(a), px * np.sin(a) + py * np.cos(a)
        tilt = 0.30 * np.sin(tau * t)
        x, pz = x * np.cos(tilt) + pz * np.sin(tilt), pz * np.cos(tilt) - x * np.sin(tilt) * 0.4
        scale, tube = 138.0, 84.0
        for cx, cy, d in zip(WIDTH / 2 + x * scale, HEIGHT * 0.45 + y * scale, pz):
            _sphere(z, cx, cy, tube, tube, 0.52 + 0.20 * d, tube / DEPTH_PX)
    elif name == "ball":
        base = int(HEIGHT * 0.86)
        x = np.arange(WIDTH, dtype=np.float32)
        for cx in (330, 1590):                        # pillars with rounded fronts
            u = ((x - cx) / 105.0) ** 2
            col = np.where(u < 1, 0.20 + 0.12 * np.sqrt(np.clip(1 - u, 0, 1)), 0).astype(np.float32)
            np.maximum(z[150:base], col, out=z[150:base])
        lift = np.sin(np.pi * t)                      # one bounce per loop
        squash = max(0.0, 1 - lift * 5)
        r = 290.0
        rx, ry = r * (1 + 0.18 * squash), r * (1 - 0.20 * squash)
        cy = HEIGHT * 0.86 - ry - lift * 230
        _sphere(z, WIDTH / 2, cy, rx, ry, 0.42, r / DEPTH_PX)
    else:
        raise SystemExit(f"unknown demo '{name}'. Available: {', '.join(DEMOS)}")
    return np.clip(z, 0, 1)


# ---------------------------------------------------------------- light
def light_from_depth(z):
    """Optional soft light derived from a depth map (1 = neutral). Nothing is drawn where the depth
    jumps: darkened outlines repeat across a stereogram and give the subject away."""
    d = engine.box_blur(engine.box_blur(z.astype(np.float64), 6), 6) * DEPTH_PX
    gy, gx = np.gradient(d)
    nz = 1.0 / np.sqrt(gx * gx + gy * gy + 1.0)
    lx, ly, lz = -0.50, -0.60, 0.62                     # from the upper left, towards the viewer
    lambert = np.clip(-gx * nz * lx - gy * nz * ly + nz * lz, 0, 1)
    light = np.clip(((0.5 + lambert) / (0.5 + lz)) ** SHADE_POWER, 0.7, 1.25)
    ey, ex = np.gradient(z.astype(np.float64))
    step = (np.hypot(ex, ey) > 0.02).astype(np.float64)
    near = np.clip(engine.box_blur(engine.box_blur(step, 9), 9) * 12, 0, 1)
    return (1 + (light - 1) * (1 - near)).astype(np.float32)


def light_from_passes(shade_path, rim_path, empty, k):
    """Light of the subject from the Blender passes; exactly 1 everywhere else."""
    ratio = engine.load_gray(shade_path) / np.maximum(empty, 1e-3)
    rim = engine.load_gray(rim_path)
    subject = np.clip((1.0 - rim) / 0.02, 0, 1)
    facing = np.clip((rim - 0.02) / 0.96, 0, 1)
    s = (np.clip(ratio / k, 0.05, 5) ** SHADE_POWER) * (RIM_FLOOR + (1 - RIM_FLOOR) * facing ** RIM_POWER)
    return 1 + subject * (s - 1)


# ---------------------------------------------------------------- depth images
def fit_depth(z):
    """Fit any depth map into 1920x1080, keeping proportions; the borders get the farthest value."""
    if z.shape == (HEIGHT, WIDTH):
        return z
    from PIL import Image
    h, w = z.shape
    k = min(WIDTH / w, HEIGHT / h)
    nw, nh = max(1, round(w * k)), max(1, round(h * k))
    small = np.asarray(Image.fromarray(z.astype(np.float32), mode="F").resize((nw, nh), Image.BICUBIC))
    edge = np.concatenate([z[0], z[-1], z[:, 0], z[:, -1]])
    out = np.full((HEIGHT, WIDTH), float(np.median(edge)), np.float32)
    y, x = (HEIGHT - nh) // 2, (WIDTH - nw) // 2
    out[y:y + nh, x:x + nw] = np.clip(small, 0, 1)
    return out


def open_source(path):
    """A depth image, a folder of depth images, or a folder with depth/ shade/ rim/ passes."""
    if os.path.isfile(path):
        return {"kind": "images", "files": [os.path.abspath(path)]}
    if not os.path.isdir(path):
        raise SystemExit(f"not found: {path}")
    path = os.path.abspath(path)
    if os.path.isdir(os.path.join(path, "depth")):
        files = sorted(glob.glob(os.path.join(path, "depth", "*.png")))
        if not files:
            raise SystemExit(f"no PNG frames in {path}/depth")
        empty = os.path.join(path, "shade", "empty.png")
        if os.path.isdir(os.path.join(path, "rim")) and os.path.exists(empty):
            return {"kind": "passes", "dir": path, "files": files}
        return {"kind": "images", "files": files}
    files = sorted(f for f in glob.glob(os.path.join(path, "*")) if f.lower().endswith(IMAGE_TYPES))
    if not files:
        raise SystemExit(f"no images in {path}")
    return {"kind": "images", "files": files}


def _number(path):
    digits = "".join(c if c.isdigit() else " " for c in os.path.splitext(os.path.basename(path))[0]).split()
    return int(digits[-1])


def _pass_paths(src, depth_file):
    n = _number(depth_file)
    return (os.path.join(src["dir"], "shade", f"h_{n:04d}.png"), os.path.join(src["dir"], "rim", f"r_{n:04d}.png"))


def prepare(src):
    """Values that must be identical for all frames (the typical light level of the subject)."""
    if src["kind"] != "passes":
        return src
    empty = engine.load_gray(os.path.join(src["dir"], "shade", "empty.png"))
    levels = []
    for f in src["files"][::max(1, len(src["files"]) // 6)]:
        hp, rp = _pass_paths(src, f)
        if not os.path.exists(hp):
            continue
        subject = engine.load_gray(rp) < 0.985
        if subject.any():
            levels.append(np.median((engine.load_gray(hp) / np.maximum(empty, 1e-3))[subject]))
    return dict(src, k=float(np.median(levels)) if levels else 1.0)


def load_frame(src, index, shade=True, invert=False, strength=1.0):
    """(depth, light) of frame `index` (0-based). light is None when shading is off."""
    if src["kind"] == "demo":
        z = demo_depth(src["name"], index / src["loop"])
    else:
        f = src["files"][index % len(src["files"])]
        z = fit_depth(engine.load_gray(f))
    if invert:
        z = 1 - z
    if strength != 1:
        z = np.clip(z * strength, 0, 1)
    light = None
    if shade and src["kind"] == "passes":
        hp, rp = _pass_paths(src, src["files"][index % len(src["files"])])
        empty = engine.load_gray(os.path.join(src["dir"], "shade", "empty.png"))
        light = light_from_passes(hp, rp, empty, src["k"])
    elif shade:
        light = light_from_depth(z)
    return z, light
