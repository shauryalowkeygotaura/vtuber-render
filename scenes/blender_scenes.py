"""Blender b-roll, built in code:  blender -b --factory-startup -P scenes/blender_scenes.py -- zero|dive <out folder> [still frame]
zero = gold "$0" under falling coins (1080x1920, 72 frames); dive = a deep-sea sub going down (1600x900, 150 frames)."""
import math
import random
import sys

import bpy

args = sys.argv[sys.argv.index("--") + 1:]
kind, out = args[0], args[1]
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.engine = "BLENDER_EEVEE_NEXT"
sc.eevee.taa_render_samples = 32
sc.render.fps = 30
sc.render.image_settings.file_format = "JPEG"
sc.render.image_settings.quality = 95
sc.view_settings.view_transform = "AgX"
sc.view_settings.look = "AgX - Punchy"
world = bpy.data.worlds.new("w"); sc.world = world; world.use_nodes = True
bg = world.node_tree.nodes["Background"]
rnd = random.Random(4)


def mat(name, color, metal=0.0, rough=0.4, emit=None, power=0.0):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Metallic"].default_value = metal
    b.inputs["Roughness"].default_value = rough
    if emit:
        b.inputs["Emission Color"].default_value = (*emit, 1)
        b.inputs["Emission Strength"].default_value = power
    return m


def area(loc, size, power, color=(1, 1, 1), target=(0, 0, 0)):
    d = bpy.data.lights.new("a", "AREA"); d.size = size; d.energy = power; d.color = color
    o = bpy.data.objects.new("a", d); sc.collection.objects.link(o); o.location = loc
    from mathutils import Vector
    o.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    return o


def camera(loc, target, lens):
    from mathutils import Vector
    c = bpy.data.cameras.new("c"); c.lens = lens; o = bpy.data.objects.new("c", c); sc.collection.objects.link(o)
    o.location = loc; o.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler(); sc.camera = o
    return o


def key(o, path, rows, interp="BEZIER"):
    for f, v in rows:
        setattr(o, path, v); o.keyframe_insert(path, frame=f)
    for fc in o.animation_data.action.fcurves:
        for k in fc.keyframe_points:
            k.interpolation = interp


if kind == "zero":
    sc.render.resolution_x, sc.render.resolution_y, sc.frame_end = 1080, 1920, 72
    # A striped studio sky, only seen in the gold's reflections: the backdrop fills the view.
    nt = world.node_tree; tc, wv, cr = (nt.nodes.new(n) for n in ("ShaderNodeTexCoord", "ShaderNodeTexWave", "ShaderNodeValToRGB"))
    wv.bands_direction = "Z"; wv.inputs["Scale"].default_value = 0.55; wv.inputs["Distortion"].default_value = 2.5
    cr.color_ramp.elements[0].position, cr.color_ramp.elements[0].color = 0.25, (0.03, 0.03, 0.05, 1)
    cr.color_ramp.elements[1].position, cr.color_ramp.elements[1].color = 0.8, (2.2, 1.9, 1.5, 1)
    nt.links.new(tc.outputs["Generated"], wv.inputs["Vector"]); nt.links.new(wv.outputs["Fac"], cr.inputs[0]); nt.links.new(cr.outputs[0], bg.inputs[0])
    gold = mat("gold", (1.0, 0.62, 0.12), 1.0, 0.16)
    t = bpy.data.curves.new("t", "FONT"); t.body = "$0"; t.extrude = 0.28; t.bevel_depth = 0.05; t.bevel_resolution = 5
    t.align_x = "CENTER"; t.align_y = "CENTER"; t.size = 3.6; t.font = bpy.data.fonts.load("C:/Windows/Fonts/ariblk.ttf")
    o = bpy.data.objects.new("t", t); sc.collection.objects.link(o); o.data.materials.append(gold)
    key(o, "rotation_euler", [(1, (math.radians(90), 0, math.radians(-200))), (16, (math.radians(90), 0, math.radians(14))), (22, (math.radians(90), 0, math.radians(-4))), (72, (math.radians(90), 0, math.radians(20)))])
    key(o, "scale", [(1, (0.05,) * 3), (12, (1.15,) * 3), (17, (1, 1, 1)), (72, (1.06,) * 3)])
    o.location = (0, 0, 2.5)
    bpy.ops.mesh.primitive_cylinder_add(radius=0.34, depth=0.08, vertices=48); coin = bpy.context.object
    coin.data.materials.append(gold); coin.location = (0, 0, -50)
    mod = coin.modifiers.new("b", "BEVEL"); mod.width = 0.02; mod.segments = 3
    for i in range(46):
        c = coin.copy(); sc.collection.objects.link(c); x, y = rnd.uniform(-3.4, 3.4), rnd.uniform(-1.2, 4); s = rnd.randint(-20, 46)
        z0, z1 = 9, -6
        key(c, "location", [(s, (x, y, z0)), (s + rnd.randint(30, 44), (x + rnd.uniform(-.4, .4), y, z1))], "LINEAR")
        key(c, "rotation_euler", [(s, (rnd.uniform(0, 6), 0, 0)), (s + 40, (rnd.uniform(6, 14), rnd.uniform(2, 9), 3))], "LINEAR")
    back = mat("back", (0.02, 0.035, 0.10), 0, 0.6)
    bpy.ops.mesh.primitive_plane_add(size=60, location=(0, 9, 0), rotation=(math.radians(90), 0, 0)); bpy.context.object.data.materials.append(back)
    area((-5, -6, 8), 5, 900, (1, .93, .8), (0, 0, 2.5)); area((6, -3, 4), 3, 900, (.35, .6, 1), (0, 0, 2.5)); area((2, -9, -5), 5, 700, (1, .6, .3), (0, 0, 0))
    camera((0, -15.5, 0.3), (0, 0, 0.3), 38)
