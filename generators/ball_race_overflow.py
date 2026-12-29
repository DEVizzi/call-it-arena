"""
Call It Arena / @oddlyburst — 6 Industrial Stress-Crush Container Break Sims (`generators/ball_race_overflow.py`).

Real-Life Physics & Visual Architecture:
1. Exact contour-fitted mechanisms (`_contour_half_width_at_y`) — ZERO clipping behind glass walls!
2. Strict moving-tool-only crush physics + Anti-Stall Watchdog + 240 Hz fixed substep + QA Gate.
3. True Newtonian shatter collapse: when the glass breaks, a real wooden tabletop rigid collider
   (`table_floor_y`) catches ALL falling marbles, glass wall shards, AND every internal metal gear,
   hydraulic ram, trough wedge, lever, AND solid metal/cork lid (all converted to real DYNAMIC
   Pymunk rigid bodies — NOTHING vanishes!).
4. Photorealistic 3D optical glass on sunlit home tables (`home_table` default, zero ghost shadow).
5. Genuine TrueType Poppins editorial typography + 5 pixel-aligned rotating designer HUD styles.
"""

import hashlib
import logging
import math
from pathlib import Path
import random
from typing import Any, Dict, List, Optional, Tuple

import pymunk
import skia

from common.ball_race_audio import HitFoleyEvent, MUSIC_STYLES, measure_wav_peak_dbfs, render_ball_race_audio
from common.ball_race_gfx import (
    Color,
    GlitterFx,
    HUD_STYLES,
    SkiaTextCache,
    build_skia_gear_image,
    draw_brushed_steel_path,
    draw_editorial_hud_dock,
    draw_editorial_top_header,
    draw_glitter_snapshot,
    draw_pivot_bearing,
    make_skia_surface,
    skia_color,
    surface_to_rgba_bytes,
)
from common.ball_race_themes import (
    LustrousMarbleCache,
    MARBLE_FINISHES,
    OVERFLOW_PALETTES,
    WORLD_KEYS,
    WORLD_THEMES,
    build_world_backdrop,
    draw_glass_cracks,
    draw_glass_shatter_shards,
)
from common.branding import VIDEO_HEIGHT, VIDEO_WIDTH
from common.container_shapes import (
    CIRCULAR_EVERYDAY_SHAPES,
    SHAPED_EVERYDAY_SHAPES,
    SHAPE_LABELS,
    build_container_wall,
    build_static_container_glass_image,
    contour_to_path,
    draw_container_glass,
    enforce_container_containment,
    generate_contour_cracks,
    get_container_contour,
    make_contour_shatter_shards,
    point_inside_contour,
    polygon_area,
    resolve_shape_key,
)
from common.realistic_glass import HOME_ROOM_KEYS, build_home_table_scene_layers
from common.render import FFmpegFramePipe
from common.stress_physics import (
    ANVIL_CTYPE,
    AntiStallWatchdog,
    BALL_CTYPE,
    CAT_BALL,
    CAT_DEBRIS,
    CAT_TABLE,
    CAT_TOOL,
    CAT_WALL,
    PHYSICS_HZ,
    StressBall,
    TABLE_CTYPE,
    TOOL_CTYPE_BASE,
    attach_global_stress_handler,
    validate_sim_qa,
)

logger = logging.getLogger("call_it_arena.ball_race_overflow")

# Compact 9:16 mobile safe-zone geometry grounded right ON the home wooden table (`base ~ y=1270px`)
ARENA_CX = 540.0
ARENA_CY = 950.0
RING_INNER_R = 340.0
RING_OUTER_R = 362.0
GLASS_THICK = RING_OUTER_R - RING_INNER_R

OVERFLOW_VARIANTS: List[str] = [
    "hydraulic_v_press",
    "swinging_pendulum",
    "dual_crush_rollers",
    "spiral_screw_press",
    "twin_scissors",
    "anvil_clappers",
]

SHAPE_HOOKS: Dict[str, str] = {
    "light_bulb": "Can the Bulb Hold?",
    "potion_flask": "Will the Flask Burst?",
    "mason_jar": "Can the Jar Survive?",
    "milk_bottle": "Will the Bottle Break?",
    "perfume_bottle": "Can the Glass Hold?",
    "bell_jar": "Will the Dome Shatter?",
    "honey_jar": "Can the Jar Hold?",
    "fishbowl": "Will the Bowl Burst?",
    "crystal_vase": "Will the Vase Break?",
    "glass_bowl": "Can the Bowl Hold?",
    "candy_jar": "Will the Jar Burst?",
    "coffee_pot": "Can the Pot Hold?",
    "glass_teapot": "Will the Teapot Break?",
    "lantern_jar": "Can the Lantern Hold?",
    "snow_globe": "Can the Globe Hold?",
    "glass_bauble": "Will It Shatter?",
    "pocket_watch": "Can the Glass Hold?",
    "magnifying_glass": "Will the Lens Break?",
}

VARIANT_LABELS: Dict[str, str] = {
    "hydraulic_v_press": "Hydraulic V-Press",
    "swinging_pendulum": "Swinging Crusher Rod",
    "dual_crush_rollers": "Twin Crush Gears",
    "spiral_screw_press": "Rotary Cam Crusher",
    "twin_scissors": "Twin Shear Blades",
    "anvil_clappers": "Twin Anvil Clappers",
}

MILESTONES = (50, 100, 200, 350, 500, 750, 1000)


def _poly_path(pts: List[Tuple[float, float]]) -> skia.Path:
    p = skia.Path()
    p.addPoly(pts, True)
    return p


def _contour_half_width_at_y(contour: List[Tuple[float, float]], y: float) -> float:
    """Exact horizontal interior half-width of any glass container at height `y`."""
    hits: List[float] = []
    n = len(contour)
    for i in range(n):
        x1, y1 = contour[i]
        x2, y2 = contour[(i + 1) % n]
        if (y1 > y) != (y2 > y):
            hits.append(x1 + (x2 - x1) * (y - y1) / (y2 - y1 + 1e-12))
    if len(hits) >= 2:
        return max(10.0, 0.5 * (max(hits) - min(hits)))
    return 60.0


def _fit_drum_y(contour: List[Tuple[float, float]], gx: float, drum_r: float, min_gap: float = 20.0) -> float:
    """Computes the lowest safe drum center Y strictly `min_gap` px inside ANY curved lower contour."""
    clearance = drum_r + min_gap
    max_gy = ARENA_CY + 240.0
    for px, py in contour:
        if py <= ARENA_CY:
            continue
        dx = abs(px - gx)
        if dx < clearance:
            dy = math.sqrt(max(0.0, clearance * clearance - dx * dx))
            cand_gy = py - dy
            if cand_gy < max_gy:
                max_gy = cand_gy
    return max_gy


def _make_static_wedge_meta(pts: List[Tuple[float, float]]) -> Dict[str, Any]:
    """Stores a static anvil wedge centered on its centroid so it converts cleanly to a DYNAMIC body on shatter!"""
    cx = sum(p[0] for p in pts) / float(len(pts))
    cy = sum(p[1] for p in pts) / float(len(pts))
    local = [(p[0] - cx, p[1] - cy) for p in pts]
    xs = [p[0] for p in local]
    ys = [p[1] for p in local]
    return {
        "world_pts": pts,
        "local_pts": local,
        "cx": cx,
        "cy": cy,
        "path": _poly_path(local),
        "gp1": (min(xs), min(ys)),
        "gp2": (max(xs), max(ys)),
        "shape": None,
        "dyn_body": None,
    }


