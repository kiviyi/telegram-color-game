"""Low-poly models for the shooter: soldiers and weapons.

Usage (from the repository root):

    "C:\\Program Files\\Blender Foundation\\Blender 5.3\\blender.exe" \
        --background --factory-startup --python tools/build_shooter_assets.py

Outputs
-------
web/assets/shooter-assets.glb   models used by web/shooter.js
web/assets/previews/soldiers.png  preview of both team variants

Model conventions
-----------------
* Models are built in Blender (Z-up) and exported to glTF (Y-up), so they line
  up with the map without any extra rotation.
* Characters face -Y in Blender, which becomes +Z in glTF (Three.js).
* The soldier is split into named meshes by role so the game can recolour it per
  team (team vs team) or per player (free for all):
      Soldier_Body   uniform fabric        -> team colour / player hue
      Soldier_Accent shoulder stripes       -> bright accent colour
      Soldier_Gear   vest, belt, backpack  -> dark gear
      Soldier_Boots  footwear              -> dark gear
      Soldier_Visor  visor glass           -> emissive
* Every weapon has a `<Name>_Muzzle` empty that marks the muzzle position.
"""

import math
import os
import sys

import bpy
from mathutils import Vector

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(SCRIPT_DIR)
sys.path.insert(0, SCRIPT_DIR)

import map_lib  # noqa: E402

ASSET_DIR = os.path.join(ROOT, "web", "assets")
PREVIEW_DIR = os.path.join(ASSET_DIR, "previews")
GLB_PATH = os.path.join(ASSET_DIR, "shooter-assets.glb")

os.makedirs(PREVIEW_DIR, exist_ok=True)


# --------------------------------------------------------------------------
# materials
# --------------------------------------------------------------------------

ASSET_MATERIALS = {}


def build_asset_materials():
    map_lib.build_materials()
    ASSET_MATERIALS.clear()
    ASSET_MATERIALS["Uniform"] = map_lib.mat("Paint_Blue")
    ASSET_MATERIALS["Accent"] = map_lib.mat("Paint_Yellow")
    ASSET_MATERIALS["Gear"] = map_lib.mat("Metal_Dark")
    ASSET_MATERIALS["Boots"] = map_lib.mat("Rubber")
    ASSET_MATERIALS["Visor"] = map_lib.mat("Screen_Cyan")
    ASSET_MATERIALS["Gunmetal"] = map_lib.mat("Metal_Dark")
    ASSET_MATERIALS["GunLight"] = map_lib.mat("Metal_Panel")
    ASSET_MATERIALS["GunGrip"] = map_lib.mat("Rubber")
    ASSET_MATERIALS["GunAccent"] = map_lib.mat("Paint_Orange")
    ASSET_MATERIALS["Frag"] = map_lib.mat("Paint_Green")
    ASSET_MATERIALS["Smoke"] = map_lib.mat("Paint_Blue")


# --------------------------------------------------------------------------
# soldier
# --------------------------------------------------------------------------

