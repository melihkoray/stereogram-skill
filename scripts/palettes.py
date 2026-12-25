"""Row-dependent colour tables.

A palette is defined by two things:
  tone : texture rank (0..1) -> brightness. It fixes how much of the picture is dark or bright.
  rows : image row (0 top .. 1 bottom) -> five colour stops from dark to light.
Colours are mixed in OKLab and then pulled to the brightness the tone curve asks for, so the
brightness order (which carries the hidden image) is never broken.
"""
import re
import numpy as np

B, K = 27, 96
LW = np.array([0.299, 0.587, 0.114])
M1 = np.array([[0.4122214708, 0.5363325363, 0.0514459929], [0.2119034982, 0.6806995451, 0.1073969566],
               [0.0883024619, 0.2817188376, 0.6299787005]])
M2 = np.array([[0.2104542553, 0.7936177850, -0.0040720468], [1.9779984951, -2.4285922050, 0.4505937099],
               [0.0259040371, 0.7827717662, -0.8086757660]])

SD = 0.20       # tone spread (standard deviation of brightness). Frame-to-frame glare grows with it.
TARGET = 54     # glare target: mean per-pixel brightness change between two textures, on 0..255

TONES = {
    "dark": [(0, 0.03), (0.12, 0.09), (0.45, 0.27), (0.72, 0.47), (0.90, 0.72), (0.97, 0.90), (1, 0.98)],
    "medium": [(0, 0.06), (0.10, 0.18), (0.35, 0.40), (0.60, 0.58), (0.85, 0.80), (1, 0.97)],
    "bright": [(0, 0.07), (0.10, 0.20), (0.35, 0.43), (0.60, 0.60), (0.85, 0.81), (1, 0.97)],
}

# name: (tone, rows[, spread])
PALETTES = {
    "synthwave": ("dark", [(0.00, ["#0B0221", "#3B0F73", "#7C3AED", "#C4A1FF", "#F4ECFF"]),
                           (0.34, ["#14021E", "#7A0F5E", "#F43F8E", "#FF9EC6", "#FFEAF4"]),
                           (0.52, ["#1A0612", "#A3243B", "#FF7A2F", "#FFD166", "#FFF8DC"]),
                           (0.70, ["#0F0F23", "#3A0CA3", "#8B5CF6", "#C9B8FF", "#F3EEFF"]),
                           (1.00, ["#03081F", "#0A3F7A", "#00B4D8", "#8DEBFF", "#EFFFFF"])]),
    "sunset": ("medium", [(0.00, ["#12061C", "#4A1259", "#B03A8C", "#F2A7C8", "#FFF1F5"]),
                          (0.35, ["#1A0810", "#7A1E3A", "#E0563F", "#F8B58A", "#FFF4E6"]),
                          (0.65, ["#1C0E06", "#8A4A12", "#E79A2E", "#F8D58C", "#FFF8E1"]),
                          (1.00, ["#1A0A08", "#6E2414", "#C2502A", "#F0A77E", "#FFF1E6"])]),
    "night": ("dark", [(0.00, ["#060818", "#2B1B6B", "#7C3AED", "#C4B5FD", "#F5F0FF"]),
                       (0.30, ["#06101C", "#0D3F5A", "#10B5A0", "#8FF0D0", "#F0FFFA"]),
                       (0.62, ["#07131A", "#0B4A45", "#22C55E", "#B5F5C0", "#F6FFF2"]),
                       (1.00, ["#07091A", "#1E2A78", "#4F6BED", "#B3C5FF", "#F2F5FF"])]),
    "jewel": ("bright", [(0.00, ["#2A0B33", "#8A2F9C", "#D65CD0", "#F5B5EC", "#FFF2FD"]),
                         (0.32, ["#1B0F3D", "#5B2EC0", "#8B5CF6", "#CDB8FB", "#F7F2FF"]),
                         (0.62, ["#1E1F2B", "#5D6072", "#A3A6B8", "#DADCE8", "#FBFBFF"]),
                         (1.00, ["#04262D", "#0C7F8F", "#22CFDB", "#A8F1F4", "#F1FFFF"])], 0.195),
}
DESCRIPTIONS = {
    "synthwave": "navy shadows, violet, magenta, an orange sun band, cyan",
    "sunset": "plum and rose, coral, amber, terracotta",
    "night": "navy shadows, violet, emerald, indigo",
    "jewel": "orchid pink, violet, silver, turquoise",
}
HEX = re.compile(r"#[0-9A-Fa-f]{6}(@(0(\.\d+)?|1(\.0+)?))?")


