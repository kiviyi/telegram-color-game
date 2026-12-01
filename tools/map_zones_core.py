"""Zone builders, part 1: terrain, perimeter and the central factory hall."""

import math

from map_lib import (box, boxes, cylinder, crate_stack, hazard_stripes, mat, plane,
                     point_light, railing, rack, stairs, wall_run)

MAP_HALF = 50.0
HALL = dict(x0=-20.0, x1=16.0, y0=-12.0, y1=16.0, wall=0.6, height=9.0)


def build_ground(coll):
    plane("Floor_Ground", (MAP_HALF * 2 + 2, MAP_HALF * 2 + 2), (0, 0, 0.0),
          mat("Floor_Concrete"), coll, kind="floor", collider=False)

    # gravel yards (disjoint from the asphalt ring road)
    plane("Ground_Gravel_SouthYard", (44, 28), (-2, -32, 0.02), mat("Gravel"), coll)
    plane("Ground_Gravel_TankFarm", (22, 26), (36, 13, 0.02), mat("Gravel"), coll)
    plane("Ground_Gravel_NorthYard", (52, 16), (0, 40, 0.02), mat("Gravel"), coll)
    plane("Ground_Gravel_WestYard", (16, 34), (-38, -4, 0.02), mat("Gravel"), coll)


def build_roads(coll):
    asphalt = mat("Asphalt")
    white = mat("Paint_White")
    # ring road around the central hall
    ring = [
        ("Road_Ring_North", (46, 4), (-1, 18, 0.03)),
        ("Road_Ring_South", (46, 4), (-1, -14, 0.03)),
        ("Road_Ring_West", (4, 36), (-22, 2, 0.03)),
        ("Road_Ring_East", (6, 36), (19, 2, 0.03)),
        ("Road_Spur_North", (4, 22), (20, 30, 0.03)),
        ("Road_Spur_NorthWest", (4, 22), (-22, 30, 0.03)),
        ("Road_Spur_Logistics", (14, 4), (29, -21.5, 0.03)),
        ("Road_Spur_East", (22, 4), (37, 20, 0.03)),
        ("Road_Apron_South", (30, 6), (-6, -20, 0.03)),
    ]
    for name, size, location in ring:
        plane(name, size, location, asphalt, coll)

    # dashed centre lines
    dashes = []
    for x in range(-22, 22, 4):
        dashes.append(((1.8, 0.22, 0.02), (x, 18, 0.05)))
        dashes.append(((1.8, 0.22, 0.02), (x, -14, 0.05)))
    for y in range(-14, 18, 4):
        dashes.append(((0.22, 1.8, 0.02), (-22, y, 0.05)))
        dashes.append(((0.22, 1.8, 0.02), (19, y, 0.05)))
    boxes("Road_CentreLines", dashes, white, coll, kind="deco", collider=False)

    hazard_stripes("Deco_Hazard_SouthDoor", -12.5, -13.4, 5.0, 1.6, coll, count=7)
    hazard_stripes("Deco_Hazard_NorthDoor", -13.5, 17.4, 5.0, 1.6, coll, count=7)
    hazard_stripes("Deco_Hazard_EastDoor", 17.4, 4.5, 5.0, 1.6, coll, count=7, angle=math.pi / 2)