def _build_overflow_trap(space: pymunk.Space, variant: str, contour: List[Tuple[float, float]]) -> Dict[str, Any]:
    static_parts: List[Dict[str, Any]] = []
    moving_parts: List[Dict[str, Any]] = []
    pivots: List[Tuple[float, float]] = []
    gears: List[Dict[str, Any]] = []

    max_y_wall = max(p[1] for p in contour)
    min_y_wall = min(p[1] for p in contour)

    if variant == "hydraulic_v_press":
        # Contour-fitted static V-trough strictly inside the lower glass belly (NEVER pokes behind glass!)
        y_t1 = ARENA_CY + 114.0
        y_t2 = ARENA_CY + 224.0
        hw1 = min(230.0, _contour_half_width_at_y(contour, y_t1) - 10.0)
        hw2 = min(194.0, _contour_half_width_at_y(contour, y_t2) - 10.0)
        y_valley = max_y_wall - 56.0
        y_base = max_y_wall - 12.0
        for side in (-1, 1):
            t_pts = [
                (ARENA_CX + side * hw1, y_t1),
                (ARENA_CX, y_valley),
                (ARENA_CX, y_base),
                (ARENA_CX + side * hw2, y_t2),
            ]
            pt = pymunk.Poly(space.static_body, t_pts)
            pt.elasticity = 0.56; pt.friction = 0.25; pt.collision_type = ANVIL_CTYPE
            pt.filter = pymunk.ShapeFilter(categories=CAT_TOOL, mask=CAT_BALL)
            space.add(pt)
            meta = _make_static_wedge_meta(t_pts)
            meta["shape"] = pt
            static_parts.append(meta)

        # Size the descending V-ram head strictly narrower than the container's tightest neck width
        # so it descends cleanly INSIDE the glass without EVER touching or clipping behind the glass!
        top_y = min_y_wall + (max_y_wall - min_y_wall) * 0.24
        head_tip_h = 94.0
        bottom_y = y_valley - head_tip_h - 8.0
        stroke = max(140.0, bottom_y - top_y)
        min_travel_hw = min(
            _contour_half_width_at_y(contour, float(y))
            for y in range(int(top_y - 22), int(bottom_y + 20), 10)
        )
        head_hw = max(62.0, min(142.0, min_travel_hw - 12.0))
        stem_top = -(top_y - (min_y_wall + 10.0))  # terminates cleanly at the top stopper gland!

        body = pymunk.Body(body_type=pymunk.Body.KINEMATIC)
        init_u = 0.5 - 0.5 * math.cos(1.35)
        body.position = (ARENA_CX, top_y + stroke * (init_u ** 1.25))
        space.add(body)
        head_pts = [(-head_hw, -24.0), (head_hw, -24.0), (head_hw, 8.0), (0.0, head_tip_h), (-head_hw, 8.0)]
        stem_pts = [(-15.0, min(-80.0, stem_top)), (15.0, min(-80.0, stem_top)), (15.0, -20.0), (-15.0, -20.0)]
        shapes_m = []
        for pts in (head_pts, stem_pts):
            sh = pymunk.Poly(body, pts); sh.elasticity = 0.56; sh.friction = 0.26
            sh.collision_type = TOOL_CTYPE_BASE; sh.filter = pymunk.ShapeFilter(categories=CAT_TOOL, mask=CAT_BALL)
            space.add(sh)
            shapes_m.append(sh)
        pivots.append((ARENA_CX, min_y_wall + 18.0))
        moving_parts.append({
            "body": body, "shapes": shapes_m, "polys": [head_pts, stem_pts],
            "mode": "vertical_press", "top_y": top_y, "stroke": stroke, "freq": 1.85, "phase": 1.35,
            "paths": [(_poly_path(stem_pts), (-15.0, min(-80.0, stem_top)), (15.0, -20.0)), (_poly_path(head_pts), (-head_hw, -24.0), (head_hw, head_tip_h))],
        })

    elif variant == "swinging_pendulum":
        y_w1 = ARENA_CY + 132.0
        y_w2 = ARENA_CY + 224.0
        hw1 = min(268.0, _contour_half_width_at_y(contour, y_w1) - 10.0)
        hw2 = min(246.0, _contour_half_width_at_y(contour, y_w2) - 10.0)
        for side in (-1, 1):
            w_pts = [
                (ARENA_CX + side * 88.0, max_y_wall - 12.0),
                (ARENA_CX + side * hw1, y_w1),
                (ARENA_CX + side * hw2, y_w2),
                (ARENA_CX + side * 164.0, max_y_wall - 14.0),
            ]
            pw = pymunk.Poly(space.static_body, w_pts); pw.elasticity = 0.60; pw.friction = 0.24
            pw.collision_type = ANVIL_CTYPE; pw.filter = pymunk.ShapeFilter(categories=CAT_TOOL, mask=CAT_BALL)
            space.add(pw)
            meta = _make_static_wedge_meta(w_pts)
            meta["shape"] = pw
            static_parts.append(meta)

        pivot = (ARENA_CX, max_y_wall - 28.0)
        pivots.append(pivot)
        body = pymunk.Body(body_type=pymunk.Body.KINEMATIC)
        body.position = pivot; body.angle = -math.pi * 0.5 + 0.42
        space.add(body)
        # Fit rod strictly inside container contour across the ENTIRE swing arc (>= 28px clearance!)
        amp_rod = 0.72
        max_arc_r = min(RING_INNER_R * 1.48, (pivot[1] - min_y_wall) - 28.0)
        for k_ang in range(-8, 9):
            ang_t = -math.pi * 0.5 + (k_ang / 8.0) * amp_rod
            ca, sa = math.cos(ang_t), math.sin(ang_t)
            for test_r in range(int(max_arc_r), 120, -6):
                if point_inside_contour(pivot[0] + ca * test_r, pivot[1] + sa * test_r, contour, margin=28.0):
                    max_arc_r = min(max_arc_r, float(test_r))
                    break
        rod_len = max(140.0, max_arc_r)
        rod_verts = [(0.0, -12.0), (rod_len, -9.0), (rod_len, 9.0), (0.0, 12.0)]
        pr = pymunk.Poly(body, rod_verts); pr.elasticity = 0.62; pr.friction = 0.24
        pr.collision_type = TOOL_CTYPE_BASE; pr.filter = pymunk.ShapeFilter(categories=CAT_TOOL, mask=CAT_BALL)
        space.add(pr)
        moving_parts.append({
            "body": body, "shapes": [pr], "polys": [rod_verts],
            "mode": "swing", "base_angle": -math.pi * 0.5, "amp": amp_rod, "freq": 1.65, "phase": 0.52,
            "paths": [(_poly_path(rod_verts), (0.0, -12.0), (rod_len, 12.0))],
        })

    elif variant == "dual_crush_rollers":
        # Strictly contour-fitted twin steel gears (both vertical & horizontal wall clearance >= 16px!)
        drum_r = 102.0
        dx_axle = drum_r + 6.0
        gy = min(
            _fit_drum_y(contour, ARENA_CX - dx_axle, drum_r, min_gap=18.0),
            _fit_drum_y(contour, ARENA_CX + dx_axle, drum_r, min_gap=18.0),
        )
        hw_at_gy = _contour_half_width_at_y(contour, gy)
        if dx_axle + drum_r > hw_at_gy - 12.0:
            drum_r = max(76.0, (hw_at_gy - 20.0) * 0.47)
            dx_axle = drum_r + 5.0
            gy = min(
                _fit_drum_y(contour, ARENA_CX - dx_axle, drum_r, min_gap=18.0),
                _fit_drum_y(contour, ARENA_CX + dx_axle, drum_r, min_gap=18.0),
            )
        for idx, (side, omega) in enumerate(((-1, -2.55), (1, 2.55))):
            gx = ARENA_CX + side * dx_axle
            body = pymunk.Body(body_type=pymunk.Body.KINEMATIC)
            body.position = (gx, gy); body.angular_velocity = omega
            space.add(body)
            g_shapes = []
            core = pymunk.Circle(body, drum_r - 11.0)
            core.elasticity = 0.52; core.friction = 0.36; core.collision_type = TOOL_CTYPE_BASE + idx
            core.filter = pymunk.ShapeFilter(categories=CAT_TOOL, mask=CAT_BALL)
            space.add(core); g_shapes.append(core)
            n_teeth = 14
            for ti in range(n_teeth):
                ta = (2.0 * math.pi * ti) / n_teeth
                ts = pymunk.Segment(
                    body,
                    (math.cos(ta) * (drum_r - 16.0), math.sin(ta) * (drum_r - 16.0)),
                    (math.cos(ta) * drum_r, math.sin(ta) * drum_r),
                    8.5,
                )
                ts.elasticity = 0.52; ts.friction = 0.36; ts.collision_type = TOOL_CTYPE_BASE + idx
                ts.filter = pymunk.ShapeFilter(categories=CAT_TOOL, mask=CAT_BALL)
                space.add(ts); g_shapes.append(ts)
            gears.append({"body": body, "shapes": g_shapes, "drum_r": drum_r, "pos": (gx, gy), "pitch_r": drum_r - 6.0, "teeth": n_teeth, "tooth_h": 18.0, "angle": 0.0, "omega": omega})

    elif variant == "spiral_screw_press":
        body = pymunk.Body(body_type=pymunk.Body.KINEMATIC)
        body.position = (ARENA_CX, ARENA_CY)
        body.angle = 0.65
        body.angular_velocity = 1.95
        space.add(body)
        nose_c = pymunk.Circle(body, 90.0, (234.0, 0.0))
        hub_c = pymunk.Circle(body, 66.0, (0.0, 0.0))
        arm_pts = [(-144.0, -20.0), (238.0, -36.0), (238.0, 36.0), (-144.0, 20.0)]
        arm_p = pymunk.Poly(body, arm_pts)
        tail_c = pymunk.Circle(body, 60.0, (-264.0, 0.0))
        shapes_m = [nose_c, hub_c, arm_p, tail_c]
        for sh in shapes_m:
            sh.elasticity = 0.55; sh.friction = 0.30; sh.collision_type = TOOL_CTYPE_BASE
            sh.filter = pymunk.ShapeFilter(categories=CAT_TOOL, mask=CAT_BALL)
            space.add(sh)
        cam_path = skia.Path()
        cam_path.addCircle(234.0, 0.0, 90.0); cam_path.addCircle(0.0, 0.0, 66.0); cam_path.addCircle(-264.0, 0.0, 60.0)
        arm_sk = skia.Path()
        arm_sk.addPoly([(-264.0, -26.0), (234.0, -42.0), (234.0, 42.0), (-264.0, 26.0)], True)
        pivots.append((ARENA_CX, ARENA_CY))
        moving_parts.append({
            "body": body, "shapes": shapes_m, "polys": [arm_pts], "mode": "spin", "omega": 1.95,
            "paths": [(arm_sk, (-266.0, -46.0), (250.0, 46.0)), (cam_path, (-324.0, -90.0), (324.0, 90.0))],
        })

    elif variant == "twin_scissors":
        pivot = (ARENA_CX, ARENA_CY)
        pivots.append(pivot)
        min_r_wall = min(math.hypot(px - ARENA_CX, py - ARENA_CY) for px, py in contour)
        blade_half = max(120.0, min(RING_INNER_R - 28.0, min_r_wall - 32.0))
        for idx, sign in enumerate((1.0, -1.0)):
            body = pymunk.Body(body_type=pymunk.Body.KINEMATIC)
            body.position = pivot; body.angle = sign * 0.45
            space.add(body)
            verts = [(-blade_half, -9.0), (-40.0, -15.0), (40.0, -15.0), (blade_half, -9.0),
                     (blade_half, 9.0), (40.0, 15.0), (-40.0, 15.0), (-blade_half, 9.0)]
            ps = pymunk.Poly.create_box(body, (blade_half * 2.0, 20.0))
            ps.elasticity = 0.48; ps.friction = 0.30; ps.collision_type = TOOL_CTYPE_BASE + idx
            ps.filter = pymunk.ShapeFilter(categories=CAT_TOOL, mask=CAT_BALL)
            space.add(ps)
            moving_parts.append({
                "body": body, "shapes": [ps], "polys": [[(-blade_half, -10.0), (blade_half, -10.0), (blade_half, 10.0), (-blade_half, 10.0)]],
                "mode": "swing", "base_angle": 0.0, "amp": 1.18 * sign, "freq": 1.48, "phase": 0.65,
                "paths": [(_poly_path(verts), (-blade_half, -15.0), (blade_half, 15.0))],
            })
        gears.append({"body": None, "shapes": [], "drum_r": 46.0, "pos": pivot, "pitch_r": 46.0, "teeth": 14, "tooth_h": 12.0, "angle": 0.0, "omega": 1.8})

    else:  # "anvil_clappers"
        ped_pts = [
            (ARENA_CX - 48.0, ARENA_CY + 184.0),
            (ARENA_CX + 48.0, ARENA_CY + 184.0),
            (ARENA_CX + 68.0, max_y_wall - 12.0),
            (ARENA_CX - 68.0, max_y_wall - 12.0),
        ]
        pped = pymunk.Poly(space.static_body, ped_pts)
        pped.elasticity = 0.52; pped.friction = 0.30; pped.collision_type = ANVIL_CTYPE
        pped.filter = pymunk.ShapeFilter(categories=CAT_TOOL, mask=CAT_BALL)
        space.add(pped)
        meta = _make_static_wedge_meta(ped_pts)
        meta["shape"] = pped
        static_parts.append(meta)

        hw_piv = min(266.0, _contour_half_width_at_y(contour, ARENA_CY + 38.0) - 22.0)
        arm_len = max(165.0, hw_piv - 44.0)
        for idx, side in enumerate((-1, 1)):
            pivot = (ARENA_CX + side * hw_piv, ARENA_CY + 38.0)
            pivots.append(pivot)
            body = pymunk.Body(body_type=pymunk.Body.KINEMATIC)
            body.position = pivot
            base_ang = 0.78 if side < 0 else (math.pi - 0.78)
            body.angle = base_ang
            space.add(body)
            arm_pts = [(0.0, -12.0), (arm_len - 10.0, -12.0), (arm_len - 10.0, 12.0), (0.0, 12.0)]
            head_pts = [(arm_len - 16.0, -50.0), (arm_len + 18.0, -44.0), (arm_len + 18.0, 44.0), (arm_len - 16.0, 50.0)]
            shapes_m = []
            for pts in (arm_pts, head_pts):
                sh = pymunk.Poly(body, pts); sh.elasticity = 0.50; sh.friction = 0.30
                sh.collision_type = TOOL_CTYPE_BASE + idx; sh.filter = pymunk.ShapeFilter(categories=CAT_TOOL, mask=CAT_BALL)
                space.add(sh); shapes_m.append(sh)
            moving_parts.append({
                "body": body, "shapes": shapes_m, "polys": [arm_pts, head_pts],
                "mode": "swing", "base_angle": base_ang, "amp": 0.50 * (-side), "freq": 1.82, "phase": 0.45 if side < 0 else 0.65,
                "paths": [(_poly_path(arm_pts), (0.0, -12.0), (arm_len, 12.0)), (_poly_path(head_pts), (arm_len - 16.0, -50.0), (arm_len + 18.0, 50.0))],
            })

    return {"static_parts": static_parts, "moving_parts": moving_parts, "pivots": pivots, "gears": gears}


