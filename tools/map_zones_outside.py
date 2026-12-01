"""Zone builders, part 2: warehouses, tank farm, office block, silos and yard."""

import math

from map_lib import (barrel, box, boxes, cone, crate_stack, cylinder, empty,
                     hazard_stripes, mat, plane, point_light, railing, rack,
                     shipping_container, stairs, wall_run)


def build_west_warehouse(coll):
    x0, x1, y0, y1 = -46.0, -28.0, 10.0, 34.0
    wall, height = 0.5, 7.5
    concrete = mat("Wall_Concrete")

    wall_run("Wall_WarehouseWest_South", "x", y0, x0, x1, height, wall,
             [(-40, -35, 4.5)], concrete, coll)
    wall_run("Wall_WarehouseWest_East", "y", x1, y0, y1, height, wall,
             [(15, 20, 4.5)], concrete, coll)
    wall_run("Wall_WarehouseWest_North", "x", y1, x0, x1, height, wall, [], concrete, coll)
    wall_run("Wall_WarehouseWest_West", "y", x0, y0, y1, height, wall, [], concrete, coll)

    boxes("Roof_WarehouseWest_Panels", [
        ((x1 - x0, 6.0, 0.35), (-37.0, 16.0, height + 0.2)),
        ((x1 - x0, 6.0, 0.35), (-37.0, 28.0, height + 0.2)),
        ((9.0, 6.0, 0.35), (-41.5, 22.0, height + 0.2)),
    ], mat("Metal_Panel"), coll, kind="structure")

    for index, rx in enumerate((-42.0, -36.5, -31.0), start=1):
        rack(f"Rack_West_{index:02d}", rx, 22.0, 20.0, 1.4, 5.2, coll, axis="y")

    crate_stack("Cover_Crate_West_01", (-33.0, 13.5, 0.0), coll, rotation_z=0.3)
    crate_stack("Cover_Crate_West_02", (-32.0, 15.0, 0.0), coll, rotation_z=-0.2)
    shipping_container("Cover_Container_West_01", (-38.0, 13.5, 1.3), coll, mat("Paint_Blue"))

    lamps = [((-42.0, 18.0), 7.0), ((-31.0, 26.0), 7.0)]
    for index, ((lx, ly), lz) in enumerate(lamps, start=1):
        box(f"Lamp_WarehouseWest_{index:02d}", (0.8, 0.3, 0.2), (lx, ly, lz),
            mat("Lamp_Warm"), coll, kind="deco", collider=False)
        point_light(f"Light_WarehouseWest_{index:02d}", (lx, ly, lz - 0.8), coll, energy=700.0)


def build_logistics_hall(coll):
    x0, x1, y0, y1 = 24.0, 44.0, -30.0, -14.0
    wall, height = 0.5, 8.0
    concrete = mat("Wall_Concrete")

    wall_run("Wall_Logistics_West", "y", x0, y0, y1, height, wall,
             [(-24, -19, 4.5)], concrete, coll)
    wall_run("Wall_Logistics_South", "x", y0, x0, x1, height, wall,
             [(30, 35, 4.5)], concrete, coll)
    wall_run("Wall_Logistics_East", "y", x1, y0, y1, height, wall, [], concrete, coll)
    wall_run("Wall_Logistics_North", "x", y1, x0, x1, height, wall, [], concrete, coll)

    boxes("Roof_Logistics_Panels", [
        ((x1 - x0, 6.0, 0.35), (34.0, -24.0, height + 0.2)),
        ((x1 - x0, 6.0, 0.35), (34.0, -17.0, height + 0.2)),
        ((8.0, 5.0, 0.35), (26.5, -20.5, height + 0.2)),
    ], mat("Metal_Panel"), coll, kind="structure")

    # conveyor line
    belt = box("Prop_Conveyor_Belt", (16.0, 1.1, 0.22), (33.5, -21.0, 1.05),
               mat("Rubber"), coll, kind="prop")
    legs = []
    rollers = []
    for i in range(15):
        x = 26.0 + i * 1.05
        legs.append(((0.16, 0.16, 0.95), (x, -21.0, 0.48)))
        rollers.append(((0.12, 1.2, 0.12), (x, -21.0, 1.18)))
    boxes("Prop_Conveyor_Frame", legs, mat("Metal_Dark"), coll, kind="prop")
    boxes("Prop_Conveyor_Rollers", rollers, mat("Metal_Panel"), coll, kind="deco", collider=False)
    crate_stack("Cover_Crate_Logistics_01", (30.0, -21.0, 1.2), coll, rotation_z=0.1)
    crate_stack("Cover_Crate_Logistics_02", (35.0, -21.0, 1.2), coll, rotation_z=-0.15)

    box("Prop_LoadingPlatform", (9.0, 6.0, 1.2), (39.0, -25.5, 0.6), mat("Wall_Concrete_Dark"), coll, kind="structure")
    stairs("Stairs_LoadingPlatform", (39.0, -22.6), (0, 1), 4, 0.3, 0.35, 2.0, coll, mat("Metal_Dark"))

    shipping_container("Cover_Container_Logistics_01", (27.5, -26.5, 1.3), coll, mat("Paint_Red"))
    shipping_container("Cover_Container_Logistics_02", (27.5, -18.0, 1.3), coll, mat("Paint_Green"))

    for index, (lx, ly) in enumerate(((28.0, -22.0), (40.0, -22.0)), start=1):
        box(f"Lamp_Logistics_{index:02d}", (0.8, 0.3, 0.2), (lx, ly, 7.2),
            mat("Lamp_Warm"), coll, kind="deco", collider=False)
        point_light(f"Light_Logistics_{index:02d}", (lx, ly, 7.0), coll, energy=700.0)


