"""Procedural textures (numpy only). Every style is one function make(h, w, seed) -> (h, w) float32.

The result is a RANK map: values 0..1 with a flat histogram, periodic in x with period w,
deterministic for a seed, and with the local mean removed. See references/new-style.md.
"""
import numpy as np


# ---------------------------------------------------------------- small numeric helpers
def gaussian(a, sigma):
    """Gaussian filter: mirrored at top and bottom, wrapped (periodic) left and right."""
    r = int(4.0 * sigma + 0.5)
    if r < 1:
        return a
    x = np.arange(-r, r + 1)
    k = np.exp(-0.5 * (x / sigma) ** 2)
    k /= k.sum()
    out = a.astype(np.float64)
    for axis, mode in ((0, "symmetric"), (1, "wrap")):
        widths = [(r, r) if d == axis else (0, 0) for d in range(2)]
        p = np.pad(out, widths, mode=mode)
        n = out.shape[axis]
        acc = np.zeros_like(out)
        for i, weight in enumerate(k):
            acc += weight * (p[i:i + n, :] if axis == 0 else p[:, i:i + n])
        out = acc
    return out.astype(a.dtype)


def delaunay(pts):
    """Delaunay triangulation (Bowyer-Watson). pts: (n, 2). Returns (m, 3) indices in a fixed order."""
    pts = np.asarray(pts, np.float64)
    n = len(pts)
    lo, hi = pts.min(0), pts.max(0)
    mid, span = (lo + hi) / 2, float(max(hi - lo)) + 1.0
    P = [(float(x - mid[0]), float(y - mid[1])) for x, y in pts]
    big = 1000.0 * span
    P += [(-big, -big), (big, -big), (0.0, big)]

    tri = [[n, n + 1, n + 2]]       # vertex ids, counter-clockwise
    nb = [[-1, -1, -1]]             # neighbour across the edge opposite each vertex
    cc = [None]

    def circle(a, b, c):
        ax, ay = P[a]
        bx, by = P[b]
        cx, cy = P[c]
        bx -= ax
        by -= ay
        cx -= ax
        cy -= ay
        d = 2.0 * (bx * cy - by * cx)
        b2, c2 = bx * bx + by * by, cx * cx + cy * cy
        ux, uy = (cy * b2 - by * c2) / d, (bx * c2 - cx * b2) / d
        return ux + ax, uy + ay, ux * ux + uy * uy

    cc[0] = circle(n, n + 1, n + 2)

    def inside(t, x, y):
        ux, uy, r2 = cc[t]
        return (x - ux) ** 2 + (y - uy) ** 2 < r2

    def locate(t, x, y):
        for _ in range(len(tri) + 8):
            v = tri[t]
            for i in range(3):
                ax, ay = P[v[(i + 1) % 3]]
                bx, by = P[v[(i + 2) % 3]]
                if (bx - ax) * (y - ay) - (by - ay) * (x - ax) < 0 and nb[t][i] >= 0:
                    t = nb[t][i]
                    break
            else:
                return t
        return next(t for t in range(len(tri)) if tri[t] and inside(t, x, y))

    cell = span / max(1.0, n ** 0.5)
    row = np.floor((pts[:, 1] - lo[1]) / cell).astype(int)
    order = np.lexsort((np.where(row % 2, -pts[:, 0], pts[:, 0]), row))
    free, last = [], 0
    for p in order.tolist():
        x, y = P[p]
        start = locate(last, x, y)
        cavity, stack, border = {start}, [start], []
        while stack:
            t = stack.pop()
            for i in range(3):
                u = nb[t][i]
                if u in cavity:
                    continue
                if u >= 0 and inside(u, x, y):
                    cavity.add(u)
                    stack.append(u)
                else:
                    border.append((tri[t][(i + 1) % 3], tri[t][(i + 2) % 3], u, t))
        first_of, second_of, made = {}, {}, []
        for a, b, outer, old in border:
            if free:
                t = free.pop()
            else:
                t = len(tri)
                tri.append(None)
                nb.append(None)
                cc.append(None)
            tri[t] = [p, a, b]
            nb[t] = [outer, -1, -1]
            cc[t] = circle(p, a, b)
            made.append((t, a, b, outer, old))
            first_of[a] = t
            second_of[b] = t
        for t, a, b, outer, old in made:
            nb[t][1] = first_of[b]      # across edge (b, p)
            nb[t][2] = second_of[a]     # across edge (p, a)
            if outer >= 0:
                k = next(i for i in range(3) if tri[outer][i] not in (a, b))
                nb[outer][k] = t
        for t in cavity:
            if not any(t == m[0] for m in made):
                tri[t] = None
                free.append(t)
        last = made[0][0]

    T = np.array([t for t in tri if t and max(t) < n], np.int64)
    shift = T.argmin(1)
    T = T[np.arange(len(T))[:, None], (shift[:, None] + np.arange(3)) % 3]     # smallest id first
    return T[np.lexsort((T[:, 2], T[:, 1], T[:, 0]))]