def build_soldier(name, coll, uniform="Uniform", accent="Accent"):
    """Low-poly soldier, ~1.95 m tall, facing -Y."""
    body = map_lib.mat(uniform)
    accent_mat = map_lib.mat(accent)
    gear = ASSET_MATERIALS["Gear"]
    boots = ASSET_MATERIALS["Boots"]
    visor = ASSET_MATERIALS["Visor"]

    map_lib.boxes(f"{name}_Body", [
        # legs
        ((0.21, 0.23, 0.80), (0.155, 0.0, 0.46)),
        ((0.21, 0.23, 0.80), (-0.155, 0.0, 0.46)),
        # hips
        ((0.45, 0.26, 0.24), (0.0, 0.0, 0.96)),
        # torso
        ((0.48, 0.28, 0.58), (0.0, 0.0, 1.36)),
        # neck
        ((0.15, 0.15, 0.10), (0.0, 0.0, 1.69)),
        # head
        ((0.23, 0.25, 0.25), (0.0, 0.0, 1.86)),
        # upper arms
        ((0.14, 0.15, 0.30), (0.315, 0.0, 1.38)),
        ((0.14, 0.15, 0.30), (-0.315, 0.0, 1.38)),
        # forearms
        ((0.12, 0.13, 0.30), (0.315, -0.04, 1.07)),
        ((0.12, 0.13, 0.30), (-0.315, -0.04, 1.07)),
        # hands
        ((0.11, 0.13, 0.12), (0.30, -0.09, 0.86)),
        ((0.11, 0.13, 0.12), (-0.30, -0.09, 0.86)),
    ], body, coll, kind="character", collider=False)

    map_lib.boxes(f"{name}_Accent", [
        # shoulder stripes
        ((0.17, 0.22, 0.05), (0.315, 0.0, 1.64)),
        ((0.17, 0.22, 0.05), (-0.315, 0.0, 1.64)),
        # chest stripe
        ((0.10, 0.04, 0.42), (0.13, -0.15, 1.36)),
        # helmet band
        ((0.31, 0.33, 0.04), (0.0, 0.0, 1.95)),
    ], accent_mat, coll, kind="character", collider=False)

    map_lib.boxes(f"{name}_Gear", [
        # helmet
        ((0.29, 0.31, 0.16), (0.0, 0.0, 1.99)),
        ((0.31, 0.16, 0.06), (0.0, -0.16, 1.94)),
        # vest
        ((0.52, 0.34, 0.44), (0.0, 0.0, 1.40)),
        # belt
        ((0.49, 0.30, 0.09), (0.0, 0.0, 1.07)),
        # backpack
        ((0.36, 0.20, 0.38), (0.0, 0.24, 1.42)),
        # pouches
        ((0.12, 0.10, 0.14), (0.20, -0.18, 1.20)),
        ((0.12, 0.10, 0.14), (-0.20, -0.18, 1.20)),
    ], gear, coll, kind="character", collider=False)

    map_lib.boxes(f"{name}_Boots", [
        ((0.25, 0.32, 0.12), (0.155, -0.03, 0.06)),
        ((0.25, 0.32, 0.12), (-0.155, -0.03, 0.06)),
    ], boots, coll, kind="character", collider=False)

    map_lib.box(f"{name}_Visor", (0.25, 0.05, 0.10), (0.0, -0.13, 1.87), visor, coll,
                kind="character", collider=False)


# --------------------------------------------------------------------------
# weapons
# --------------------------------------------------------------------------

