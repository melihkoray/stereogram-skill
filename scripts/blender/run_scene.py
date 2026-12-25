"""Runs a scene script headlessly and renders the three passes the stereogram engine reads.

  blender -b --factory-startup -P run_scene.py -- --scene my_scene.py --out DIR --loop 150 [--frames 1,16]

The scene script defines  build(kit) -> animate(t)  (t = loop phase in [0, 1)). See
references/scene-contract.md. Output: depth/d_####.png, shade/h_####.png + shade/empty.png,
rim/r_####.png (16 bit grayscale, 1920x1080).
"""
import argparse
import importlib.util
import math
import os
import sys

sys.dont_write_bytecode = True
import bpy
from mathutils import Vector

WIDTH, HEIGHT = 1920, 1080
VIEW_WIDTH = 6.8                       # visible width in Blender units
TILT = math.radians(9)                 # camera looks down
DEPTH_RANGE = 2.5                      # near to far, in units
SUBJECT_DEPTH = 0.72                   # depth of the ground at y = 0 (0 far .. 1 near)
HORIZON_ROW = 895                      # image row where the ground meets the far plane

FORWARD = Vector((0, math.cos(TILT), -math.sin(TILT)))
UP = Vector((0, math.sin(TILT), math.cos(TILT)))
PX = WIDTH / VIEW_WIDTH
Y_FAR = SUBJECT_DEPTH * DEPTH_RANGE / math.cos(TILT)
CENTER_UP = Y_FAR * math.sin(TILT) + (HORIZON_ROW - HEIGHT / 2) / PX
CAMERA = -12 * FORWARD + CENTER_UP * UP
FAR = (Vector((0, Y_FAR, 0)) - CAMERA).dot(FORWARD)
NEAR = FAR - DEPTH_RANGE


class Kit:
    """Helpers handed to the scene script."""

    view_width = VIEW_WIDTH

    def __init__(self, loop):
        self.loop = loop

    def y_at(self, depth, z=0.0):
        """The y position that lands at `depth` (0 far .. 1 near) for a point at height z."""
        return Y_FAR - (depth * DEPTH_RANGE - z * math.sin(TILT)) / math.cos(TILT)

    def subject(self, *objects):
        """Mark objects (and their children) as the subject: they get light and darkened edges."""
        for o in objects:
            o["stereo_subject"] = True
            self.subject(*o.children)

    def smooth(self, obj, subdivide=0):
        for p in obj.data.polygons:
            p.use_smooth = True
        if subdivide:
            m = obj.modifiers.new("Subdivision", "SUBSURF")
            m.levels = m.render_levels = subdivide
        return obj

    def sphere(self, location, radius=1.0, scale=(1, 1, 1)):
        bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=24, radius=radius, location=location)
        bpy.context.object.scale = scale
        return self.smooth(bpy.context.object)

    def cylinder(self, location, radius=0.3, height=2.0):
        bpy.ops.mesh.primitive_cylinder_add(vertices=48, radius=radius, depth=height, location=location)
        o = bpy.context.object
        for p in o.data.polygons:
            p.use_smooth = abs(p.normal.z) < 0.5
        return o


def material(name, build):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    build(m.node_tree)
    return m


def depth_nodes(nt):
    """d = (P - camera) . forward, mapped near = 1, far = 0 (the same for every frame)."""
    nt.nodes.clear()
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    dot = nt.nodes.new("ShaderNodeVectorMath")
    dot.operation = "DOT_PRODUCT"
    dot.inputs[1].default_value = tuple(FORWARD)
    sub = nt.nodes.new("ShaderNodeMath")
    sub.operation = "SUBTRACT"
    sub.inputs[1].default_value = CAMERA.dot(FORWARD)
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.inputs["From Min"].default_value = NEAR
    mr.inputs["From Max"].default_value = FAR
    mr.inputs["To Min"].default_value = 1.0
    mr.inputs["To Max"].default_value = 0.0
    mr.clamp = True
    em = nt.nodes.new("ShaderNodeEmission")
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(geo.outputs["Position"], dot.inputs[0])
    nt.links.new(dot.outputs["Value"], sub.inputs[0])
    nt.links.new(sub.outputs["Value"], mr.inputs["Value"])
    nt.links.new(mr.outputs["Result"], em.inputs["Strength"])
    nt.links.new(em.outputs["Emission"], out.inputs["Surface"])


def shade_nodes(nt):
    b = nt.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = (0.8, 0.8, 0.8, 1)
    b.inputs["Roughness"].default_value = 0.55