def locate_pixels(V, h, w, wx=None, wy=None):
    """Triangle index of every pixel centre (optionally displaced by wx, wy). V: (m, 3, 2)."""
    if wx is None:
        wx = wy = np.zeros((h, w))
    pad = float(max(np.abs(wx).max(), np.abs(wy).max())) + 1.0
    x0 = np.clip(np.ceil(V[:, :, 0].min(1) - 0.5 - pad), 0, w).astype(np.int64)
    x1 = np.clip(np.floor(V[:, :, 0].max(1) - 0.5 + pad), -1, w - 1).astype(np.int64)
    y0 = np.clip(np.ceil(V[:, :, 1].min(1) - 0.5 - pad), 0, h).astype(np.int64)
    y1 = np.clip(np.floor(V[:, :, 1].max(1) - 0.5 + pad), -1, h - 1).astype(np.int64)
    nx, ny = np.maximum(x1 - x0 + 1, 0), np.maximum(y1 - y0 + 1, 0)
    count = nx * ny
    idx = np.repeat(np.arange(len(V)), count)
    off = np.arange(count.sum()) - np.repeat(np.cumsum(count) - count, count)
    px, py = x0[idx] + off % nx[idx], y0[idx] + off // nx[idx]
    qx, qy = px + 0.5 + wx[py, px], py + 0.5 + wy[py, px]
    A = V[idx]
    d = (A[:, 1, 0] - A[:, 0, 0]) * (A[:, 2, 1] - A[:, 0, 1]) - (A[:, 1, 1] - A[:, 0, 1]) * (A[:, 2, 0] - A[:, 0, 0])
    inside = np.ones(len(idx), bool)
    for a, b in ((0, 1), (1, 2), (2, 0)):
        e = (A[:, b, 0] - A[:, a, 0]) * (qy - A[:, a, 1]) - (A[:, b, 1] - A[:, a, 1]) * (qx - A[:, a, 0])
        inside &= e * np.sign(d) >= -1e-7
    out = np.full(h * w, -1, np.int64)
    out[py[inside] * w + px[inside]] = idx[inside]
    out[out < 0] = 0
    return out


def rank(img):
    """Values -> their rank in 0..1 (flat histogram)."""
    order = np.argsort(img.ravel(), kind="stable")
    u = np.empty(img.size, np.float32)
    u[order] = (np.arange(img.size) + 0.5) / img.size
    return u.reshape(img.shape)


def face_slopes(V):
    """Slope (dz/dx, dz/dy) of each triangle. V: (m, 3, 3)."""
    e1, e2 = V[:, 1] - V[:, 0], V[:, 2] - V[:, 0]
    det = e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0]
    det = np.where(np.abs(det) < 1e-6, 1e-6, det)
    gx = (e1[:, 2] * e2[:, 1] - e2[:, 2] * e1[:, 1]) / det
    gy = (e2[:, 2] * e1[:, 0] - e1[:, 2] * e2[:, 0]) / det
    return gx, gy


# ---------------------------------------------------------------- gem and crystal
GEM = dict(
    spacing=13.4,                      # vertex spacing (px), rounded to fit the period
    stretch=1.3, jitter=0.42,          # vertical elongation of faces, vertex displacement
    slope=0.95, gmax=2.4,              # face slope (sd) and its upper limit
    lights=(((-0.55, -0.60, 0.58), 1.00), ((0.70, 0.25, 0.66), 0.45)),
    face_jit=0.07,                     # random tone per face
    hp=22.0, hp_k=1.0,                 # remove the local mean (sigma px, amount)
    blur=0.45,                         # edge smoothing (px)
)
CRYSTAL = dict(GEM, spacing=9.1, stretch=1.55, jitter=0.44, slope=1.05, face_jit=0.09, hp=16.0, blur=0.40)