WEAPONS = {
    "Pistol": {
        "parts": [
            ((0.055, 0.26, 0.075), (0.0, -0.04, 0.05)),   # slide
            ((0.05, 0.20, 0.03), (0.0, -0.04, 0.005)),     # frame
            ((0.05, 0.09, 0.15), (0.0, 0.045, -0.06)),    # grip
            ((0.035, 0.05, 0.02), (0.0, -0.02, -0.015)),  # trigger guard
        ],
        "muzzle": (0.0, -0.18, 0.05),
        "scale": 1.0,
    },
    "Rifle": {
        "parts": [
            ((0.075, 0.52, 0.11), (0.0, 0.02, 0.03)),      # receiver
            ((0.05, 0.40, 0.05), (0.0, -0.42, 0.045)),     # barrel
            ((0.09, 0.26, 0.10), (0.0, -0.26, 0.04)),      # handguard
            ((0.07, 0.11, 0.22), (0.0, 0.02, -0.12)),      # magazine
            ((0.06, 0.10, 0.16), (0.0, 0.17, -0.08)),      # grip
            ((0.08, 0.24, 0.11), (0.0, 0.31, 0.03)),       # stock
            ((0.035, 0.06, 0.05), (0.0, -0.12, 0.10)),     # front sight
            ((0.035, 0.06, 0.05), (0.0, 0.16, 0.10)),      # rear sight
            ((0.05, 0.22, 0.02), (0.0, 0.02, 0.09)),       # top rail
        ],
        "muzzle": (0.0, -0.63, 0.045),
        "scale": 1.0,
    },
    "Shotgun": {
        "parts": [
            ((0.07, 0.46, 0.09), (0.0, -0.10, 0.04)),     # receiver
            ((0.055, 0.62, 0.055), (0.0, -0.62, 0.05)),    # barrel
            ((0.06, 0.18, 0.075), (0.0, -0.42, 0.005)),    # pump
            ((0.08, 0.26, 0.12), (0.0, 0.24, -0.01)),      # stock
            ((0.06, 0.10, 0.15), (0.0, 0.10, -0.09)),      # grip
        ],
        "muzzle": (0.0, -0.94, 0.05),
        "scale": 1.0,
    },
    "Sniper": {
        "parts": [
            ((0.07, 0.56, 0.10), (0.0, 0.02, 0.03)),      # receiver
            ((0.04, 0.78, 0.04), (0.0, -0.66, 0.05)),     # barrel
            ((0.10, 0.34, 0.11), (0.0, -0.28, 0.035)),    # handguard
            ((0.06, 0.11, 0.20), (0.0, 0.02, -0.11)),      # magazine
            ((0.06, 0.10, 0.16), (0.0, 0.17, -0.08)),      # grip
            ((0.08, 0.30, 0.12), (0.0, 0.34, 0.02)),       # stock
            ((0.05, 0.30, 0.03), (0.0, 0.0, 0.12)),        # scope rail
        ],
        "muzzle": (0.0, -1.06, 0.05),
        "scale": 1.0,
        "scope": ((0.07, 0.30, 0.07), (0.0, 0.0, 0.17)),
    },
}

GRENADES = {
    "Frag": {
        "parts": [
            ((0.13, 0.13, 0.17), (0.0, 0.0, 0.0)),
            ((0.06, 0.06, 0.05), (0.0, 0.0, 0.11)),
            ((0.02, 0.09, 0.02), (0.05, 0.0, 0.13)),
        ],
        "muzzle": (0.0, 0.0, 0.14),
    },
    "Smoke": {
        "parts": [
            ((0.12, 0.12, 0.20), (0.0, 0.0, 0.0)),
            ((0.07, 0.07, 0.04), (0.0, 0.0, 0.12)),
        ],
        "muzzle": (0.0, 0.0, 0.15),
    },
}


def build_weapons(coll):
    for name, spec in WEAPONS.items():
        parts = list(spec["parts"])
        metal = []
        dark = []
        for size, location in parts:
            (dark if size[2] < 0.05 else metal).append((size, location))
        map_lib.boxes(f"Weapon_{name}_Body", metal, ASSET_MATERIALS["GunLight"], coll,
                      kind="weapon", collider=False)
        map_lib.boxes(f"Weapon_{name}_Detail", dark, ASSET_MATERIALS["Gunmetal"], coll,
                      kind="weapon", collider=False)
        if "scope" in spec:
            size, location = spec["scope"]
            map_lib.cylinder(f"Weapon_{name}_Scope", size[0] / 2, size[1], location,
                             ASSET_MATERIALS["Gunmetal"], coll, rotation=(math.pi / 2, 0, 0),
                             segments=10, kind="weapon", collider=False)
        muzzle = spec["muzzle"]
        marker = map_lib.empty(f"Weapon_{name}_Muzzle", muzzle, coll, kind="weapon_muzzle")
        marker.empty_display_size = 0.05

    for name, spec in GRENADES.items():
        material = ASSET_MATERIALS["Frag"] if name == "Frag" else ASSET_MATERIALS["Smoke"]
        map_lib.boxes(f"Grenade_{name}_Body", spec["parts"], material,
                      coll, kind="weapon", collider=False)
        map_lib.empty(f"Grenade_{name}_Muzzle", spec["muzzle"], coll, kind="weapon_muzzle")