def _release_trap_to_dynamic_physics(
    space: pymunk.Space,
    trap: Dict[str, Any],
    lid_spec: Optional[Tuple[float, float, float, float]],
    rng: random.Random,
) -> Optional[pymunk.Body]:
    """
    Converts EVERY internal metal gear, lever, hydraulic ram, V-trough wedge, AND solid metal/cork lid
    into REAL DYNAMIC Pymunk rigid bodies so they fall, hit the wooden table, bounce & roll naturally!
    """
    debris_filter = pymunk.ShapeFilter(categories=CAT_DEBRIS, mask=CAT_TABLE | CAT_BALL | CAT_DEBRIS)

    # 1. Static steel wedges/troughs -> dynamic tumbling metal chunks
    for sp in trap["static_parts"]:
        if sp["shape"] is not None:
            space.remove(sp["shape"])
            sp["shape"] = None
        mass = 15.0
        mom = max(12000.0, pymunk.moment_for_poly(mass, sp["local_pts"]))
        db = pymunk.Body(mass, mom)
        db.position = (sp["cx"], sp["cy"])
        side_sign = -1.0 if sp["cx"] < ARENA_CX else 1.0
        db.velocity = (side_sign * rng.uniform(55.0, 125.0), rng.uniform(-35.0, 15.0))
        db.angular_velocity = side_sign * rng.uniform(1.4, 3.6)
        sh = pymunk.Poly(db, sp["local_pts"])
        sh.elasticity = 0.30; sh.friction = 0.48; sh.filter = debris_filter
        space.add(db, sh)
        sp["dyn_body"] = db

    # 2. Moving steel parts (ram, rod, scissor blades, hammers, rotary cam) -> dynamic falling bodies!
    for part in trap["moving_parts"]:
        old_b: pymunk.Body = part["body"]
        px, py, pang = float(old_b.position.x), float(old_b.position.y), float(old_b.angle)
        vx, vy, av = float(old_b.velocity.x), float(old_b.velocity.y), float(old_b.angular_velocity)
        for sh in part["shapes"]:
            space.remove(sh)
        space.remove(old_b)
        mass = 16.0
        # Compute moment across polygons
        mom = max(24000.0, sum(abs(pymunk.moment_for_poly(mass * 0.5, pts)) for pts in part["polys"]))
        db = pymunk.Body(mass, mom)
        db.position = (px, py)
        db.angle = pang
        db.velocity = (max(-220.0, min(220.0, vx * 0.35 + rng.uniform(-65.0, 65.0))), max(-160.0, min(180.0, vy * 0.25 - 30.0)))
        db.angular_velocity = max(-4.5, min(4.5, av * 0.55 + rng.uniform(-1.8, 1.8)))
        new_shapes = []
        for pts in part["polys"]:
            sh = pymunk.Poly(db, pts)
            sh.elasticity = 0.28; sh.friction = 0.48; sh.filter = debris_filter
            new_shapes.append(sh)
        space.add(db, *new_shapes)
        part["body"] = db
        part["shapes"] = new_shapes

    # 3. Spinning steel gears -> dynamic heavy rolling steel wheels!
    for g in trap["gears"]:
        old_b = g["body"]
        r_g = float(g["drum_r"])
        if old_b is not None:
            px, py, pang = float(old_b.position.x), float(old_b.position.y), float(old_b.angle)
            av = float(old_b.angular_velocity)
            for sh in g["shapes"]:
                space.remove(sh)
            space.remove(old_b)
        else:
            px, py = g["pos"]
            pang = float(g["angle"])
            av = float(g["omega"])
        mass = 18.0
        db = pymunk.Body(mass, pymunk.moment_for_circle(mass, 0.0, r_g))
        db.position = (px, py)
        db.angle = pang
        side_sign = -1.0 if px < ARENA_CX else 1.0
        db.velocity = (side_sign * rng.uniform(75.0, 155.0), rng.uniform(-45.0, 10.0))
        db.angular_velocity = av * 0.85
        sh = pymunk.Circle(db, r_g)
        sh.elasticity = 0.34; sh.friction = 0.52; sh.filter = debris_filter
        space.add(db, sh)
        g["body"] = db
        g["shapes"] = [sh]

    # 4. Solid detachable Metal Lid / Cork Stopper / Brass Cap -> real falling dynamic rigid body!
    if lid_spec is not None:
        lx, ly, lw, lh = lid_spec
        mass = 6.5
        bw_c, bh_c = max(24.0, lw * 0.82), max(16.0, lh * 0.82)
        lb = pymunk.Body(mass, pymunk.moment_for_box(mass, (bw_c, bh_c)))
        lb.position = (lx, ly)
        # Falls straight down with a natural slight wobble from the glass breaking beneath it!
        lb.velocity = (rng.uniform(-75.0, 75.0), rng.uniform(-40.0, 30.0))
        lb.angular_velocity = rng.uniform(-3.2, 3.2)
        lsh = pymunk.Poly.create_box(lb, (bw_c, bh_c))
        lsh.elasticity = 0.36; lsh.friction = 0.45; lsh.filter = debris_filter
        space.add(lb, lsh)
        return lb
    return None


