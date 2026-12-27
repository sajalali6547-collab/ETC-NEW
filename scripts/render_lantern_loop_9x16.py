"""Headless Blender 4.0.2 EEVEE script (via xvfb-run):
Vertical 9:16 "1-Rule" Viral Horror Loop Short (16.0s @ 24fps = 384 frames).

Assets (all watertight Sculta 0.5.1 GLBs):
  - runs/blender_lantern_demo/lantern.glb (13 parts)
  - runs/horror_loop_9x16/clock.glb (8 parts)
  - runs/horror_loop_9x16/shadow_figure.glb (10 parts)

Every 4.0s pendulum cycle triggers the 1-Rule escalation:
  Cycle 1 (f1..96):    Empty platform, clock 12:00.
  Cycle 2 (f97..192):  Shadow figure appears far back (y=5.2m), eyes OFF.
  Cycle 3 (f193..288): Teleports closer (y=2.65m), tilted head, eyes dimly lit, clock slips backward.
  Cycle 4 (f289..384): Flicker blackout -> looms right behind lantern (y=1.05m -> 0.78m lunge),
                       blazing eyes, camera shake -> blackout -> sparks back empty matching Frame 1!
"""

import math
import os
import sys
import time
import bpy
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
BENCHMARK = "--benchmark" in argv
RES_X, RES_Y = 540, 960
SAMPLES = 4
F_START, F_END = 1, 384
for a in argv:
    if a.startswith("--res="):
        w, h = a.split("=", 1)[1].lower().split("x")
        RES_X, RES_Y = int(w), int(h)
    elif a.startswith("--samples="):
        SAMPLES = int(a.split("=", 1)[1])
    elif a.startswith("--range="):
        s, e = a.split("=", 1)[1].split(",")
        F_START, F_END = int(s), int(e)

