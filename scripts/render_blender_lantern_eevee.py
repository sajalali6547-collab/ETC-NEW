"""Headless Blender 4.0.2 EEVEE script (via xvfb-run): animate the Sculta watertight brass
railway lantern at crisp 1280x720 @ 24fps (6.0s = 144 frames) with native bloom, SSR wet planks,
pendulum sway, flickering emerald flame, moon rim light, and smooth cinematic arc camera."""

import math
import os
import sys
import time
import bpy
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
BENCHMARK = "--benchmark" in argv
RES_X, RES_Y = 1280, 720
SAMPLES = 4
USE_SSR = "--no-ssr" not in argv
USE_GTAO = "--no-gtao" not in argv
F_START, F_END = 1, 144
for a in argv:
    if a.startswith("--res="):
        w, h = a.split("=", 1)[1].lower().split("x")
        RES_X, RES_Y = int(w), int(h)
    elif a.startswith("--samples="):
        SAMPLES = int(a.split("=", 1)[1])
    elif a.startswith("--range="):
        s, e = a.split("=", 1)[1].split(",")
        F_START, F_END = int(s), int(e)

ROOT = os.path.abspath("runs/blender_lantern_demo")
GLB_PATH = os.path.join(ROOT, "lantern.glb")
FRAMES_DIR = os.path.join(ROOT, "frames")
os.makedirs(FRAMES_DIR, exist_ok=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene

# Render engine: BLENDER_EEVEE (super clean, zero noise, native bloom & wet-plank SSR!)
scene.render.engine = "BLENDER_EEVEE"
eevee = scene.eevee
eevee.taa_render_samples = SAMPLES
eevee.use_bloom = True
eevee.bloom_threshold = 0.85
eevee.bloom_knee = 0.45
eevee.bloom_radius = 6.0
eevee.bloom_intensity = 0.11
eevee.bloom_color = (0.24, 1.0, 0.58)
eevee.use_ssr = USE_SSR
eevee.use_ssr_refraction = False
eevee.ssr_quality = 0.35
eevee.use_gtao = USE_GTAO
eevee.gtao_distance = 0.25
eevee.shadow_cube_size = "1024"
eevee.shadow_cascade_size = "1024"
eevee.use_soft_shadows = True

scene.render.resolution_x = RES_X
scene.render.resolution_y = RES_Y
scene.render.resolution_percentage = 100
scene.render.fps = 24
scene.frame_start = F_START
scene.frame_end = F_END
scene.render.image_settings.file_format = "PNG"
scene.render.image_settings.color_mode = "RGB"

try:
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - High Contrast"
except Exception:
    scene.view_settings.view_transform = "Filmic"
scene.view_settings.exposure = 0.28

# Dark eerie teal-blue night sky
world = bpy.data.worlds.new("NightWorld")
scene.world = world
world.use_nodes = True
wn = world.node_tree.nodes
wl = world.node_tree.links
wn.clear()
w_out = wn.new("ShaderNodeOutputWorld")
w_bg = wn.new("ShaderNodeBackground")
w_bg.inputs["Color"].default_value = (0.015, 0.036, 0.068, 1.0)
w_bg.inputs["Strength"].default_value = 0.90
wl.new(w_bg.outputs["Background"], w_out.inputs["Surface"])

# Import Sculta lantern GLB
bpy.ops.import_scene.gltf(filepath=GLB_PATH)
lantern_objs = [o for o in scene.objects if o.type == "MESH"]
bpy.context.view_layer.update()

pts = [o.matrix_world @ Vector(v) for o in lantern_objs for v in o.bound_box]
z_min = min(p.z for p in pts)
z_top = max(p.z for p in pts)
pivot_z = z_top - 0.025

pivot = bpy.data.objects.new("LanternPivot", None)
scene.collection.objects.link(pivot)
pivot.location = (0.0, 0.0, pivot_z)
bpy.context.view_layer.update()

for o in lantern_objs:
    wm = o.matrix_world.copy()
    o.parent = pivot
    o.matrix_parent_inverse = pivot.matrix_world.inverted()
    o.matrix_world = wm
bpy.context.view_layer.update()

# Enhance Sculta materials for EEVEE
flame_obj = None
flame_emit_node = None
flame_world_center = Vector((0.0, 0.0, 0.229))
for o in lantern_objs:
    nm = o.name.lower()
    if "flame" in nm:
        flame_obj = o
        fpts = [o.matrix_world @ Vector(v) for v in o.bound_box]
        flame_world_center = sum(fpts, Vector((0, 0, 0))) / len(fpts)
    if not o.data.materials:
        continue
    mat = o.data.materials[0]
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if not bsdf:
        continue

    if "flame" in nm:
        nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        em = nt.nodes.new("ShaderNodeEmission")
        em.inputs["Color"].default_value = (0.12, 1.0, 0.46, 1.0)
        em.inputs["Strength"].default_value = 9.5
        nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
        flame_emit_node = em
        o.visible_shadow = False
    elif "glass" in nm:
        # Thin crisp green-tinted transparent glass that doesn't cast solid shadows!
        nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        mix = nt.nodes.new("ShaderNodeMixShader")
        transp = nt.nodes.new("ShaderNodeBsdfTransparent")
        transp.inputs["Color"].default_value = (0.80, 1.0, 0.89, 1.0)
        gloss = nt.nodes.new("ShaderNodeBsdfGlossy")
        gloss.inputs["Color"].default_value = (0.80, 1.0, 0.90, 1.0)
        gloss.inputs["Roughness"].default_value = 0.07
        fresnel = nt.nodes.new("ShaderNodeLayerWeight")
        fresnel.inputs["Blend"].default_value = 0.24
        nt.links.new(fresnel.outputs["Fresnel"], mix.inputs["Fac"])
        nt.links.new(transp.outputs["BSDF"], mix.inputs[1])
        nt.links.new(gloss.outputs["BSDF"], mix.inputs[2])
        nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])
        mat.blend_method = "BLEND"
        mat.shadow_method = "NONE"
    else:
        is_dark = any(k in nm for k in ("guard", "mid_ring", "bail", "top_ring", "lug"))
        bsdf.inputs["Base Color"].default_value = (
            (0.50, 0.36, 0.14, 1.0) if is_dark else (0.90, 0.66, 0.26, 1.0)
        )
        bsdf.inputs["Metallic"].default_value = 0.92
        bsdf.inputs["Roughness"].default_value = 0.30 if is_dark else 0.22

