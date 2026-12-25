# Blender scenes

A scene script is a normal Python file with one function:

```python
import math, bpy

def build(kit):
    bpy.ops.mesh.primitive_torus_add(location=(0, 0, 1.6), major_radius=1.2, minor_radius=0.45)
    ring = kit.smooth(bpy.context.object)
    ring.rotation_euler.x = math.radians(75)
    kit.subject(ring)                       # light and dark edges; everything else is depth only

    def animate(t):                         # t = 0 .. 1, once per loop
        ring.rotation_euler.z = 2 * math.pi * t
    return animate                          # return None for a static scene
```

Run it with `stereogram.py make --scene ring.py --video`. The runner (`scripts/blender/run_scene.py`)
supplies the camera, the ground, the light, the materials and the three render passes.
It starts Blender with `--factory-startup --disable-autoexec`.

## Space

| | |
|---|---|
| x | right. Visible from -3.4 to 3.4 |
| z | up. Ground at 0; the picture shows about -0.35 to 3.45 |
| y | away from the viewer. The ground ends at the far plane |
| camera | orthographic, looking 9 degrees down |
| depth | 1 = nearest, 0 = farthest, over 2.5 units. A point at y = 0 on the ground has depth 0.72 |

`kit.y_at(depth, z)` gives the y for a wanted depth at height z. Helpers: `kit.sphere(location, radius,
scale)`, `kit.cylinder(location, radius, height)`, `kit.smooth(obj, subdivide=0)`, `kit.subject(*objs)`.
Any `bpy` mesh code works too.

## What reads well

- **One subject**, big (50 to 65% of the width, about 3.5 to 4.4 units), closed and rounded, centred
  near depth 0.6 to 0.75.
- **Thin parts read badly**: legs, wires, leaves, hair cards. Thicken them or replace them by volumes.
- **World objects large and simple**, few (3 to 6), background depth 0.03 to 0.25.
- Avoid wide horizontal bars in front of the subject, and huge flat surfaces very close to the camera.
- **Seamless loop**: use whole cycles (`sin(2 pi k t)`, whole turns, or a third of a turn for an object
  with 3-fold symmetry). Scrolling scenery must move exactly one repeat length per loop.
- **Calm motion**: one action per loop. 150 frames at 60 fps is 2.5 s; use `--loop 240` for slower.
- Keep the depth mapping fixed. Never normalise depth per frame, it makes the picture pulse.

## Pass files (if you render elsewhere)

1920x1080, 16 bit grayscale PNG, numbered alike:

| File | Content |
|---|---|
| `depth/d_0001.png` | white = near, black = far, same mapping in all frames |
| `shade/h_0001.png`, `shade/empty.png` | grey material + sun, no cast shadows; `empty.png` = scene without the subject |
| `rim/r_0001.png` | subject: `0.02 + 0.96 * abs(normal . view)`; everything else exactly 1 |

Then: `stereogram.py make --depth <folder> --video`. A folder with only `depth/` works too; the picture is
then flat-lit (`--shade 0.5` derives a soft light from the depth).
