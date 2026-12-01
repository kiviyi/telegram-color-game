"""Build the first-person shooter map (industrial factory) and export it.

Usage (from the repository root):

    "C:\\Program Files\\Blender Foundation\\Blender 5.3\\blender.exe" \
        --background --factory-startup --python tools/build_shooter_map.py

Outputs
-------
web/assets/shooter-map.glb     glTF 2.0 binary (Y-up) for Three.js
web/assets/shooter-map.blend   editable source of the map
web/assets/previews/*.png      top-down layout and first-person previews
"""

import json
import math
import os
import sys

import bpy
from mathutils import Vector

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(SCRIPT_DIR)
sys.path.insert(0, SCRIPT_DIR)

import map_lib  # noqa: E402
import map_zones_core as core  # noqa: E402
import map_zones_outside as outside  # noqa: E402

ASSET_DIR = os.path.join(ROOT, "web", "assets")
PREVIEW_DIR = os.path.join(ASSET_DIR, "previews")
GLB_PATH = os.path.join(ASSET_DIR, "shooter-map.glb")
COLLISION_PATH = os.path.join(ASSET_DIR, "shooter-map.collision.json")
BLEND_PATH = os.path.join(ASSET_DIR, "shooter-map.blend")

os.makedirs(PREVIEW_DIR, exist_ok=True)


# --------------------------------------------------------------------------
# scene
# --------------------------------------------------------------------------

def setup_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0
    world = bpy.data.worlds.new("World")
    world.use_nodes = True
    background = world.node_tree.nodes.get("Background")
    background.inputs[0].default_value = (0.42, 0.52, 0.62, 1.0)
    background.inputs[1].default_value = 1.0
    scene.world = world
    return scene


def build_collections():
    root = map_lib.make_collection("ShooterMap")
    map_lib.make_collection("Map_Terrain", root)
    map_lib.make_collection("Map_Perimeter", root)
    map_lib.make_collection("Map_Hall", root)
    map_lib.make_collection("Map_Outbuildings", root)
    map_lib.make_collection("Map_Props", root)
    map_lib.make_collection("Map_Lights", root)
    map_lib.make_collection("Map_Markers", root)


def build_map():
    map_lib.build_materials()
    terrain = map_lib.get_collection("Map_Terrain")
    perimeter = map_lib.get_collection("Map_Perimeter")
    hall = map_lib.get_collection("Map_Hall")
    outside_coll = map_lib.get_collection("Map_Outbuildings")
    markers = map_lib.get_collection("Map_Markers")

    core.build_ground(terrain)
    core.build_roads(terrain)
    core.build_perimeter(perimeter)
    core.build_main_hall(hall)

    outside.build_west_warehouse(outside_coll)
    outside.build_logistics_hall(outside_coll)
    outside.build_pump_house(outside_coll)
    outside.build_tank_farm(outside_coll)
    outside.build_office_block(outside_coll)
    outside.build_silo_yard(outside_coll)
    outside.build_south_yard(outside_coll)
    outside.build_open_yards(outside_coll)
    outside.build_markers(markers)

    # lamps and point lights live in one place for easy tweaking
    lights = map_lib.get_collection("Map_Lights")
    for obj in list(map_lib.get_collection("Map_Outbuildings").objects):
        if obj.type == "LIGHT":
            for collection in obj.users_collection:
                collection.objects.unlink(obj)
            lights.objects.link(obj)
    for obj in list(map_lib.get_collection("Map_Hall").objects):
        if obj.type == "LIGHT":
            for collection in obj.users_collection:
                collection.objects.unlink(obj)
            lights.objects.link(obj)


# --------------------------------------------------------------------------
# export
# --------------------------------------------------------------------------

def map_objects():
    objects = []
    for collection in map_lib.COLLECTIONS.values():
        for obj in collection.objects:
            objects.append(obj)
    return objects


def export_glb():
    objects = map_objects()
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
        export_lights=True,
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
    kwargs = {key: value for key, value in desired.items() if key in supported}
    bpy.ops.export_scene.gltf(**kwargs)

    triangles = 0
    for obj in objects:
        if obj.type == "MESH" and obj.data:
            for polygon in obj.data.polygons:
                triangles += max(0, len(polygon.vertices) - 2)
    print(f"[map] exported {GLB_PATH}")
    print(f"[map] objects={len(objects)} triangles~{triangles} size={os.path.getsize(GLB_PATH)}")


# --------------------------------------------------------------------------
# previews
# --------------------------------------------------------------------------

def make_camera(name, location, target=None, ortho_scale=None, lens=24.0):
    data = bpy.data.cameras.new(name)
    obj = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(obj)
    obj.location = location
    if ortho_scale:
        data.type = "ORTHO"
        data.ortho_scale = ortho_scale
    else:
        data.lens = lens
    if target:
        direction = Vector(target) - Vector(location)
        obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    return obj


