"""Stereogram solver and colouring (numpy + Pillow only).

The method, in short (see references/how-it-works.md):
  depth -> separation per pixel -> links between the two pixels each surface point must share
  -> chains solved from the image centre outward -> one texture value per chain
  -> light multiplier per chain -> row-dependent colour table -> downsample.
"""
import numpy as np
from PIL import Image

WIDTH, HEIGHT = 1920, 1080
SS = 3                              # horizontal supersampling: depth moves in 1/3 pixel steps
P_FAR = 228                         # repeat period of the far plane, in output pixels
RATIO = 0.818                       # near period / far period
E = 2 * P_FAR                       # "eye distance" term: sep(0) = E / 2
MU = 2 * (1 - RATIO) / (2 - RATIO)  # depth of field, so that sep(1) = RATIO * P_FAR
CLIP = (0.35, 1.35)                 # limits of the light multiplier of one chain


def separation_ss(z):
    """Separation in supersampled pixels for depth z (0 far, 1 near)."""
    return np.rint(SS * (1 - MU * z) * E / (2 - MU * z)).astype(np.int32)


def separation_px(z):
    """Separation in output pixels (used by the decode check)."""
    return P_FAR * (1 - MU * z) * 2 / (2 - MU * z)


def upsample_x(a, k):
    """Linear k-times upsampling along x."""
    h, w = a.shape
    xs = (np.arange(w * k) + 0.5) / k - 0.5
    x0 = np.clip(np.floor(xs).astype(int), 0, w - 1)
    x1 = np.clip(x0 + 1, 0, w - 1)
    fr = np.clip(xs - x0, 0, 1)[None, :]
    return a[:, x0] * (1 - fr) + a[:, x1] * fr


def box_blur(a, r):
    if r <= 0:
        return a
    k = 2 * r + 1
    p = np.pad(a, ((r, r), (r, r)), mode="edge")
    c = np.cumsum(np.cumsum(p, 0), 1)
    c = np.pad(c, ((1, 0), (1, 0)))
    return (c[k:, k:] - c[:-k, k:] - c[k:, :-k] + c[:-k, :-k]) / (k * k)


def solve(z, scene=None):
    """Links with hidden-surface removal, chains resolved from the centre outward.

    z sets the separations. scene is the depth used to decide what each eye can see; it differs from
    z only for cross-eyed pictures, where z is inverted but the scene itself is not.

    Returns root (H, W): the pixel each pixel copies its value from; link_mid (H, W): for every
    right end of a link, the position of the surface point that created it (-1 = no link); x0: the
    left edge of the central strip that receives the texture directly.
    """
    h, w = z.shape
    rows = np.arange(h)[:, None]
    xs = np.arange(w)[None, :]
    s = separation_ss(z)
    left = xs - (s + (s & 1) * (rows & 1)) // 2
    right = left + s

    # hidden-surface removal: a point one eye cannot see must not create a link
    scene = z if scene is None else scene
    visible = np.ones_like(z, dtype=bool)
    pad = 256
    zp = np.pad(scene, ((0, 0), (pad, pad)), constant_values=0)
    e_ss = E * SS
    t_max = int(np.ceil(MU * e_ss / 4)) + 1
    for t in range(1, min(t_max, pad)):
        zt = scene + 2 * (2 - MU * scene) * t / (MU * e_ss)
        active = zt < 1
        if not active.any():
            break
        zl = zp[:, pad - t: pad - t + w]
        zr = zp[:, pad + t: pad + t + w]
        visible &= ~(active & ((zl >= zt) | (zr >= zt)))

    ok = visible & (left >= 0) & (right < w)
    ry, rx = np.nonzero(ok)
    lx, rix, zz = left[ry, rx], right[ry, rx], z[ry, rx]
    order = np.argsort(zz, kind="stable")          # nearer links are written last, so they win
    ry, lx, rix, cx = ry[order], lx[order], rix[order], rx[order]
    r2l = np.full((h, w), -1, np.int32)
    r2l[ry, rix] = lx
    l2r = np.full((h, w), -1, np.int32)
    l2r[ry, lx] = rix
    link_mid = np.full((h, w), -1, np.int32)
    link_mid[ry, rix] = cx

    root = np.empty((h, w), np.int32)
    r1 = np.arange(h)
    x0 = w // 2 - SS * P_FAR // 2
    for x in range(x0, w):
        src = r2l[:, x]
        m = src >= x0
        root[:, x] = np.where(m, root[r1, np.where(m, src, x)], x)
    for x in range(x0 - 1, -1, -1):
        dst = l2r[:, x]
        m = dst >= 0
        root[:, x] = np.where(m, root[r1, np.where(m, dst, x)], x)
    return root, link_mid, x0