ROOT = os.path.abspath("runs/horror_loop_9x16")
LANTERN_GLB = os.path.abspath("runs/blender_lantern_demo/lantern.glb")
CLOCK_GLB = os.path.join(ROOT, "clock.glb")
SHADOW_GLB = os.path.join(ROOT, "shadow_figure.glb")
FRAMES_DIR = os.path.join(ROOT, "frames")
os.makedirs(FRAMES_DIR, exist_ok=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene

# Fast, clean EEVEE setup (per blender-horror-3d skill)
scene.render.engine = "BLENDER_EEVEE"
eevee = scene.eevee
eevee.taa_render_samples = SAMPLES
eevee.use_bloom = True
eevee.bloom_threshold = 0.80
eevee.bloom_knee = 0.45
eevee.bloom_radius = 6.2
eevee.bloom_intensity = 0.13
eevee.bloom_color = (0.24, 1.0, 0.58)
eevee.use_ssr = False
eevee.use_gtao = False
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

# Dark misty teal-blue midnight world
world = bpy.data.worlds.new("NightWorld")
scene.world = world
world.use_nodes = True
wn = world.node_tree.nodes
wl = world.node_tree.links
wn.clear()
w_out = wn.new("ShaderNodeOutputWorld")
w_bg = wn.new("ShaderNodeBackground")
w_bg.inputs["Color"].default_value = (0.012, 0.032, 0.062, 1.0)
w_bg.inputs["Strength"].default_value = 0.85
wl.new(w_bg.outputs["Background"], w_out.inputs["Surface"])


def import_group(glb_path, name):
    before = set(scene.objects)
    bpy.ops.import_scene.gltf(filepath=glb_path)
    objs = [o for o in scene.objects if o not in before and o.type == "MESH"]
    bpy.context.view_layer.update()
    return objs


def parent_keep_world(objs, pivot):
    bpy.context.view_layer.update()  # CRITICAL per blender-horror-3d skill
    for o in objs:
        wm = o.matrix_world.copy()
        o.parent = pivot
        o.matrix_parent_inverse = pivot.matrix_world.inverted()
        o.matrix_world = wm
    bpy.context.view_layer.update()


# ---------------------------------------------------------------------------
# 1. Hero Railway Lantern (foreground, raised slightly so platform extends behind)
# ---------------------------------------------------------------------------
lantern_objs = import_group(LANTERN_GLB, "Lantern")
for o in lantern_objs:
    o.location.z += 0.06
bpy.context.view_layer.update()
lpts = [o.matrix_world @ Vector(v) for o in lantern_objs for v in o.bound_box]
lz_top = max(p.z for p in lpts)
pivot_z = lz_top - 0.025

lantern_pivot = bpy.data.objects.new("LanternPivot", None)
scene.collection.objects.link(lantern_pivot)
lantern_pivot.location = (0.0, 0.0, pivot_z)
parent_keep_world(lantern_objs, lantern_pivot)

flame_obj = None
flame_emit = None
flame_center = Vector((0.0, 0.0, 0.289))
for o in lantern_objs:
    nm = o.name.lower()
    if "flame" in nm:
        flame_obj = o
        fpts = [o.matrix_world @ Vector(v) for v in o.bound_box]
        flame_center = sum(fpts, Vector((0, 0, 0))) / len(fpts)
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
        em.inputs["Color"].default_value = (0.14, 1.0, 0.48, 1.0)
        em.inputs["Strength"].default_value = 9.5
        nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
        flame_emit = em
        o.visible_shadow = False
    elif "glass" in nm:
        nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        mix = nt.nodes.new("ShaderNodeMixShader")
        transp = nt.nodes.new("ShaderNodeBsdfTransparent")
        transp.inputs["Color"].default_value = (0.82, 1.0, 0.90, 1.0)
        gloss = nt.nodes.new("ShaderNodeBsdfGlossy")
        gloss.inputs["Color"].default_value = (0.80, 1.0, 0.90, 1.0)
        gloss.inputs["Roughness"].default_value = 0.07
        fres = nt.nodes.new("ShaderNodeLayerWeight")
        fres.inputs["Blend"].default_value = 0.22
        nt.links.new(fres.outputs["Fresnel"], mix.inputs["Fac"])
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

# Hanging iron chain rod extending upward out of frame
bpy.ops.mesh.primitive_cylinder_add(radius=0.008, depth=2.6, location=(0.0, 0.0, pivot_z + 1.29))
chain_rod = bpy.context.active_object
chain_rod.name = "IronChain"
iron_mat = bpy.data.materials.new("RustedIron")
iron_mat.use_nodes = True
ib = iron_mat.node_tree.nodes["Principled BSDF"]
ib.inputs["Base Color"].default_value = (0.14, 0.13, 0.12, 1.0)
ib.inputs["Metallic"].default_value = 0.85
ib.inputs["Roughness"].default_value = 0.52
chain_rod.data.materials.append(iron_mat)

# ---------------------------------------------------------------------------
# 2. Haunted Station Clock (high on back arch/wall at y=4.6m, z=1.68m)
# ---------------------------------------------------------------------------
clock_objs = import_group(CLOCK_GLB, "Clock")
clock_pivot = bpy.data.objects.new("ClockPivot", None)
scene.collection.objects.link(clock_pivot)
clock_pivot.location = (0.52, 4.6, 1.98)
clock_pivot.scale = (1.15, 1.15, 1.15)
bpy.context.view_layer.update()

hour_hand = None
minute_hand = None
for o in clock_objs:
    nm = o.name.lower()
    o.parent = clock_pivot
    if "hour_hand" in nm:
        hour_hand = o
    elif "minute_hand" in nm:
        minute_hand = o
    if o.data.materials and "dial" in nm:
        mat = o.data.materials[0]
        mat.use_nodes = True
        bsdf = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf and "Emission Color" in bsdf.inputs:
            bsdf.inputs["Base Color"].default_value = (0.85, 0.80, 0.66, 1.0)
            bsdf.inputs["Emission Color"].default_value = (0.62, 0.66, 0.56, 1.0)
            bsdf.inputs["Emission Strength"].default_value = 0.65

# ---------------------------------------------------------------------------
# 3. Eerie Shadow Figure ("The Hat Man" silhouette + separate glowing eyes!)
# ---------------------------------------------------------------------------
shadow_objs = import_group(SHADOW_GLB, "ShadowFigure")
shadow_pivot = bpy.data.objects.new("ShadowPivot", None)
scene.collection.objects.link(shadow_pivot)
shadow_pivot.location = (0.0, 14.0, -0.35)  # starts hidden far behind wall
shadow_pivot.scale = (0.98, 0.98, 0.98)
bpy.context.view_layer.update()

eye_emits = []
seen_eye_mats = set()
head_pivot = bpy.data.objects.new("HeadPivot", None)
scene.collection.objects.link(head_pivot)
head_pivot.parent = shadow_pivot
head_pivot.location = (0.0, 0.0, 1.78)
bpy.context.view_layer.update()

for o in shadow_objs:
    nm = o.name.lower()
    if any(k in nm for k in ("head", "hat", "eye")):
        o.parent = head_pivot
        o.location.z -= 1.78  # preserve X/Y (eye_r has glTF instanced X=+0.088 offset!)
    else:
        o.parent = shadow_pivot
    if not o.data.materials:
        continue
    mat = o.data.materials[0]
    mat.use_nodes = True
    nt = mat.node_tree
    if "eye" in nm:
        o.visible_shadow = False
        if mat.name not in seen_eye_mats:
            seen_eye_mats.add(mat.name)
            nt.nodes.clear()
            out = nt.nodes.new("ShaderNodeOutputMaterial")
            em = nt.nodes.new("ShaderNodeEmission")
            em.inputs["Color"].default_value = (0.58, 1.0, 0.80, 1.0)
            em.inputs["Strength"].default_value = 0.0
            nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
            eye_emits.append(em)
    else:
        bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf:
            bsdf.inputs["Base Color"].default_value = (0.014, 0.020, 0.028, 1.0)
            bsdf.inputs["Roughness"].default_value = 0.92
            bsdf.inputs["Metallic"].default_value = 0.04

# ---------------------------------------------------------------------------
# 4. Wet Wooden Railway Platform Deck + Iron Station Pillars + Misty Backdrop
# ---------------------------------------------------------------------------
wood_mat = bpy.data.materials.new("WetWood")
wood_mat.use_nodes = True
wt = wood_mat.node_tree
wb = wt.nodes["Principled BSDF"]
tc = wt.nodes.new("ShaderNodeTexCoord")
mp = wt.nodes.new("ShaderNodeMapping")
mp.inputs["Scale"].default_value = (1.6, 22.0, 1.0)
ns = wt.nodes.new("ShaderNodeTexNoise")
ns.inputs["Scale"].default_value = 7.5
ns.inputs["Detail"].default_value = 6.0
ns.inputs["Roughness"].default_value = 0.65
rmp = wt.nodes.new("ShaderNodeValToRGB")
rmp.color_ramp.elements[0].position = 0.25
rmp.color_ramp.elements[0].color = (0.032, 0.026, 0.022, 1.0)
rmp.color_ramp.elements[1].position = 0.78
rmp.color_ramp.elements[1].color = (0.12, 0.09, 0.064, 1.0)
bmp = wt.nodes.new("ShaderNodeBump")
bmp.inputs["Strength"].default_value = 0.22
bmp.inputs["Distance"].default_value = 0.01
wt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
wt.links.new(mp.outputs["Vector"], ns.inputs["Vector"])
wt.links.new(ns.outputs["Fac"], rmp.inputs["Fac"])
wt.links.new(rmp.outputs["Color"], wb.inputs["Base Color"])
wt.links.new(ns.outputs["Fac"], bmp.inputs["Height"])
wt.links.new(bmp.outputs["Normal"], wb.inputs["Normal"])
wb.inputs["Roughness"].default_value = 0.23
if "Specular IOR Level" in wb.inputs:
    wb.inputs["Specular IOR Level"].default_value = 0.78

for i in range(-4, 24):
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, i * 0.34, -0.38))
    plank = bpy.context.active_object
    plank.scale = (5.4, 0.315, 0.06)
    plank.data.materials.append(wood_mat)

