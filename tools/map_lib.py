"""Shared helpers for building the shooter map in Blender.

Blender is Z-up; the glTF exporter converts to Y-up (glTF standard), so the
exported map drops into Three.js without any extra rotation.

Every generated object carries custom properties (exported as glTF `extras`):

    kind      = floor | structure | cover | prop | deco | marker
    collider  = true | false

so the game code can build its collision set straight from `extras`.
"""

import math

import bmesh
import bpy
from mathutils import Matrix, Vector

# --------------------------------------------------------------------------
# collections
# --------------------------------------------------------------------------

COLLECTIONS = {}


def make_collection(name, parent=None):
    coll = bpy.data.collections.new(name)
    (parent or bpy.context.scene.collection).children.link(coll)
    COLLECTIONS[name] = coll
    return coll


def get_collection(name):
    return COLLECTIONS[name]


# --------------------------------------------------------------------------
# materials
# --------------------------------------------------------------------------

MATERIALS = {}

PALETTE = {
    "Floor_Concrete": ((0.40, 0.41, 0.43), 0.90, 0.0),
    "Wall_Concrete": ((0.52, 0.52, 0.50), 0.85, 0.0),
    "Wall_Concrete_Dark": ((0.34, 0.34, 0.33), 0.88, 0.0),
    "Metal_Panel": ((0.52, 0.58, 0.62), 0.42, 0.80),
    "Metal_Dark": ((0.15, 0.16, 0.18), 0.48, 0.75),
    "Metal_Rust": ((0.40, 0.23, 0.11), 0.92, 0.40),
    "Paint_Yellow": ((0.86, 0.68, 0.10), 0.60, 0.10),
    "Paint_White": ((0.88, 0.88, 0.85), 0.65, 0.05),
    "Paint_Red": ((0.60, 0.13, 0.11), 0.62, 0.10),
    "Paint_Blue": ((0.11, 0.24, 0.50), 0.62, 0.10),
    "Paint_Green": ((0.16, 0.34, 0.20), 0.65, 0.10),
    "Paint_Orange": ((0.80, 0.35, 0.07), 0.62, 0.10),
    "Wood_Crate": ((0.50, 0.36, 0.21), 0.85, 0.0),
    "Gravel": ((0.25, 0.24, 0.23), 0.95, 0.0),
    "Asphalt": ((0.13, 0.13, 0.14), 0.92, 0.0),
    "Glass_Dark": ((0.08, 0.12, 0.18), 0.18, 0.20),
    "Tank_White": ((0.78, 0.78, 0.75), 0.45, 0.35),
    "Rubber": ((0.07, 0.07, 0.07), 0.95, 0.0),
    "Pipe_Green": ((0.18, 0.33, 0.28), 0.55, 0.35),
    "Lamp_Warm": ((1.00, 0.93, 0.78), 0.35, 0.0),
    "Screen_Cyan": ((0.10, 0.50, 0.62), 0.25, 0.0),
}


def build_materials():
    MATERIALS.clear()
    for name, (color, rough, metal) in PALETTE.items():
        mat = bpy.data.materials.new(name)
        mat.use_nodes = True
        bsdf = mat.node_tree.nodes.get("Principled BSDF")
        bsdf.inputs["Base Color"].default_value = (*color, 1.0)
        bsdf.inputs["Roughness"].default_value = rough
        bsdf.inputs["Metallic"].default_value = metal
        mat.diffuse_color = (*color, 1.0)
        MATERIALS[name] = mat

    lamp = MATERIALS["Lamp_Warm"]
    bsdf = lamp.node_tree.nodes.get("Principled BSDF")
    emission_socket = bsdf.inputs.get("Emission Color") or bsdf.inputs.get("Emission")
    if emission_socket is not None:
        emission_socket.default_value = (1.0, 0.88, 0.66, 1.0)
    if bsdf.inputs.get("Emission Strength") is not None:
        bsdf.inputs["Emission Strength"].default_value = 5.0

    screen = MATERIALS["Screen_Cyan"]
    bsdf = screen.node_tree.nodes.get("Principled BSDF")
    emission_socket = bsdf.inputs.get("Emission Color") or bsdf.inputs.get("Emission")
    if emission_socket is not None:
        emission_socket.default_value = (0.20, 0.85, 1.0, 1.0)
    if bsdf.inputs.get("Emission Strength") is not None:
        bsdf.inputs["Emission Strength"].default_value = 2.5