# Hanging iron rod above pivot
bpy.ops.mesh.primitive_cylinder_add(radius=0.008, depth=0.90, location=(0, 0, pivot_z + 0.44))
chain_rod = bpy.context.active_object
chain_rod.name = "IronChain"
chain_mat = bpy.data.materials.new("RustedIron")
chain_mat.use_nodes = True
cb = chain_mat.node_tree.nodes["Principled BSDF"]
cb.inputs["Base Color"].default_value = (0.18, 0.16, 0.15, 1.0)
cb.inputs["Metallic"].default_value = 0.85
cb.inputs["Roughness"].default_value = 0.50
chain_rod.data.materials.append(chain_mat)

# Wet dark wooden railway platform deck below lantern
wood_mat = bpy.data.materials.new("WetWood")
wood_mat.use_nodes = True
wt = wood_mat.node_tree
wb = wt.nodes["Principled BSDF"]
tex_coord = wt.nodes.new("ShaderNodeTexCoord")
mapping = wt.nodes.new("ShaderNodeMapping")
mapping.inputs["Scale"].default_value = (1.8, 20.0, 1.0)
noise = wt.nodes.new("ShaderNodeTexNoise")
noise.inputs["Scale"].default_value = 7.5
noise.inputs["Detail"].default_value = 6.0
noise.inputs["Roughness"].default_value = 0.65
ramp = wt.nodes.new("ShaderNodeValToRGB")
ramp.color_ramp.elements[0].position = 0.25
ramp.color_ramp.elements[0].color = (0.045, 0.036, 0.028, 1.0)
ramp.color_ramp.elements[1].position = 0.78
ramp.color_ramp.elements[1].color = (0.14, 0.10, 0.068, 1.0)
bump = wt.nodes.new("ShaderNodeBump")
bump.inputs["Strength"].default_value = 0.22
bump.inputs["Distance"].default_value = 0.01
wt.links.new(tex_coord.outputs["Object"], mapping.inputs["Vector"])
wt.links.new(mapping.outputs["Vector"], noise.inputs["Vector"])
wt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
wt.links.new(ramp.outputs["Color"], wb.inputs["Base Color"])
wt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
wt.links.new(bump.outputs["Normal"], wb.inputs["Normal"])
wb.inputs["Roughness"].default_value = 0.24
if "Specular IOR Level" in wb.inputs:
    wb.inputs["Specular IOR Level"].default_value = 0.75