else:
    sc.render.resolution_x, sc.render.resolution_y, sc.frame_end = 1600, 900, 150
    bg.inputs[0].default_value = (0.003, 0.018, 0.04, 1)
    sc.eevee.volumetric_tile_size = "4"; sc.eevee.volumetric_samples = 64; sc.eevee.taa_render_samples = 12
    white, dark, ti = mat("w", (.82, .86, .9), .1, .35), mat("d", (.03, .035, .04), .2, .45), mat("ti", (.5, .52, .55), 1, .3)
    glow = mat("g", (1, 1, 1), 0, .3, (1, .9, .65), 30)
    sub = bpy.data.objects.new("sub", None); sc.collection.objects.link(sub)
    def add(m):
        o = bpy.context.object; o.data.materials.append(m); o.parent = sub
        for p in o.data.polygons: p.use_smooth = True
        return o
    R = (0, math.radians(90), 0)
    bpy.ops.mesh.primitive_cylinder_add(radius=.84, depth=2.6, vertices=64, rotation=R); add(dark)
    for x in (-1.3, 1.3):
        bpy.ops.mesh.primitive_uv_sphere_add(radius=.86, segments=64, ring_count=32, location=(x, 0, 0)); add(ti)
        bpy.ops.mesh.primitive_torus_add(major_radius=.87, minor_radius=.07, location=(x, 0, 0), rotation=R, major_segments=64); add(ti)
    bpy.ops.mesh.primitive_cylinder_add(radius=.27, depth=.1, location=(2.13, 0, 0), rotation=R); add(glow)
    bpy.ops.mesh.primitive_cone_add(radius1=.8, radius2=.15, depth=1.5, vertices=48, location=(-2.35, 0, .15), rotation=(0, math.radians(-90), 0)); add(white)
    for y in (-.7, .7):
        bpy.ops.mesh.primitive_cylinder_add(radius=.07, depth=3.6, location=(0, y, -1.15), rotation=R); add(white)
        for x in (-1, 1):
            bpy.ops.mesh.primitive_cylinder_add(radius=.05, depth=.5, location=(x, y, -.95)); add(white)
        bpy.ops.mesh.primitive_uv_sphere_add(radius=.1, location=(1.85, y, -.75)); add(glow)
        sp = bpy.data.lights.new("s", "SPOT"); sp.energy = 9000; sp.spot_size = math.radians(34); sp.spot_blend = .5; sp.color = (1, .93, .78)
        so = bpy.data.objects.new("s", sp); sc.collection.objects.link(so); so.parent = sub; so.location = (2, y, -.75); so.rotation_euler = (0, math.radians(-72), 0)
    sub.rotation_euler = (0, math.radians(9), math.radians(-28))
    key(sub, "location", [(1, (-1.0, 0, 3.1)), (150, (1.2, -.6, -1.9))], "LINEAR")
    bpy.ops.mesh.primitive_cube_add(size=60); v = bpy.context.object; m = bpy.data.materials.new("v"); m.use_nodes = True; n = m.node_tree; n.nodes.clear()
    vo = n.nodes.new("ShaderNodeVolumePrincipled"); vo.inputs["Color"].default_value = (.12, .5, .75, 1); vo.inputs["Density"].default_value = .035; vo.inputs["Anisotropy"].default_value = .5
    n.links.new(vo.outputs[0], n.nodes.new("ShaderNodeOutputMaterial").inputs["Volume"]); v.data.materials.append(m)
    speck = mat("sp", (.8, .9, 1), 0, .5, (.6, .8, 1), 1.2)
    bpy.ops.mesh.primitive_ico_sphere_add(radius=.014, subdivisions=3, location=(0, 0, -90)); s0 = bpy.context.object; s0.data.materials.append(speck)
    for i in range(420):
        s = s0.copy(); sc.collection.objects.link(s); p = (rnd.uniform(-9, 9), rnd.uniform(-6, 9), rnd.uniform(-7, 5)); k = rnd.uniform(.6, 2); s.scale = (k,) * 3
        key(s, "location", [(1, p), (150, (p[0] + .3, p[1], p[2] + 1.1))], "LINEAR")
    area((-3, 3, 12), 9, 2600, (.25, .65, 1)); area((4, -8, 4), 6, 900, (.4, .7, 1))
    cam = camera((.6, -10.5, .5), (0, 0, 0), 36); key(cam, "location", [(1, (.6, -10.5, .5)), (150, (.2, -8.6, -.4))], "LINEAR")

sc.render.filepath = out.rstrip("/\\") + "/f_"
if len(args) > 2:
    sc.frame_set(int(args[2])); sc.render.filepath += "still"; bpy.ops.render.render(write_still=True)
else:
    bpy.ops.render.render(animation=True)