def build_perimeter(coll):
    concrete = mat("Wall_Concrete")
    panel = mat("Metal_Panel")
    h = 7.0
    t = 1.0

    walls = [
        ("Wall_Perimeter_North", (101, t, h), (0, 49.5, h / 2)),
        ("Wall_Perimeter_South", (101, t, h), (0, -49.5, h / 2)),
        ("Wall_Perimeter_West", (t, 99, h), (-49.5, 0, h / 2)),
        ("Wall_Perimeter_East", (t, 99, h), (49.5, 0, h / 2)),
    ]
    for name, size, location in walls:
        box(name, size, location, concrete, coll)

    # corrugated inner skin, merged per side
    ribs = []
    for x in range(-48, 49, 2):
        ribs.append(((0.35, 0.22, h - 0.6), (x, 48.9, h / 2)))
    boxes("Wall_Perimeter_North_Ribs", ribs, panel, coll, kind="deco", collider=False)

    ribs = []
    for x in range(-48, 49, 2):
        ribs.append(((0.35, 0.22, h - 0.6), (x, -48.9, h / 2)))
    boxes("Wall_Perimeter_South_Ribs", ribs, panel, coll, kind="deco", collider=False)

    ribs = []
    for y in range(-48, 49, 2):
        ribs.append(((0.22, 0.35, h - 0.6), (-48.9, y, h / 2)))
    boxes("Wall_Perimeter_West_Ribs", ribs, panel, coll, kind="deco", collider=False)

    ribs = []
    for y in range(-48, 49, 2):
        ribs.append(((0.22, 0.35, h - 0.6), (48.9, y, h / 2)))
    boxes("Wall_Perimeter_East_Ribs", ribs, panel, coll, kind="deco", collider=False)

    # corner towers and buttresses
    pillars = []
    for sx in (-1, 1):
        for sy in (-1, 1):
            pillars.append(((3.2, 3.2, 9.0), (sx * 48.4, sy * 48.4, 4.5)))
    for x in range(-40, 41, 20):
        pillars.append(((1.4, 1.0, h), (x, 48.4, h / 2)))
        pillars.append(((1.4, 1.0, h), (x, -48.4, h / 2)))
    for y in range(-40, 41, 20):
        pillars.append(((1.0, 1.4, h), (-48.4, y, h / 2)))
        pillars.append(((1.0, 1.4, h), (48.4, y, h / 2)))
    boxes("Wall_Perimeter_Pillars", pillars, mat("Wall_Concrete_Dark"), coll)

    # fence tops (decorative)
    for name, size, location in [
        ("Fence_North", (100, 0.12, 1.2), (0, 48.6, 7.6)),
        ("Fence_South", (100, 0.12, 1.2), (0, -48.6, 7.6)),
        ("Fence_West", (0.12, 98, 1.2), (-48.6, 0, 7.6)),
        ("Fence_East", (0.12, 98, 1.2), (48.6, 0, 7.6)),
    ]:
        box(name, size, location, mat("Metal_Rust"), coll, kind="deco", collider=False)


