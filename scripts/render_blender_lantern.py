"""Headless Blender 4.0.2 script: animate the Sculta watertight brass railway lantern
with pendulum sway, flickering emerald flame, wet wooden planks, rim moonlight, glare bloom,
and smooth cinematic camera orbit (6s @ 24fps = 144 frames)."""

import math
import os
import sys
import time
import bpy
from mathutils import Vector

# Parse script args after "--"
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
BENCHMARK = "--benchmark" in argv
RES_X = 960
RES_Y = 540
SAMPLES = 16
for a in argv:
    if a.startswith("--res="):
        w, h = a.split("=", 1)[1].lower().split("x")
        RES_X, RES_Y = int(w), int(h)
    elif a.startswith("--samples="):
        SAMPLES = int(a.split("=", 1)[1])

ROOT = os.path.abspath("runs/blender_lantern_demo")
GLB_PATH = os.path.join(ROOT, "lantern.glb")
FRAMES_DIR = os.path.join(ROOT, "frames")
os.makedirs(FRAMES_DIR, exist_ok=True)

# Clean default scene
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene

# Render engine: Cycles CPU (fast, deterministic, photoreal shadows & glass!)
scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.threads_mode = "AUTO"
scene.cycles.samples = SAMPLES
scene.cycles.use_adaptive_sampling = True
scene.cycles.adaptive_threshold = 0.05
scene.cycles.use_denoising = False  # distro build has no OIDN
scene.cycles.max_bounces = 4
scene.cycles.diffuse_bounces = 2
scene.cycles.glossy_bounces = 3
scene.cycles.transmission_bounces = 4
scene.cycles.transparent_max_bounces = 4
scene.cycles.sample_clamp_indirect = 6.0

# Resolution & frame range (6.0 s @ 24 fps = 144 frames)
scene.render.resolution_x = RES_X
scene.render.resolution_y = RES_Y
scene.render.resolution_percentage = 100
scene.render.fps = 24
scene.frame_start = 1
scene.frame_end = 144
scene.render.image_settings.file_format = "PNG"
scene.render.image_settings.color_mode = "RGB"

# Color management (Filmic/AgX rich night contrast)
try:
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - High Contrast"
except Exception:
    scene.view_settings.view_transform = "Filmic"
scene.view_settings.exposure = 0.55

# Dark spooky teal-blue night world
world = bpy.data.worlds.new("NightWorld")
scene.world = world
world.use_nodes = True
wn = world.node_tree.nodes
wl = world.node_tree.links
wn.clear()
w_out = wn.new("ShaderNodeOutputWorld")
w_bg = wn.new("ShaderNodeBackground")
w_bg.inputs["Color"].default_value = (0.015, 0.036, 0.068, 1.0)
w_bg.inputs["Strength"].default_value = 0.9
wl.new(w_bg.outputs["Background"], w_out.inputs["Surface"])

# Subtle Compositor Glare (FOG_GLOW) for cinematic glowing emerald flame halo!
scene.use_nodes = True
cn = scene.node_tree.nodes
cl = scene.node_tree.links
cn.clear()
rl = cn.new("CompositorNodeRLayers")
glare = cn.new("CompositorNodeGlare")
glare.glare_type = "FOG_GLOW"
glare.quality = "MEDIUM"
glare.threshold = 0.70
glare.size = 7
glare.mix = 0.0
comp = cn.new("CompositorNodeComposite")
cl.new(rl.outputs["Image"], glare.inputs["Image"])
cl.new(glare.outputs["Image"], comp.inputs["Image"])

# Import Sculta lantern GLB
bpy.ops.import_scene.gltf(filepath=GLB_PATH)
lantern_objs = [o for o in scene.objects if o.type == "MESH"]
bpy.context.view_layer.update()

# Compute exact lantern bounds in world space & place pivot at top suspension ring
pts = [o.matrix_world @ Vector(v) for o in lantern_objs for v in o.bound_box]
z_min = min(p.z for p in pts)
z_top = max(p.z for p in pts)
pivot_z = z_top - 0.025  # center of top ring

pivot = bpy.data.objects.new("LanternPivot", None)
scene.collection.objects.link(pivot)
pivot.location = (0.0, 0.0, pivot_z)
bpy.context.view_layer.update()  # CRITICAL: update matrix_world before parenting!

for o in lantern_objs:
    wm = o.matrix_world.copy()
    o.parent = pivot
    o.matrix_parent_inverse = pivot.matrix_world.inverted()
    o.matrix_world = wm
bpy.context.view_layer.update()

pts_after = [o.matrix_world @ Vector(v) for o in lantern_objs for v in o.bound_box]
print(
    f"LANTERN BOUNDS Z: before=({z_min:.3f}, {z_top:.3f}) "
    f"after=({min(p.z for p in pts_after):.3f}, {max(p.z for p in pts_after):.3f}) pivot_z={pivot_z:.3f}"
)