def mat(name):
    return MATERIALS[name]


# --------------------------------------------------------------------------
# mesh primitives (built with bmesh, no object scaling -> clean transforms)
# --------------------------------------------------------------------------


COLLISION_PARTS = {}


def _finish(name, bm, material, coll, location, rotation, kind, collider, extra=None, parts=None):
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    obj.location = location
    obj.rotation_euler = rotation
    if material is not None:
        mesh.materials.append(material)
    obj["kind"] = kind
    obj["collider"] = bool(collider)
    if parts:
        # локальные AABB частей: [minx, miny, minz, maxx, maxy, maxz, ...]
        # хранится вне объекта, чтобы не раздувать extras в glTF
        COLLISION_PARTS[name] = [list(part) for part in parts]
    for key, value in (extra or {}).items():
        obj[key] = value
    coll.objects.link(obj)
    return obj


def box(name, size, location, material, coll, rotation=(0, 0, 0), kind="structure", collider=True, extra=None):
    """Axis aligned box given by full size and centre location."""
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=Vector(size), verts=bm.verts)
    half = (size[0] / 2.0, size[1] / 2.0, size[2] / 2.0)
    part = (-half[0], -half[1], -half[2], half[0], half[1], half[2])
    return _finish(name, bm, material, coll, location, rotation, kind, collider, extra,
                   [part] if collider else None)


def boxes(name, parts, material, coll, kind="structure", collider=True, extra=None):
    """Many boxes merged into a single mesh. parts = [(size, (x, y, z)), ...]"""
    bm = bmesh.new()
    aabbs = []
    for size, location in parts:
        tmp = bmesh.new()
        bmesh.ops.create_cube(tmp, size=1.0)
        bmesh.ops.scale(tmp, vec=Vector(size), verts=tmp.verts)
        bmesh.ops.translate(tmp, vec=Vector(location), verts=tmp.verts)
        mesh = bpy.data.meshes.new("__tmp")
        tmp.to_mesh(mesh)
        tmp.free()
        bm.from_mesh(mesh)
        bpy.data.meshes.remove(mesh)
        half = (size[0] / 2.0, size[1] / 2.0, size[2] / 2.0)
        aabbs.append((location[0] - half[0], location[1] - half[1], location[2] - half[2],
                      location[0] + half[0], location[1] + half[1], location[2] + half[2]))
    return _finish(name, bm, material, coll, (0, 0, 0), (0, 0, 0), kind, collider, extra,
                   aabbs if collider else None)


def cylinder(name, radius, depth, location, material, coll, rotation=(0, 0, 0),
             segments=16, kind="structure", collider=True, extra=None):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=segments,
                          radius1=radius, radius2=radius, depth=depth)
    part = (-radius, -radius, -depth / 2.0, radius, radius, depth / 2.0)
    return _finish(name, bm, material, coll, location, rotation, kind, collider, extra,
                   [part] if collider else None)


def cone(name, radius_bottom, radius_top, depth, location, material, coll,
         rotation=(0, 0, 0), segments=16, kind="structure", collider=True, extra=None):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=segments,
                          radius1=radius_bottom, radius2=radius_top, depth=depth)
    radius = max(radius_bottom, radius_top)
    part = (-radius, -radius, -depth / 2.0, radius, radius, depth / 2.0)
    return _finish(name, bm, material, coll, location, rotation, kind, collider, extra,
                   [part] if collider else None)