def _step_overflow_trap(trap: Dict[str, Any], t_sec: float, dt: float, reversed_dir: bool = False) -> Tuple[bool, bool]:
    piston_whoosh = False
    gear_tick = False
    dir_sign = -1.0 if reversed_dir else 1.0
    for part in trap["moving_parts"]:
        body: pymunk.Body = part["body"]
        m = part["mode"]
        if m == "swing":
            freq = part["freq"] * (1.0 + min(0.32, t_sec * 0.010))
            target = part["base_angle"] + part["amp"] * math.sin(freq * t_sec + part["phase"])
            body.angular_velocity = (target - body.angle) / max(1e-4, dt)
        elif m == "vertical_press":
            freq = part["freq"] * (1.0 + min(0.30, t_sec * 0.010))
            ph = freq * t_sec + part.get("phase", 0.0)
            u = 0.5 - 0.5 * math.cos(ph)
            ty = part["top_y"] + part["stroke"] * (u ** 1.25)
            prev_vy = float(body.velocity.y)
            new_vy = (ty - body.position.y) / max(1e-4, dt)
            body.velocity = (0.0, new_vy)
            if prev_vy <= 80.0 and new_vy > 140.0:
                piston_whoosh = True
        elif m == "spin":
            body.angular_velocity = part["omega"] * dir_sign * (1.0 + min(0.35, t_sec * 0.010))

    for g in trap["gears"]:
        boost = 1.0 + min(0.35, t_sec * 0.010)
        if g["body"] is not None:
            g["body"].angular_velocity = g["omega"] * dir_sign * boost
            if int(abs(float(g["body"].angle)) * 3.0) != int(abs(float(g["body"].angle) - g["omega"] * boost * dt) * 3.0):
                gear_tick = True
        else:
            g["angle"] += g["omega"] * dir_sign * boost * dt
    return piston_whoosh, gear_tick


def _find_safe_overflow_spawn(
    space: pymunk.Space,
    contour: List[Tuple[float, float]],
    bx: float,
    by: float,
    pref_angle: float,
    ball_r: float,
    tool_filter: pymunk.ShapeFilter,
    rng: random.Random,
    allow_tight: bool = False,
) -> Optional[Tuple[float, float, float]]:
    margin = ball_r * (0.42 if allow_tight else 0.90)
    t_pad = ball_r * (0.32 if allow_tight else 0.58)
    for aj in (0.0, 0.4, -0.4, 0.85, -0.85, 1.35, -1.35, 2.0, -2.0):
        ang = pref_angle + aj + rng.uniform(-0.10, 0.10)
        for dm in (0.95, 1.38, 1.85, 2.35):
            nx = bx + math.cos(ang) * (ball_r * dm)
            ny = by + math.sin(ang) * (ball_r * dm)
            if not point_inside_contour(nx, ny, contour, margin=margin):
                continue
            if space.point_query_nearest((nx, ny), t_pad, tool_filter) is None:
                return (nx, ny, ang)
    return None