# Station iron corridor pillars framing the figure's approach
for py in (2.35, 4.95):
    for px in (-1.22, 1.22):
        bpy.ops.mesh.primitive_cylinder_add(radius=0.075, depth=4.4, location=(px, py, 1.85))
        pil = bpy.context.active_object
        pil.data.materials.append(iron_mat)

# Deep misty teal-blue backdrop wall at y=7.2m (hides parked shadow_figure at y=14m)
bpy.ops.mesh.primitive_plane_add(size=16.0, location=(0.0, 7.2, 2.2), rotation=(math.radians(90), 0, 0))
bg_plane = bpy.context.active_object
bg_mat = bpy.data.materials.new("BackMist")
bg_mat.use_nodes = True
bt = bg_mat.node_tree
bb = bt.nodes["Principled BSDF"]
btc = bt.nodes.new("ShaderNodeTexCoord")
bno = bt.nodes.new("ShaderNodeTexNoise")
bno.inputs["Scale"].default_value = 2.6
bno.inputs["Detail"].default_value = 4.0
brp = bt.nodes.new("ShaderNodeValToRGB")
brp.color_ramp.elements[0].position = 0.25
brp.color_ramp.elements[0].color = (0.010, 0.032, 0.058, 1.0)
brp.color_ramp.elements[1].position = 0.80
brp.color_ramp.elements[1].color = (0.038, 0.095, 0.145, 1.0)
bt.links.new(btc.outputs["Generated"], bno.inputs["Vector"])
bt.links.new(bno.outputs["Fac"], brp.inputs["Fac"])
bt.links.new(brp.outputs["Color"], bb.inputs["Base Color"])
bb.inputs["Roughness"].default_value = 0.96
bg_plane.data.materials.append(bg_mat)