def build_main_hall(coll):
    x0, x1, y0, y1 = HALL["x0"], HALL["x1"], HALL["y0"], HALL["y1"]
    wall = HALL["wall"]
    height = HALL["height"]
    concrete = mat("Wall_Concrete")

    south_doors = [(-15, -10, 5.0), (0, 5, 5.0)]
    north_doors = [(-16, -11, 5.0), (5, 10, 5.0)]
    west_doors = [(-6, -1, 5.0)]
    east_doors = [(2, 7, 5.0)]

    wall_run("Wall_Hall_South", "x", y0, x0, x1, height, wall, south_doors, concrete, coll)
    wall_run("Wall_Hall_North", "x", y1, x0, x1, height, wall, north_doors, concrete, coll)
    wall_run("Wall_Hall_West", "y", x0, y0, y1, height, wall, west_doors, concrete, coll)
    wall_run("Wall_Hall_East", "y", x1, y0, y1, height, wall, east_doors, concrete, coll)

    # exterior pilasters and a corrugated band
    pilasters = []
    for x in range(-18, 17, 6):
        pilasters.append(((0.9, 0.5, height), (x, y0 - 0.25, height / 2)))
        pilasters.append(((0.9, 0.5, height), (x, y1 + 0.25, height / 2)))
    for y in range(-10, 16, 6):
        pilasters.append(((0.5, 0.9, height), (x0 - 0.25, y, height / 2)))
        pilasters.append(((0.5, 0.9, height), (x1 + 0.25, y, height / 2)))
    boxes("Wall_Hall_Pilasters", pilasters, mat("Wall_Concrete_Dark"), coll)

    bands = []
    for z in (3.4, 6.6):
        bands.append(((x1 - x0 + 0.6, 0.35, 0.7), (-2, y0 - 0.35, z)))
        bands.append(((x1 - x0 + 0.6, 0.35, 0.7), (-2, y1 + 0.35, z)))
        bands.append(((0.35, y1 - y0 + 0.6, 0.7), (x0 - 0.35, 2, z)))
        bands.append(((0.35, y1 - y0 + 0.6, 0.7), (x1 + 0.35, 2, z)))
    boxes("Wall_Hall_Bands", bands, mat("Paint_Blue"), coll, kind="deco", collider=False)

    # roll-up door frames around every opening
    frames = []
    for a, b, door_height in south_doors + north_doors:
        for y in (y0, y1):
            frames.append(((0.4, 0.5, door_height + 0.4), (a - 0.2, y, (door_height + 0.4) / 2)))
            frames.append(((0.4, 0.5, door_height + 0.4), (b + 0.2, y, (door_height + 0.4) / 2)))
            frames.append(((b - a + 0.8, 0.5, 0.4), ((a + b) / 2, y, door_height + 0.2)))
    for a, b, door_height in west_doors + east_doors:
        for x in (x0, x1):
            frames.append(((0.5, 0.4, door_height + 0.4), (x, a - 0.2, (door_height + 0.4) / 2)))
            frames.append(((0.5, 0.4, door_height + 0.4), (x, b + 0.2, (door_height + 0.4) / 2)))
            frames.append(((0.5, b - a + 0.8, 0.4), (x, (a + b) / 2, door_height + 0.2)))
    boxes("Prop_Hall_DoorFrames", frames, mat("Paint_Yellow"), coll, kind="deco", collider=False)

    # roof with skylight gaps
    roof_z = height + 0.2
    roof_parts = [
        ((x1 - x0, 5.0, 0.4), (-2, -13.0, roof_z)),
        ((x1 - x0, 5.0, 0.4), (-2, 13.0, roof_z)),
        ((x1 - x0, 5.0, 0.4), (-2, -3.0, roof_z)),
        ((x1 - x0, 5.0, 0.4), (-2, 7.0, roof_z)),
    ]
    boxes("Roof_Hall_Panels", roof_parts, mat("Metal_Panel"), coll, kind="structure")

    # steel trusses under the roof
    trusses = []
    for y in (-10.0, -5.0, 0.0, 5.0, 10.0, 14.5):
        trusses.append(((x1 - x0 - 1.0, 0.35, 0.55), (-2, y, height - 0.9)))
        for x in range(-18, 16, 4):
            trusses.append(((0.22, 0.22, 1.1), (x, y, height - 1.6)))
    boxes("Roof_Hall_Trusses", trusses, mat("Metal_Dark"), coll, kind="deco", collider=False)

    # gantry crane
    crane = []
    for y in (-6.0, 2.0):
        crane.append(((x1 - x0 - 2.0, 0.45, 0.6), (-2, y, 7.2)))
    crane.append(((2.4, 8.6, 0.8), (-3.5, -2.0, 6.8)))
    crane.append(((0.16, 0.16, 4.6), (-3.5, -2.0, 4.3)))
    crane.append(((0.9, 0.9, 0.5), (-3.5, -2.0, 1.8)))
    boxes("Prop_GantryCrane", crane, mat("Paint_Yellow"), coll, kind="prop", collider=False)

    # hydraulic presses (centrepiece cover)
    for index, (px, py) in enumerate([(-6.0, -4.0), (-1.5, -4.0), (-6.0, 1.0), (-1.5, 1.0)], start=1):
        box(f"Press_{index:02d}_Base", (3.6, 3.6, 0.4), (px, py, 0.2), mat("Paint_Yellow"), coll, kind="cover")
        box(f"Press_{index:02d}_Body", (2.6, 2.6, 4.2), (px, py, 2.5), mat("Metal_Dark"), coll, kind="cover")
        cylinder(f"Press_{index:02d}_Ram", 0.85, 1.4, (px, py, 5.3), mat("Metal_Panel"), coll,
                 segments=12, kind="cover")
        box(f"Press_{index:02d}_Cap", (3.0, 3.0, 0.25), (px, py, 6.1), mat("Metal_Rust"), coll, kind="cover")

    # control room in the north-east corner
    wall_run("Wall_ControlRoom_South", "x", 8.0, 6.0, 15.7, 3.6, 0.3,
             [(8.0, 10.0, 2.4)], mat("Wall_Concrete_Dark"), coll)
    wall_run("Wall_ControlRoom_West", "y", 6.0, 8.0, 15.7, 3.6, 0.3,
             [(12.0, 14.0, 2.4)], mat("Wall_Concrete_Dark"), coll)
    box("Roof_ControlRoom", (9.7, 7.7, 0.25), (10.85, 11.85, 3.7), mat("Metal_Panel"), coll, kind="structure")
    for index, cx in enumerate((8.6, 11.2, 13.8), start=1):
        box(f"Prop_Console_{index:02d}", (1.9, 0.85, 1.0), (cx, 14.7, 0.5), mat("Metal_Dark"), coll, kind="prop")
        box(f"Prop_Console_{index:02d}_Screen", (1.1, 0.12, 0.65), (cx, 14.25, 1.35),
            mat("Screen_Cyan"), coll, kind="deco", collider=False)

    # mezzanine along the north wall
    box("Catwalk_Mezzanine", (21.7, 5.7, 0.3), (-8.85, 12.85, 4.35), mat("Metal_Dark"), coll, kind="structure")
    columns = []
    for cx in (-18.0, -12.0, -6.0, 0.0):
        columns.append(((0.35, 0.35, 4.5), (cx, 12.85, 2.25)))
    boxes("Catwalk_Mezzanine_Columns", columns, mat("Metal_Dark"), coll)
    railing("Railing_Mezzanine_South", (-17.2, 10.0), (2.0, 10.0), 1.05, coll)
    railing("Railing_Mezzanine_East", (2.0, 10.0), (2.0, 15.7), 1.05, coll)
    stairs("Stairs_Mezzanine", (-18.35, 5.6), (0, 1), 9, 0.5, 0.5, 1.6, coll)
    railing("Railing_Stairs_Mezzanine", (-19.2, 5.4), (-19.2, 10.2), 1.0, coll)

    # storage racks in the west half
    rack("Rack_Hall_West_01", -17.4, -3.0, 12.0, 1.4, 5.0, coll, axis="y")
    rack("Rack_Hall_West_02", -13.2, -3.0, 12.0, 1.4, 5.0, coll, axis="y")

    # crates and pallets used as cover
    crate_stack("Cover_Crate_Hall_01", (-8.5, 8.5, 0.0), coll, rotation_z=0.2)
    crate_stack("Cover_Crate_Hall_02", (-7.4, 10.0, 0.0), coll, rotation_z=-0.35)
    crate_stack("Cover_Crate_Hall_03", (2.5, -8.0, 0.0), coll, rotation_z=0.1)
    crate_stack("Cover_Crate_Hall_04", (10.5, 3.0, 0.0), coll, rotation_z=0.5)

    # hanging lamps (kept to six so the exported light count stays mobile friendly)
    lamp_cells = [(-12.0, -6.0), (-2.0, -6.0), (8.0, -6.0), (-12.0, 4.0), (-2.0, 4.0), (8.0, 4.0)]
    lamps = []
    for lx, ly in lamp_cells:
        lamps.append(((0.9, 0.35, 0.25), (lx, ly, 7.6)))
    boxes("Lamp_Hall_Fixtures", lamps, mat("Lamp_Warm"), coll, kind="deco", collider=False)
    for lx, ly in lamp_cells:
        point_light(f"Light_Hall_{lx:.0f}_{ly:.0f}", (lx, ly, 7.0), coll, energy=550.0)

    # interior wall detail: pipe runs, electrical cabinets, hazard band at the floor
    pipes = [
        ((0.32, 26.0, 0.32), (-2, 1.5, 6.1)),
        ((0.26, 34.0, 0.26), (-2, 2.0, 5.6)),
    ]
    boxes("Prop_Hall_WallPipes", pipes, mat("Pipe_Green"), coll, kind="deco", collider=False)
    cabinets = []
    for index, (cx, cy) in enumerate(((-18.5, -10.5), (-18.5, 5.0), (14.5, -10.0), (14.5, 6.0)), start=1):
        cabinets.append(((1.1, 0.5, 1.6), (cx, cy, 1.3)))
    boxes("Prop_Hall_Cabinets", cabinets, mat("Paint_Green"), coll, kind="cover")
    stripes = [
        ((x1 - x0 - 1.2, 0.25, 0.02), (-2, -11.0, 0.02)),
        ((x1 - x0 - 1.2, 0.25, 0.02), (-2, 15.0, 0.02)),
        ((0.25, y1 - y0 - 1.2, 0.02), (-19.0, 2, 0.02)),
        ((0.25, y1 - y0 - 1.2, 0.02), (15.0, 2, 0.02)),
    ]
    boxes("Deco_Hall_BaseStripes", stripes, mat("Paint_Yellow"), coll, kind="deco", collider=False)

    # interior colour accents
    box("Deco_Hall_Stripe_South", (36.0, 0.5, 0.02), (-2, -10.5, 0.02), mat("Paint_Yellow"), coll,
        kind="deco", collider=False)
    box("Deco_Hall_Stripe_North", (36.0, 0.5, 0.02), (-2, 4.0, 0.02), mat("Paint_Yellow"), coll,
        kind="deco", collider=False)