def plane(name, size, location, material, coll, rotation=(0, 0, 0), kind="deco", collider=False):
    """Flat quad, used for painted markings and ground patches."""
    bm = bmesh.new()
    half_x, half_y = size[0] / 2.0, size[1] / 2.0
    verts = [
        bm.verts.new((-half_x, -half_y, 0)),
        bm.verts.new((half_x, -half_y, 0)),
        bm.verts.new((half_x, half_y, 0)),
        bm.verts.new((-half_x, half_y, 0)),
    ]
    bm.faces.new(verts)
    return _finish(name, bm, material, coll, location, rotation, kind, collider)


def empty(name, location, coll, kind="marker", extra=None):
    obj = bpy.data.objects.new(name, None)
    obj.empty_display_type = "PLAIN_AXES"
    obj.empty_display_size = 0.6
    obj.location = location
    obj["kind"] = kind
    obj["collider"] = False
    for key, value in (extra or {}).items():
        obj[key] = value
    coll.objects.link(obj)
    return obj


def point_light(name, location, coll, energy=600.0, color=(1.0, 0.94, 0.82), radius=0.6):
    data = bpy.data.lights.new(name, type="POINT")
    data.energy = energy
    data.color = color
    data.shadow_soft_size = radius
    obj = bpy.data.objects.new(name, data)
    obj.location = location
    obj["kind"] = "light"
    obj["collider"] = False
    coll.objects.link(obj)
    return obj


# --------------------------------------------------------------------------
# composite building blocks
# --------------------------------------------------------------------------


def wall_run(name, orientation, fixed, start, end, height, thickness, openings,
             material, coll, kind="structure"):
    """Wall with door openings.

    orientation = "x" -> wall runs along X at y = fixed
    orientation = "y" -> wall runs along Y at x = fixed
    openings     = [(a, b, door_height), ...]
    """
    cursor = start
    segments = []
    for a, b, door_height in sorted(openings):
        if a > cursor:
            segments.append((cursor, a, 0.0, height))
        segments.append((a, b, door_height, height))
        cursor = b
    if cursor < end:
        segments.append((cursor, end, 0.0, height))

    merged = []
    for a, b, base, top in segments:
        length = b - a
        centre = (a + b) / 2.0
        if orientation == "x":
            merged.append(((length, thickness, top - base), (centre, fixed, (base + top) / 2.0)))
        else:
            merged.append(((thickness, length, top - base), (fixed, centre, (base + top) / 2.0)))
    return boxes(name, merged, material, coll, kind=kind)


def railing(name, start, end, height, coll, material=None, post_every=2.0, kind="structure"):
    """Posts plus two horizontal rails along a straight segment."""
    material = material or mat("Metal_Dark")
    x0, y0 = start
    x1, y1 = end
    dx, dy = x1 - x0, y1 - y0
    length = math.hypot(dx, dy)
    if length < 0.01:
        return None
    ux, uy = dx / length, dy / length
    parts = []
    posts = max(2, int(length / post_every) + 1)
    for i in range(posts):
        t = length * i / (posts - 1)
        parts.append(((0.09, 0.09, height), (x0 + ux * t, y0 + uy * t, height / 2.0)))
    for level in (height * 0.5, height):
        parts.append(((abs(dx) + 0.09, abs(dy) + 0.09, 0.07),
                      ((x0 + x1) / 2.0, (y0 + y1) / 2.0, level)))
    return boxes(name, parts, material, coll, kind=kind)


def stairs(name, base, direction, steps, rise, run, width, coll, material=None, kind="structure"):
    """Solid staircase. base = (x, y, z) of the bottom step."""
    material = material or mat("Metal_Dark")
    dx, dy = direction
    length = math.hypot(dx, dy)
    ux, uy = dx / length, dy / length
    parts = []
    for i in range(steps):
        height = rise * (i + 1)
        distance = run * (i + 0.5)
        cx = base[0] + ux * distance
        cy = base[1] + uy * distance
        if abs(ux) > abs(uy):
            parts.append(((run, width, height), (cx, cy, height / 2.0)))
        else:
            parts.append(((width, run, height), (cx, cy, height / 2.0)))
    return boxes(name, parts, material, coll, kind=kind)