# ---------------------------------------------------------------------------
# 5. Horror Lighting Triad
# ---------------------------------------------------------------------------
# Emerald flickering point light inside lantern globe
pl_data = bpy.data.lights.new("EmeraldLight", type="POINT")
pl_data.color = (0.14, 1.0, 0.52)
pl_data.energy = 20.0
pl_data.shadow_soft_size = 0.03
pl_obj = bpy.data.objects.new("EmeraldLight", pl_data)
scene.collection.objects.link(pl_obj)
pl_obj.location = flame_center
bpy.context.view_layer.update()
pl_obj.parent = lantern_pivot
pl_obj.matrix_parent_inverse = lantern_pivot.matrix_world.inverted()
pl_obj.location = flame_center

# Cold moonlight backlight rim behind corridor (silhouettes the Hat Man eerily!)
rim_data = bpy.data.lights.new("MoonRim", type="AREA")
rim_data.color = (0.48, 0.74, 1.0)
rim_data.energy = 165.0
rim_data.size = 2.8
rim_obj = bpy.data.objects.new("MoonRim", rim_data)
scene.collection.objects.link(rim_obj)
rim_obj.location = (-1.1, 6.2, 2.55)
rim_obj.rotation_euler = (Vector((0.0, 1.8, 0.8)) - rim_obj.location).to_track_quat("-Z", "Y").to_euler()

# Subtle warm front-right fill so aged brass shines beautifully
fill_data = bpy.data.lights.new("WarmFill", type="AREA")
fill_data.color = (1.0, 0.80, 0.54)
fill_data.energy = 13.0
fill_data.size = 1.6
fill_obj = bpy.data.objects.new("WarmFill", fill_data)
scene.collection.objects.link(fill_obj)
fill_obj.location = (1.25, -1.55, 0.78)
fill_obj.rotation_euler = (Vector((0.0, 0.0, 0.35)) - fill_obj.location).to_track_quat("-Z", "Y").to_euler()

# Soft eerie green mist glow pool further down platform (makes Hat Man silhouette POP!)
mist_data = bpy.data.lights.new("CorridorGlow", type="POINT")
mist_data.color = (0.16, 0.92, 0.62)
mist_data.energy = 135.0
mist_data.use_shadow = False
mist_obj = bpy.data.objects.new("CorridorGlow", mist_data)
scene.collection.objects.link(mist_obj)
mist_obj.location = (0.0, 5.6, 1.55)

# ---------------------------------------------------------------------------
# 6. Camera (vertical 9:16 portrait hero composition)
# ---------------------------------------------------------------------------
cam_data = bpy.data.cameras.new("Cam")
cam_data.lens = 30.0
cam_obj = bpy.data.objects.new("Cam", cam_data)
scene.collection.objects.link(cam_obj)
scene.camera = cam_obj