def facets(h, w, seed, q):
    """Flat-shaded triangles over a jittered grid: cut stones, broken glass."""
    rng = np.random.default_rng(seed)
    sp, st = q["spacing"], q["stretch"]
    ncol = max(3, int(round(w / sp)))
    sx = w / ncol
    sy = sx * st
    m = 3 * sy
    jj, ii = np.mgrid[0:int(np.ceil((h + 2 * m) / sy)) + 1, 0:ncol]
    px = ((ii + 0.5 * (jj % 2) + rng.uniform()) * sx + rng.uniform(-1, 1, ii.shape) * q["jitter"] * sx).ravel() % w
    py = (-m + (jj + rng.uniform()) * sy + rng.uniform(-1, 1, ii.shape) * q["jitter"] * sy).ravel()
    pz = rng.normal(0, q["slope"] * sx * 0.62, px.size)
    P3 = np.concatenate([np.stack([px + k * w, py, pz], 1) for k in (-1, 0, 1)])     # three copies in x: periodic
    V = P3[delaunay(P3[:, :2])]
    si = locate_pixels(V[:, :, :2], h, w)
    gx, gy = face_slopes(V)
    k = np.minimum(1.0, q["gmax"] / np.maximum(np.hypot(gx, gy), 1e-9))
    gx, gy = gx * k, gy * k
    inv = 1.0 / np.sqrt(gx * gx + gy * gy + 1.0)
    tone = np.zeros(len(gx))
    for (lx, ly, lz), g in q["lights"]:
        ln = (lx * lx + ly * ly + lz * lz) ** 0.5
        tone += g * np.clip((-gx * lx - gy * ly + lz) * inv / ln, 0, 1)
    tone += rng.normal(0, q["face_jit"], len(tone))
    img = tone[si].reshape(h, w).astype(np.float32)
    if q["hp_k"]:
        img = img - q["hp_k"] * gaussian(img, q["hp"])
    if q["blur"]:
        img = gaussian(img, q["blur"])
    return rank(img)


def gem(h, w, seed):
    return facets(h, w, seed, GEM)


def crystal(h, w, seed):
    return facets(h, w, seed, CRYSTAL)


# ---------------------------------------------------------------- foil
FOIL = dict(
    spacing=23, stretch=1.7,
    base_amp=0.30, base_period=60,      # smooth underlying surface
    tip_frac=0.5, tip_slope=0.7,        # share of vertices pushed out as cone tips
    kappa=0.022,                        # curvature inside a face
    gmax=1.6,
    round=1.0,                          # rounding of the fold lines (px)
    soft=2.5, soft_period=60,
    warp=1.5, warp_period=80,           # bend the fold lines
    curve_amp=0.10, curve_period=90,
    wr_amp=0.03, wr_period=9, wr_aspect=3.0,   # fine wrinkles
    blade_frac=0.5, blade_w=(2.0, 6.5), blade_len=14,   # sharp lens-shaped creases
    bright_frac=0.22, pair_frac=0.35,
    blade_dark=2.2, blade_bright=2.0,
    hp=16.0, hp_k=1.0,
    blur=0.7,
)


def _hash01(a, b, salt):
    return (((a * 73856093) ^ (b * 19349663) ^ (salt * 83492791)) % 100003) / 100003.0


def _band_noise(rng, h, w, f0):
    n = rng.standard_normal((h, w))
    fy = np.fft.fftfreq(h)[:, None]
    fx = np.fft.fftfreq(w)[None, :]
    fr = np.sqrt(fx ** 2 + fy ** 2)
    out = np.real(np.fft.ifft2(np.fft.fft2(n) * np.exp(-((fr - f0) ** 2) / (2 * (0.55 * f0) ** 2))))
    return (out - out.mean()) / (out.std() + 1e-9)


def _aniso_noise(rng, h, w, f0, theta, aspect):
    n = rng.standard_normal((h, w))
    fy = np.fft.fftfreq(h)[:, None]
    fx = np.fft.fftfreq(w)[None, :]
    u = (fx * np.cos(theta) + fy * np.sin(theta)) * aspect
    v = -fx * np.sin(theta) + fy * np.cos(theta)
    fr = np.sqrt(u * u + v * v)
    out = np.real(np.fft.ifft2(np.fft.fft2(n) * np.exp(-((fr - f0) ** 2) / (2 * (0.5 * f0) ** 2))))
    return (out - out.mean()) / (out.std() + 1e-9)