for i in range(-6, 7):
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, i * 0.28, -0.20))
    plank = bpy.context.active_object
    plank.scale = (5.2, 0.258, 0.06)
    plank.data.materials.append(wood_mat)

# Soft misty midnight backdrop wall
bpy.ops.mesh.primitive_plane_add(size=12.0, location=(0.0, 2.2, 1.3), rotation=(math.radians(90), 0, 0))
bg_plane = bpy.context.active_object
bg_mat = bpy.data.materials.new("BackMist")
bg_mat.use_nodes = True
bt = bg_mat.node_tree
bb = bt.nodes["Principled BSDF"]
btc = bt.nodes.new("ShaderNodeTexCoord")
bno = bt.nodes.new("ShaderNodeTexNoise")
bno.inputs["Scale"].default_value = 2.8
bno.inputs["Detail"].default_value = 4.0
brp = bt.nodes.new("ShaderNodeValToRGB")
brp.color_ramp.elements[0].position = 0.25
brp.color_ramp.elements[0].color = (0.014, 0.042, 0.072, 1.0)
brp.color_ramp.elements[1].position = 0.80
brp.color_ramp.elements[1].color = (0.045, 0.11, 0.16, 1.0)
bt.links.new(btc.outputs["Generated"], bno.inputs["Vector"])
bt.links.new(bno.outputs["Fac"], brp.inputs["Fac"])
bt.links.new(brp.outputs["Color"], bb.inputs["Base Color"])
bb.inputs["Roughness"].default_value = 0.96
bg_plane.data.materials.append(bg_mat)

# Emerald flickering point light inside glass globe (swings with lantern!)
pl_data = bpy.data.lights.new("EmeraldLight", type="POINT")
pl_data.color = (0.14, 1.0, 0.52)
pl_data.energy = 18.0
pl_data.shadow_soft_size = 0.03
pl_obj = bpy.data.objects.new("EmeraldLight", pl_data)
scene.collection.objects.link(pl_obj)
pl_obj.location = flame_world_center
bpy.context.view_layer.update()
pl_obj.parent = pivot
pl_obj.matrix_parent_inverse = pivot.matrix_world.inverted()
pl_obj.location = flame_world_center

# Cool moonlight rim area light (back-left)
rim_data = bpy.data.lights.new("MoonRim", type="AREA")
rim_data.color = (0.50, 0.74, 1.0)
rim_data.energy = 60.0
rim_data.size = 1.6
rim_obj = bpy.data.objects.new("MoonRim", rim_data)
scene.collection.objects.link(rim_obj)
rim_obj.location = (-1.6, 0.9, 1.5)
rim_obj.rotation_euler = (Vector((0, 0, 0.28)) - rim_obj.location).to_track_quat("-Z", "Y").to_euler()

# Warm front-right fill for gorgeous aged brass sheen
fill_data = bpy.data.lights.new("WarmFill", type="AREA")
fill_data.color = (1.0, 0.80, 0.54)
fill_data.energy = 16.0
fill_data.size = 1.8
fill_obj = bpy.data.objects.new("WarmFill", fill_data)
scene.collection.objects.link(fill_obj)
fill_obj.location = (1.3, -1.7, 0.70)
fill_obj.rotation_euler = (Vector((0, 0, 0.28)) - fill_obj.location).to_track_quat("-Z", "Y").to_euler()