def _run_overflow_sim(
    seed_int: int,
    variant: str,
    container_shape: str,
    palette: List[Color],
    fps: int,
    launch_x_off: float,
    launch_vx: float,
    split_cd: float,
    split_kids: int,
    record_frames: bool,
    core_rgb: Color = (238, 248, 255),
    glow_rgb: Color = (118, 188, 255),
    lid_spec: Optional[Tuple[float, float, float, float]] = None,
) -> Dict[str, Any]:
    rng = random.Random(seed_int)
    space = pymunk.Space()
    space.gravity = (0.0, 740.0)
    space.iterations = 10

    contour = get_container_contour(container_shape, ARENA_CX, ARENA_CY, RING_INNER_R)
    min_y_wall = min(p[1] for p in contour)
    max_y_wall = max(p[1] for p in contour)
    table_floor_y = max_y_wall + 6.0

    seal_shapes = build_container_wall(space, contour, thickness=40.0, elasticity=0.66, friction=0.18)
    trap = _build_overflow_trap(space, variant, contour)
    trap_filter = pymunk.ShapeFilter(mask=CAT_TOOL)

    ball_r = 11.4
    tool_area = 70000.0 if variant in ("dual_crush_rollers", "hydraulic_v_press", "spiral_screw_press") else 50000.0
    free_area = max(145000.0, polygon_area(contour) - tool_area)
    packed_per_ball = (math.pi * ball_r * ball_r) / 0.78
    fill_balls = max(250, int(free_area / packed_per_ball))
    over_balls = int(fill_balls * 1.15)
    overpressure_dur = 1.65

    balls: List[StressBall] = []
    shape_to_ball: Dict[pymunk.Shape, StressBall] = {}
    attach_global_stress_handler(space, shape_to_ball)

    def _spawn(x: float, y: float, vx: float, vy: float, team: int, r: float, t_now: float) -> StressBall:
        b = pymunk.Body(1.0, pymunk.moment_for_circle(1.0, 0.0, r))
        b.position = (x, y); b.velocity = (vx, vy)
        sh = pymunk.Circle(b, r); sh.elasticity = 0.62; sh.friction = 0.16; sh.collision_type = BALL_CTYPE
        sh.filter = pymunk.ShapeFilter(categories=CAT_BALL, mask=CAT_BALL | CAT_WALL | CAT_TOOL)
        space.add(b, sh)
        rec = StressBall(body=b, shape=sh, team=team, radius=r, last_split_t=t_now)
        balls.append(rec); shape_to_ball[sh] = rec
        return rec

    init_spots: List[Tuple[float, float, float, float]] = []
    if variant == "hydraulic_v_press":
        init_spots = [
            (ARENA_CX - 42.0 + launch_x_off * 0.4, ARENA_CY + 135.0, launch_vx * 0.55, 120.0),
            (ARENA_CX + 38.0 + launch_x_off * 0.4, ARENA_CY + 148.0, -launch_vx * 0.55, 140.0),
            (ARENA_CX - 8.0, ARENA_CY + 195.0, 35.0, 90.0),
            (ARENA_CX + 16.0, ARENA_CY + 108.0, -45.0, 170.0),
        ]
    elif variant == "dual_crush_rollers":
        init_spots = [
            (ARENA_CX - 28.0, ARENA_CY + 35.0, 35.0, 260.0),
            (ARENA_CX + 26.0, ARENA_CY + 22.0, -35.0, 280.0),
            (ARENA_CX - 88.0, ARENA_CY + 12.0, 85.0, 220.0),
            (ARENA_CX + 88.0, ARENA_CY + 10.0, -85.0, 220.0),
        ]
    elif variant == "anvil_clappers":
        init_spots = [
            (ARENA_CX - 60.0, ARENA_CY + 110.0, 65.0, 140.0),
            (ARENA_CX + 60.0, ARENA_CY + 110.0, -65.0, 140.0),
            (ARENA_CX - 16.0, ARENA_CY + 136.0, 25.0, 120.0),
            (ARENA_CX + 20.0, ARENA_CY + 92.0, -30.0, 160.0),
        ]
    else:
        init_spots = [
            (ARENA_CX - 52.0 + launch_x_off * 0.3, ARENA_CY - 82.0, launch_vx, 160.0),
            (ARENA_CX + 52.0 + launch_x_off * 0.3, ARENA_CY - 68.0, -launch_vx, 180.0),
            (ARENA_CX - 18.0, ARENA_CY + 38.0, 105.0, 120.0),
            (ARENA_CX + 22.0, ARENA_CY + 52.0, -105.0, 110.0),
        ]
    for idx_i, (ix, iy, ivx, ivy) in enumerate(init_spots):
        if point_inside_contour(ix, iy, contour, margin=ball_r + 2.0):
            _spawn(ix, iy, ivx, ivy, team=idx_i % len(palette), r=ball_r, t_now=-5.0)
    if not balls:
        _spawn(ARENA_CX, ARENA_CY, launch_vx, 140.0, team=0, r=ball_r, t_now=-5.0)

    dt = 1.0 / float(fps)
    substeps = max(1, int(round(PHYSICS_HZ / float(fps))))
    sub_dt = dt / float(substeps)
    max_sim_sec = 29.8
    post_shatter_sec = 2.55   # Full real-time Newtonian collapse & spill across the wooden table!
    decay = math.exp(-10.0 * dt)

    watchdog = AntiStallWatchdog(stall_trigger_s=2.2, min_avg_speed=42.0, check_interval=0.25)
    watchdog.reset(len(balls))

    full_t: Optional[float] = None
    shattered = False
    valid_shatter = False
    shatter_t: Optional[float] = None
    escaped = 0
    crushes = 0
    free_splits = 0
    pre_burst_top_gap = 999.0
    lid_body: Optional[pymunk.Body] = None

    fx = GlitterFx()
    foley_events: List[HitFoleyEvent] = []
    frame_records: List[Dict[str, Any]] = []
    glass_shards: List[Dict[str, object]] = []
    crack_stage_fired = 0
    milestone_idx = 0
    pop_timer = 0.0

    frame_idx = 0
    while True:
        t_sec = frame_idx * dt
        if shattered and shatter_t is not None and (t_sec - shatter_t) >= post_shatter_sec:
            break
        if not shattered and t_sec >= max_sim_sec:
            break

        if not shattered:
            piston_whoosh, gear_tick = _step_overflow_trap(trap, t_sec, dt, reversed_dir=watchdog.is_reversed(t_sec))
            if record_frames:
                if piston_whoosh:
                    foley_events.append(HitFoleyEvent(t_sec, "mech_whoosh", 0.34, 0.25, 0.0))
                if gear_tick:
                    foley_events.append(HitFoleyEvent(t_sec, "gear_tick", 0.22, 0.35, 0.0))

        for b in balls:
            b.sum_j = 0.0; b.net_jx = 0.0; b.net_jy = 0.0
            b.pinch_tool = -1; b.tool_imp = 0.0; b.touched_wall = False; b.wall_imp = 0.0

        # Continuous 100% real-time Newtonian physics!
        for _ in range(substeps):
            space.step(sub_dt)

        fill_ratio = min(1.0, len(balls) / float(fill_balls))
        overpressure = 0.0
        if not shattered:
            escaped += enforce_container_containment(balls, contour, ARENA_CX, ARENA_CY, outer_pad=GLASS_THICK + 8.0)
            watchdog.update(t_sec, balls, fill_ratio, ARENA_CX, ARENA_CY, rng)
            cur_top_gap = min((float(b.body.position.y) - b.radius for b in balls), default=ARENA_CY) - min_y_wall

            if full_t is None and len(balls) >= fill_balls and cur_top_gap <= 64.0:
                full_t = t_sec
                pre_burst_top_gap = cur_top_gap
            elif full_t is None and len(balls) >= int(fill_balls * 1.05):
                full_t = t_sec
                pre_burst_top_gap = cur_top_gap

            in_overpressure = full_t is not None
            if in_overpressure and full_t is not None:
                overpressure = min(1.0, (t_sec - full_t) / overpressure_dur)
                pre_burst_top_gap = min(pre_burst_top_gap, cur_top_gap)

            new_spawns: List[Tuple[float, float, float, float, int]] = []
            audio_done = False
            wall_done = False
            glitter_done = 0
            stress_thresh = 96.0
            eff_cd = 0.26 if in_overpressure else split_cd
            fps_scale = 30.0 / float(fps)

            for b in balls:
                net = math.hypot(b.net_jx, b.net_jy)
                pinch = max(0.0, b.sum_j - net)

                if b.touched_wall and pinch < 20.0 and b.wall_imp > 105.0 and not wall_done and record_frames:
                    wall_done = True
                    foley_events.append(HitFoleyEvent(t_sec, "marimba_ping", min(0.45, 0.20 + b.wall_imp / 950.0), fill_ratio, (float(b.body.position.x) - ARENA_CX) / RING_INNER_R))

                active_crush = (b.pinch_tool >= 0 and b.tool_imp >= 38.0 * fps_scale and pinch >= 34.0 * fps_scale)
                if active_crush:
                    b.stress += pinch
                    b.visual_stress = min(1.0, b.stress / stress_thresh)
                else:
                    b.stress *= decay
                    b.visual_stress *= decay

                if (
                    active_crush
                    and b.stress >= stress_thresh
                    and (t_sec - b.last_split_t) >= eff_cd
                    and (len(balls) + len(new_spawns)) < over_balls
                ):
                    if pinch < 34.0 * fps_scale or b.tool_imp < 38.0 * fps_scale:
                        free_splits += 1
                    crushes += 1
                    b.stress = 0.0
                    b.visual_stress = 1.0
                    b.last_split_t = t_sec

                    bx, by = float(b.body.position.x), float(b.body.position.y)
                    cx_fx = b.contact_x if b.contact_x > 1.0 else bx
                    cy_fx = b.contact_y if b.contact_y > 1.0 else by
                    inw = math.atan2(ARENA_CY - by, ARENA_CX - bx)
                    rec_spd = rng.uniform(220.0, 340.0)
                    b.body.velocity = (math.cos(inw) * rec_spd, math.sin(inw) * rec_spd - 60.0)
                    n_kids = min(split_kids, over_balls - (len(balls) + len(new_spawns)))
                    for ki in range(n_kids):
                        spread = (ki - (n_kids - 1) * 0.5) * 0.54
                        spot = _find_safe_overflow_spawn(space, contour, bx, by, inw + spread, ball_r, trap_filter, rng, allow_tight=in_overpressure)
                        if spot is not None:
                            nx, ny, ao = spot
                            spd = rng.uniform(250.0, 390.0)
                            new_spawns.append((nx, ny, math.cos(ao) * spd, math.sin(ao) * spd, rng.randrange(len(palette))))

                    if record_frames:
                        if glitter_done < 7:
                            glitter_done += 1
                            fx.burst_glitter(cx_fx, cy_fx, palette[b.team % len(palette)], count=10 if len(balls) < 280 else 6, speed=275.0, ring_r=44.0, rng=rng, ring_life=0.16, shatter_marble=True)
                        if not audio_done:
                            audio_done = True
                            pan = (bx - ARENA_CX) / RING_INNER_R
                            foley_events.append(HitFoleyEvent(t_sec, "glitter_chime", 0.56 + 0.24 * fill_ratio, fill_ratio, pan))
                            foley_events.append(HitFoleyEvent(t_sec, "glass_click", 0.44 + 0.20 * fill_ratio, fill_ratio, pan))

            for nx, ny, nvx, nvy, ntm in new_spawns:
                _spawn(nx, ny, nvx, nvy, team=ntm, r=ball_r, t_now=t_sec)

            while milestone_idx < len(MILESTONES) and len(balls) >= MILESTONES[milestone_idx]:
                milestone_idx += 1
                pop_timer = 0.24

            pressure_metric = 0.75 + 0.25 * overpressure if in_overpressure else (fill_ratio * 0.94)
            stage_now = 4 if pressure_metric >= 0.98 else (3 if pressure_metric >= 0.93 else (2 if pressure_metric >= 0.85 else (1 if pressure_metric >= 0.75 else 0)))
            if record_frames and stage_now > crack_stage_fired:
                crack_stage_fired = stage_now
                foley_events.append(HitFoleyEvent(t_sec, "glass_creak", 0.62 + 0.08 * stage_now, 0.82 + 0.04 * stage_now, 0.0))
                fx.trigger_shake(magnitude=2.5 + 1.8 * stage_now)

            if in_overpressure and overpressure >= 1.0:
                shattered = True
                valid_shatter = True
                shatter_t = t_sec

        if shattered and shatter_t == t_sec:
            # 1. Remove glass vessel walls & activate REAL WOODEN TABLETOP rigid floor!
            for seg in seal_shapes:
                space.remove(seg)
            seal_shapes.clear()

            space.gravity = (0.0, 920.0)  # Crisp natural gravity so collapsed marbles & steel parts fall onto the table!
            table_seg = pymunk.Segment(space.static_body, (-900.0, table_floor_y + 12.0), (VIDEO_WIDTH + 900.0, table_floor_y + 12.0), 12.0)
            table_seg.elasticity = 0.42
            table_seg.friction = 0.46
            table_seg.collision_type = TABLE_CTYPE
            table_seg.filter = pymunk.ShapeFilter(categories=CAT_TABLE, mask=CAT_BALL | CAT_DEBRIS)
            space.add(table_seg)

            # 2. Convert EVERY metal gear, lever, hydraulic ram, V-trough wedge, AND solid lid/cork into DYNAMIC bodies!
            lid_body = _release_trap_to_dynamic_physics(space, trap, lid_spec=lid_spec, rng=rng)

            # 3. Realistic glass-break spill: moderate horizontal decompression + natural gravity collapse onto table!
            ball_post_filter = pymunk.ShapeFilter(categories=CAT_BALL, mask=CAT_BALL | CAT_TABLE | CAT_DEBRIS)
            for b in balls:
                b.shape.filter = ball_post_filter
                b.shape.elasticity = 0.48
                b.shape.friction = 0.34
                dx = float(b.body.position.x) - ARENA_CX
                dy = float(b.body.position.y) - ARENA_CY
                dist = max(1.0, math.hypot(dx, dy))
                # Realistic horizontal spill & gentle decompression pop (NO zero-G bomb rocket!)
                horiz = (dx / dist) * (120.0 + 240.0 * (dist / RING_INNER_R)) + rng.uniform(-75.0, 75.0)
                vert = rng.uniform(-90.0, 45.0) + (dy / dist) * 65.0
                b.body.velocity = (float(b.body.velocity.x) * 0.4 + horiz, float(b.body.velocity.y) * 0.4 + vert)

            if record_frames:
                glass_shards = make_contour_shatter_shards(contour, ARENA_CX, ARENA_CY, 56, rng, core_rgb=core_rgb, glow_rgb=glow_rgb, thickness=12.0)
                # Moderate realistic outward spill for broken glass shards so they fall & clatter on the table
                for sh in glass_shards:
                    sh["vx"] = float(sh["vx"]) * 0.48
                    sh["vy"] = float(sh["vy"]) * 0.35 - rng.uniform(20.0, 90.0)
                fx.trigger_shake(magnitude=18.0, flash=0.35)
                fx.burst_supernova(ARENA_CX, ARENA_CY, RING_INNER_R, glow_rgb, rng)
                foley_events.append(HitFoleyEvent(t_sec, "shatter_boom", 1.0, 1.0, 0.0))
                # Synced marble tabletop bounce clatter + heavy metal gear thud on wood!
                foley_events.append(HitFoleyEvent(t_sec + 0.36, "metal_tap", 0.78, 0.30, -0.25))
                foley_events.append(HitFoleyEvent(t_sec + 0.48, "metal_tap", 0.72, 0.25, 0.28))
                for si in range(26):
                    st_off = 0.14 + (si / 26.0) ** 1.25 * 1.95
                    foley_events.append(HitFoleyEvent(t_sec + st_off, "scatter_click", 0.44 * (1.0 - si / 32.0), max(0.18, 0.88 - si * 0.025), rng.uniform(-0.75, 0.75)))

        if record_frames:
            pop_timer = max(0.0, pop_timer - dt)
            if shattered and shatter_t is not None:
                for sh in glass_shards:
                    sh["vy"] = float(sh["vy"]) + 920.0 * dt
                    sh["x"] = float(sh["x"]) + float(sh["vx"]) * dt
                    sh["y"] = float(sh["y"]) + float(sh["vy"]) * dt
                    sh["rot"] = float(sh["rot"]) + float(sh["vrot"]) * dt
                    # Real glass shards bounce & slide across the wooden tabletop!
                    if float(sh["y"]) >= table_floor_y:
                        sh["y"] = table_floor_y
                        if abs(float(sh["vy"])) > 55.0:
                            sh["vy"] = -float(sh["vy"]) * 0.28
                            sh["vx"] = float(sh["vx"]) * 0.72
                            sh["vrot"] = float(sh["vrot"]) * 0.65
                        else:
                            sh["vy"] = 0.0
                            sh["vx"] = float(sh["vx"]) * 0.88
                            sh["vrot"] = float(sh["vrot"]) * 0.75

            fx.step(dt, gravity=640.0)
            tension_metric = max(fill_ratio * 0.94, 0.80 + 0.20 * overpressure if overpressure > 0.0 else 0.0)
            micro_shake = max(0.0, (tension_metric - 0.80) / 0.19) * 7.5 if not shattered else 0.0

            ball_snaps = [
                (float(b.body.position.x), float(b.body.position.y), b.team, 1 if b.visual_stress > 0.32 else 0)
                for b in balls
                if -80.0 <= b.body.position.x <= VIDEO_WIDTH + 80.0 and -80.0 <= b.body.position.y <= VIDEO_HEIGHT + 80.0
            ]
            static_snaps = [
                (
                    float(sp["dyn_body"].position.x) if sp["dyn_body"] is not None else sp["cx"],
                    float(sp["dyn_body"].position.y) if sp["dyn_body"] is not None else sp["cy"],
                    float(sp["dyn_body"].angle) if sp["dyn_body"] is not None else 0.0,
                )
                for sp in trap["static_parts"]
            ]
            gear_snaps = [
                (
                    float(g["body"].position.x) if g["body"] is not None else g["pos"][0],
                    float(g["body"].position.y) if g["body"] is not None else g["pos"][1],
                    float(g["body"].angle) if g["body"] is not None else float(g["angle"]),
                )
                for g in trap["gears"]
            ]
            lid_snap = (float(lid_body.position.x), float(lid_body.position.y), float(lid_body.angle)) if lid_body is not None else None

            stars_s, rings_s = fx.snapshot()
            crack_p = (0.93 + 0.07 * overpressure) if overpressure > 0.0 else (fill_ratio * 0.94)
            frame_records.append({
                "t": t_sec,
                "balls": ball_snaps,
                "total": len(balls),
                "fill_ratio": fill_ratio,
                "overpressure": overpressure,
                "crack_p": crack_p,
                "pop_scale": 1.0 + 0.16 * math.sin((pop_timer / 0.24) * math.pi) if pop_timer > 0.0 else 1.0,
                "shards": [dict(s) for s in glass_shards],
                "static_parts": static_snaps,
                "parts": [(float(p["body"].position.x), float(p["body"].position.y), float(p["body"].angle)) for p in trap["moving_parts"]],
                "gears": gear_snaps,
                "lid": lid_snap,
                "shattered": shattered,
                "shatter_el": (t_sec - shatter_t) if (shattered and shatter_t is not None) else -1.0,
                "stars": stars_s,
                "rings": rings_s,
                "shake": fx.shake_mag + micro_shake,
                "flash": fx.flash_alpha,
            })

        frame_idx += 1

    return {
        "valid_shatter": valid_shatter,
        "shatter_t": shatter_t if shatter_t is not None else t_sec,
        "full_t": full_t if full_t is not None else t_sec,
        "total_duration": frame_idx * dt,
        "fill_balls": fill_balls,
        "final_balls": len(balls),
        "escaped": escaped,
        "crushes": crushes,
        "free_splits": free_splits,
        "max_stall_s": round(watchdog.max_stall_s, 2),
        "total_stall_s": round(watchdog.total_stall_s, 2),
        "unstick_count": watchdog.unstick_count,
        "pre_burst_top_gap": round(pre_burst_top_gap, 1),
        "contour": contour,
        "trap": trap,
        "foley_events": foley_events,
        "frame_records": frame_records,
        "ball_r": ball_r,
    }


