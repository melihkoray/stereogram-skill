"""Measurements: decode the depth back out of a stereogram, and frame-to-frame glare."""
import numpy as np

import engine

GATE = 93.0             # percent of pixels whose depth must decode within 2 px
TOP, BOTTOM, SIDE = 55, 50, 150    # borders left out of the measurement (pixels)


def decode(img, smin=int(engine.P_FAR * 0.78), smax=int(engine.P_FAR * 1.04), r=4):
    """For every pixel, the horizontal distance at which the picture repeats (sub-pixel)."""
    img = img.astype(np.float32)
    h, w, _ = img.shape
    prev = np.full((h, w), 500.0, np.float32)
    best = np.full((h, w), np.inf, np.float32)
    idx = np.zeros((h, w), np.int32)
    before = np.full((h, w), 500.0, np.float32)
    after = np.full((h, w), 500.0, np.float32)
    seps = np.arange(smin, smax + 1)
    for i, s in enumerate(seps):
        e = np.full((h, w), 500.0, np.float32)
        e[:, s // 2: s // 2 + w - s] = np.abs(img[:, s:] - img[:, :-s]).sum(-1)
        e = engine.box_blur(e.astype(np.float64), r).astype(np.float32)
        after = np.where(idx == i - 1, e, after)
        better = e < best
        before = np.where(better, prev, before)
        best = np.where(better, e, best)
        idx = np.where(better, i, idx)
        prev = e
    den = before - 2 * best + after
    inner = (idx > 0) & (idx < len(seps) - 1) & (den > 1e-6)
    off = np.where(inner, 0.5 * (before - after) / np.where(den > 1e-6, den, 1), 0)
    return seps[idx] + np.clip(off, -1, 1)


def accuracy(img, depth, cross=False):
    """Percent of correctly decoded pixels: whole picture, subject, left / middle / right.

    depth is the map the solver was given (already inverted when cross is True).
    """
    ok = np.abs(decode(img) - engine.separation_px(depth)) < 2.0
    h, w = depth.shape
    area = np.zeros((h, w), bool)
    area[TOP:h - BOTTOM, SIDE:w - SIDE] = True
    natural = 1 - depth if cross else depth
    lo, hi = np.percentile(natural[area], [1, 99.5])
    subject = area & (natural > (lo + hi) / 2)
    x = np.arange(w)[None, :]
    thirds = [area & (x < w // 3), area & (x >= w // 3) & (x < 2 * w // 3), area & (x >= 2 * w // 3)]
    pct = lambda m: float(100 * ok[m].mean()) if m.any() else float("nan")
    return dict(whole=pct(area), subject=pct(subject), thirds=[pct(m) for m in thirds])


def glare(a, b):
    """Mean per-pixel brightness change between two frames (0..255)."""
    lw = np.array([0.299, 0.587, 0.114], np.float32)
    la, lb = (a.astype(np.float32) @ lw)[45:-40], (b.astype(np.float32) @ lw)[45:-40]
    return float(np.abs(la - lb)[1:-1, 1:-1].mean())