def build_pump_house(coll):
    x0, x1, y0, y1 = -44.0, -28.0, -30.0, -16.0
    wall, height = 0.5, 6.5
    concrete = mat("Wall_Concrete")

    wall_run("Wall_PumpHouse_East", "y", x1, y0, y1, height, wall,
             [(-26, -21, 4.0)], concrete, coll)
    wall_run("Wall_PumpHouse_West", "y", x0, y0, y1, height, wall, [], concrete, coll)
    wall_run("Wall_PumpHouse_South", "x", y0, x0, x1, height, wall, [], concrete, coll)
    wall_run("Wall_PumpHouse_North", "x", y1, x0, x1, height, wall, [], concrete, coll)
    box("Roof_PumpHouse", (x1 - x0, y1 - y0, 0.35), (-36.0, -23.0, height + 0.2),
        mat("Metal_Panel"), coll, kind="structure")

    for index, (px, py) in enumerate(((-40.0, -26.0), (-34.5, -26.0), (-37.0, -19.0)), start=1):
        box(f"Prop_Pump_{index:02d}_Plinth", (3.2, 2.6, 0.4), (px, py, 0.2),
            mat("Wall_Concrete_Dark"), coll, kind="structure")
        cylinder(f"Prop_Pump_{index:02d}_Body", 1.15, 1.9, (px, py, 1.35),
                 mat("Pipe_Green"), coll, segments=14, kind="cover")
        box(f"Prop_Pump_{index:02d}_Motor", (1.5, 1.1, 0.9), (px, py - 1.9, 1.15),
            mat("Metal_Dark"), coll, kind="cover")

    pipes = [
        ((0.55, 13.0, 0.55), (-36.0, -23.0, 3.4)),
        ((0.45, 13.0, 0.45), (-40.5, -23.0, 4.6)),
    ]
    boxes("Prop_PumpHouse_Pipes", pipes, mat("Pipe_Green"), coll, kind="prop")
    cylinder("Prop_PumpHouse_Riser", 0.45, 6.0, (-41.0, -29.0, 3.0), mat("Pipe_Green"), coll,
             segments=12, kind="prop")
    box("Prop_PumpHouse_Cabinet", (1.0, 0.6, 2.0), (-30.5, -18.0, 1.0), mat("Paint_Yellow"), coll, kind="cover")
    point_light("Light_PumpHouse", (-36.0, -23.0, 5.6), coll, energy=600.0)
    box("Lamp_PumpHouse", (0.8, 0.3, 0.2), (-36.0, -23.0, 6.0), mat("Lamp_Warm"), coll,
        kind="deco", collider=False)