def shipping_container(name, location, coll, material, rotation_z=0.0, size=(6.06, 2.44, 2.59)):
    """ISO container with corrugated side ribs."""
    parts = [((size[0], size[1], size[2]), (0, 0, 0))]
    rib_count = int(size[0] / 0.55)
    for i in range(rib_count):
        x = -size[0] / 2.0 + 0.3 + i * 0.55
        for side in (-1, 1):
            parts.append(((0.14, 0.08, size[2] * 0.92), (x, side * (size[1] / 2.0), 0)))
    for side in (-1, 1):
        parts.append(((size[0], 0.12, 0.14), (0, side * (size[1] / 2.0), size[2] / 2.0 - 0.07)))
        parts.append(((size[0], 0.12, 0.14), (0, side * (size[1] / 2.0), -size[2] / 2.0 + 0.07)))
    obj = boxes(name, parts, material, coll, kind="cover", collider=True)
    obj.location = location
    obj.rotation_euler = (0, 0, rotation_z)
    return obj


def crate_stack(name, location, coll, rotation_z=0.0, size=1.2):
    """Wooden crate with a smaller crate on top."""
    parts = [
        ((size, size, size), (0, 0, size / 2.0)),
        ((size * 0.7, size * 0.7, size * 0.7), (0.05, -0.05, size + size * 0.35)),
    ]
    obj = boxes(name, parts, mat("Wood_Crate"), coll, kind="cover", collider=True)
    obj.location = location
    obj.rotation_euler = (0, 0, rotation_z)
    return obj


def barrel(name, location, coll, material=None, radius=0.31, height=0.9):
    material = material or mat("Paint_Red")
    obj = cylinder(name, radius, height, location, material, coll, segments=12, kind="cover")
    return obj


def rack(name, x, y, length, depth, height, coll, axis="y", levels=(1.3, 2.8, 4.3)):
    """Industrial shelving rack, optionally loaded with crates."""
    parts = []
    posts = max(2, int(length / 3.0) + 1)
    for i in range(posts):
        t = -length / 2.0 + length * i / (posts - 1)
        for side in (-1, 1):
            if axis == "y":
                parts.append(((0.12, 0.12, height), (x + side * depth / 2.0, y + t, height / 2.0)))
            else:
                parts.append(((0.12, 0.12, height), (x + t, y + side * depth / 2.0, height / 2.0)))
    for level in levels:
        if axis == "y":
            parts.append(((depth, length, 0.1), (x, y, level)))
        else:
            parts.append(((length, depth, 0.1), (x, y, level)))
    obj = boxes(name, parts, mat("Paint_Orange"), coll, kind="structure", collider=True)

    crate_parts = []
    count = int(length / 3.0)
    for i in range(count):
        t = -length / 2.0 + 1.6 + i * 3.0
        for level in levels[:2]:
            if random_offset(i) > 0.35:
                continue
            size = 1.0
            if axis == "y":
                crate_parts.append(((size, size, size), (x, y + t, level + 0.55)))
            else:
                crate_parts.append(((size, size, size), (x + t, y, level + 0.55)))
    if crate_parts:
        boxes(name + "_Cargo", crate_parts, mat("Wood_Crate"), coll, kind="cover", collider=True)
    return obj


def random_offset(seed):
    """Deterministic pseudo random in [0, 1) so builds stay reproducible."""
    value = math.sin(seed * 12.9898) * 43758.5453
    return value - math.floor(value)


def hazard_stripes(name, x, y, width, depth, coll, material=None, count=6, angle=0.0):
    """Diagonal warning stripes painted on the floor."""
    material = material or mat("Paint_Yellow")
    parts = []
    step = width / count
    for i in range(count):
        cx = -width / 2.0 + step * (i + 0.5)
        parts.append(((step * 0.42, depth, 0.02), (cx, 0, 0)))
    obj = boxes(name, parts, material, coll, kind="deco", collider=False)
    obj.location = (x, y, 0.015)
    obj.rotation_euler = (0, 0, angle)
    return obj