# ---------------------------------------------------------------------------
# 7. Animate 16.0s (384 frames @ 24fps) — 4 pendulum cycles, seamless loop!
# ---------------------------------------------------------------------------
for f in range(1, 385):
    t = (f - 1) / 24.0
    # 4 exact 4.0s cycles -> t=0 and t=16 both at sin(0) = 0 for seamless loop!
    amp_deg = 22.0 if t < 12.0 else (28.0 if t < 15.2 else 18.0)
    # Use smooth pendulum sway crossing center cleanly at t=1, 3, 5, 7, 9, 11, 13, 15
    swing = math.sin(2.0 * math.pi * t / 4.0)
    lantern_pivot.rotation_euler = (
        math.radians(3.5 * math.sin(2.0 * math.pi * t / 4.0 + 0.5)),
        math.radians(amp_deg * swing),
        math.radians(16.0 * math.sin(2.0 * math.pi * t / 8.0)),
    )
    lantern_pivot.keyframe_insert(data_path="rotation_euler", frame=f)

    # Organic flame flicker + violent blackout right before final reveal & loop cut
    flk = 1.0 + 0.22 * math.sin(11.3 * t) * math.sin(4.7 * t) + 0.08 * math.cos(19.1 * t)
    if 13.08 <= t <= 13.42:
        # Cycle 4 blackout flicker hiding teleport!
        flk = 0.06 if (f % 3 != 0) else 0.30
    elif 15.33 <= t <= 15.66:
        # End pitch-black snap for seamless viral loop!
        flk = 0.015
    elif t > 15.66:
        # Re-ignite smoothly matching Frame 1
        flk = min(1.0, (t - 15.66) / 0.28) * 1.0
    elif 8.85 <= t <= 9.05:
        flk *= 0.45  # subtle sputter at Cycle 3 teleport

    pl_data.energy = 20.0 * flk
    pl_data.keyframe_insert(data_path="energy", frame=f)
    mist_data.energy = (135.0 if not (15.33 <= t <= 15.66) else 2.0) * (0.85 + 0.15 * math.sin(1.8 * t))
    mist_data.keyframe_insert(data_path="energy", frame=f)
    rim_data.energy = 165.0 if not (15.33 <= t <= 15.66) else 4.0
    rim_data.keyframe_insert(data_path="energy", frame=f)
    fill_data.energy = 13.0 if not (15.33 <= t <= 15.66) else 0.5
    fill_data.keyframe_insert(data_path="energy", frame=f)
    if flame_emit:
        flame_emit.inputs["Strength"].default_value = 9.5 * flk
        flame_emit.inputs["Strength"].keyframe_insert(data_path="default_value", frame=f)
    if flame_obj:
        sc_z = 1.0 + 0.14 * math.sin(13.1 * t)
        sc_xy = 1.0 + 0.06 * math.cos(9.7 * t)
        flame_obj.scale = (sc_xy, sc_xy, sc_z)
        flame_obj.keyframe_insert(data_path="scale", frame=f)

    # Haunted Station Clock hands: 12:00 -> slips backward -> spins erratically -> resets 12:00
    if minute_hand and hour_hand:
        if t < 4.8:
            m_ang = 0.0
            h_ang = 0.0
        elif t < 9.0:
            # Ticks backward to 11:55
            m_ang = math.radians(30.0 * ((t - 4.8) / 4.2))
            h_ang = math.radians(2.5 * ((t - 4.8) / 4.2))
        elif t < 15.33:
            # Creepy reverse spin accelerating!
            u = (t - 9.0) / 6.33
            m_ang = math.radians(30.0 + 540.0 * (u * u))
            h_ang = math.radians(2.5 + 45.0 * (u * u))
        else:
            # Snap back to 12:00 during blackout for loop!
            m_ang = 0.0
            h_ang = 0.0
        minute_hand.rotation_euler = (0.0, m_ang, 0.0)
        hour_hand.rotation_euler = (0.0, h_ang, 0.0)
        minute_hand.keyframe_insert(data_path="rotation_euler", frame=f)
        hour_hand.keyframe_insert(data_path="rotation_euler", frame=f)

    # Shadow Figure 1-Rule Teleportation
    eye_s = 0.0
    head_tilt = 0.0
    lean_x = 0.0
    if t < 4.95 or t >= 15.55:
        # Cycle 1 & Loop reset: EMPTY platform
        shadow_pivot.location = (0.0, 14.0, -0.35)
    elif t < 8.95:
        # Cycle 2: Far back in mist, no glowing eyes yet
        shadow_pivot.location = (0.08, 5.20, -0.35)
        eye_s = 0.0
        head_tilt = 2.0
    elif t < 13.25:
        # Cycle 3: Midground, tilted head, faint eerie glowing eyes!
        shadow_pivot.location = (-0.06, 2.65, -0.35)
        eye_s = 4.2 + 1.2 * math.sin(9.0 * t)
        head_tilt = 8.0
    elif t < 14.55:
        # Cycle 4 Reveal: RIGHT BEHIND LANTERN, looming huge!
        shadow_pivot.location = (0.02, 1.32, -0.35)
        eye_s = 16.0 + 3.0 * math.sin(15.0 * t)
        head_tilt = -12.0
    else:
        # Final Lunge before blackout!
        u = min(1.0, (t - 14.55) / 0.78)
        shadow_pivot.location = (0.0, 1.32 - 0.36 * u, -0.35)
        eye_s = 26.0
        head_tilt = -14.0
        lean_x = 9.0 * u

    shadow_pivot.rotation_euler = (math.radians(lean_x), 0.0, 0.0)
    shadow_pivot.keyframe_insert(data_path="location", frame=f)
    shadow_pivot.keyframe_insert(data_path="rotation_euler", frame=f)
    for em in eye_emits:
        em.inputs["Strength"].default_value = eye_s
        em.inputs["Strength"].keyframe_insert(data_path="default_value", frame=f)
    head_pivot.rotation_euler = (0.0, math.radians(head_tilt), 0.0)
    head_pivot.keyframe_insert(data_path="rotation_euler", frame=f)

    # Camera creep-in + terror shake during Cycle 4 lunge (loops cleanly back to start!)
    shake_x = 0.0
    shake_z = 0.0
    if 13.3 <= t < 15.33:
        mag = 0.008 + 0.026 * ((t - 13.3) / 2.03)
        shake_x = mag * math.sin(41.0 * t)
        shake_z = mag * math.cos(37.0 * t)
    push = 0.0 if t >= 15.55 else 0.24 * (math.sin(math.pi * min(1.0, t / 15.33)) ** 1.1)
    cam_obj.location = (
        0.04 * math.sin(2.0 * math.pi * t / 16.0) + shake_x,
        -1.92 + push,
        0.58 + 0.04 * math.sin(2.0 * math.pi * t / 16.0) + shake_z,
    )
    target = Vector((0.0, 0.65, 0.72 + (0.14 if 13.3 <= t < 15.33 else 0.0)))
    cam_obj.rotation_euler = (target - cam_obj.location).to_track_quat("-Z", "Y").to_euler()
    cam_obj.keyframe_insert(data_path="location", frame=f)
    cam_obj.keyframe_insert(data_path="rotation_euler", frame=f)

