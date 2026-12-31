"""build_scene.py - 'The Runaway Heart' (3D Animated Love Story Short, 9:16, 20s @ 24fps)

Blender 4.0.2 EEVEE headless pipeline:
  xvfb-run -a -s "-screen 0 540x960x24" blender --background --python build_scene.py -- --benchmark
  xvfb-run -a -s "-screen 0 540x960x24" blender --background --python build_scene.py -- --stills 1,45,120,205,295,390,460
  xvfb-run -a -s "-screen 0 540x960x24" blender --background --python build_scene.py -- --range 1,240
"""
import math
import os
import random
import sys
import time
import bmesh
import bpy
from mathutils import Vector, Euler

ROOT = "/home/antigravity/projects/runaway_heart_3d"
GLB_PATH = os.path.join(ROOT, "assets", "park_scene.glb")
RENDERS_DIR = os.path.join(ROOT, "renders")
FPS = 24
TOTAL_FRAMES = 480  # 20.0s exact
RES_X, RES_Y = 540, 960
SAMPLES = 4


def parse_args():
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1:]
    else:
        argv = []
    mode = "benchmark"
    values = None
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--benchmark":
            mode = "benchmark"
        elif a == "--stills" and i + 1 < len(argv):
            mode = "stills"
            values = [int(x) for x in argv[i + 1].split(",")]
            i += 1
        elif a == "--range" and i + 1 < len(argv):
            mode = "range"
            p = argv[i + 1].split(",")
            values = (int(p[0]), int(p[1]))
            i += 1
        elif a.startswith("--range="):
            mode = "range"
            p = a.split("=", 1)[1].split(",")
            values = (int(p[0]), int(p[1]))
        elif a.startswith("--stills="):
            mode = "stills"
            values = [int(x) for x in a.split("=", 1)[1].split(",")]
        i += 1
    return mode, values


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def world_center(obj):
    pts = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
    return sum(pts, Vector((0, 0, 0))) / 8.0


def set_smooth(obj):
    mesh = obj.data
    if hasattr(mesh, "polygons"):
        for p in mesh.polygons:
            p.use_smooth = True


def make_principled(name, color, roughness=0.4, metallic=0.0, emission=None, emission_strength=0.0,
                    coat=0.0, coat_roughness=0.1, alpha=1.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = coat
        bsdf.inputs["Coat Roughness"].default_value = coat_roughness
    if emission is not None and emission_strength > 0.0:
        bsdf.inputs["Emission Color"].default_value = (*emission, 1.0)
        bsdf.inputs["Emission Strength"].default_value = emission_strength
    if alpha < 1.0:
        bsdf.inputs["Alpha"].default_value = alpha
        mat.blend_method = "BLEND"
        mat.shadow_method = "NONE"
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def make_glass_mat(name, tint=(1.0, 0.90, 0.68)):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    trans = nt.nodes.new("ShaderNodeBsdfTransparent")
    trans.inputs["Color"].default_value = (*tint, 1.0)
    glossy = nt.nodes.new("ShaderNodeBsdfGlossy")
    glossy.inputs["Color"].default_value = (1.0, 0.95, 0.85, 1.0)
    glossy.inputs["Roughness"].default_value = 0.08
    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.25
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(lw.outputs["Fresnel"], mix.inputs["Fac"])
    nt.links.new(trans.outputs["BSDF"], mix.inputs[1])
    nt.links.new(glossy.outputs["BSDF"], mix.inputs[2])
    nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])
    mat.blend_method = "BLEND"
    mat.shadow_method = "NONE"
    return mat


