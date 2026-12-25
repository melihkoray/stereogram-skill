# New colours and new textures

## Colours

Usually enough for a new theme. No code needed:

```bash
python3 stereogram.py make --demo knot --colors "#0F766E,#C2703D,#6D2E5B" --tone medium
```

Colours are bands from top to bottom (`#RRGGBB@0.52` places one: 0 = top, 1 = bottom). Each becomes a
dark-to-light ramp. `--tone dark|medium|bright` picks the overall brightness. Glare is tuned on first use.

To keep a palette, add it to `PALETTES` in `scripts/palettes.py`: a tone name plus rows of
`(position, [five hex colours, dark to light])`. Very pale, low-contrast palettes make the light on the
subject show in the flat picture; lower `--shade` if that happens.

## Textures

A texture is one function in its own file (or in `scripts/textures.py`):

```python
import numpy as np

def make(h, w, seed):                       # h = 1080, w = 228 (one repeat)
    rng = np.random.default_rng(seed)
    a = rng.random((h, w))
    a = (a + np.roll(a, 1, 1) + np.roll(a, 1, 0)) / 3      # np.roll keeps it periodic
    order = np.argsort(a.ravel(), kind="stable")           # value -> rank
    u = np.empty(h * w, np.float32)
    u[order] = (np.arange(h * w) + 0.5) / (h * w)
    return u.reshape(h, w)
```

`python3 stereogram.py make --demo knot --style mytex.py`

Rules (each one costs decode accuracy or comfort when broken):

- **Horizontal detail**: the eyes match features left to right. Vertical edges help, horizontal stripes
  carry nothing.
- **No big blotches**: every frame has new noise, so large patches flash. Remove the local mean.
- **No regular grid** and no motif spaced evenly: the pattern then repeats inside one period and the
  eyes can lock onto the wrong depth. Scatter randomly with a minimum distance.
- **Flat histogram**: return ranks, not raw values.
- **Periodic in x** with period `w`, and the same output for the same seed.

Then run a still and read the decode check (93% or more), and a short video to judge the flicker.