# --------------------------------------------------------------------------
# scene
# --------------------------------------------------------------------------

def build_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0
    world = bpy.data.worlds.new("World")
    world.use_nodes = True
    world.node_tree.nodes.get("Background").inputs[0].default_value = (0.36, 0.44, 0.55, 1.0)
    scene.world = world

    build_asset_materials()
    root = map_lib.make_collection("ShooterAssets")
    soldiers = map_lib.make_collection("Assets_Soldiers", root)
    weapons = map_lib.make_collection("Assets_Weapons", root)

    # two variants: team (blue/yellow) and free for all (orange/green)
    build_soldier("Soldier_TeamA", soldiers, "Paint_Blue", "Paint_White")
    build_soldier("Soldier_TeamB", soldiers, "Paint_Red", "Paint_Yellow")
    build_soldier("Soldier_Free", soldiers, "Paint_Orange", "Paint_Green")
    build_weapons(weapons)
    return scene


def export_glb():
    objects = []
    for collection in map_lib.COLLECTIONS.values():
        objects.extend(collection.objects)
    bpy.ops.object.select_all(action="DESELECT")
    for obj in objects:
        obj.select_set(True)
    if objects:
        bpy.context.view_layer.objects.active = objects[0]

    desired = dict(
        filepath=GLB_PATH,
        export_format="GLB",
        use_selection=True,
        export_apply=True,
        export_lights=False,
        export_extras=True,
        export_cameras=False,
        export_yup=True,
        export_materials="EXPORT",
        export_animations=False,
        export_texcoords=False,
        export_normals=True,
        export_draco_mesh_compression_enable=True,
        export_draco_mesh_compression_level=6,
    )
    supported = set(bpy.ops.export_scene.gltf.get_rna_type().properties.keys())
    bpy.ops.export_scene.gltf(**{k: v for k, v in desired.items() if k in supported})

    triangles = 0
    for obj in objects:
        if obj.type == "MESH" and obj.data:
            for polygon in obj.data.polygons:
                triangles += max(0, len(polygon.vertices) - 2)
    print(f"[assets] exported {GLB_PATH}")
    print(f"[assets] objects={len(objects)} triangles~{triangles} size={os.path.getsize(GLB_PATH)}")


def render_previews(scene):
    sun_data = bpy.data.lights.new("PreviewSun", type="SUN")
    sun_data.energy = 3.0
    sun = bpy.data.objects.new("PreviewSun", sun_data)
    scene.collection.objects.link(sun)
    sun.rotation_euler = (math.radians(60), 0.0, math.radians(200))

    scene.render.engine = "CYCLES"
    scene.cycles.samples = 24
    scene.cycles.use_denoising = True
    scene.render.resolution_x = 1400
    scene.render.resolution_y = 700
    scene.render.image_settings.file_format = "PNG"

    data = bpy.data.cameras.new("PreviewCamera")
    data.lens = 55
    camera = bpy.data.objects.new("PreviewCamera", data)
    scene.collection.objects.link(camera)
    camera.location = (0.0, -7.5, 2.3)
    camera.rotation_euler = (math.radians(78), 0.0, 0.0)
    scene.camera = camera

    for name, x in (("Soldier_TeamA", -1.6), ("Soldier_TeamB", 0.0), ("Soldier_Free", 1.6)):
        for obj in scene.objects:
            if obj.name.startswith("Soldier_") and not obj.name.startswith(name):
                obj.hide_render = True
        scene.render.filepath = os.path.join(PREVIEW_DIR, f"{name.lower()}.png")
        bpy.ops.render.render(write_still=True)
        print(f"[assets] preview {scene.render.filepath}")

    for obj in scene.objects:
        obj.hide_render = False


def main():
    scene = build_scene()
    bpy.context.view_layer.update()
    export_glb()
    if "--no-previews" not in sys.argv:
        render_previews(scene)
    print("[assets] done")


main()