def make_wet_ground_mat():
    mat = bpy.data.materials.new("wet_cobbles")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    tex_coord = nt.nodes.new("ShaderNodeTexCoord")

    # Puddle variation
    noise_puddle = nt.nodes.new("ShaderNodeTexNoise")
    noise_puddle.inputs["Scale"].default_value = 2.6
    noise_puddle.inputs["Detail"].default_value = 6.0
    noise_puddle.inputs["Roughness"].default_value = 0.55

    ramp_r = nt.nodes.new("ShaderNodeValToRGB")
    ramp_r.color_ramp.elements[0].position = 0.36
    ramp_r.color_ramp.elements[0].color = (0.05, 0.05, 0.05, 1.0)  # mirror puddle
    ramp_r.color_ramp.elements[1].position = 0.64
    ramp_r.color_ramp.elements[1].color = (0.48, 0.48, 0.48, 1.0)  # damp stone

    # Subtle cobble tile pattern (silky wet reflections)
    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.feature = "DISTANCE_TO_EDGE"
    vor.inputs["Scale"].default_value = 18.0
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.055
    bump.inputs["Distance"].default_value = 0.008

    # Color modulation
    ramp_c = nt.nodes.new("ShaderNodeValToRGB")
    ramp_c.color_ramp.elements[0].position = 0.35
    ramp_c.color_ramp.elements[0].color = (0.032, 0.042, 0.068, 1.0)
    ramp_c.color_ramp.elements[1].position = 0.70
    ramp_c.color_ramp.elements[1].color = (0.075, 0.088, 0.125, 1.0)

    bsdf.inputs["Specular IOR Level"].default_value = 0.65
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = 0.55
        bsdf.inputs["Coat Roughness"].default_value = 0.08

    nt.links.new(tex_coord.outputs["Object"], noise_puddle.inputs["Vector"])
    nt.links.new(tex_coord.outputs["Object"], vor.inputs["Vector"])
    nt.links.new(noise_puddle.outputs["Fac"], ramp_r.inputs["Fac"])
    nt.links.new(noise_puddle.outputs["Fac"], ramp_c.inputs["Fac"])
    nt.links.new(ramp_c.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(ramp_r.outputs["Color"], bsdf.inputs["Roughness"])
    nt.links.new(vor.outputs["Distance"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def make_sky_backdrop():
    # Curved distant backdrop with rich twilight gradient (no horizon harsh seam)
    bm = bmesh.new()
    segs_x, segs_z = 24, 14
    radius = 12.0
    for iz in range(segs_z + 1):
        z = -1.0 + (iz / segs_z) * 14.0
        for ix in range(segs_x + 1):
            ang = math.radians(-85.0 + (ix / segs_x) * 170.0)
            x = radius * math.sin(ang)
            y = radius * math.cos(ang) + 2.0
            bm.verts.new((x, y, z))
    bm.verts.ensure_lookup_table()
    for iz in range(segs_z):
        for ix in range(segs_x):
            a = iz * (segs_x + 1) + ix
            b = a + 1
            c = a + (segs_x + 1) + 1
            d = a + (segs_x + 1)
            bm.faces.new((bm.verts[a], bm.verts[b], bm.verts[c], bm.verts[d]))
    mesh = bpy.data.meshes.new("sky_dome")
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new("sky_dome", mesh)
    bpy.context.scene.collection.objects.link(obj)
    set_smooth(obj)
    obj.visible_shadow = False

    mat = bpy.data.materials.new("twilight_sky")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    emit = nt.nodes.new("ShaderNodeEmission")
    emit.inputs["Strength"].default_value = 1.0
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.inputs["From Min"].default_value = -0.5
    mr.inputs["From Max"].default_value = 8.8
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = (0.045, 0.032, 0.075, 1.0)  # subtle rose-indigo mist
    e1 = ramp.color_ramp.elements.new(0.28)
    e1.color = (0.115, 0.068, 0.145, 1.0)  # romantic plum-dusk glow at horizon
    e2 = ramp.color_ramp.elements.new(0.58)
    e2.color = (0.025, 0.048, 0.115, 1.0)  # twilight royal blue
    ramp.color_ramp.elements[-1].position = 1.0
    ramp.color_ramp.elements[-1].color = (0.008, 0.015, 0.042, 1.0)  # deep night zenith

    nt.links.new(tc.outputs["Object"], sep.inputs["Vector"])
    nt.links.new(sep.outputs["Z"], mr.inputs["Value"])
    nt.links.new(mr.outputs["Result"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], emit.inputs["Color"])
    nt.links.new(emit.outputs["Emission"], out.inputs["Surface"])
    obj.data.materials.append(mat)
    return obj


def make_heart_mesh(name, scale=0.14, u_segs=36, v_segs=18):
    """Smooth, plump, glossy 3D parametric heart centered at local origin."""
    bm = bmesh.new()
    # Parametric outline in X-Z plane, puffed cleanly in +/-Y with rounded bevel profile
    rings = []
    for iv in range(1, v_segs):
        phi = (iv / v_segs) * math.pi  # 0 (front tip) -> pi (back tip)
        sin_p = math.sin(phi)
        cos_p = math.cos(phi)
        # Plump heart pillow curve
        rad = sin_p ** 0.72
        y = cos_p * 0.48 * scale
        ring = []
        for iu in range(u_segs):
            t = (iu / u_segs) * 2.0 * math.pi
            hx = 16.0 * (math.sin(t) ** 3)
            hz = (13.0 * math.cos(t) - 5.0 * math.cos(2 * t)
                  - 2.0 * math.cos(3 * t) - math.cos(4 * t))
            x = (hx / 16.0) * scale * rad
            z = ((hz + 1.8) / 16.0) * scale * rad
            ring.append(bm.verts.new((x, y, z)))
        rings.append(ring)

    front_v = bm.verts.new((0.0, 0.48 * scale, 0.0))
    back_v = bm.verts.new((0.0, -0.48 * scale, 0.0))

    # Connect front cap
    r0 = rings[0]
    for iu in range(u_segs):
        inext = (iu + 1) % u_segs
        bm.faces.new((front_v, r0[inext], r0[iu]))
    # Connect middle quads
    for ir in range(len(rings) - 1):
        ra = rings[ir]
        rb = rings[ir + 1]
        for iu in range(u_segs):
            inext = (iu + 1) % u_segs
            bm.faces.new((ra[iu], ra[inext], rb[inext], rb[iu]))
    # Connect back cap
    rl = rings[-1]
    for iu in range(u_segs):
        inext = (iu + 1) % u_segs
        bm.faces.new((back_v, rl[iu], rl[inext]))

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    set_smooth(obj)
    obj.visible_shadow = False
    return obj


def make_sphere(name, radius, loc, mat, segs=24, rings=16, parent=None, scale=(1, 1, 1), shadow=True):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=segs, ring_count=rings, radius=radius, location=(0, 0, 0))
    obj = bpy.context.active_object
    obj.name = name
    obj.scale = scale
    set_smooth(obj)
    obj.data.materials.append(mat)
    obj.visible_shadow = shadow
    if parent is not None:
        obj.parent = parent
    obj.location = loc
    return obj


def make_cylinder(name, r1, r2, depth, loc, mat, segs=20, parent=None, rot=(0, 0, 0)):
    bpy.ops.mesh.primitive_cone_add(vertices=segs, radius1=r1, radius2=r2, depth=depth, location=(0, 0, 0))
    obj = bpy.context.active_object
    obj.name = name
    set_smooth(obj)
    obj.data.materials.append(mat)
    if parent is not None:
        obj.parent = parent
    obj.location = loc
    obj.rotation_euler = rot
    return obj


def make_torus(name, major_r, minor_r, loc, mat, parent=None, rot=(0, 0, 0), scale=(1, 1, 1)):
    bpy.ops.mesh.primitive_torus_add(
        major_segments=28, minor_segments=14,
        major_radius=major_r, minor_radius=minor_r, location=(0, 0, 0)
    )
    obj = bpy.context.active_object
    obj.name = name
    obj.scale = scale
    set_smooth(obj)
    obj.data.materials.append(mat)
    if parent is not None:
        obj.parent = parent
    obj.location = loc
    obj.rotation_euler = rot
    return obj


def create_figurine(name, base_loc, coat_color, scarf_color, hair_color, is_girl=False):
    """Charming Pixar-maquette / vinyl-toy seated character built cleanly with smooth spheres/cones."""
    root = bpy.data.objects.new(name, None)
    root.empty_display_size = 0.2
    root.location = base_loc
    bpy.context.scene.collection.objects.link(root)

    coat_mat = make_principled(f"{name}_coat", coat_color, roughness=0.52, coat=0.12)
    scarf_mat = make_principled(f"{name}_scarf", scarf_color, roughness=0.68)
    skin_mat = make_principled(f"{name}_skin", (0.94, 0.78, 0.68), roughness=0.45, coat=0.08)
    blush_mat = make_principled(f"{name}_blush", (0.95, 0.48, 0.48), roughness=0.60,
                                emission=(0.95, 0.35, 0.40), emission_strength=0.15)
    hair_mat = make_principled(f"{name}_hair", hair_color, roughness=0.38, coat=0.22)
    eye_mat = make_principled(f"{name}_eye", (0.04, 0.04, 0.06), roughness=0.05, coat=1.0)
    catch_mat = make_principled(f"{name}_catch", (1.0, 1.0, 1.0), roughness=0.0,
                                emission=(1.0, 1.0, 1.0), emission_strength=3.5)
    shoe_mat = make_principled(f"{name}_shoe", (0.14, 0.10, 0.08), roughness=0.35, coat=0.3)

    # Torso / Coat (gentle bell/teardrop silhouette)
    if is_girl:
        make_cylinder(f"{name}_torso", 0.175, 0.095, 0.36, (0, 0.0, 0.18), coat_mat, segs=28, parent=root)
        make_sphere(f"{name}_skirt_base", 0.172, (0, 0.0, 0.04), coat_mat, scale=(1.0, 0.92, 0.42), parent=root)
    else:
        make_cylinder(f"{name}_torso", 0.155, 0.112, 0.37, (0, 0.0, 0.185), coat_mat, segs=28, parent=root)
        make_sphere(f"{name}_hip", 0.152, (0, 0.0, 0.045), coat_mat, scale=(1.0, 0.94, 0.45), parent=root)

    # Shoulders cap
    make_sphere(f"{name}_shoulders", 0.125, (0, 0.0, 0.34), coat_mat, scale=(1.12, 0.85, 0.55), parent=root)

    # Cozy Scarf ring around neck + small scarf tail
    make_torus(f"{name}_scarf", 0.108, 0.036, (0, -0.005, 0.39), scarf_mat, parent=root, scale=(1.06, 1.02, 0.95))
    tail_x = 0.065 if not is_girl else -0.065
    make_sphere(f"{name}_scarf_tail", 0.032, (tail_x, -0.115, 0.31), scarf_mat,
                scale=(0.85, 0.45, 2.4), parent=root)

    # Seated legs dangling gently forward over the bench seat edge (-Y) with smooth knee caps
    for sx in (-0.068, 0.068):
        make_cylinder(f"{name}_thigh_{sx:.2f}", 0.046, 0.043, 0.18, (sx, -0.105, 0.038),
                      coat_mat, segs=18, parent=root, rot=(math.radians(90), 0, 0))
        make_sphere(f"{name}_knee_{sx:.2f}", 0.044, (sx, -0.195, 0.036), coat_mat,
                    segs=14, rings=10, parent=root)
        make_cylinder(f"{name}_shin_{sx:.2f}", 0.035, 0.041, 0.22, (sx, -0.205, -0.072),
                      coat_mat, segs=18, parent=root, rot=(math.radians(-6), 0, 0))
        make_sphere(f"{name}_shoe_{sx:.2f}", 0.042, (sx, -0.232, -0.185), shoe_mat,
                    scale=(0.95, 1.38, 0.68), parent=root)

    # Arms (shoulder spheres + correctly oriented downward-forward arms pivoting from shoulder!)
    arm_l = bpy.data.objects.new(f"{name}_arm_l_piv", None)
    arm_l.parent = root
    arm_l.location = (-0.125, -0.005, 0.325)
    bpy.context.scene.collection.objects.link(arm_l)
    make_sphere(f"{name}_shoulder_l", 0.042, (0.0, 0.0, 0.0), coat_mat, segs=14, rings=10, parent=arm_l)
    make_cylinder(f"{name}_arm_l_mesh", 0.031, 0.039, 0.20, (-0.012, -0.042, -0.092),
                  coat_mat, segs=16, parent=arm_l, rot=(math.radians(-24), math.radians(-8), 0))
    make_sphere(f"{name}_hand_l", 0.032, (-0.022, -0.086, -0.185), skin_mat, parent=arm_l)

    arm_r = bpy.data.objects.new(f"{name}_arm_r_piv", None)
    arm_r.parent = root
    arm_r.location = (0.125, -0.005, 0.325)
    bpy.context.scene.collection.objects.link(arm_r)
    make_sphere(f"{name}_shoulder_r", 0.042, (0.0, 0.0, 0.0), coat_mat, segs=14, rings=10, parent=arm_r)
    make_cylinder(f"{name}_arm_r_mesh", 0.031, 0.039, 0.20, (0.012, -0.042, -0.092),
                  coat_mat, segs=16, parent=arm_r, rot=(math.radians(-24), math.radians(8), 0))
    make_sphere(f"{name}_hand_r", 0.032, (0.022, -0.086, -0.185), skin_mat, parent=arm_r)

    # Head pivot (for expressive shy turns & tilts!)
    head_piv = bpy.data.objects.new(f"{name}_head_piv", None)
    head_piv.parent = root
    head_piv.location = (0, 0, 0.42)
    bpy.context.scene.collection.objects.link(head_piv)

    make_sphere(f"{name}_head", 0.145, (0, 0, 0.13), skin_mat, segs=32, rings=24,
                scale=(1.02, 0.96, 0.98), parent=head_piv)

    # Hair silhouette
    make_sphere(f"{name}_hair_cap", 0.152, (0, 0.015, 0.165), hair_mat, segs=28, rings=20,
                scale=(1.04, 1.01, 0.88), parent=head_piv)
    if is_girl:
        # Soft side bob curls + warm gold hairclip
        make_sphere(f"{name}_bob_l", 0.072, (-0.125, 0.02, 0.085), hair_mat,
                    scale=(0.68, 0.95, 1.45), parent=head_piv)
        make_sphere(f"{name}_bob_r", 0.072, (0.125, 0.02, 0.085), hair_mat,
                    scale=(0.68, 0.95, 1.45), parent=head_piv)
        make_sphere(f"{name}_bob_back", 0.132, (0, 0.08, 0.08), hair_mat,
                    scale=(1.02, 0.65, 1.08), parent=head_piv)
        clip_mat = make_principled("girl_clip", (1.0, 0.78, 0.36), roughness=0.2, metallic=0.9,
                                   emission=(1.0, 0.72, 0.30), emission_strength=0.6)
        make_sphere(f"{name}_hairclip", 0.020, (-0.095, -0.105, 0.19), clip_mat,
                    scale=(1.5, 0.55, 0.65), parent=head_piv)
    else:
        # Cute slightly tousled swoop tuft
        make_sphere(f"{name}_tuft1", 0.068, (-0.04, -0.075, 0.255), hair_mat,
                    scale=(1.25, 0.82, 0.65), parent=head_piv)
        make_sphere(f"{name}_tuft2", 0.056, (0.048, -0.065, 0.245), hair_mat,
                    scale=(1.1, 0.78, 0.58), parent=head_piv)

    # Expressive glossy eyes facing -Y
    for side in (-1, 1):
        ex = side * 0.052
        make_sphere(f"{name}_eye_{side}", 0.022, (ex, -0.128, 0.125), eye_mat,
                    segs=16, rings=12, scale=(0.95, 0.55, 1.12), parent=head_piv)
        make_sphere(f"{name}_catch_{side}", 0.007, (ex + 0.007, -0.139, 0.134), catch_mat,
                    segs=8, rings=6, parent=head_piv, shadow=False)
        make_sphere(f"{name}_blush_{side}", 0.026, (side * 0.088, -0.108, 0.090), blush_mat,
                    segs=12, rings=8, scale=(1.25, 0.40, 0.62), parent=head_piv, shadow=False)

    # Sweet little curved smile built from tiny seamless arc spheres
    smile_mat = make_principled(f"{name}_mouth", (0.50, 0.22, 0.22), roughness=0.45)
    for si in range(7):
        u = (si / 6.0) * 2.0 - 1.0
        sx = u * 0.024
        sz = 0.086 + 0.010 * (u * u)
        sy = -0.135 + 0.006 * (u * u)
        make_sphere(f"{name}_smile_{si}", 0.0046, (sx, sy, sz), smile_mat,
                    segs=8, rings=6, parent=head_piv, shadow=False)

    return {
        "root": root,
        "head": head_piv,
        "arm_l": arm_l,
        "arm_r": arm_r,
    }


def smoothstep(edge0, edge1, x):
    t = max(0.0, min(1.0, (x - edge0) / (edge1 - edge0)))
    return t * t * (3.0 - 2.0 * t)


def ease_out_back(x):
    x = max(0.0, min(1.0, x))
    c1 = 1.70158
    c3 = c1 + 1.0
    return 1.0 + c3 * ((x - 1.0) ** 3) + c1 * ((x - 1.0) ** 2)


def add_key(obj, path, frame, value):
    setattr(obj, path, value)
    obj.keyframe_insert(data_path=path, frame=frame)


def build():
    clear_scene()
    scene = bpy.context.scene
    scene.render.fps = FPS
    scene.frame_start = 1
    scene.frame_end = TOTAL_FRAMES

    # ---- Import Sculta watertight park assets ----
    bpy.ops.import_scene.gltf(filepath=GLB_PATH)
    bpy.context.view_layer.update()

    bulb_pos = Vector((1.05, 0.65, 2.82))
    globe_positions = []

    for obj in list(bpy.data.objects):
        if obj.type != "MESH":
            continue
        nm = obj.name.lower()
        if "lamp_glass" in nm:
            obj.data.materials.clear()
            obj.data.materials.append(make_glass_mat("lamp_glass_eevee"))
            obj.visible_shadow = False
        elif "lamp_bulb" in nm:
            bulb_pos = world_center(obj)
            obj.data.materials.clear()
            obj.data.materials.append(
                make_principled("lamp_bulb_emit", (1.0, 0.88, 0.62), roughness=0.1,
                                emission=(1.0, 0.76, 0.36), emission_strength=6.8)
            )
            obj.visible_shadow = False
        elif "pier_globe" in nm:
            globe_positions.append(world_center(obj))
            obj.data.materials.clear()
            obj.data.materials.append(
                make_principled(f"{obj.name}_emit", (1.0, 0.84, 0.56), roughness=0.15,
                                emission=(1.0, 0.70, 0.34), emission_strength=4.2)
            )
            obj.visible_shadow = False
        elif "bench_seat" in nm or "bench_back" in nm:
            # Rich warm oiled teak wood look
            obj.data.materials.clear()
            obj.data.materials.append(
                make_principled(f"{obj.name}_teak", (0.28, 0.145, 0.072), roughness=0.42, coat=0.22)
            )
        elif "lamp_post" in nm or "bench_iron" in nm:
            obj.data.materials.clear()
            obj.data.materials.append(
                make_principled(f"{obj.name}_iron", (0.045, 0.052, 0.072), roughness=0.34, metallic=0.90)
            )
        elif "lamp_cage" in nm or "bench_bolts" in nm or "pier_bases" in nm:
            obj.data.materials.clear()
            obj.data.materials.append(
                make_principled(f"{obj.name}_brass", (0.64, 0.46, 0.20), roughness=0.28, metallic=0.92)
            )
        elif "balustrade" in nm:
            obj.data.materials.clear()
            obj.data.materials.append(
                make_principled(f"{obj.name}_stone", (0.14, 0.16, 0.22), roughness=0.72, metallic=0.0)
            )

    # ---- Wet cobblestone ground + twilight sky dome ----
    bpy.ops.mesh.primitive_plane_add(size=24.0, location=(0, 1.0, 0.0))
    ground = bpy.context.active_object
    ground.name = "wet_ground"
    ground.data.materials.append(make_wet_ground_mat())

    make_sky_backdrop()

    # Distant dreamy bokeh fairy orbs behind the promenade balustrade (soft golden/rose!)
    rng = random.Random(42)
    bokeh_colors = [
        (1.0, 0.68, 0.34),
        (1.0, 0.38, 0.48),
        (0.46, 0.72, 1.0),
        (1.0, 0.80, 0.48),
    ]
    bokeh_orbs = []
    for i in range(18):
        bx = rng.uniform(-4.4, 4.4)
        by = rng.uniform(5.2, 9.8)
        bz = rng.uniform(1.1, 4.8)
        br = rng.uniform(0.045, 0.105)
        col = bokeh_colors[i % len(bokeh_colors)]
        mat = make_principled(f"bokeh_m_{i}", col, emission=col, emission_strength=rng.uniform(1.6, 3.0))
        orb = make_sphere(f"bokeh_{i}", br, (bx, by, bz), mat, segs=12, rings=8, shadow=False)
        bokeh_orbs.append((orb, Vector((bx, by, bz)), rng.uniform(0, 6.28), rng.uniform(0.06, 0.18)))

    # Subtle string of tiny warm fairy bulbs arched across top background
    for i in range(13):
        t = (i / 12.0) * 2.0 - 1.0
        fx = t * 3.4
        fy = 2.65
        fz = 3.05 - 0.55 * (1.0 - t * t)
        fmat = make_principled(f"fairy_{i}", (1.0, 0.78, 0.46), emission=(1.0, 0.72, 0.36), emission_strength=3.6)
        make_sphere(f"fairy_orb_{i}", 0.028, (fx, fy, fz), fmat, segs=10, rings=8, shadow=False)

    # ---- Stylized Couple Figurines seated on the Sculta park bench ----
    boy = create_figurine(
        "boy", (-0.64, -0.02, 0.47),
        coat_color=(0.14, 0.28, 0.44),     # deep slate-blue coat
        scarf_color=(0.82, 0.20, 0.26),    # crimson scarf matching his ruby heart
        hair_color=(0.11, 0.08, 0.07),
        is_girl=False
    )
    girl = create_figurine(
        "girl", (0.64, -0.02, 0.47),
        coat_color=(0.86, 0.78, 0.74),     # soft warm cream-blush coat
        scarf_color=(0.92, 0.50, 0.48),    # coral rose-gold scarf
        hair_color=(0.18, 0.10, 0.08),
        is_girl=True
    )

    # ---- Hero Glowing 3D Hearts (deep glossy ruby & coral rose-gold under AgX!) ----
    boy_heart_mat = make_principled(
        "ruby_heart_mat", (0.85, 0.012, 0.045), roughness=0.07, metallic=0.18,
        coat=1.0, coat_roughness=0.03,
        emission=(1.0, 0.02, 0.07), emission_strength=0.65
    )
    girl_heart_mat = make_principled(
        "rosegold_heart_mat", (1.0, 0.16, 0.26), roughness=0.07, metallic=0.25,
        coat=1.0, coat_roughness=0.03,
        emission=(1.0, 0.16, 0.28), emission_strength=0.60
    )

    heart_boy = make_heart_mesh("heart_boy", scale=0.132)
    heart_boy.data.materials.append(boy_heart_mat)
    heart_girl = make_heart_mesh("heart_girl", scale=0.125)
    heart_girl.data.materials.append(girl_heart_mat)

    # Dynamic glowing point lights parented to hearts (soft romantic wash, no coat blow-out)
    hb_light_data = bpy.data.lights.new("hb_light", "POINT")
    hb_light_data.color = (1.0, 0.12, 0.24)
    hb_light_data.energy = 8.0
    hb_light_data.shadow_soft_size = 0.28
    hb_light = bpy.data.objects.new("hb_light", hb_light_data)
    bpy.context.scene.collection.objects.link(hb_light)
    hb_light.parent = heart_boy
    hb_light.location = (0, -0.06, 0)

    hg_light_data = bpy.data.lights.new("hg_light", "POINT")
    hg_light_data.color = (1.0, 0.36, 0.42)
    hg_light_data.energy = 0.0
    hg_light_data.shadow_soft_size = 0.28
    hg_light = bpy.data.objects.new("hg_light", hg_light_data)
    bpy.context.scene.collection.objects.link(hg_light)
    hg_light.parent = heart_girl
    hg_light.location = (0, -0.06, 0)

    # ---- Floating Glowing Petals / Fireflies (magic climax burst!) ----
    petals = []
    for i in range(28):
        ang = rng.uniform(0, 2.0 * math.pi)
        rad = rng.uniform(0.18, 0.78)
        col = (1.0, 0.16, 0.30) if i % 3 == 0 else ((1.0, 0.68, 0.32) if i % 3 == 1 else (1.0, 0.42, 0.56))
        pmat = make_principled(f"petal_m_{i}", col, emission=col, emission_strength=3.8)
        p = make_sphere(f"petal_{i}", rng.uniform(0.015, 0.025), (0, -0.1, 1.0), pmat,
                        segs=8, rings=6, scale=(1.0, 0.45, 1.25), shadow=False)
        petals.append((p, ang, rad, rng.uniform(0.0, 1.2), rng.uniform(0.6, 1.5)))

    # ---- World & Lighting Triad ----
    world = bpy.data.worlds.new("twilight_world")
    scene.world = world
    world.use_nodes = True
    wnt = world.node_tree
    bg = wnt.nodes.get("Background")
    bg.inputs["Color"].default_value = (0.022, 0.032, 0.068, 1.0)
    bg.inputs["Strength"].default_value = 0.85

    # 1. Warm Golden Streetlamp Practical Light
    lamp_ld = bpy.data.lights.new("lamp_practical", "POINT")
    lamp_ld.color = (1.0, 0.74, 0.38)
    lamp_ld.energy = 135.0
    lamp_ld.shadow_soft_size = 0.32
    lamp_l = bpy.data.objects.new("lamp_practical", lamp_ld)
    lamp_l.location = bulb_pos
    bpy.context.scene.collection.objects.link(lamp_l)

    # Small warm fill lights near pier globes
    for idx, gp in enumerate(globe_positions):
        gld = bpy.data.lights.new(f"globe_l_{idx}", "POINT")
        gld.color = (1.0, 0.70, 0.36)
        gld.energy = 26.0
        gld.shadow_soft_size = 0.25
        gl = bpy.data.objects.new(f"globe_l_{idx}", gld)
        gl.location = gp + Vector((0, -0.15, 0.05))
        bpy.context.scene.collection.objects.link(gl)

    # 2. Cool Moonlight Rim Light (back-left)
    rim_ld = bpy.data.lights.new("moon_rim", "AREA")
    rim_ld.color = (0.48, 0.74, 1.0)
    rim_ld.energy = 210.0
    rim_ld.size = 3.2
    rim_l = bpy.data.objects.new("moon_rim", rim_ld)
    rim_l.location = (-2.6, 2.4, 3.2)
    direction = Vector((0.0, 0.0, 0.85)) - rim_l.location
    rim_l.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    bpy.context.scene.collection.objects.link(rim_l)

    # 3. Subtle Soft Front Fill (keeps faces & wood warm and readable)
    fill_ld = bpy.data.lights.new("front_fill", "AREA")
    fill_ld.color = (0.72, 0.74, 0.94)
    fill_ld.energy = 44.0
    fill_ld.size = 3.6
    fill_l = bpy.data.objects.new("front_fill", fill_ld)
    fill_l.location = (-0.8, -4.0, 1.8)
    direction = Vector((0.0, 0.0, 0.92)) - fill_l.location
    fill_l.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    bpy.context.scene.collection.objects.link(fill_l)

    # ---- Camera (9:16 portrait vertical composition) ----
    cam_data = bpy.data.cameras.new("cam")
    cam_data.lens = 36.0
    cam_data.dof.use_dof = False
    cam = bpy.data.objects.new("cam", cam_data)
    bpy.context.scene.collection.objects.link(cam)
    scene.camera = cam

    # ---- EEVEE & Color Management ----
    scene.render.engine = "BLENDER_EEVEE"
    eevee = scene.eevee
    eevee.taa_render_samples = SAMPLES
    eevee.use_ssr = False
    eevee.use_gtao = False
    eevee.use_bloom = True
    eevee.bloom_threshold = 0.88
    eevee.bloom_intensity = 0.075
    eevee.bloom_radius = 6.2
    eevee.bloom_color = (1.0, 0.68, 0.74)
    eevee.shadow_cube_size = "1024"
    eevee.shadow_cascade_size = "1024"

    scene.render.resolution_x = RES_X
    scene.render.resolution_y = RES_Y
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"

    try:
        scene.view_settings.view_transform = "AgX"
        scene.view_settings.look = "AgX - High Contrast"
    except Exception:
        scene.view_settings.view_transform = "Filmic"
        scene.view_settings.look = "Medium High Contrast"
    scene.view_settings.exposure = 0.10

    # ---- Frame-by-frame procedural animation (20.0s = 480 frames, seamless loop!) ----
    boy_emit_node = boy_heart_mat.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"]
    girl_emit_node = girl_heart_mat.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"]

    for f in range(1, TOTAL_FRAMES + 1, 2):
        t = (f - 1) / FPS  # 0.0 .. 19.958 s

        # Loop fade-back in final 1.4s (t = 18.6 .. 20.0)
        loop_reset = smoothstep(18.6, 19.95, t)

        # ---- Heartbeat pulse function ----
        beat_phase = (t * 1.15) % 1.0
        beat = math.exp(-((beat_phase - 0.12) / 0.055) ** 2) + 0.65 * math.exp(-((beat_phase - 0.28) / 0.06) ** 2)

        # ---- Boy & Girl slide closer during climax, back on loop ----
        slide = smoothstep(14.0, 17.2, t) * (1.0 - loop_reset)
        boy_x = -0.64 + 0.34 * slide
        girl_x = 0.64 - 0.34 * slide
        boy["root"].location = (boy_x, -0.02, 0.47)
        boy["root"].keyframe_insert("location", frame=f)
        girl["root"].location = (girl_x, -0.02, 0.47)
        girl["root"].keyframe_insert("location", frame=f)

        # Face slightly inward toward each other! (+Z rot turns -Y face toward +X right)
        bob_b = 0.006 * math.sin(t * 2.2)
        boy["root"].rotation_euler = (0.0, 0.03 * slide, math.radians(16.0 * (1.0 - 0.3 * slide)))
        boy["root"].keyframe_insert("rotation_euler", frame=f)
        girl["root"].rotation_euler = (0.0, -0.03 * slide, math.radians(-16.0 * (1.0 - 0.3 * slide)))
        girl["root"].keyframe_insert("rotation_euler", frame=f)

        # Head turns & expressive tilts (boy turns +Z toward right/heart; girl turns -Z toward left/heart!)
        boy_yaw = math.radians(16.0 * smoothstep(2.0, 5.5, t) * (1.0 - loop_reset))
        boy_pitch = math.radians(-14.0 * smoothstep(13.5, 16.5, t) * (1.0 - loop_reset) + 4.0 * smoothstep(1.2, 2.5, t))
        boy["head"].rotation_euler = (boy_pitch, 0.035 * math.sin(t * 1.4), boy_yaw)
        boy["head"].keyframe_insert("rotation_euler", frame=f)

        girl_turn = smoothstep(6.2, 8.2, t) * (1.0 - loop_reset)
        girl_yaw = math.radians(-24.0 * girl_turn)
        girl_pitch = math.radians(-14.0 * smoothstep(13.5, 16.5, t) * (1.0 - loop_reset))
        girl["head"].rotation_euler = (girl_pitch, -0.05 * girl_turn, girl_yaw)
        girl["head"].keyframe_insert("rotation_euler", frame=f)

        # Gentle arm reach toward runaway heart (rot +X lifts forearm forward/up from hanging pose!)
        reach = smoothstep(2.2, 3.8, t) * (1.0 - smoothstep(10.5, 13.0, t)) * (1.0 - loop_reset)
        boy["arm_r"].rotation_euler = (math.radians(42.0 * reach), 0.0, math.radians(16.0 * reach))
        boy["arm_r"].keyframe_insert("rotation_euler", frame=f)
        girl["arm_l"].rotation_euler = (math.radians(28.0 * smoothstep(10.5, 12.8, t) * (1.0 - loop_reset)), 0.0, 0.0)
        girl["arm_l"].keyframe_insert("rotation_euler", frame=f)

        # ---- Ruby Heart (Boy's Runaway Heart) trajectory ----
        if t < 1.2:
            hb_pos = Vector((boy_x + 0.06, -0.21, 0.72 + bob_b))
            hb_scale = 0.56 + 0.14 * beat
            hb_rot = (0.0, 0.0, math.radians(-8.0))
            hb_emit = 0.55 + 0.45 * beat
            hb_energy = 5.0 + 5.0 * beat
        elif t < 6.5:
            u = smoothstep(1.2, 6.5, t)
            pop = ease_out_back(min(1.0, (t - 1.2) / 0.85))
            x = boy_x + 0.06 + 0.86 * u
            bounce = abs(math.sin((t - 1.8) * 3.1)) * 0.22 * (1.0 - 0.35 * u)
            z = 0.72 + 0.32 * pop + bounce
            y = -0.24 - 0.08 * math.sin(u * math.pi)
            hb_pos = Vector((x, y, z))
            hb_scale = (0.56 + 0.56 * pop) * (1.0 + 0.08 * beat)
            hb_rot = (0.10 * math.sin(t * 4.5), 0.16 * math.cos(t * 3.2), math.radians(-10.0 + 18.0 * u))
            hb_emit = 0.65 + 0.42 * beat
            hb_energy = 11.0 + 5.0 * beat
        elif t < 10.2:
            u = smoothstep(6.5, 7.6, t)
            dip = smoothstep(7.2, 8.2, t) * (1.0 - smoothstep(9.2, 10.2, t))
            x = 0.24 - 0.12 * u
            z = 1.06 - 0.14 * dip + 0.025 * math.sin(t * 5.0)
            y = -0.25
            hb_pos = Vector((x, y, z))
            hb_scale = 0.98 - 0.18 * dip + 0.08 * beat
            hb_rot = (0.0, 0.18 * dip, math.radians(10.0 - 20.0 * dip))
            hb_emit = 0.60 + 0.38 * beat
            hb_energy = 9.0 + 5.0 * beat
        elif t < 14.0:
            u = smoothstep(10.2, 14.0, t)
            x = 0.12 - 0.30 * u
            z = 1.06 + 0.36 * u + 0.04 * math.sin(t * 3.2)
            y = -0.22
            hb_pos = Vector((x, y, z))
            hb_scale = 1.05 + 0.10 * beat
            hb_rot = (0.0, 0.0, math.radians(-12.0 + 360.0 * u * 0.25))
            hb_emit = 0.70 + 0.42 * beat
            hb_energy = 12.0 + 5.0 * beat
        else:
            u = smoothstep(14.0, 18.0, t)
            ang = (t - 14.0) * 2.8
            orb_r = 0.30 * (1.0 - 0.62 * smoothstep(16.6, 18.2, t))
            cx = 0.0
            cz = 1.46 + 0.22 * math.sin(u * math.pi * 0.85)
            x = cx + orb_r * math.cos(ang)
            y = -0.22 + orb_r * 0.45 * math.sin(ang)
            z = cz + 0.07 * math.sin(ang * 2.0)
            # Arc cleanly forward & downward so heart NEVER clips through boy's face!
            target_start = Vector((boy_x + 0.06, -0.21, 0.72))
            arc_mid = Vector((x, y, z)).lerp(target_start, loop_reset)
            arc_mid.y -= 0.26 * math.sin(loop_reset * math.pi)
            hb_pos = arc_mid
            hb_scale = (1.12 + 0.14 * beat) * (1.0 - 0.50 * loop_reset)
            hb_rot = (0.0, 0.0, math.radians(15.0 * math.sin(ang)) * (1.0 - loop_reset))
            hb_emit = (0.82 + 0.42 * beat) * (1.0 - loop_reset) + 0.55 * loop_reset
            hb_energy = (16.0 + 6.0 * beat) * (1.0 - 0.68 * loop_reset) + 5.0 * loop_reset

        heart_boy.location = hb_pos
        heart_boy.scale = (hb_scale, hb_scale, hb_scale)
        heart_boy.rotation_euler = hb_rot
        heart_boy.keyframe_insert("location", frame=f)
        heart_boy.keyframe_insert("scale", frame=f)
        heart_boy.keyframe_insert("rotation_euler", frame=f)
        boy_emit_node.default_value = hb_emit
        boy_emit_node.keyframe_insert("default_value", frame=f)
        hb_light_data.energy = hb_energy
        hb_light_data.keyframe_insert("energy", frame=f)

        # ---- Rose-Gold Heart (Girl's Heart) trajectory ----
        if t < 10.0:
            hg_pos = Vector((girl_x - 0.06, -0.20, 0.73))
            hg_scale = 0.001 + 0.36 * smoothstep(7.4, 9.8, t) * (1.0 + 0.12 * beat)
            hg_rot = (0.0, 0.0, math.radians(8.0))
            hg_emit = 0.45 + 0.32 * smoothstep(7.4, 9.8, t)
            hg_energy = 5.0 * smoothstep(7.4, 9.8, t)
        elif t < 14.0:
            u = smoothstep(10.0, 14.0, t)
            pop = ease_out_back(min(1.0, (t - 10.0) / 1.1))
            x = (girl_x - 0.06) * (1.0 - u) + 0.22 * u
            z = 0.73 + 0.69 * pop + 0.035 * math.sin(t * 2.8)
            y = -0.22
            hg_pos = Vector((x, y, z))
            hg_scale = 0.38 + 0.68 * pop + 0.08 * beat
            hg_rot = (0.0, 0.0, math.radians(8.0 * (1.0 - u)))
            hg_emit = 0.60 + 0.38 * beat
            hg_energy = 10.0 + 4.5 * beat
        else:
            u = smoothstep(14.0, 18.0, t)
            ang = (t - 14.0) * 2.8 + math.pi
            orb_r = 0.30 * (1.0 - 0.62 * smoothstep(16.6, 18.2, t))
            cx = 0.0
            cz = 1.46 + 0.22 * math.sin(u * math.pi * 0.85)
            x = cx + orb_r * math.cos(ang)
            y = -0.22 + orb_r * 0.45 * math.sin(ang)
            z = cz + 0.07 * math.sin(ang * 2.0)
            target_end = Vector((girl_x - 0.06, -0.20, 0.73))
            arc_mid = Vector((x, y, z)).lerp(target_end, loop_reset)
            arc_mid.y -= 0.26 * math.sin(loop_reset * math.pi)
            hg_pos = arc_mid
            fade_g = smoothstep(18.5, 19.45, t)
            hg_scale = (1.08 + 0.14 * beat) * (1.0 - 0.99 * fade_g)
            hg_rot = (0.0, 0.0, math.radians(-15.0 * math.sin(ang)) * (1.0 - loop_reset))
            hg_emit = (0.76 + 0.40 * beat) * (1.0 - fade_g)
            hg_energy = (14.0 + 5.0 * beat) * (1.0 - fade_g)

        heart_girl.location = hg_pos
        heart_girl.scale = (hg_scale, hg_scale, hg_scale)
        heart_girl.rotation_euler = hg_rot
        heart_girl.keyframe_insert("location", frame=f)
        heart_girl.keyframe_insert("scale", frame=f)
        heart_girl.keyframe_insert("rotation_euler", frame=f)
        girl_emit_node.default_value = hg_emit
        girl_emit_node.keyframe_insert("default_value", frame=f)
        hg_light_data.energy = hg_energy
        hg_light_data.keyframe_insert("energy", frame=f)

        # ---- Floating petals/fireflies burst during climax ----
        petal_vis = smoothstep(13.2, 14.8, t) * (1.0 - smoothstep(18.0, 19.6, t))
        for p, ang, rad, delay, spd in petals:
            if petal_vis <= 0.01:
                p.scale = (0.001, 0.001, 0.001)
                p.location = (0.0, -0.15, 1.35)
            else:
                pt = max(0.0, t - 13.2 - delay * 0.45)
                a = ang + pt * spd * 1.15
                r = rad * (0.45 + 0.95 * smoothstep(0.0, 2.8, pt))
                pz = 1.25 + pt * 0.34 * spd
                p.location = (r * math.cos(a), -0.15 + r * 0.55 * math.sin(a), pz)
                ps = petal_vis * (0.75 + 0.35 * math.sin(t * 6.0 + ang))
                p.scale = (ps, ps * 0.45, ps * 1.25)
                p.rotation_euler = (a * 0.6, a, a * 0.3)
            p.keyframe_insert("location", frame=f)
            p.keyframe_insert("scale", frame=f)
            p.keyframe_insert("rotation_euler", frame=f)

        # Gentle bokeh drift
        for orb, base_p, ph, amp in bokeh_orbs:
            orb.location = (
                base_p.x + amp * math.sin(t * 0.65 + ph),
                base_p.y,
                base_p.z + amp * 0.7 * math.cos(t * 0.55 + ph)
            )
            orb.keyframe_insert("location", frame=f)

        # ---- Cinematic Camera (9:16 vertical, smooth push-in & climax tilt up!) ----
        cam_u = smoothstep(0.0, 16.5, t) * (1.0 - loop_reset)
        cam_x = -0.35 + 0.50 * math.sin(t * 0.22) * (1.0 - loop_reset)
        cam_y = -4.25 + 0.65 * cam_u
        cam_z = 1.18 + 0.08 * cam_u
        cam.location = (cam_x, cam_y, cam_z)
        target_z = 1.18 + 0.24 * smoothstep(13.5, 16.8, t) * (1.0 - loop_reset)
        target = Vector((0.06, 0.15, target_z))
        cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
        cam.keyframe_insert("location", frame=f)
        cam.keyframe_insert("rotation_euler", frame=f)

    return scene


def render_frame(scene, frame, out_path):
    scene.frame_set(frame)
    scene.render.filepath = out_path
    t0 = time.time()
    bpy.ops.render.render(write_still=True)
    dt = time.time() - t0
    print(f"RENDERED frame={frame} -> {out_path} in {dt:.2f}s", flush=True)
    return dt


def main():
    mode, values = parse_args()
    os.makedirs(RENDERS_DIR, exist_ok=True)
    scene = build()

    if mode == "benchmark":
        dt1 = render_frame(scene, 1, os.path.join(RENDERS_DIR, "bench_0001.png"))
        dt2 = render_frame(scene, 385, os.path.join(RENDERS_DIR, "bench_0385.png"))
        print(f"BENCHMARK: f1={dt1:.2f}s f385(steady)={dt2:.2f}s est_480_1w={dt2*480:.0f}s est_480_2w={dt2*240:.0f}s", flush=True)
    elif mode == "stills":
        for f in values:
            render_frame(scene, f, os.path.join(RENDERS_DIR, f"still_{f:04d}.png"))
    elif mode == "range":
        start, end = values
        for f in range(start, end + 1):
            render_frame(scene, f, os.path.join(RENDERS_DIR, f"frame_{f:04d}.png"))


if __name__ == "__main__":
    main()