def build_tank_farm(coll):
    tanks = [(29.5, 6.0), (41.0, 9.0), (29.5, 20.0)]
    for index, (tx, ty) in enumerate(tanks, start=1):
        cylinder(f"Tank_{index:02d}_Shell", 3.2, 8.5, (tx, ty, 4.55), mat("Tank_White"), coll,
                 segments=20, kind="structure")
        cone(f"Tank_{index:02d}_Roof", 3.2, 0.7, 1.3, (tx, ty, 9.45), mat("Metal_Rust"), coll,
             segments=20, kind="structure")
        cylinder(f"Tank_{index:02d}_Base", 3.4, 0.4, (tx, ty, 0.2), mat("Wall_Concrete_Dark"), coll,
                 segments=20, kind="structure")
        ring = []
        for i in range(10):
            angle = math.tau * i / 10.0
            ring.append(((0.1, 0.1, 1.0), (tx + math.cos(angle) * 2.9, ty + math.sin(angle) * 2.9, 9.9)))
        boxes(f"Tank_{index:02d}_RailPosts", ring, mat("Metal_Dark"), coll, kind="deco", collider=False)
        ladder = []
        for i in range(14):
            ladder.append(((0.7, 0.08, 0.08), (tx, ty - 3.55, 0.5 + i * 0.62)))
        ladder.append(((0.08, 0.08, 9.0), (tx - 0.35, ty - 3.55, 4.5)))
        ladder.append(((0.08, 0.08, 9.0), (tx + 0.35, ty - 3.55, 4.5)))
        boxes(f"Tank_{index:02d}_Ladder", ladder, mat("Metal_Dark"), coll, kind="deco", collider=False)

    pipes = [
        ((11.0, 0.5, 0.5), (35.2, 6.0, 4.4)),
        ((0.5, 14.0, 0.5), (29.5, 13.0, 4.4)),
        ((12.0, 0.42, 0.42), (35.0, 15.0, 6.4)),
    ]
    boxes("Prop_TankFarm_Pipes", pipes, mat("Pipe_Green"), coll, kind="prop")
    risers = [
        ((0.45, 0.45, 4.4), (41.0, 6.0, 2.2)),
        ((0.45, 0.45, 6.4), (29.5, 15.0, 3.2)),
    ]
    boxes("Prop_TankFarm_Risers", risers, mat("Pipe_Green"), coll, kind="prop")

    # service catwalk with stairs
    box("Catwalk_TankFarm", (1.8, 11.0, 0.25), (35.5, 11.5, 5.38), mat("Metal_Dark"), coll, kind="structure")
    railing("Railing_TankFarm_West", (34.6, 6.0), (34.6, 17.0), 1.05, coll)
    railing("Railing_TankFarm_East", (36.4, 6.0), (36.4, 17.0), 1.05, coll)
    stairs("Stairs_TankFarm", (35.5, 0.6), (0, 1), 11, 0.5, 0.5, 1.8, coll)
    railing("Railing_Stairs_TankFarm", (34.5, 0.4), (34.5, 6.2), 1.0, coll)

    # pump shed
    box("Building_PumpShed", (6.0, 5.0, 4.2), (43.0, 22.0, 2.1), mat("Wall_Concrete"), coll, kind="structure")
    box("Roof_PumpShed", (6.4, 5.4, 0.3), (43.0, 22.0, 4.35), mat("Metal_Panel"), coll, kind="structure")
    box("Door_PumpShed", (1.6, 0.2, 2.4), (41.0, 19.4, 1.2), mat("Paint_Red"), coll, kind="deco", collider=False)

    for index, (bx, by) in enumerate(((27.0, 14.0), (38.0, 17.0), (44.0, 3.0)), start=1):
        crate_stack(f"Cover_Crate_TankFarm_{index:02d}", (bx, by, 0.0), coll, rotation_z=0.4 * index)