def calibrate_overflow_sim(
    seed: str,
    variant: str,
    container_shape: str,
    palette: List[Color],
    max_retries: int = 5,
    core_rgb: Color = (238, 248, 255),
    glow_rgb: Color = (118, 188, 255),
) -> Tuple[Tuple[float, float, float, int, int], Dict[str, Any], int, List[str]]:
    base_seed = int(hashlib.sha256(f"overflow_v6:{seed}".encode("utf-8")).hexdigest()[:12], 16)
    probe_grid = (
        (1, 3.60), (1, 2.50), (1, 1.75), (1, 1.15), (2, 2.15), (2, 1.45), (2, 0.95), (3, 1.05),
    )
    best_cfg = (0.0, 95.0, 1.65, 2, base_seed)
    best_probe: Optional[Dict[str, Any]] = None
    best_score = 1e9
    reject_log: List[str] = []
    retries_used = 0

    for retry in range(max_retries + 1):
        seed_try = base_seed + retry * 997
        for attempt, (kids, cd) in enumerate(probe_grid):
            xoff = (attempt - 2.0) * 14.0
            lvx = 85.0 * (1 if (attempt + retry) % 2 == 0 else -1) + attempt * 12.0
            probe = _run_overflow_sim(
                seed_try + attempt, variant, container_shape, palette,
                fps=30, launch_x_off=xoff, launch_vx=lvx, split_cd=cd, split_kids=kids,
                record_frames=False, core_rgb=core_rgb, glow_rgb=glow_rgb,
            )
            ok, reasons = validate_sim_qa(probe, min_valid_balls=150, min_total_duration=21.5, max_total_duration=33.0, max_allowed_stall=3.0)
            score = abs(probe["total_duration"] - 27.5) + (0.0 if ok else 80.0) + probe["total_stall_s"] * 10.0
            if score < best_score:
                best_score = score
                best_cfg = (xoff, lvx, cd, kids, seed_try + attempt)
                best_probe = probe
            if ok:
                return best_cfg, probe, retries_used, reject_log
            reject_log.append(f"r{retry}.a{attempt}({','.join(reasons)})")
        retries_used += 1
        logger.warning("Pre-render QA retry %d/%d for %s/%s: %s", retry + 1, max_retries, variant, container_shape, reject_log[-1] if reject_log else "unknown")

    assert best_probe is not None
    return best_cfg, best_probe, retries_used, reject_log