# Use CONSTANT interpolation for shadow teleport location so it SNAPS instantaneously!
if shadow_pivot.animation_data and shadow_pivot.animation_data.action:
    for fc in shadow_pivot.animation_data.action.fcurves:
        if fc.data_path == "location":
            for kp in fc.keyframe_points:
                kp.interpolation = "CONSTANT"

if BENCHMARK:
    test_frames = [1, 145, 240, 340, 360]
    times = []
    for tf in test_frames:
        t0 = time.time()
        scene.frame_set(tf)
        scene.render.filepath = os.path.join(ROOT, f"bench_f{tf:03d}.png")
        bpy.ops.render.render(write_still=True)
        dt = time.time() - t0
        times.append(dt)
        print(f"BENCH f{tf:03d}: {dt:.2f}s")
    print(f"STEADY AVG ({RES_X}x{RES_Y}, {SAMPLES}spp): {sum(times[1:])/len(times[1:]):.2f}s/frame")
else:
    t0 = time.time()
    scene.render.filepath = os.path.join(FRAMES_DIR, "frame_")
    bpy.ops.render.render(animation=True)
    print(f"LOOP FRAMES {F_START}..{F_END} ({RES_X}x{RES_Y}, {SAMPLES}spp) DONE IN {time.time() - t0:.2f}s")