def chain_light(root, link_mid, light):
    """One light multiplier per chain: product of the light values at the middle of its links."""
    h, w = root.shape
    yy, right = np.nonzero(link_mid >= 0)
    chain = yy * w + root[yy, right]
    lg = np.bincount(chain, weights=np.log(np.clip(light[yy, link_mid[yy, right]], 0.05, 5)), minlength=h * w)
    lg = np.clip(lg, np.log(CLIP[0]), np.log(CLIP[1]))
    return np.exp(lg.reshape(h, w)[np.arange(h)[:, None], root])


def sample_texture(tex, root, x0):
    """Read the periodic texture strip at each chain root (bilinear in x)."""
    h, pw = tex.shape
    u = ((root - x0) / SS) % pw
    i0 = np.floor(u).astype(int) % pw
    i1 = (i0 + 1) % pw
    fr = u - np.floor(u)
    r = np.arange(h)[:, None]
    return tex[r, i0] * (1 - fr) + tex[r, i1] * fr


def palette_rows(h, pal):
    """Spread a palette (y, lum, rgb) over h image rows."""
    t = (np.arange(h) + 0.5) / h
    k = pal["lum"].shape[1]
    lum = np.stack([np.interp(t, pal["y"], pal["lum"][:, i]) for i in range(k)], 1)
    rgb = np.stack([np.stack([np.interp(t, pal["y"], pal["rgb"][:, i, c]) for i in range(k)], 1) for c in range(3)], 2)
    return lum, rgb


def colorize(u, mult, lum, rgb):
    """Texture rank u -> row brightness -> times light multiplier -> colour of that brightness."""
    h, w = u.shape
    k = lum.shape[1]
    uq = (np.arange(k) + 0.5) / k
    out = np.empty((h, w, 3), np.float32)
    for y in range(h):
        level = np.interp(u[y], uq, lum[y]) * mult[y]
        for c in range(3):
            out[y, :, c] = np.interp(level, lum[y], rgb[y, :, c])
    return out


def prepare_depth(z, cross=False):
    """Depth as the solver sees it: lightly smoothed; inverted for cross-eyed viewers."""
    z = np.clip(box_blur(z, 1), 0, 1)
    return 1 - z if cross else z


def render(z, light, tex, pal, shade_strength=1.0, cross=False):
    """One stereogram frame.

    z: (H, W) depth from prepare_depth (pass the same cross flag to both). light: (H, W) multiplier map (1 = neutral) or None.
    tex: (H, P_FAR) texture rank values. pal: palette dict. Returns (H, W, 3) uint8.
    """
    h, w = z.shape
    light = np.ones_like(z) if light is None else box_blur(light, 1)
    zs, ls = upsample_x(z, SS), upsample_x(light, SS)
    root, link_mid, x0 = solve(zs, 1 - zs if cross else None)
    mult = chain_light(root, link_mid, ls)
    if shade_strength != 1:
        mult = mult ** shade_strength
    lum, rgb = palette_rows(h, pal)
    col = colorize(sample_texture(tex, root, x0), mult, lum, rgb)
    col = col.reshape(h, w, SS, 3).mean(2)
    return (np.clip(col, 0, 1) * 255 + 0.5).astype(np.uint8)


def load_gray(path):
    """Any 8 or 16 bit image as float32 0..1."""
    im = Image.open(path)
    if im.mode in ("RGB", "RGBA", "P", "LA", "CMYK"):
        im = im.convert("L")
    a = np.asarray(im).astype(np.float32)
    if a.ndim == 3:
        a = a[..., 0]
    a /= 65535.0 if a.max() > 255 else 255.0
    return a