def build_office_block(coll):
    x0, x1, y0, y1 = 28.0, 44.0, 28.0, 44.0
    wall, height = 0.4, 8.4
    concrete = mat("Wall_Concrete")

    wall_run("Wall_Office_South", "x", y0, x0, x1, height, wall,
             [(33.0, 35.0, 2.4)], concrete, coll)
    wall_run("Wall_Office_North", "x", y1, x0, x1, height, wall, [], concrete, coll)
    wall_run("Wall_Office_West", "y", x0, y0, y1, height, wall,
             [(32.0, 34.0, 2.4)], concrete, coll)
    wall_run("Wall_Office_East", "y", x1, y0, y1, height, wall, [], concrete, coll)

    box("Floor_Office_Upper", (x1 - x0 - 0.8, 7.6, 0.25), (36.0, 32.0, 4.2),
        mat("Wall_Concrete_Dark"), coll, kind="structure")
    box("Catwalk_Office_Balcony", (x1 - x0 - 0.8, 1.6, 0.25), (36.0, 28.8, 4.2),
        mat("Metal_Dark"), coll, kind="structure")
    railing("Railing_Office_Balcony", (28.6, 28.1), (43.4, 28.1), 1.05, coll)
    stairs("Stairs_Office", (30.0, 24.0), (0, 1), 8, 0.525, 0.5, 1.6, coll)
    box("Roof_Office", (x1 - x0 + 0.8, y1 - y0 + 0.8, 0.4), (36.0, 36.0, height + 0.2),
        mat("Wall_Concrete"), coll, kind="structure")

    windows = []
    for x in range(29, 44, 3):
        if 32.0 <= x <= 36.0:      # keep the south doorway clear
            continue
        windows.append(((1.6, 0.12, 1.6), (x, 27.75, 1.9)))
        windows.append(((1.6, 0.12, 1.6), (x, 27.75, 6.1)))
        windows.append(((1.6, 0.12, 1.6), (x, 44.25, 1.9)))
        windows.append(((1.6, 0.12, 1.6), (x, 44.25, 6.1)))
    for y in range(29, 44, 3):
        if 31.0 <= y <= 35.0:      # keep the west doorway clear
            continue
        windows.append(((0.12, 1.6, 1.6), (27.75, y, 1.9)))
        windows.append(((0.12, 1.6, 1.6), (27.75, y, 6.1)))
        windows.append(((0.12, 1.6, 1.6), (44.25, y, 1.9)))
        windows.append(((0.12, 1.6, 1.6), (44.25, y, 6.1)))
    boxes("Prop_Office_Windows", windows, mat("Glass_Dark"), coll, kind="deco", collider=False)

    desks = []
    for index, (dx, dy) in enumerate(((31.0, 34.0), (34.0, 34.0), (37.0, 34.0), (31.0, 39.0)), start=1):
        desks.append(((1.8, 0.9, 0.1), (dx, dy, 0.78)))
        desks.append(((0.16, 0.8, 0.75), (dx - 0.8, dy, 0.38)))
        desks.append(((0.16, 0.8, 0.75), (dx + 0.8, dy, 0.38)))
    boxes("Prop_Office_Desks", desks, mat("Wood_Crate"), coll, kind="prop")
    point_light("Light_Office", (36.0, 36.0, 6.5), coll, energy=500.0)


def build_silo_yard(coll):
    for index, (sx, sy) in enumerate(((-40.0, 41.0), (-32.5, 43.0)), start=1):
        legs = []
        for angle in (0.6, 2.1, 3.7, 5.2):
            legs.append(((0.35, 0.35, 4.0), (sx + math.cos(angle) * 2.2, sy + math.sin(angle) * 2.2, 2.0)))
        boxes(f"Silo_{index:02d}_Legs", legs, mat("Metal_Dark"), coll)
        cone(f"Silo_{index:02d}_Hopper", 0.45, 2.8, 2.4, (sx, sy, 5.2), mat("Metal_Rust"), coll,
             segments=16, kind="structure")
        cylinder(f"Silo_{index:02d}_Body", 2.8, 7.6, (sx, sy, 10.2), mat("Tank_White"), coll,
                 segments=20, kind="structure")
        cone(f"Silo_{index:02d}_Cap", 2.8, 0.6, 1.2, (sx, sy, 14.6), mat("Metal_Rust"), coll,
             segments=20, kind="structure")

    # conveyor bridge between the silos and the yard
    bridge = box("Prop_ConveyorBridge", (1.0, 9.0, 0.5), (-30.0, 41.0, 4.6),
                 mat("Metal_Dark"), coll, kind="prop")
    bridge.rotation_euler = (math.radians(-12), 0, math.radians(90))
    supports = []
    for sy in (38.0, 44.0):
        supports.append(((0.3, 0.3, 4.4), (-30.0, sy, 2.2)))
    boxes("Prop_ConveyorBridge_Supports", supports, mat("Metal_Dark"), coll)

    # guard cabin
    box("Building_GuardCabin", (4.5, 4.5, 3.4), (-25.5, 37.0, 1.7), mat("Wall_Concrete"), coll, kind="structure")
    box("Roof_GuardCabin", (5.0, 5.0, 0.25), (-25.5, 37.0, 3.5), mat("Metal_Panel"), coll, kind="structure")
    boxes("Prop_GuardCabin_Windows", [
        ((3.4, 0.12, 1.1), (-25.5, 34.7, 2.2)),
        ((0.12, 3.4, 1.1), (-27.8, 37.0, 2.2)),
    ], mat("Glass_Dark"), coll, kind="deco", collider=False)
    box("Door_GuardCabin", (1.0, 0.15, 2.1), (-25.5, 34.7, 1.05), mat("Paint_Red"), coll, kind="deco", collider=False)