# Upgrade imported Sculta materials for richer Cycles realism
flame_obj = None
flame_emit_node = None
flame_world_center = Vector((0.0, 0.0, 0.24))
for o in lantern_objs:
    nm = o.name.lower()
    if "flame" in nm:
        flame_obj = o
        fpts = [o.matrix_world @ Vector(v) for v in o.bound_box]
        flame_world_center = sum(fpts, Vector((0, 0, 0))) / len(fpts)
        print(f"FLAME CENTER WORLD: {tuple(round(c, 3) for c in flame_world_center)}")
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
        em.inputs["Color"].default_value = (0.30, 1.0, 0.62, 1.0)
        em.inputs["Strength"].default_value = 34.0
        nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
        flame_emit_node = em
    elif "glass" in nm:
        # Thin crisp green-tinted transparent glass so flame shines brightly through!
        nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        mix = nt.nodes.new("ShaderNodeMixShader")
        transp = nt.nodes.new("ShaderNodeBsdfTransparent")
        transp.inputs["Color"].default_value = (0.76, 1.0, 0.88, 1.0)
        gloss = nt.nodes.new("ShaderNodeBsdfGlossy")
        gloss.inputs["Color"].default_value = (0.78, 1.0, 0.90, 1.0)
        gloss.inputs["Roughness"].default_value = 0.05
        fresnel = nt.nodes.new("ShaderNodeLayerWeight")
        fresnel.inputs["Blend"].default_value = 0.22
        nt.links.new(fresnel.outputs["Fresnel"], mix.inputs["Fac"])
        nt.links.new(transp.outputs["BSDF"], mix.inputs[1])
        nt.links.new(gloss.outputs["BSDF"], mix.inputs[2])
        nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])
    else:
        # Aged railway brass with subtle roughness variation
        is_dark = "guard" in nm or "mid_ring" in nm or "bail" in nm or "top_ring" in nm or "lug" in nm
        bsdf.inputs["Base Color"].default_value = (
            (0.48, 0.35, 0.14, 1.0) if is_dark else (0.86, 0.62, 0.24, 1.0)
        )
        bsdf.inputs["Metallic"].default_value = 0.93
        bsdf.inputs["Roughness"].default_value = 0.28 if is_dark else 0.20

# Hanging rusted iron chain rod above pivot
bpy.ops.mesh.primitive_cylinder_add(radius=0.008, depth=0.65, location=(0, 0, pivot_z + 0.32))
chain_rod = bpy.context.active_object
chain_rod.name = "IronChain"
chain_mat = bpy.data.materials.new("RustedIron")
chain_mat.use_nodes = True
cb = chain_mat.node_tree.nodes["Principled BSDF"]
cb.inputs["Base Color"].default_value = (0.16, 0.14, 0.13, 1.0)
cb.inputs["Metallic"].default_value = 0.85
cb.inputs["Roughness"].default_value = 0.55
chain_rod.data.materials.append(chain_mat)

# Wet dark wooden railway platform deck below lantern (procedural grain + sheen!)
wood_mat = bpy.data.materials.new("WetWood")
wood_mat.use_nodes = True
wt = wood_mat.node_tree
wb = wt.nodes["Principled BSDF"]
tex_coord = wt.nodes.new("ShaderNodeTexCoord")
mapping = wt.nodes.new("ShaderNodeMapping")
mapping.inputs["Scale"].default_value = (2.0, 22.0, 1.0)
noise = wt.nodes.new("ShaderNodeTexNoise")
noise.inputs["Scale"].default_value = 8.0
noise.inputs["Detail"].default_value = 6.0
noise.inputs["Roughness"].default_value = 0.65
ramp = wt.nodes.new("ShaderNodeValToRGB")
ramp.color_ramp.elements[0].position = 0.25
ramp.color_ramp.elements[0].color = (0.04, 0.032, 0.025, 1.0)
ramp.color_ramp.elements[1].position = 0.78
ramp.color_ramp.elements[1].color = (0.11, 0.082, 0.056, 1.0)
bump = wt.nodes.new("ShaderNodeBump")
bump.inputs["Strength"].default_value = 0.18
bump.inputs["Distance"].default_value = 0.01
wt.links.new(tex_coord.outputs["Object"], mapping.inputs["Vector"])
wt.links.new(mapping.outputs["Vector"], noise.inputs["Vector"])
wt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
wt.links.new(ramp.outputs["Color"], wb.inputs["Base Color"])
wt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
wt.links.new(bump.outputs["Normal"], wb.inputs["Normal"])
wb.inputs["Roughness"].default_value = 0.22
if "Specular IOR Level" in wb.inputs:
    wb.inputs["Specular IOR Level"].default_value = 0.72

for i in range(-5, 6):
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, i * 0.28, -0.20))
    plank = bpy.context.active_object
    plank.scale = (4.6, 0.258, 0.06)
    plank.data.materials.append(wood_mat)