def rim_nodes(nt):
    """Subject: 0.02 + 0.96 |N.V| (dark at the edges). Everything else: exactly 1 (also the mask)."""
    nt.nodes.clear()
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    dot = nt.nodes.new("ShaderNodeVectorMath")
    dot.operation = "DOT_PRODUCT"
    dot.inputs[1].default_value = tuple(-FORWARD)
    ab = nt.nodes.new("ShaderNodeMath")
    ab.operation = "ABSOLUTE"
    ma = nt.nodes.new("ShaderNodeMath")
    ma.operation = "MULTIPLY_ADD"
    ma.inputs[1].default_value = 0.96
    ma.inputs[2].default_value = 0.02
    info = nt.nodes.new("ShaderNodeObjectInfo")
    mx = nt.nodes.new("ShaderNodeMath")
    mx.operation = "MAXIMUM"
    em = nt.nodes.new("ShaderNodeEmission")
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(geo.outputs["Normal"], dot.inputs[0])
    nt.links.new(dot.outputs["Value"], ab.inputs[0])
    nt.links.new(ab.outputs["Value"], ma.inputs[0])
    nt.links.new(ma.outputs["Value"], mx.inputs[0])
    nt.links.new(info.outputs["Object Index"], mx.inputs[1])
    nt.links.new(mx.outputs["Value"], em.inputs["Strength"])
    nt.links.new(em.outputs["Emission"], out.inputs["Surface"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scene", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--loop", type=int, default=150)
    ap.add_argument("--frames", default="")
    a = ap.parse_args(sys.argv[sys.argv.index("--") + 1:])

    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.resolution_x, sc.render.resolution_y = WIDTH, HEIGHT
    sc.render.resolution_percentage = 100

    bpy.ops.mesh.primitive_plane_add(size=1, location=(0, (Y_FAR - 6) / 2, 0))
    ground = bpy.context.object
    ground.scale = (80, Y_FAR + 6, 1)                  # y from -6 to the far plane

    spec = importlib.util.spec_from_file_location("stereo_scene", a.scene)
    scene = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(scene)
    animate = scene.build(Kit(a.loop))

    for o in bpy.data.objects:
        if o.type in ("MESH", "CURVE", "SURFACE", "META", "FONT") and not o.get("stereo_subject"):
            o.pass_index = 1                           # world: depth only
    if not any(o.get("stereo_subject") for o in bpy.data.objects):
        print("warning: no object was marked with kit.subject(...); the picture will have no light")

    cam = bpy.data.cameras.new("Camera")
    cam.type = "ORTHO"
    cam.ortho_scale = VIEW_WIDTH
    cam.clip_start, cam.clip_end = 0.1, 100
    camera = bpy.data.objects.new("Camera", cam)
    sc.collection.objects.link(camera)
    camera.location = CAMERA
    camera.rotation_euler = (math.pi / 2 - TILT, 0, 0)
    sc.camera = camera

    sun_data = bpy.data.lights.new("Sun", "SUN")
    sun_data.energy, sun_data.angle, sun_data.use_shadow = 1.0, math.radians(4), False
    sun = bpy.data.objects.new("Sun", sun_data)
    sc.collection.objects.link(sun)
    sun.rotation_euler = (math.radians(40), math.radians(-35), math.radians(-25))

    for engine in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
        try:
            sc.render.engine = engine
            break
        except TypeError:
            continue
    try:
        sc.eevee.taa_render_samples = 32
    except AttributeError:
        pass
    for transform in ("Raw", "Standard"):
        try:
            sc.view_settings.view_transform = transform
            break
        except TypeError:
            continue
    sc.view_settings.look = "None"
    img = sc.render.image_settings
    img.file_format, img.color_mode, img.color_depth = "PNG", "BW", "16"

    world = bpy.data.worlds.new("World")
    sc.world = world
    world.use_nodes = True
    background = world.node_tree.nodes.get("Background")
    layer = sc.view_layers[0]
    passes = {"depth": ("d", material("Depth", depth_nodes), (0, 0, 0, 1), 0.0, True),
              "shade": ("h", material("Shade", shade_nodes), (1, 1, 1, 1), 0.5, False),
              "rim": ("r", material("Rim", rim_nodes), (1, 1, 1, 1), 1.0, True)}

    frames = [int(x) for x in a.frames.split(",") if x] or list(range(1, a.loop + 1))
    out = os.path.abspath(a.out)

    def render(path):
        sc.render.filepath = path
        bpy.ops.render.render(write_still=True)

    for name, (prefix, mat, color, strength, sun_off) in passes.items():
        layer.material_override = mat
        background.inputs["Color"].default_value = color
        background.inputs["Strength"].default_value = strength
        sun.hide_render = sun_off
        os.makedirs(os.path.join(out, name), exist_ok=True)
        for i in frames:
            if animate:
                animate((i - 1) / a.loop)
            bpy.context.view_layer.update()
            render(os.path.join(out, name, f"{prefix}_{i:04d}.png"))
        if name == "shade":                            # the same scene without the subject
            hidden = [o for o in bpy.data.objects if o.get("stereo_subject") and not o.hide_render]
            for o in hidden:
                o.hide_render = True
            render(os.path.join(out, name, "empty.png"))
            for o in hidden:
                o.hide_render = False
    print("rendered", len(frames), "frame(s) to", out)


main()
