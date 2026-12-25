"""Scene template: the Blender monkey head swinging above a floor with a few pillars.
Copy this file, change what build() makes, and keep the contract:  build(kit) -> animate(t)."""
import math
import bpy


def build(kit):
    # subject: one big, closed, rounded volume, about 55% of the picture width, at ground depth 0.72
    bpy.ops.mesh.primitive_monkey_add(location=(0, 0, 1.55))
    head = kit.smooth(bpy.context.object, subdivide=2)
    head.scale = (1.3, 1.3, 1.3)
    kit.subject(head)

    # world: big simple shapes far behind (depth 0.05 .. 0.25); they only appear in the depth pass
    for x, depth, radius, height in ((-2.75, 0.22, 0.30, 2.6), (2.75, 0.18, 0.34, 2.2),
                                     (-1.85, 0.08, 0.20, 3.0), (1.9, 0.06, 0.22, 3.2)):
        kit.cylinder((x, kit.y_at(depth, height / 2), height / 2), radius, height)
    for x, depth, radius in ((-2.3, 0.62, 0.22), (2.35, 0.55, 0.27)):
        kit.sphere((x, kit.y_at(depth, radius), radius * 0.8), radius)

    def animate(t):
        """t runs from 0 to 1 once per loop; use whole cycles of sin/cos so the loop has no seam."""
        a = 2 * math.pi * t
        head.rotation_euler = (0.10 * math.sin(2 * a), 0, 0.60 * math.sin(a))
        head.location.z = 1.55 + 0.07 * math.sin(2 * a)

    return animate