def setup_render(scene, resolution):
    scene.render.resolution_x = resolution[0]
    scene.render.resolution_y = resolution[1]
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.film_transparent = False
    # Cycles is used for the previews: EEVEE is unreliable in background mode
    # on this machine (Vulkan device lost) and produced stale frames.
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 24
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 4
    scene.cycles.diffuse_bounces = 2
    try:
        scene.view_settings.view_transform = "AgX"
    except TypeError:
        scene.view_settings.view_transform = "Standard"


def render_preview(scene, camera, path):
    scene.camera = camera
    scene.render.filepath = path
    bpy.ops.render.render(write_still=True)
    print(f"[map] preview {path}")


def build_previews(scene):
    sun_data = bpy.data.lights.new("PreviewSun", type="SUN")
    sun_data.energy = 3.5
    sun_data.angle = math.radians(3.0)
    sun = bpy.data.objects.new("PreviewSun", sun_data)
    bpy.context.scene.collection.objects.link(sun)
    sun.rotation_euler = (math.radians(52), 0.0, math.radians(35))

    setup_render(scene, (1400, 1400))

    # top-down layout, roofs hidden
    hidden = []
    for obj in map_objects():
        if obj.name.startswith("Roof_"):
            obj.hide_render = True
            hidden.append(obj)
    top = make_camera("PreviewTop", (0, 0, 160), ortho_scale=108)
    render_preview(scene, top, os.path.join(PREVIEW_DIR, "shooter-map-top.png"))
    for obj in hidden:
        obj.hide_render = False

    # first person views
    setup_render(scene, (1280, 820))
    fps_hall = make_camera("PreviewFpsHall", (-13.5, -9.5, 1.7), (-1.0, 3.0, 2.0), lens=22.0)
    render_preview(scene, fps_hall, os.path.join(PREVIEW_DIR, "shooter-map-fps-hall.png"))

    fps_yard = make_camera("PreviewFpsYard", (-2.0, -34.0, 1.8), (-4.0, -10.0, 4.0), lens=24.0)
    render_preview(scene, fps_yard, os.path.join(PREVIEW_DIR, "shooter-map-fps-yard.png"))

    fps_tanks = make_camera("PreviewFpsTanks", (45.0, 1.5, 1.8), (31.0, 11.0, 3.5), lens=24.0)
    render_preview(scene, fps_tanks, os.path.join(PREVIEW_DIR, "shooter-map-fps-tanks.png"))

    fps_office = make_camera("PreviewFpsOffice", (20.0, 30.0, 1.8), (36.0, 34.0, 5.0), lens=24.0)
    render_preview(scene, fps_office, os.path.join(PREVIEW_DIR, "shooter-map-fps-office.png"))


# --------------------------------------------------------------------------

def export_collision(objects):
    """Export precise collision boxes (glTF / Y-up coordinates).

    Meshes are merged for draw-call efficiency, so their AABB in the renderer
    covers the whole merged object. The real boxes are tracked in Blender and
    written here as a flat list of AABBs the game can use directly.
    """
    entries = []
    spawns = []
    for obj in objects:
        if obj.name.startswith("Spawn_"):
            position = obj.matrix_world.translation
            spawns.append({"name": obj.name, "x": position.x, "y": position.z, "z": -position.y})

        parts = map_lib.COLLISION_PARTS.get(obj.name)
        if not parts:
            continue
        matrix = obj.matrix_world
        kind = obj.get("kind", "structure")
        for part in parts:
            part = list(part)
            corners = []
            for cx in (part[0], part[3]):
                for cy in (part[1], part[4]):
                    for cz in (part[2], part[5]):
                        corners.append(matrix @ Vector((cx, cy, cz)))
            bmin = [min(corner[i] for corner in corners) for i in range(3)]
            bmax = [max(corner[i] for corner in corners) for i in range(3)]
            entries.append({
                "name": obj.name,
                "kind": kind,
                # Blender (x, y, z-up) -> glTF (x, z, -y)
                "min": [round(bmin[0], 4), round(bmin[2], 4), round(-bmax[1], 4)],
                "max": [round(bmax[0], 4), round(bmax[2], 4), round(-bmin[1], 4)],
            })

    data = {
        "map": "shooter-map",
        "ground": {"y": 0.0, "bounds": {"x": [-51.0, 51.0], "z": [-51.0, 51.0]}},
        "spawns": spawns,
        "boxes": entries,
    }
    with open(COLLISION_PATH, "w", encoding="utf-8") as handle:
        json.dump(data, handle, separators=(",", ":"))
    print(f"[map] collision {COLLISION_PATH} boxes={len(entries)} spawns={len(spawns)}")


def main():
    scene = setup_scene()
    build_collections()
    build_map()
    bpy.context.view_layer.update()

    export_glb()
    export_collision(map_objects())
    bpy.ops.wm.save_as_mainfile(filepath=BLEND_PATH)
    print(f"[map] saved {BLEND_PATH}")

    if "--no-previews" not in sys.argv:
        build_previews(scene)
    print("[map] done")


main()