def build_south_yard(coll):
    layout = [
        ("Cover_Container_Yard_01", (-18.0, -40.0), 0.0, mat("Paint_Red")),
        ("Cover_Container_Yard_02", (-18.0, -36.4), 0.0, mat("Paint_Blue")),
        ("Cover_Container_Yard_03", (-11.0, -40.0), 0.0, mat("Paint_Green")),
        ("Cover_Container_Yard_04", (-11.0, -36.4), 0.0, mat("Paint_Orange")),
        ("Cover_Container_Yard_05", (4.0, -42.0), math.pi / 2, mat("Paint_Blue")),
        ("Cover_Container_Yard_06", (12.0, -26.0), math.pi / 2, mat("Paint_Red")),
    ]
    for name, (cx, cy), rotation, material in layout:
        shipping_container(name, (cx, cy, 1.3), coll, material, rotation_z=rotation)

    shipping_container("Cover_Container_Yard_Stack", (-11.0, -36.4, 4.19), coll,
                       mat("Paint_Yellow"), rotation_z=0.0)

    # concrete barriers along the loading lane
    barriers = []
    for i in range(7):
        barriers.append(((2.4, 0.7, 1.05), (-2.0 + i * 2.6, -22.0, 0.52)))
    boxes("Cover_Barriers_South", barriers, mat("Wall_Concrete_Dark"), coll, kind="cover")

    # barrel clusters
    for index, (bx, by) in enumerate(((-4.0, -33.0), (-2.6, -32.2), (-3.3, -31.4), (8.0, -36.0), (9.2, -35.4)), start=1):
        material = mat("Paint_Yellow") if index % 2 else mat("Paint_Red")
        barrel(f"Cover_Barrel_South_{index:02d}", (bx, by, 0.45), coll, material)

    # pallet stacks
    for index, (px, py) in enumerate(((-6.0, -30.0), (2.0, -31.0), (10.0, -30.0)), start=1):
        crate_stack(f"Cover_Pallet_South_{index:02d}", (px, py, 0.0), coll, rotation_z=0.2 * index)

    # flatbed trailer
    trailer = []
    trailer.append(((9.0, 2.6, 0.35), (0.0, 0.0, 1.05)))
    trailer.append(((1.6, 2.4, 1.3), (5.2, 0.0, 1.85)))
    obj = boxes("Prop_Trailer_Bed", trailer, mat("Metal_Dark"), coll, kind="prop")
    obj.location = (2.0, -35.0, 0.0)
    obj.rotation_euler = (0, 0, math.radians(12))
    wheels = []
    for wx in (-2.6, -1.0, 2.2, 3.8):
        wheels.append(((0.55, 0.4, 0.55), (wx, 1.35, 0.55)))
        wheels.append(((0.55, 0.4, 0.55), (wx, -1.35, 0.55)))
    wheel_obj = boxes("Prop_Trailer_Wheels", wheels, mat("Rubber"), coll, kind="deco", collider=False)
    wheel_obj.location = (2.0, -35.0, 0.0)
    wheel_obj.rotation_euler = (0, 0, math.radians(12))

    # yard lamp posts
    for index, (px, py) in enumerate(((-22.0, -24.0), (16.0, -36.0), (-44.0, 30.0), (46.0, -8.0)), start=1):
        cylinder(f"Prop_LampPost_{index:02d}", 0.16, 7.5, (px, py, 3.75), mat("Metal_Dark"), coll,
                 segments=10, kind="prop")
        box(f"Lamp_Post_{index:02d}", (0.7, 0.35, 0.25), (px, py, 7.6), mat("Lamp_Warm"), coll,
            kind="deco", collider=False)
        if index in (1, 2):
            point_light(f"Light_Post_{index:02d}", (px, py, 7.2), coll, energy=450.0)