def generate_overflow_video(
    seed: str,
    output_dir: Path,
    variant: Optional[str] = None,
    world_theme: Optional[str] = None,
    marble_finish: Optional[str] = None,
    container_shape: Optional[str] = None,
    music_style: Optional[str] = None,
    fps: int = 60,
    background_style: str = "home_table",
    render_style: Optional[str] = None,
    room_key: Optional[str] = None,
    hud_style: Optional[str] = None,
    watermark: str = "@oddlyburst",
    bgm_enabled: bool = False,
    ambient_drone: bool = False,
) -> Dict[str, Any]:
    seed_int = int(hashlib.sha256(f"overflow_v6:{seed}".encode("utf-8")).hexdigest()[:12], 16)
    chosen_variant = variant if variant in OVERFLOW_VARIANTS else OVERFLOW_VARIANTS[seed_int % len(OVERFLOW_VARIANTS)]
    chosen_world = world_theme if world_theme in WORLD_THEMES else WORLD_KEYS[(seed_int // 5) % len(WORLD_KEYS)]
    chosen_finish = marble_finish if marble_finish in MARBLE_FINISHES else MARBLE_FINISHES[(seed_int // 7) % len(MARBLE_FINISHES)]
    chosen_style = music_style if music_style in MUSIC_STYLES else MUSIC_STYLES[(seed_int // 11) % len(MUSIC_STYLES)]
    chosen_room = room_key if room_key in HOME_ROOM_KEYS else HOME_ROOM_KEYS[(seed_int // 19) % len(HOME_ROOM_KEYS)]
    chosen_hud = hud_style if hud_style in HUD_STYLES else HUD_STYLES[(seed_int // 23) % len(HUD_STYLES)]
    palette = OVERFLOW_PALETTES[(seed_int // 13) % len(OVERFLOW_PALETTES)]
    is_home = background_style == "home_table"
    eff_render_style = render_style or ("physical" if background_style in ("home_table", "physical_desk") else "neon")

    if chosen_variant == "spiral_screw_press":
        compat_shapes = list(CIRCULAR_EVERYDAY_SHAPES)
    elif chosen_variant in ("hydraulic_v_press", "dual_crush_rollers"):
        compat_shapes = list(SHAPED_EVERYDAY_SHAPES)
    elif chosen_variant == "twin_scissors":
        compat_shapes = ["snow_globe", "glass_bauble", "pocket_watch", "magnifying_glass", "fishbowl", "glass_bowl", "glass_teapot", "candy_jar", "lantern_jar", "honey_jar", "bell_jar", "mason_jar", "perfume_bottle"]
    else:
        compat_shapes = ["mason_jar", "bell_jar", "honey_jar", "perfume_bottle", "fishbowl", "glass_bowl", "candy_jar", "coffee_pot", "glass_teapot", "lantern_jar", "crystal_vase", "snow_globe", "milk_bottle"]

    req_shape = resolve_shape_key(container_shape) if container_shape else None
    chosen_shape = req_shape if req_shape in compat_shapes else compat_shapes[(seed_int // 17) % len(compat_shapes)]

    wspec = WORLD_THEMES[chosen_world]
    ring_core: Color = wspec["ring_core"]  # type: ignore[assignment]
    ring_glow: Color = wspec["ring_glow"]  # type: ignore[assignment]
    crack_rgb: Color = (242, 248, 255) if eff_render_style == "physical" else wspec["crack_rgb"]  # type: ignore[assignment]
    if is_home:
        st_base: Color = (154, 160, 170)
        st_hi: Color = (244, 247, 252)
        st_lo: Color = (54, 60, 70)
    else:
        st_base = wspec["steel_base"]  # type: ignore[assignment]
        st_hi = wspec["steel_hi"]  # type: ignore[assignment]
        st_lo = wspec["steel_lo"]  # type: ignore[assignment]

    # Pre-bake room & detachable lid sprite BEFORE final sim so the real lid rigid body matches pixel-for-pixel!
    contour_pre = get_container_contour(chosen_shape, ARENA_CX, ARENA_CY, RING_INNER_R)
    chamber_path = contour_to_path(contour_pre)
    lid_info: Optional[Dict[str, object]] = None
    if is_home:
        clean_room_img, bg_img, static_glass_img, lid_info = build_home_table_scene_layers(
            contour_pre, chosen_shape, ARENA_CX, ARENA_CY, RING_INNER_R, room_key=chosen_room, seed=seed_int,
        )
    else:
        bg_img = build_world_backdrop(
            chosen_world, ARENA_CX, ARENA_CY, RING_INNER_R, seed=seed_int,
            chamber_path=chamber_path, background_style=background_style, shape_key=chosen_shape,
        )
        clean_room_img = bg_img
        static_glass_img = build_static_container_glass_image(
            contour_pre, chosen_shape, ARENA_CX, ARENA_CY, RING_INNER_R, ring_core, ring_glow,
            thickness=GLASS_THICK, is_light=(background_style == "physical_desk"), render_style=eff_render_style,
        )
    lid_spec = (float(lid_info["cx"]), float(lid_info["cy"]), float(lid_info["w"]), float(lid_info["h"])) if lid_info is not None else None

    best_cfg, _probe, retries_used, reject_log = calibrate_overflow_sim(
        seed, chosen_variant, chosen_shape, palette, max_retries=5, core_rgb=ring_core, glow_rgb=ring_glow,
    )
    chosen_kids = best_cfg[3]
    sim = _run_overflow_sim(
        best_cfg[4], chosen_variant, chosen_shape, palette, fps=fps,
        launch_x_off=best_cfg[0], launch_vx=best_cfg[1], split_cd=best_cfg[2], split_kids=chosen_kids,
        record_frames=True, core_rgb=ring_core, glow_rgb=ring_glow, lid_spec=lid_spec,
    )
    qa_ok, qa_reasons = validate_sim_qa(sim, min_valid_balls=150, min_total_duration=20.0, max_total_duration=34.5, max_allowed_stall=3.5)
    if not qa_ok:
        for r_i, (rkids, rcd) in enumerate(((1, 1.35), (2, 1.65), (2, 1.05))):
            cand = _run_overflow_sim(
                best_cfg[4] + 313 * (r_i + 1), chosen_variant, chosen_shape, palette, fps=fps,
                launch_x_off=(r_i - 1) * 16.0, launch_vx=85.0 * (1 if r_i % 2 == 0 else -1),
                split_cd=rcd, split_kids=rkids, record_frames=True, core_rgb=ring_core, glow_rgb=ring_glow, lid_spec=lid_spec,
            )
            ok_c, rs_c = validate_sim_qa(cand, min_valid_balls=150, min_total_duration=20.0, max_total_duration=34.5, max_allowed_stall=3.5)
            retries_used += 1
            if ok_c:
                sim, chosen_kids, qa_ok, qa_reasons = cand, rkids, True, []
                break
            qa_reasons = rs_c
    if not qa_ok:
        raise RuntimeError(f"Pre-render QA blocked broken video ({chosen_variant}/{chosen_shape}): {qa_reasons}")

    frame_records = sim["frame_records"]
    total_duration = sim["total_duration"]
    climax_sec = sim["shatter_t"]
    final_balls = sim["final_balls"]
    contour = sim["contour"]
    trap = sim["trap"]
    ball_r = sim["ball_r"]

    hook_title = SHAPE_HOOKS.get(chosen_shape, "Will It Shatter?")
    eyebrow_text = f"{SHAPE_LABELS[chosen_shape].upper()}  •  {chosen_kids + 1}X ON BREAK"

    output_dir.mkdir(parents=True, exist_ok=True)
    safe_seed = "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in seed)
    bg_tag = chosen_room if is_home else ("desk" if background_style == "physical_desk" else chosen_world)
    stem = f"ball_race_overflow_{chosen_variant}_{chosen_shape}_{bg_tag}_{safe_seed}"
    wav_path = output_dir / f"{stem}.wav"
    mp4_path = output_dir / f"{stem}.mp4"

    _, track_title = render_ball_race_audio(
        duration_sec=total_duration,
        climax_sec=climax_sec,
        output_wav_path=wav_path,
        foley_events=sim["foley_events"],
        style=chosen_style,
        seed=seed_int & 0xFFFFFFFF,
        bgm_enabled=bgm_enabled,
        ambient_drone=ambient_drone,
    )
    audio_peak_dbfs = measure_wav_peak_dbfs(wav_path)

    surf = make_skia_surface(VIDEO_WIDTH, VIDEO_HEIGHT)
    canvas = surf.getCanvas()
    glass_cracks = generate_contour_cracks(contour, ARENA_CX, ARENA_CY, 10.0 if is_home else GLASS_THICK, seed_int, num_clusters=24)

    gear_imgs = [build_skia_gear_image(g["pitch_r"], g["teeth"], g["tooth_h"], st_base, st_hi, st_lo) for g in trap["gears"]]
    marbles = LustrousMarbleCache(chosen_finish)
    texts = SkiaTextCache()
    samp = skia.SamplingOptions()

    pastel_imgs = [marbles.get(c, ball_r, stressed=False) for c in palette]
    pastel_hot = [marbles.get(c, ball_r, stressed=True) for c in palette]
    lid_img = lid_info["img"] if lid_info is not None else None

    with FFmpegFramePipe(mp4_path, wav_path, width=VIDEO_WIDTH, height=VIDEO_HEIGHT, fps=fps, crf=22, maxrate="12M", pix_fmt="rgba") as pipe:
        assert pipe.proc is not None and pipe.proc.stdin is not None
        for rec in frame_records:
            # Swap immediately to 100% clean empty wooden table upon shatter -> ZERO ghost shadow!
            canvas.drawImage(clean_room_img if rec["shattered"] else bg_img, 0, 0)

            t_sec = rec["t"]
            overp = rec["overpressure"]
            fill_r = rec["fill_ratio"]
            shake = rec["shake"]
            ox = math.sin(t_sec * 82.0) * shake if shake > 0.25 else 0.0
            oy = math.cos(t_sec * 67.0) * shake if shake > 0.25 else 0.0
            bulge = (0.028 * (overp ** 1.35) + 0.004 * overp * math.sin(t_sec * 46.0)) if (not rec["shattered"] and overp > 0.0) else 0.0

            canvas.save()
            canvas.translate(ox, oy)

            if not rec["shattered"]:
                canvas.save()
                canvas.clipPath(contour_to_path(contour, ARENA_CX, ARENA_CY, bulge=bulge), doAntiAlias=True)

            # Draw ALL internal steel wedges/troughs, moving rams/levers, AND gears (REAL DYNAMIC PHYSICS post-shatter — NEVER vanish!)
            for si, sp in enumerate(trap["static_parts"]):
                sx, sy, sang = rec["static_parts"][si]
                canvas.save()
                canvas.translate(sx, sy)
                if abs(sang) > 1e-4:
                    canvas.rotate(math.degrees(sang))
                draw_brushed_steel_path(canvas, sp["path"], sp["gp1"], sp["gp2"], st_base, st_hi, st_lo, stroke_w=2.2)
                canvas.restore()

            for pi, part in enumerate(trap["moving_parts"]):
                px, py, pang = rec["parts"][pi]
                canvas.save()
                canvas.translate(px, py)
                canvas.rotate(math.degrees(pang))
                for pth, gp1, gp2 in part["paths"]:
                    draw_brushed_steel_path(canvas, pth, gp1, gp2, st_base, st_hi, st_lo, stroke_w=2.4)
                canvas.restore()

            for gi, _g in enumerate(trap["gears"]):
                gx, gy, gang = rec["gears"][gi]
                img = gear_imgs[gi]
                canvas.save()
                canvas.translate(gx, gy)
                canvas.rotate(math.degrees(gang))
                canvas.drawImage(img, -img.width() * 0.5, -img.height() * 0.5, samp)
                canvas.restore()

            for bx, by, cidx, is_hot in rec["balls"]:
                img, h = pastel_hot[cidx % len(palette)] if is_hot else pastel_imgs[cidx % len(palette)]
                canvas.drawImage(img, bx - h, by - h, samp)

            if not rec["shattered"]:
                canvas.restore()

            if not rec["shattered"]:
                if is_home:
                    if bulge > 1e-4:
                        canvas.save()
                        canvas.translate(ARENA_CX, ARENA_CY)
                        canvas.scale(1.0 + bulge, 1.0 + bulge)
                        canvas.translate(-ARENA_CX, -ARENA_CY)
                        canvas.drawImage(static_glass_img, 0, 0, samp)
                        if lid_img is not None and lid_info is not None:
                            canvas.drawImage(lid_img, float(lid_info["cx"]) - lid_img.width() * 0.5, float(lid_info["cy"]) - lid_img.height() * 0.5, samp)
                        canvas.restore()
                    else:
                        canvas.drawImage(static_glass_img, 0, 0)
                        if lid_img is not None and lid_info is not None:
                            canvas.drawImage(lid_img, float(lid_info["cx"]) - lid_img.width() * 0.5, float(lid_info["cy"]) - lid_img.height() * 0.5, samp)
                elif overp <= 0.0:
                    canvas.drawImage(static_glass_img, 0, 0)
                else:
                    draw_container_glass(canvas, contour, chosen_shape, ARENA_CX, ARENA_CY, RING_INNER_R, ring_core, ring_glow, thickness=GLASS_THICK, bulge=bulge, overpressure=overp, is_light=(background_style == "physical_desk"), render_style=eff_render_style)
                if rec["crack_p"] >= 0.75:
                    draw_glass_cracks(canvas, glass_cracks, rec["crack_p"], crack_rgb)
            else:
                # Real broken glass shards + falling solid metal/cork/lid hardware!
                draw_glass_shatter_shards(canvas, rec["shards"], ring_core, glow_rgb=ring_glow, render_style=eff_render_style)
                if lid_img is not None and rec["lid"] is not None:
                    lx, ly, lang = rec["lid"]
                    canvas.save()
                    canvas.translate(lx, ly)
                    canvas.rotate(math.degrees(lang))
                    canvas.drawImage(lid_img, -lid_img.width() * 0.5, -lid_img.height() * 0.5, samp)
                    canvas.restore()

            if not rec["shattered"]:
                for px, py in trap["pivots"]:
                    draw_pivot_bearing(canvas, px, py, radius=13.0, accent_rgb=st_hi)

            draw_glitter_snapshot(canvas, rec["stars"], rec["rings"])
            canvas.restore()

            # ---- Real TrueType Poppins Editorial 9:16 Safe-Zone HUD (5 rotating styles!) ----
            draw_editorial_top_header(canvas, texts, eyebrow=eyebrow_text, headline=hook_title, top_y=266.0, hud_style=chosen_hud)

            dock_accent = (242, 186, 86) if eff_render_style == "physical" else ring_glow
            draw_editorial_hud_dock(
                canvas, texts, ball_count=rec["total"], fill_ratio=fill_r, overpressure=overp,
                pop_scale=rec["pop_scale"], t_sec=t_sec, dock_y=1332.0, accent_rgb=dock_accent, watermark=watermark, hud_style=chosen_hud,
            )

            # Clean borderless stat callout floating cleanly above the tabletop collapse
            sh_el = rec["shatter_el"]
            if sh_el >= 0.45:
                pop = min(1.0, (sh_el - 0.45) / 0.26)
                ease = 1.0 - (1.0 - pop) ** 3
                stat_sc = 0.88 + 0.12 * ease
                texts.draw_centered(canvas, f"{final_balls:,}", VIDEO_WIDTH * 0.5, ARENA_CY - 120.0, "Inter-Bold.ttf", 92, (255, 255, 255), alpha=ease, drop_shadow=True, scale=stat_sc)
                texts.draw_centered(canvas, "MARBLES  •  SHATTERED", VIDEO_WIDTH * 0.5, ARENA_CY - 8.0, "Inter-Bold.ttf", 28, (255, 242, 206), alpha=ease, drop_shadow=True, scale=stat_sc)

            if rec["flash"] > 0.02:
                canvas.drawRect(skia.Rect.MakeWH(VIDEO_WIDTH, VIDEO_HEIGHT), skia.Paint(Color=skia_color((255, 252, 244), int(min(1.0, rec["flash"]) * 120))))

            pipe.proc.stdin.write(surface_to_rgba_bytes(surf))

    if wav_path.exists():
        wav_path.unlink()

    return {
        "video_path": mp4_path,
        "format": "ball_race",
        "sub_engine": "will_it_overflow",
        "variant": chosen_variant,
        "variant_label": VARIANT_LABELS[chosen_variant],
        "container_shape": chosen_shape,
        "shape_label": SHAPE_LABELS[chosen_shape],
        "world_theme": chosen_world,
        "world_label": str(wspec["label"]),
        "background_style": background_style,
        "room_key": chosen_room if is_home else None,
        "hud_style": chosen_hud,
        "render_style": eff_render_style,
        "marble_finish": chosen_finish,
        "music_style": chosen_style,
        "melody": track_title,
        "audio_peak_dbfs": audio_peak_dbfs,
        "winner": f"SHATTERED ({final_balls:,} BALLS)",
        "fill_balls": sim["fill_balls"],
        "final_balls": final_balls,
        "total_crushes": sim["crushes"],
        "free_bounce_splits": sim["free_splits"],
        "max_stall_s": sim["max_stall_s"],
        "total_stall_s": sim["total_stall_s"],
        "qa_retries": retries_used,
        "pre_burst_top_gap": sim["pre_burst_top_gap"],
        "escaped_before_shatter": sim["escaped"],
        "duration_sec": round(total_duration, 2),
        "climax_sec": round(climax_sec, 2),
        "fps": fps,
        "seed": seed,
    }