# Soft misty dark backdrop wall behind so rim silhouette & emerald halo pop cleanly
bpy.ops.mesh.primitive_plane_add(size=10.0, location=(0.0, 2.0, 1.2), rotation=(math.radians(90), 0, 0))
bg_plane = bpy.context.active_object
bg_mat = bpy.data.materials.new("BackMist")
bg_mat.use_nodes = True
bb = bg_mat.node_tree.nodes["Principled BSDF"]
bb.inputs["Base Color"].default_value = (0.025, 0.065, 0.105, 1.0)
bb.inputs["Roughness"].default_value = 0.92
bg_plane.data.materials.append(bg_mat)

# Emerald flickering point light INSIDE the glass globe (parented to pivot so it swings with lantern!)
pl_data = bpy.data.lights.new("EmeraldLight", type="POINT")
pl_data.color = (0.18, 1.0, 0.56)
pl_data.energy = 16.0
pl_data.shadow_soft_size = 0.024  # sharp eerie cage-bar shadow projections!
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
rim_data.energy = 48.0
rim_data.size = 1.4
rim_obj = bpy.data.objects.new("MoonRim", rim_data)
scene.collection.objects.link(rim_obj)
rim_obj.location = (-1.6, 0.9, 1.4)
rim_dir = Vector((0, 0, 0.28)) - rim_obj.location
rim_obj.rotation_euler = rim_dir.to_track_quat("-Z", "Y").to_euler()

# Subtle warm front fill so aged brass shines beautifully
fill_data = bpy.data.lights.new("WarmFill", type="AREA")
fill_data.color = (1.0, 0.80, 0.56)
fill_data.energy = 9.0
fill_data.size = 1.8
fill_obj = bpy.data.objects.new("WarmFill", fill_data)
scene.collection.objects.link(fill_obj)
fill_obj.location = (1.3, -1.7, 0.65)
fill_dir = Vector((0, 0, 0.26)) - fill_obj.location
fill_obj.rotation_euler = fill_dir.to_track_quat("-Z", "Y").to_euler()

# Camera aimed smoothly at the swinging lantern center
cam_data = bpy.data.cameras.new("Cam")
cam_data.lens = 45.0
cam_obj = bpy.data.objects.new("Cam", cam_data)
scene.collection.objects.link(cam_obj)
scene.camera = cam_obj

# Keyframe REAL 3D motion across all 144 frames (6.0 seconds @ 24 fps)
target = Vector((0.0, 0.0, 0.24))
for f in range(1, 145):
    t = (f - 1) / 24.0
    # Realistic pendulum sway + subtle twist revealing filler cap & guard bars
    pivot.rotation_euler = (
        math.radians(4.5 * math.sin(2.0 * math.pi * t / 4.2 + 0.6)),
        math.radians(13.5 * math.sin(2.0 * math.pi * t / 3.0)),
        math.radians(24.0 * math.sin(2.0 * math.pi * t / 6.0)),
    )
    pivot.keyframe_insert(data_path="rotation_euler", frame=f)

    # Organic flickering flame energy & subtle teardrop wobble
    flk = 1.0 + 0.22 * math.sin(11.3 * t) * math.sin(4.7 * t) + 0.08 * math.cos(19.1 * t)
    pl_data.energy = 16.0 * flk
    pl_data.keyframe_insert(data_path="energy", frame=f)
    if flame_emit_node:
        flame_emit_node.inputs["Strength"].default_value = 34.0 * flk
        flame_emit_node.inputs["Strength"].keyframe_insert(data_path="default_value", frame=f)
    if flame_obj:
        sc_z = 1.0 + 0.14 * math.sin(13.1 * t)
        sc_xy = 1.0 + 0.06 * math.cos(9.7 * t)
        flame_obj.scale = (sc_xy, sc_xy, sc_z)
        flame_obj.keyframe_insert(data_path="scale", frame=f)

    # Smooth cinematic arc camera push-in
    ang = math.radians(-26.0 + 52.0 * (t / 6.0))
    dist = 1.18 - 0.18 * math.sin(math.pi * t / 6.0)
    cam_obj.location = (
        math.sin(ang) * dist,
        -math.cos(ang) * dist,
        0.34 + 0.05 * math.sin(2.0 * math.pi * t / 6.0),
    )
    dvec = target - cam_obj.location
    cam_obj.rotation_euler = dvec.to_track_quat("-Z", "Y").to_euler()
    cam_obj.keyframe_insert(data_path="location", frame=f)
    cam_obj.keyframe_insert(data_path="rotation_euler", frame=f)

if BENCHMARK:
    t0 = time.time()
    scene.frame_set(36)
    scene.render.filepath = os.path.join(ROOT, "bench_f36.png")
    bpy.ops.render.render(write_still=True)
    print(f"BENCHMARK FRAME 36 ({RES_X}x{RES_Y}, {SAMPLES}spp) DONE IN {time.time() - t0:.2f}s")
else:
    t0 = time.time()
    scene.render.filepath = os.path.join(FRAMES_DIR, "frame_")
    bpy.ops.render.render(animation=True)
    print(f"ALL 144 FRAMES ({RES_X}x{RES_Y}, {SAMPLES}spp) DONE IN {time.time() - t0:.2f}s")