def _hex(c): return np.array([int(c[i:i + 2], 16) for i in (1, 3, 5)]) / 255.0
def _lin(c): return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
def _srgb(c): return np.where(c <= 0.0031308, c * 12.92, 1.055 * np.clip(c, 0, None) ** (1 / 2.4) - 0.055)
def _oklab(c): return np.cbrt(_lin(c) @ M1.T) @ M2.T
def _rgb(lab): return np.clip(_srgb(((lab @ np.linalg.inv(M2).T) ** 3) @ np.linalg.inv(M1).T), 0, 1)
def _hexstr(c): return "#" + "".join(f"{int(round(float(v) * 255)):02X}" for v in np.clip(c, 0, 1))


def _to_lum(c, level):
    """Pull a colour to the given brightness: scale first, then blend towards white if it clips."""
    y = max(float(c @ LW), 1e-4)
    c2 = np.clip(c * (level / y), 0, 1)
    y2 = float(c2 @ LW)
    if y2 < level - 1e-4:
        c2 = c2 + (1 - c2) * (level - y2) / max(1 - y2, 1e-4)
    return np.clip(c2, 0, 1)


def build(tone, rows, spread=SD):
    q = (np.arange(K) + 0.5) / K
    tq, tl = np.array(TONES[tone]).T
    lum1 = np.interp(q, tq, tl)
    lum1 = np.clip(lum1.mean() + (lum1 - lum1.mean()) * spread / lum1.std(), 0.02, 0.99)
    ys = (np.arange(B) + 0.5) / B
    rpos = np.array([r[0] for r in rows])
    labs = np.stack([np.stack([_oklab(_hex(c)) for c in r[1]]) for r in rows])
    n = labs.shape[1]
    sp = np.linspace(0, 1, n)
    s = (lum1 - lum1[0]) / (lum1[-1] - lum1[0])
    lum = np.tile(lum1, (B, 1))
    rgb = np.zeros((B, K, 3))
    for b, y in enumerate(ys):
        row = np.stack([[np.interp(y, rpos, labs[:, j, c]) for c in range(3)] for j in range(n)])
        for k in range(K):
            lab = np.array([np.interp(s[k], sp, row[:, c]) for c in range(3)])
            rgb[b, k] = _to_lum(_rgb(lab), lum1[k])
    return dict(y=ys.astype(np.float32), lum=lum.astype(np.float32), rgb=rgb.astype(np.float32))


def ramp(c):
    """One colour -> five stops from dark to light, keeping the hue."""
    L, a, b = _oklab(_hex(c))
    chroma, hue = float(np.hypot(a, b)), float(np.arctan2(b, a))
    return [_hexstr(_rgb(np.array([l, chroma * k * np.cos(hue), chroma * k * np.sin(hue)])))
            for l, k in ((0.17, 0.45), (0.40, 0.95), (float(L), 1.0), (0.87, 0.45), (0.975, 0.10))]


def custom_rows(colors):
    """Band colours top to bottom ("#RRGGBB" or "#RRGGBB@0.5" to place a band) -> palette rows."""
    n = len(colors)
    rows = []
    for i, item in enumerate(colors):
        c, _, pos = item.partition("@")
        rows.append((float(pos) if pos else (i / (n - 1) if n > 1 else 0.0), ramp(c)))
    if n == 1:
        rows.append((1.0, rows[0][1]))
    return sorted(rows, key=lambda t: t[0])


def definition(name=None, colors=None, tone="medium"):
    """(tone, rows, own spread) of a named or custom palette."""
    if colors:
        return tone, custom_rows(colors), SD
    spec = PALETTES[name]
    return spec[0], spec[1], (spec[2] if len(spec) > 2 else SD)