def build_open_yards(coll):
    """Clutter for the yards that would otherwise be empty open ground."""
    # north yard: stacked pipes and a parked trailer
    pipe_stack = []
    for row in range(4):
        count = 5 - row
        for column in range(count):
            pipe_stack.append(((0.55, 0.55, 5.5),
                               (-7.4 + row * 0.31 + column * 0.62, 26.5, 0.3 + row * 0.55)))
    boxes("Prop_NorthYard_PipeStack", pipe_stack, mat("Metal_Rust"), coll, kind="cover")
    for index, (sx, sy) in enumerate(((8.0, 24.5), (14.0, 25.5)), start=1):
        boxes(f"Prop_NorthYard_Sack_{index:02d}",
              [((1.4, 1.0, 0.8), (sx + dx, sy + dy, 0.4)) for dx, dy in ((0, 0), (1.5, 0.2), (0.8, 1.2))],
              mat("Wood_Crate"), coll, kind="cover")

    trailer = boxes("Prop_NorthYard_Trailer",
                    [((8.0, 2.5, 0.35), (0, 0, 1.1)), ((1.5, 2.3, 1.2), (4.6, 0, 1.9))],
                    mat("Paint_White"), coll, kind="prop")
    trailer.location = (-14.0, 36.0, 0.0)
    trailer.rotation_euler = (0, 0, math.radians(-8))

    # west yard: pallets, barrels and a small maintenance shed
    for index, (px, py) in enumerate(((-42.0, -6.0), (-39.5, -4.0), (-34.0, -8.0)), start=1):
        crate_stack(f"Cover_Crate_WestYard_{index:02d}", (px, py, 0.0), coll, rotation_z=0.3 * index)
    for index, (bx, by) in enumerate(((-45.0, -10.0), (-44.0, -10.8), (-43.0, -10.2)), start=1):
        barrel(f"Cover_Barrel_WestYard_{index:02d}", (bx, by, 0.45), coll,
               mat("Paint_Green") if index == 2 else mat("Paint_Red"))
    shipping_container("Cover_Container_WestYard_01", (-37.0, -13.0, 1.3), coll,
                       mat("Paint_Orange"), rotation_z=math.radians(90))
    boxes("Building_WestShed", [((7.0, 5.0, 3.6), (-41.0, -2.0, 1.8))], mat("Wall_Concrete"), coll,
          kind="structure")
    boxes("Roof_WestShed", [((7.4, 5.4, 0.3), (-41.0, -2.0, 3.75))], mat("Metal_Panel"), coll,
          kind="structure")

    # east apron between the hall and the logistics hall
    for index, (px, py) in enumerate(((19.0, -20.0), (20.5, -22.0), (19.5, -24.0)), start=1):
        crate_stack(f"Cover_Crate_Apron_{index:02d}", (px, py, 0.0), coll, rotation_z=0.25 * index)
    boxes("Prop_Apron_PipeBundle",
          [((0.5, 0.5, 4.5), (21.0 + dx, -8.0 + dy, 0.35 + level * 0.55))
           for level in range(3) for dx, dy in ((0, 0), (0.65, 0), (0.32, 0.55))],
          mat("Metal_Rust"), coll, kind="cover")


def build_markers(coll):
    spawns = [
        (-43.0, -43.0), (-43.0, 45.0), (43.0, 43.0), (43.0, -43.0),
        (-38.0, 20.0), (0.0, 44.0), (18.0, -40.0), (44.0, 20.0),
        (-20.0, 42.0), (46.0, -20.0), (-12.0, -40.0), (-24.0, 0.0),
        (8.0, 30.0), (-38.0, -20.0), (24.0, -8.0), (-8.0, 20.0),
    ]
    for index, (sx, sy) in enumerate(spawns, start=1):
        empty(f"Spawn_{index:02d}", (sx, sy, 0.0), coll, kind="marker", extra={"spawn_index": index})

    covers = [
        (-18.0, -38.0), (-14.5, -38.0), (4.0, -40.0), (29.5, 2.0),
        (35.5, 12.0), (39.0, -25.0), (30.0, -21.0), (-6.0, 12.0),
        (2.0, 8.0), (-13.0, 22.0), (-31.0, 13.0), (16.0, 14.0),
    ]
    for index, (cx, cy) in enumerate(covers, start=1):
        empty(f"CoverSpot_{index:02d}", (cx, cy, 0.0), coll, kind="marker",
              extra={"cover_index": index})