def _environment(nx, ny, nz):
    """What a mirror-like foil reflects: key light, fill, highlight, dark side."""
    rx, ry, rz = 2 * nz * nx, 2 * nz * ny, 2 * nz * nz - 1
    out = np.zeros_like(nx)
    for (lx, ly, lz), k, e in [((-0.50, -0.65, 0.57), 1.00, 2.2), ((0.72, 0.18, 0.67), 0.50, 5.0),
                               ((-0.15, -0.30, 0.94), 0.55, 30.0), ((0.25, 0.80, 0.54), 0.22, 3.0)]:
        n = (lx * lx + ly * ly + lz * lz) ** 0.5
        out += k * np.clip((rx * lx + ry * ly + rz * lz) / n * 0.5 + 0.5, 0, 1) ** e
    return out


def foil(h, w, seed):
    """Crumpled metal foil: soft plates with sharp crease lines."""
    p = FOIL
    rng = np.random.default_rng(seed)
    sp, st = p["spacing"], p["stretch"]
    m = int(4 * sp * st)
    n = max(8, int(w * (h + 2 * m) / sp ** 2))
    px = rng.uniform(0, w, n)
    py = rng.uniform(-m, h + m, n)
    base = _band_noise(rng, h + 2 * m, w, 1.0 / p["base_period"]) * p["base_amp"] * p["base_period"] / 6.28
    tip = rng.uniform(0, 1, n) < p["tip_frac"]
    pz = base[np.clip((py + m).astype(int), 0, h + 2 * m - 1), px.astype(int) % w] \
        + tip * rng.normal(0, p["tip_slope"] * sp * 0.62, n)
    P3 = np.concatenate([np.stack([px + k * w, py, pz], 1) for k in (-1, 0, 1)])
    th = rng.uniform(0, np.pi)
    c, s = np.cos(th), np.sin(th)
    A = np.array([[c, s], [-s, c]]).T @ np.diag([1.0 / st, 1.0]) @ np.array([[c, s], [-s, c]])
    S = delaunay(P3[:, :2] @ A.T)                  # triangulate in a stretched space
    yy, xx = np.mgrid[0:h, 0:w]
    wx = _band_noise(rng, h, w, 1.0 / p["warp_period"]) * p["warp"]
    wy = _band_noise(rng, h, w, 1.0 / p["warp_period"]) * p["warp"]
    q = np.stack([(xx + 0.5 + wx).ravel(), (yy + 0.5 + wy).ravel()], 1).astype(np.float64)
    V = P3[S]
    si = locate_pixels(V[:, :, :2], h, w, wx, wy)  # inclusion is unchanged by the linear stretch
    g_x, g_y = face_slopes(V)
    k = np.minimum(1.0, p["gmax"] / np.maximum(np.hypot(g_x, g_y), 1e-9))
    gx = (g_x * k)[si].reshape(h, w)
    gy = (g_y * k)[si].reshape(h, w)
    ids = np.sort(S.astype(np.int64) % n, 1)       # each face slightly cylindrical
    key = (ids[:, 0] * 73856093) ^ (ids[:, 1] * 19349663) ^ (ids[:, 2] * 83492791)
    phi = (key % 100003) / 100003.0 * np.pi
    kap = (((key // 7) % 100019) / 100019.0 * 2 - 1) * p["kappa"]
    cen = V[:, :, :2].mean(1)
    r = (q[:, 0] - cen[si, 0]) * np.cos(phi[si]) + (q[:, 1] - cen[si, 1]) * np.sin(phi[si])
    gx = gx + (kap[si] * r * np.cos(phi[si])).reshape(h, w)
    gy = gy + (kap[si] * r * np.sin(phi[si])).reshape(h, w)

    fy = np.fft.fftfreq(h)[:, None]
    fx = np.fft.fftfreq(w)[None, :]
    f2 = -2 * np.pi ** 2 * (fx ** 2 + fy ** 2)

    def smooth(a, sig):
        return np.real(np.fft.ifft2(np.fft.fft2(a) * np.exp(f2 * sig ** 2)))

    gx, gy = smooth(gx, p["round"]), smooth(gy, p["round"])
    mk = np.clip(_band_noise(rng, h, w, 1.0 / p["soft_period"]) * 0.8 + 0.5, 0, 1)
    gx = gx * (1 - mk) + smooth(gx, p["soft"]) * mk
    gy = gy * (1 - mk) + smooth(gy, p["soft"]) * mk
    for amp, per, th_, asp in ((p["curve_amp"], p["curve_period"], 0.0, 1.0),
                               (p["wr_amp"], p["wr_period"], rng.uniform(0, np.pi), p["wr_aspect"])):
        hg = _aniso_noise(rng, h, w, 1.0 / per, th_, asp) * amp * per / 6.28
        gx = gx + (np.roll(hg, -1, 1) - np.roll(hg, 1, 1)) / 2
        gy = gy + (np.roll(hg, -1, 0) - np.roll(hg, 1, 0)) / 2
    inv = 1.0 / np.sqrt(gx * gx + gy * gy + 1.0)
    lum = _environment(-gx * inv, -gy * inv, inv)
    lum = lum - p["hp_k"] * smooth(lum, p["hp"])
    mu, sd = lum.mean(), lum.std()

    # creases: narrow lens-shaped strips along some edges
    E = np.unique(np.sort(np.concatenate([S[:, [0, 1]], S[:, [1, 2]], S[:, [2, 0]]]), 1), axis=0)
    a_, b_ = np.minimum(E[:, 0] % n, E[:, 1] % n), np.maximum(E[:, 0] % n, E[:, 1] % n)
    A2, B2 = P3[E[:, 0], :2], P3[E[:, 1], :2]
    L = np.hypot(*(B2 - A2).T)
    wmax = p["blade_w"][1]
    sel = (tip[a_] | tip[b_]) & (L >= p["blade_len"]) & (_hash01(a_, b_, 1) < p["blade_frac"])
    sel &= (np.maximum(A2[:, 0], B2[:, 0]) > -wmax) & (np.minimum(A2[:, 0], B2[:, 0]) < w + wmax)
    sel &= (np.maximum(A2[:, 1], B2[:, 1]) > -wmax) & (np.minimum(A2[:, 1], B2[:, 1]) < h + wmax)

    def blade(ax, ay, bx, by, w0, side, bright, pair):
        ln = np.hypot(bx - ax, by - ay)
        x0, x1 = max(0, int(min(ax, bx) - wmax - 6)), min(w, int(max(ax, bx) + wmax + 6) + 1)
        y0, y1 = max(0, int(min(ay, by) - wmax - 6)), min(h, int(max(ay, by) + wmax + 6) + 1)
        if x1 <= x0 or y1 <= y0 or ln < 1:
            return
        Y, X = np.mgrid[y0:y1, x0:x1]
        dx, dy = X + 0.5 + wx[y0:y1, x0:x1] - ax, Y + 0.5 + wy[y0:y1, x0:x1] - ay
        t = (dx * (bx - ax) + dy * (by - ay)) / (ln * ln)
        d = side * (dx * (by - ay) - dy * (bx - ax)) / ln
        wid = w0 * np.clip(4 * t * (1 - t), 0, 1) ** 0.6
        for sgn_side, wk, br in ((1.0, 1.0, bright), (-1.0, 0.45, not bright)) if pair else ((1.0, 1.0, bright),):
            dd = d * sgn_side
            ww = wid * wk
            al = np.clip(np.minimum(dd + 0.5, ww - dd + 0.5), 0, 1) * ((t > 0) & (t < 1))
            if not al.any():
                continue
            rel = np.clip(dd / np.maximum(ww, 1e-6), 0, 1)
            val = mu + (p["blade_bright"] if br else -p["blade_dark"]) * sd * (1 - 0.35 * rel)
            lum[y0:y1, x0:x1] = lum[y0:y1, x0:x1] * (1 - al) + val * al

    for e in np.nonzero(sel)[0]:
        blade(*A2[e], *B2[e], p["blade_w"][0] + (p["blade_w"][1] - p["blade_w"][0]) * _hash01(a_[e], b_[e], 2) ** 1.5,
              1.0 if _hash01(a_[e], b_[e], 3) < 0.5 else -1.0, _hash01(a_[e], b_[e], 4) < p["bright_frac"],
              _hash01(a_[e], b_[e], 5) < p["pair_frac"])
    lum = smooth(lum, p["blur"])
    r = np.argsort(np.argsort(lum.ravel(), kind="stable"), kind="stable")
    return ((r.reshape(h, w) + 0.5) / r.size).astype(np.float32)


STYLES = {
    "gem": (gem, "large flat triangular facets, like cut stones"),
    "crystal": (crystal, "the same idea, fine-grained and pointed"),
    "foil": (foil, "crumpled metal foil with sharp creases (busiest of the three)"),
}