# Subtle green bounce behind to reveal brass silhouette & misty halo
bnc_data = bpy.data.lights.new("EmeraldBackHalo", type="POINT")
bnc_data.color = (0.14, 0.95, 0.54)
bnc_data.energy = 12.0
bnc_data.use_shadow = False
bnc_obj = bpy.data.objects.new("EmeraldBackHalo", bnc_data)
scene.collection.objects.link(bnc_obj)
bnc_obj.location = (0.0, 0.55, 0.30)

# Camera framed to show full swinging lantern + iron hook + wet platform planks
cam_data = bpy.data.cameras.new("Cam")
cam_data.lens = 45.0
cam_obj = bpy.data.objects.new("Cam", cam_data)
scene.collection.objects.link(cam_obj)
scene.camera = cam_obj

target = Vector((0.0, 0.0, 0.27))
for f in range(1, 145):
    t = (f - 1) / 24.0
    pivot.rotation_euler = (
        math.radians(4.5 * math.sin(2.0 * math.pi * t / 4.2 + 0.6)),
        math.radians(13.5 * math.sin(2.0 * math.pi * t / 3.0)),
        math.radians(24.0 * math.sin(2.0 * math.pi * t / 6.0)),
    )
    pivot.keyframe_insert(data_path="rotation_euler", frame=f)

    flk = 1.0 + 0.22 * math.sin(11.3 * t) * math.sin(4.7 * t) + 0.08 * math.cos(19.1 * t)
    pl_data.energy = 18.0 * flk
    pl_data.keyframe_insert(data_path="energy", frame=f)
    bnc_data.energy = 12.0 * flk
    bnc_data.keyframe_insert(data_path="energy", frame=f)
    if flame_emit_node:
        flame_emit_node.inputs["Strength"].default_value = 9.5 * flk
        flame_emit_node.inputs["Strength"].keyframe_insert(data_path="default_value", frame=f)
    if flame_obj:
        sc_z = 1.0 + 0.14 * math.sin(13.1 * t)
        sc_xy = 1.0 + 0.06 * math.cos(9.7 * t)
        flame_obj.scale = (sc_xy, sc_xy, sc_z)
        flame_obj.keyframe_insert(data_path="scale", frame=f)

    # Smooth cinematic arc camera push-in revealing 3D parallax & brass silhouette
    ang = math.radians(-28.0 + 56.0 * (t / 6.0))
    dist = 1.66 - 0.22 * math.sin(math.pi * t / 6.0)
    cam_obj.location = (
        math.sin(ang) * dist,
        -math.cos(ang) * dist,
        0.36 + 0.06 * math.sin(2.0 * math.pi * t / 6.0),
    )
    cam_obj.rotation_euler = (target - cam_obj.location).to_track_quat("-Z", "Y").to_euler()
    cam_obj.keyframe_insert(data_path="location", frame=f)
    cam_obj.keyframe_insert(data_path="rotation_euler", frame=f)

if BENCHMARK:
    t0 = time.time()
    scene.frame_set(36)
    scene.render.filepath = os.path.join(ROOT, "bench_eevee_f36.png")
    bpy.ops.render.render(write_still=True)
    t1 = time.time()
    scene.frame_set(37)
    scene.render.filepath = os.path.join(ROOT, "bench_eevee_f37.png")
    bpy.ops.render.render(write_still=True)
    t2 = time.time()
    print(f"EEVEE BENCH ({RES_X}x{RES_Y}, {SAMPLES}spp, ssr={USE_SSR}, gtao={USE_GTAO}): f36={t1-t0:.2f}s (compile+render), f37={t2-t1:.2f}s (steady)")
else:
    t0 = time.time()
    scene.render.filepath = os.path.join(FRAMES_DIR, "frame_")
    bpy.ops.render.render(animation=True)
    print(f"EEVEE FRAMES {F_START}..{F_END} ({RES_X}x{RES_Y}, {SAMPLES}spp, ssr={USE_SSR}, gtao={USE_GTAO}) DONE IN {time.time() - t0:.2f}s")
