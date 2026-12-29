"""
Call It Arena / @oddlyburst — 4-Colour Faction Container Break Sims (`generators/ball_race_colour.py`).

Upgraded Engine Architecture (matching all 6 upgrades):
1. Strict shatter gating + `AntiStallWatchdog` + unified 240 Hz physics substep + Pre-Render QA Validator.
2. Instant action at t=0.0s (4 colorful marbles launched into spinning rim tools -> first crush < 0.7s), 22-32s runtime.
3. Physics-synced pentatonic ASMR audio (`bgm_enabled=False` default, peak <= -1.2 dBFS, zero clipping).
4. Mobile-first 9:16 safe-zone HUD (`y=14%..76%`, `x=8%..84%`), 70px hook titles, compact colour tally, tabular kinetic counter.
5. Progressive stress cracks (75%/85%/93%/98%), 2-frame hitstop, slow-mo burst, wall-segment shards,
   mechanism drop/fade, and clean borderless kinetic winner callout (NO dark modal).
6. Configurable `background_style` (`dark_themed` default | `physical_desk`).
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
from common.realistic_glass import HOME_ROOM_KEYS, build_home_table_scene_layers
from common.ball_race_themes import (
    COLOUR_PALETTE_SETS,
    LustrousMarbleCache,
    MARBLE_FINISHES,
    WORLD_KEYS,
    WORLD_THEMES,
    build_world_backdrop,
    draw_glass_cracks,
    draw_glass_shatter_shards,
)
from common.branding import VIDEO_HEIGHT, VIDEO_WIDTH
from common.container_shapes import (
    CIRCULAR_EVERYDAY_SHAPES,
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

logger = logging.getLogger("call_it_arena.ball_race_colour")

# Compact 9:16 mobile safe-zone geometry grounded ON the home wooden table
ARENA_CX = 540.0
ARENA_CY = 950.0
ARENA_R = 342.0
GLASS_THICK = 22.0

COLOUR_VARIANTS: List[str] = [
    "rim_j_hooks",
    "orbiting_rollers",
    "four_pistons",
    "quad_crush_gears",
]

VARIANT_LABELS: Dict[str, str] = {
    "rim_j_hooks": "4 Rim J-Hooks",
    "orbiting_rollers": "4 Orbiting Crushers",
    "four_pistons": "4 Hydraulic Rams",
    "quad_crush_gears": "4 Rim Crush Gears",
}

MILESTONES = (50, 100, 200, 350, 500, 750, 1000)


def _make_rim_j_geometry(stem_len: float = 54.0, hook_r: float = 70.0, half_w: float = 10.5) -> Tuple[List[Tuple[float, float]], skia.Path]:
    pts: List[Tuple[float, float]] = [(0.0, 0.0), (stem_len * 0.5, 0.0), (stem_len, 0.0)]
    cx, cy = stem_len, hook_r
    for i in range(1, 12):
        ang = -math.pi * 0.5 + (i / 11.0) * (math.pi * 0.98)
        pts.append((cx + math.cos(ang) * hook_r, cy + math.sin(ang) * hook_r))

    left_s: List[Tuple[float, float]] = []
    right_s: List[Tuple[float, float]] = []
    n = len(pts)
    for i, p in enumerate(pts):
        pp = pts[max(0, i - 1)]
        pn = pts[min(n - 1, i + 1)]
        dx, dy = pn[0] - pp[0], pn[1] - pp[1]
        d = max(1e-4, math.hypot(dx, dy))
        nx, ny = -dy / d, dx / d
        taper = 1.0 - 0.16 * (i / max(1, n - 1))
        w = half_w * taper
        left_s.append((p[0] + nx * w, p[1] + ny * w))
        right_s.append((p[0] - nx * w, p[1] - ny * w))

    path = skia.Path()
    path.moveTo(*left_s[0])
    for px, py in left_s[1:]:
        path.lineTo(px, py)
    tip = pts[-1]
    tdx, tdy = pts[-1][0] - pts[-2][0], pts[-1][1] - pts[-2][1]
    td = max(1e-4, math.hypot(tdx, tdy))
    path.quadTo(tip[0] + (tdx / td) * half_w * 1.3, tip[1] + (tdy / td) * half_w * 1.3, *right_s[-1])
    for px, py in reversed(right_s[:-1]):
        path.lineTo(px, py)
    path.quadTo(-half_w * 1.3, 0.0, *left_s[0])
    path.close()
    return pts, path


def _build_faction_tools(space: pymunk.Space, variant: str) -> Tuple[List[Dict[str, Any]], List[Tuple[float, float]], Optional[Dict[str, Any]]]:
    tools: List[Dict[str, Any]] = []
    pivots: List[Tuple[float, float]] = []
    center_anvil: Optional[Dict[str, Any]] = None

    if variant == "rim_j_hooks":
        cap_r = 9.5
        j_pts, j_path = _make_rim_j_geometry(stem_len=54.0, hook_r=70.0, half_w=cap_r + 1.5)
        for team_idx, deg in enumerate((0, 90, 180, 270)):
            ang = math.radians(deg)
            px = ARENA_CX + math.cos(ang) * ARENA_R
            py = ARENA_CY + math.sin(ang) * ARENA_R
            pivots.append((px, py))
            body = pymunk.Body(body_type=pymunk.Body.KINEMATIC)
            body.position = (px, py)
            body.angle = ang + math.pi + team_idx * (math.pi * 0.5)
            body.angular_velocity = 1.95
            space.add(body)
            for k in range(len(j_pts) - 1):
                seg = pymunk.Segment(body, j_pts[k], j_pts[k + 1], cap_r)
                seg.elasticity = 0.56; seg.friction = 0.28
                seg.collision_type = TOOL_CTYPE_BASE + team_idx
                seg.filter = pymunk.ShapeFilter(categories=CAT_TOOL, mask=CAT_BALL)
                space.add(seg)
            tools.append({"team": team_idx, "kind": "j_hook", "body": body, "path": j_path, "omega": 1.95})

    elif variant == "orbiting_rollers":
        roller_r = 54.0
        orbit_r = ARENA_R - roller_r - 5.0
        for team_idx in range(4):
            phase = team_idx * (math.pi * 0.5)
            px = ARENA_CX + math.cos(phase) * orbit_r
            py = ARENA_CY + math.sin(phase) * orbit_r
            body = pymunk.Body(body_type=pymunk.Body.KINEMATIC)
            body.position = (px, py)
            body.angle = phase
            space.add(body)
            c = pymunk.Circle(body, roller_r)
            c.elasticity = 0.58; c.friction = 0.34
            c.collision_type = TOOL_CTYPE_BASE + team_idx
            c.filter = pymunk.ShapeFilter(categories=CAT_TOOL, mask=CAT_BALL)
            space.add(c)
            tools.append({"team": team_idx, "kind": "roller", "body": body, "roller_r": roller_r, "orbit_r": orbit_r, "phase": phase, "omega": 1.32})

    elif variant == "four_pistons":
        anvil_r = 76.0
        a_body = pymunk.Body(body_type=pymunk.Body.KINEMATIC)
        a_body.position = (ARENA_CX, ARENA_CY)
        a_body.angular_velocity = 1.15
        space.add(a_body)
        oct_pts = [(math.cos(i * math.pi / 4.0) * anvil_r, math.sin(i * math.pi / 4.0) * anvil_r) for i in range(8)]
        a_poly = pymunk.Poly(a_body, oct_pts)
        a_poly.elasticity = 0.55; a_poly.friction = 0.25
        a_poly.collision_type = ANVIL_CTYPE
        a_poly.filter = pymunk.ShapeFilter(categories=CAT_TOOL, mask=CAT_BALL)
        space.add(a_poly)
        a_path = skia.Path()
        a_path.addPoly(oct_pts, True)
        center_anvil = {"body": a_body, "path": a_path, "r": anvil_r}

        head_pts = [(0.0, -52.0), (28.0, -42.0), (28.0, 42.0), (0.0, 52.0)]
        stem_pts = [(-250.0, -14.0), (4.0, -14.0), (4.0, 14.0), (-250.0, 14.0)]
        h_path = skia.Path(); h_path.addPoly(head_pts, True)
        s_path = skia.Path(); s_path.addPoly(stem_pts, True)

        for team_idx, deg in enumerate((0, 90, 180, 270)):
            ang = math.radians(deg)
            dir_x, dir_y = -math.cos(ang), -math.sin(ang)
            origin_r = ARENA_R - 36.0
            ox, oy = ARENA_CX + math.cos(ang) * origin_r, ARENA_CY + math.sin(ang) * origin_r
            pivots.append((ARENA_CX + math.cos(ang) * ARENA_R, ARENA_CY + math.sin(ang) * ARENA_R))
            body = pymunk.Body(body_type=pymunk.Body.KINEMATIC)
            body.position = (ox, oy)
            body.angle = ang + math.pi
            space.add(body)
            ph = pymunk.Poly(body, head_pts); ph.elasticity = 0.55; ph.friction = 0.28
            ph.collision_type = TOOL_CTYPE_BASE + team_idx; ph.filter = pymunk.ShapeFilter(categories=CAT_TOOL, mask=CAT_BALL)
            ps = pymunk.Poly(body, stem_pts); ps.elasticity = 0.55; ps.friction = 0.25
            ps.collision_type = TOOL_CTYPE_BASE + team_idx; ps.filter = pymunk.ShapeFilter(categories=CAT_TOOL, mask=CAT_BALL)
            space.add(ph, ps)
            tools.append({
                "team": team_idx, "kind": "piston", "body": body,
                "paths": [s_path, h_path], "origin": (ox, oy), "dir": (dir_x, dir_y),
                "stroke": 204.0, "freq": 1.92, "phase": team_idx * (math.pi * 0.5) + 0.85,
            })

    else:  # "quad_crush_gears"
        pitch_r = 98.0
        tooth_h = 22.0
        n_teeth = 10
        for team_idx, deg in enumerate((0, 90, 180, 270)):
            ang = math.radians(deg)
            px = ARENA_CX + math.cos(ang) * (ARENA_R - 24.0)
            py = ARENA_CY + math.sin(ang) * (ARENA_R - 24.0)
            pivots.append((px, py))
            body = pymunk.Body(body_type=pymunk.Body.KINEMATIC)
            body.position = (px, py)
            body.angle = ang
            body.angular_velocity = 1.92
            space.add(body)
            core = pymunk.Circle(body, pitch_r - tooth_h * 0.45)
            core.elasticity = 0.56; core.friction = 0.28
            core.collision_type = TOOL_CTYPE_BASE + team_idx
            core.filter = pymunk.ShapeFilter(categories=CAT_TOOL, mask=CAT_BALL)
            space.add(core)
            for ti in range(n_teeth):
                ta = (2.0 * math.pi * ti) / n_teeth
                ts = pymunk.Segment(
                    body,
                    (math.cos(ta) * (pitch_r - 12.0), math.sin(ta) * (pitch_r - 12.0)),
                    (math.cos(ta) * (pitch_r + tooth_h * 0.54), math.sin(ta) * (pitch_r + tooth_h * 0.54)),
                    9.5,
                )
                ts.elasticity = 0.56; ts.friction = 0.28
                ts.collision_type = TOOL_CTYPE_BASE + team_idx
                ts.filter = pymunk.ShapeFilter(categories=CAT_TOOL, mask=CAT_BALL)
                space.add(ts)
            tools.append({"team": team_idx, "kind": "gear", "body": body, "pitch_r": pitch_r, "teeth": n_teeth, "tooth_h": tooth_h, "omega": 1.92})

    return tools, pivots, center_anvil


def _step_faction_tools(tools: List[Dict[str, Any]], t_sec: float, dt: float, reversed_dir: bool = False) -> None:
    boost = 1.0 + min(0.32, t_sec * 0.010)
    dir_sign = -1.0 if reversed_dir else 1.0
    for tool in tools:
        body: pymunk.Body = tool["body"]
        k = tool["kind"]
        if k in ("j_hook", "gear"):
            body.angular_velocity = tool["omega"] * dir_sign * boost
        elif k == "roller":
            ang = tool["phase"] + t_sec * tool["omega"] * (1.0 + min(0.24, t_sec * 0.008))
            tx = ARENA_CX + math.cos(ang) * tool["orbit_r"]
            ty = ARENA_CY + math.sin(ang) * tool["orbit_r"]
            body.velocity = ((tx - body.position.x) / max(1e-4, dt), (ty - body.position.y) / max(1e-4, dt))
            body.angular_velocity = -tool["omega"] * 2.5
        elif k == "piston":
            u = 0.5 - 0.5 * math.cos(tool["freq"] * t_sec + tool["phase"])
            dist = tool["stroke"] * (u ** 1.28)
            ox, oy = tool["origin"]
            dx, dy = tool["dir"]
            tx, ty = ox + dx * dist, oy + dy * dist
            body.velocity = ((tx - body.position.x) / max(1e-4, dt), (ty - body.position.y) / max(1e-4, dt))


def _find_safe_contour_spawn(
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


def _run_faction_sim(
    seed_int: int,
    variant: str,
    container_shape: str,
    palette: List[Dict[str, Any]],
    fps: int,
    launch_vx: float,
    launch_vy: float,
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

    contour = get_container_contour(container_shape, ARENA_CX, ARENA_CY, ARENA_R)
    min_y_wall = min(p[1] for p in contour)
    max_y_wall = max(p[1] for p in contour)
    table_floor_y = max_y_wall + 6.0
    wall_shapes = build_container_wall(space, contour, thickness=40.0, elasticity=0.66, friction=0.18)
    tools, pivots, center_anvil = _build_faction_tools(space, variant)
    tool_filter = pymunk.ShapeFilter(mask=CAT_TOOL)

    ball_r = 11.4
    tool_area = 34000.0 if variant == "rim_j_hooks" else (44000.0 if variant == "orbiting_rollers" else 52000.0)
    free_area = max(160000.0, polygon_area(contour) - tool_area)
    packed_per_ball = (math.pi * ball_r * ball_r) / 0.78
    fill_balls = max(260, int(free_area / packed_per_ball))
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

    # Instant action at t=0.0s: 4 colorful faction marbles (one per team) launched toward the rim crushers!
    for ti, deg in enumerate((20, 110, 200, 290)):
        ang = math.radians(deg)
        rad = ARENA_R * 0.62
        sx = ARENA_CX + math.cos(ang) * rad
        sy = ARENA_CY + math.sin(ang) * rad
        svx = math.cos(ang) * 165.0 + (launch_vx if ti % 2 == 0 else -launch_vx) * 0.45
        svy = math.sin(ang) * 165.0 + launch_vy * 0.4
        if point_inside_contour(sx, sy, contour, margin=ball_r + 2.0):
            _spawn(sx, sy, svx, svy, team=ti, r=ball_r, t_now=-5.0)

    dt = 1.0 / float(fps)
    substeps = max(1, int(round(PHYSICS_HZ / float(fps))))
    sub_dt = dt / float(substeps)
    max_sim_sec = 29.8
    post_shatter_sec = 2.55
    decay = math.exp(-10.0 * dt)

    watchdog = AntiStallWatchdog(stall_trigger_s=2.2, min_avg_speed=42.0, check_interval=0.25)
    watchdog.reset(len(balls))

    full_t: Optional[float] = None
    shattered = False
    valid_shatter = False
    shatter_t: Optional[float] = None
    winner_team = 0
    final_counts = [0, 0, 0, 0]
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
            _step_faction_tools(tools, t_sec, dt, reversed_dir=watchdog.is_reversed(t_sec))

        for b in balls:
            b.sum_j = 0.0; b.net_jx = 0.0; b.net_jy = 0.0
            b.pinch_tool = -1; b.tool_imp = 0.0; b.touched_wall = False; b.wall_imp = 0.0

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
            stress_thresh = 98.0
            eff_cd = 0.26 if in_overpressure else split_cd

            for b in balls:
                net = math.hypot(b.net_jx, b.net_jy)
                pinch = max(0.0, b.sum_j - net)

                if b.touched_wall and pinch < 20.0 and b.wall_imp > 105.0 and not wall_done and record_frames:
                    wall_done = True
                    foley_events.append(HitFoleyEvent(t_sec, "marimba_ping", min(0.45, 0.20 + b.wall_imp / 950.0), fill_ratio, (float(b.body.position.x) - ARENA_CX) / ARENA_R))

                fps_scale = 30.0 / float(fps)
                valid_tool = (0 <= b.pinch_tool < 4)
                active_crush = (valid_tool and b.tool_imp >= 38.0 * fps_scale and pinch >= 34.0 * fps_scale)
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
                    team_claim = b.pinch_tool
                    b.team = team_claim
                    b.stress = 0.0
                    b.visual_stress = 1.0
                    b.last_split_t = t_sec

                    bx, by = float(b.body.position.x), float(b.body.position.y)
                    cx_fx = b.contact_x if b.contact_x > 1.0 else bx
                    cy_fx = b.contact_y if b.contact_y > 1.0 else by
                    inw = math.atan2(ARENA_CY - by, ARENA_CX - bx)
                    rec_spd = rng.uniform(220.0, 340.0)
                    b.body.velocity = (math.cos(inw) * rec_spd, math.sin(inw) * rec_spd - 50.0)
                    n_kids = min(split_kids, over_balls - (len(balls) + len(new_spawns)))
                    for ki in range(n_kids):
                        spread = (ki - (n_kids - 1) * 0.5) * 0.52
                        spot = _find_safe_contour_spawn(space, contour, bx, by, inw + spread, ball_r, tool_filter, rng, allow_tight=in_overpressure)
                        if spot is not None:
                            nx, ny, ao = spot
                            spd = rng.uniform(250.0, 380.0)
                            new_spawns.append((nx, ny, math.cos(ao) * spd, math.sin(ao) * spd, team_claim))

                    if record_frames:
                        if glitter_done < 7:
                            glitter_done += 1
                            fx.burst_glitter(cx_fx, cy_fx, palette[team_claim]["rgb"], count=10 if len(balls) < 280 else 6, speed=275.0, ring_r=44.0, rng=rng, ring_life=0.16, shatter_marble=True)
                        if not audio_done:
                            audio_done = True
                            pan = (bx - ARENA_CX) / ARENA_R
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
            final_counts = [0, 0, 0, 0]
            for b in balls:
                if b.team >= 0:
                    final_counts[b.team] += 1
            winner_team = max(range(4), key=lambda i: final_counts[i])

            for seg in wall_shapes:
                space.remove(seg)
            wall_shapes.clear()

            # Real wooden tabletop floor + convert ALL faction metal tools, center anvil, AND lid into DYNAMIC bodies!
            space.gravity = (0.0, 920.0)
            table_seg = pymunk.Segment(space.static_body, (-900.0, table_floor_y + 12.0), (VIDEO_WIDTH + 900.0, table_floor_y + 12.0), 12.0)
            table_seg.elasticity = 0.42; table_seg.friction = 0.46; table_seg.collision_type = TABLE_CTYPE
            table_seg.filter = pymunk.ShapeFilter(categories=CAT_TABLE, mask=CAT_BALL | CAT_DEBRIS)
            space.add(table_seg)

            debris_filter = pymunk.ShapeFilter(categories=CAT_DEBRIS, mask=CAT_TABLE | CAT_BALL | CAT_DEBRIS)
            for tool in tools:
                ob = tool["body"]
                px, py, pang, av = float(ob.position.x), float(ob.position.y), float(ob.angle), float(ob.angular_velocity)
                for sh in list(ob.shapes):
                    space.remove(sh)
                space.remove(ob)
                rad = float(tool.get("roller_r", tool.get("pitch_r", 42.0)))
                db = pymunk.Body(14.0, pymunk.moment_for_circle(14.0, 0.0, rad))
                db.position = (px, py); db.angle = pang
                side_s = -1.0 if px < ARENA_CX else 1.0
                db.velocity = (side_s * rng.uniform(70.0, 160.0), rng.uniform(-50.0, 20.0))
                db.angular_velocity = max(-5.0, min(5.0, av * 0.75 + rng.uniform(-2.0, 2.0)))
                dsh = pymunk.Circle(db, rad * 0.85)
                dsh.elasticity = 0.34; dsh.friction = 0.48; dsh.filter = debris_filter
                space.add(db, dsh)
                tool["body"] = db

            if center_anvil is not None:
                ab = center_anvil["body"]
                px, py, pang = float(ab.position.x), float(ab.position.y), float(ab.angle)
                for sh in list(ab.shapes):
                    space.remove(sh)
                space.remove(ab)
                r_a = float(center_anvil["r"])
                db = pymunk.Body(20.0, pymunk.moment_for_circle(20.0, 0.0, r_a))
                db.position = (px, py); db.angle = pang
                db.velocity = (rng.uniform(-45.0, 45.0), rng.uniform(-20.0, 30.0))
                db.angular_velocity = rng.uniform(-2.2, 2.2)
                dsh = pymunk.Circle(db, r_a)
                dsh.elasticity = 0.30; dsh.friction = 0.50; dsh.filter = debris_filter
                space.add(db, dsh)
                center_anvil["body"] = db

            if lid_spec is not None:
                lx, ly, lw, lh = lid_spec
                bw_c, bh_c = max(24.0, lw * 0.82), max(16.0, lh * 0.82)
                lb = pymunk.Body(6.5, pymunk.moment_for_box(6.5, (bw_c, bh_c)))
                lb.position = (lx, ly)
                lb.velocity = (rng.uniform(-65.0, 65.0), rng.uniform(-35.0, 25.0))
                lb.angular_velocity = rng.uniform(-3.0, 3.0)
                lsh = pymunk.Poly.create_box(lb, (bw_c, bh_c))
                lsh.elasticity = 0.36; lsh.friction = 0.45; lsh.filter = debris_filter
                space.add(lb, lsh)
                lid_body = lb

            ball_post_filter = pymunk.ShapeFilter(categories=CAT_BALL, mask=CAT_BALL | CAT_TABLE | CAT_DEBRIS)
            for b in balls:
                b.shape.filter = ball_post_filter
                b.shape.elasticity = 0.48
                b.shape.friction = 0.34
                dx = float(b.body.position.x) - ARENA_CX
                dy = float(b.body.position.y) - ARENA_CY
                dist = max(1.0, math.hypot(dx, dy))
                horiz = (dx / dist) * (120.0 + 240.0 * (dist / ARENA_R)) + rng.uniform(-75.0, 75.0)
                vert = rng.uniform(-90.0, 45.0) + (dy / dist) * 65.0
                b.body.velocity = (float(b.body.velocity.x) * 0.4 + horiz, float(b.body.velocity.y) * 0.4 + vert)

            if record_frames:
                glass_shards = make_contour_shatter_shards(contour, ARENA_CX, ARENA_CY, 56, rng, core_rgb=core_rgb, glow_rgb=glow_rgb, thickness=12.0)
                for sh in glass_shards:
                    sh["vx"] = float(sh["vx"]) * 0.48
                    sh["vy"] = float(sh["vy"]) * 0.35 - rng.uniform(20.0, 90.0)
                fx.trigger_shake(magnitude=18.0, flash=0.35)
                fx.burst_supernova(ARENA_CX, ARENA_CY, ARENA_R, glow_rgb, rng)
                foley_events.append(HitFoleyEvent(t_sec, "shatter_boom", 1.0, 1.0, 0.0))
                foley_events.append(HitFoleyEvent(t_sec + 0.38, "metal_tap", 0.76, 0.28, -0.22))
                foley_events.append(HitFoleyEvent(t_sec + 0.50, "metal_tap", 0.70, 0.24, 0.26))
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

            counts_frame = [0, 0, 0, 0]
            ball_snaps: List[Tuple[float, float, int, int]] = []
            for b in balls:
                if b.team >= 0:
                    counts_frame[b.team] += 1
                bx, by = float(b.body.position.x), float(b.body.position.y)
                if -80.0 <= bx <= VIDEO_WIDTH + 80.0 and -80.0 <= by <= VIDEO_HEIGHT + 80.0:
                    ball_snaps.append((bx, by, b.team, 1 if b.visual_stress > 0.32 else 0))

            stars_s, rings_s = fx.snapshot()
            crack_p = (0.93 + 0.07 * overpressure) if overpressure > 0.0 else (fill_ratio * 0.94)
            lid_snap = (float(lid_body.position.x), float(lid_body.position.y), float(lid_body.angle)) if lid_body is not None else None
            frame_records.append({
                "t": t_sec,
                "balls": ball_snaps,
                "total": len(balls),
                "fill_ratio": fill_ratio,
                "overpressure": overpressure,
                "crack_p": crack_p,
                "pop_scale": 1.0 + 0.16 * math.sin((pop_timer / 0.24) * math.pi) if pop_timer > 0.0 else 1.0,
                "counts": tuple(final_counts if shattered else counts_frame),
                "tools": [(float(t["body"].position.x), float(t["body"].position.y), float(t["body"].angle)) for t in tools],
                "anvil_pos": (float(center_anvil["body"].position.x), float(center_anvil["body"].position.y), float(center_anvil["body"].angle)) if center_anvil else (ARENA_CX, ARENA_CY, 0.0),
                "lid": lid_snap,
                "shattered": shattered,
                "shatter_el": (t_sec - shatter_t) if (shattered and shatter_t is not None) else -1.0,
                "shards": [dict(s) for s in glass_shards],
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
        "final_counts": final_counts,
        "winner_team": winner_team,
        "escaped": escaped,
        "crushes": crushes,
        "free_splits": free_splits,
        "max_stall_s": round(watchdog.max_stall_s, 2),
        "total_stall_s": round(watchdog.total_stall_s, 2),
        "unstick_count": watchdog.unstick_count,
        "pre_burst_top_gap": round(pre_burst_top_gap, 1),
        "contour": contour,
        "tools": tools,
        "pivots": pivots,
        "center_anvil": center_anvil,
        "foley_events": foley_events,
        "frame_records": frame_records,
        "ball_r": ball_r,
    }


def calibrate_colour_sim(
    seed: str,
    variant: str,
    container_shape: str,
    palette: List[Dict[str, Any]],
    max_retries: int = 5,
    core_rgb: Color = (238, 248, 255),
    glow_rgb: Color = (118, 188, 255),
) -> Tuple[Tuple[float, float, float, int, int], Dict[str, Any], int, List[str]]:
    base_seed = int(hashlib.sha256(f"colour_v6:{seed}".encode("utf-8")).hexdigest()[:12], 16)
    probe_grid = (
        (1, 3.40), (1, 2.35), (1, 1.65), (1, 1.10), (2, 2.05), (2, 1.40), (2, 0.90), (3, 1.05),
    )
    best_cfg = (95.0, 55.0, 1.55, 2, base_seed)
    best_probe: Optional[Dict[str, Any]] = None
    best_score = 1e9
    reject_log: List[str] = []
    retries_used = 0

    for retry in range(max_retries + 1):
        seed_try = base_seed + retry * 997
        for attempt, (kids, cd) in enumerate(probe_grid):
            kvx = 90.0 + attempt * 20.0 * (1 if (attempt + retry) % 2 == 0 else -1)
            kvy = 50.0 + (attempt % 3) * 30.0
            probe = _run_faction_sim(
                seed_try + attempt, variant, container_shape, palette, fps=30,
                launch_vx=kvx, launch_vy=kvy, split_cd=cd, split_kids=kids,
                record_frames=False, core_rgb=core_rgb, glow_rgb=glow_rgb,
            )
            ok, reasons = validate_sim_qa(probe, min_valid_balls=150, min_total_duration=21.5, max_total_duration=32.5, max_allowed_stall=3.0)
            score = abs(probe["total_duration"] - 27.0) + (0.0 if ok else 80.0) + probe["total_stall_s"] * 10.0
            if score < best_score:
                best_score = score
                best_cfg = (kvx, kvy, cd, kids, seed_try + attempt)
                best_probe = probe
            if ok:
                return best_cfg, probe, retries_used, reject_log
            reject_log.append(f"r{retry}.a{attempt}({','.join(reasons)})")
        retries_used += 1

    assert best_probe is not None
    return best_cfg, best_probe, retries_used, reject_log


def generate_colour_battle_video(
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
    seed_int = int(hashlib.sha256(f"colour_v6:{seed}".encode("utf-8")).hexdigest()[:12], 16)
    chosen_variant = variant if variant in COLOUR_VARIANTS else COLOUR_VARIANTS[seed_int % len(COLOUR_VARIANTS)]
    chosen_world = world_theme if world_theme in WORLD_THEMES else WORLD_KEYS[(seed_int // 3) % len(WORLD_KEYS)]
    chosen_finish = marble_finish if marble_finish in MARBLE_FINISHES else MARBLE_FINISHES[(seed_int // 7) % len(MARBLE_FINISHES)]
    chosen_style = music_style if music_style in MUSIC_STYLES else MUSIC_STYLES[(seed_int // 11) % len(MUSIC_STYLES)]
    chosen_room = room_key if room_key in HOME_ROOM_KEYS else HOME_ROOM_KEYS[(seed_int // 19) % len(HOME_ROOM_KEYS)]
    chosen_hud = hud_style if hud_style in HUD_STYLES else HUD_STYLES[(seed_int // 23) % len(HUD_STYLES)]
    palette = COLOUR_PALETTE_SETS[(seed_int // 13) % len(COLOUR_PALETTE_SETS)]
    is_home = background_style == "home_table"
    eff_render_style = render_style or ("physical" if background_style in ("home_table", "physical_desk") else "neon")

    compat_shapes = (
        ["honey_jar", "perfume_bottle", "bell_jar", "glass_bowl", "candy_jar", "lantern_jar"] + list(CIRCULAR_EVERYDAY_SHAPES)
        if chosen_variant == "four_pistons"
        else list(CIRCULAR_EVERYDAY_SHAPES)
    )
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
    title_rgb: Color = (255, 255, 255)

    contour_pre = get_container_contour(chosen_shape, ARENA_CX, ARENA_CY, ARENA_R)
    chamber_path = contour_to_path(contour_pre)
    lid_info: Optional[Dict[str, object]] = None
    if is_home:
        clean_room_img, bg_img, static_glass_img, lid_info = build_home_table_scene_layers(
            contour_pre, chosen_shape, ARENA_CX, ARENA_CY, ARENA_R, room_key=chosen_room, seed=seed_int,
        )
    else:
        bg_img = build_world_backdrop(
            chosen_world, ARENA_CX, ARENA_CY, ARENA_R, seed=seed_int,
            chamber_path=chamber_path, background_style=background_style, shape_key=chosen_shape,
        )
        clean_room_img = bg_img
        static_glass_img = build_static_container_glass_image(
            contour_pre, chosen_shape, ARENA_CX, ARENA_CY, ARENA_R, ring_core, ring_glow,
            thickness=GLASS_THICK, is_light=(background_style == "physical_desk"), render_style=eff_render_style,
        )
    lid_spec = (float(lid_info["cx"]), float(lid_info["cy"]), float(lid_info["w"]), float(lid_info["h"])) if lid_info is not None else None

    best_cfg, _probe, retries_used, _rlog = calibrate_colour_sim(
        seed, chosen_variant, chosen_shape, palette, max_retries=5, core_rgb=ring_core, glow_rgb=ring_glow,
    )
    sim = _run_faction_sim(
        best_cfg[4], chosen_variant, chosen_shape, palette, fps=fps,
        launch_vx=best_cfg[0], launch_vy=best_cfg[1], split_cd=best_cfg[2], split_kids=best_cfg[3],
        record_frames=True, core_rgb=ring_core, glow_rgb=ring_glow, lid_spec=lid_spec,
    )
    qa_ok, qa_reasons = validate_sim_qa(sim, min_valid_balls=150, min_total_duration=20.0, max_total_duration=34.5, max_allowed_stall=3.5)
    if not qa_ok:
        for r_i, (rkids, rcd) in enumerate(((1, 1.35), (2, 1.65), (2, 1.05))):
            cand = _run_faction_sim(
                best_cfg[4] + 313 * (r_i + 1), chosen_variant, chosen_shape, palette, fps=fps,
                launch_vx=95.0 * (1 if r_i % 2 == 0 else -1), launch_vy=55.0 + r_i * 20.0,
                split_cd=rcd, split_kids=rkids, record_frames=True, core_rgb=ring_core, glow_rgb=ring_glow, lid_spec=lid_spec,
            )
            ok_c, rs_c = validate_sim_qa(cand, min_valid_balls=150, min_total_duration=20.0, max_total_duration=34.5, max_allowed_stall=3.5)
            retries_used += 1
            if ok_c:
                sim, qa_ok, qa_reasons = cand, True, []
                break
            qa_reasons = rs_c
    if not qa_ok:
        raise RuntimeError(f"Pre-render QA blocked broken video ({chosen_variant}/{chosen_shape}): {qa_reasons}")

    frame_records = sim["frame_records"]
    total_duration = sim["total_duration"]
    climax_sec = sim["shatter_t"]
    winner_team = sim["winner_team"]
    final_counts = sim["final_counts"]
    contour = sim["contour"]
    tools = sim["tools"]
    pivots = sim["pivots"]
    center_anvil = sim["center_anvil"]
    ball_r = sim["ball_r"]

    output_dir.mkdir(parents=True, exist_ok=True)
    safe_seed = "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in seed)
    bg_tag = chosen_room if is_home else ("desk" if background_style == "physical_desk" else chosen_world)
    stem = f"ball_race_colour_{chosen_variant}_{chosen_shape}_{bg_tag}_{safe_seed}"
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
    lid_img = lid_info["img"] if lid_info is not None else None

    gear_imgs = [
        build_skia_gear_image(t["pitch_r"], t["teeth"], t["tooth_h"], palette[i]["rgb"], palette[i]["hi"], palette[i]["lo"])
        for i, t in enumerate(tools) if t["kind"] == "gear"
    ]

    marbles = LustrousMarbleCache(chosen_finish)
    texts = SkiaTextCache()
    samp = skia.SamplingOptions()
    team_imgs = [marbles.get(spec["rgb"], ball_r, stressed=False) for spec in palette]
    team_hot = [marbles.get(spec["rgb"], ball_r, stressed=True) for spec in palette]

    # Compact 4-column scoreboard strictly inside x=8%..84% (`x=210..870`)!
    col_xs = [245.0, 442.0, 638.0, 835.0]
    smooth_leader_x = col_xs[0]
    win_spec = palette[winner_team]

    with FFmpegFramePipe(mp4_path, wav_path, width=VIDEO_WIDTH, height=VIDEO_HEIGHT, fps=fps, crf=22, maxrate="12M", pix_fmt="rgba") as pipe:
        assert pipe.proc is not None and pipe.proc.stdin is not None
        for rec in frame_records:
            canvas.drawImage(clean_room_img if rec["shattered"] else bg_img, 0, 0)

            t_sec = rec["t"]
            overp = rec["overpressure"]
            fill_r = rec["fill_ratio"]
            shake = rec["shake"]
            ox = math.sin(t_sec * 82.0) * shake if shake > 0.25 else 0.0
            oy = math.cos(t_sec * 67.0) * shake if shake > 0.25 else 0.0
            bulge = (0.030 * (overp ** 1.35) + 0.005 * overp * math.sin(t_sec * 46.0)) if (not rec["shattered"] and overp > 0.0) else 0.0

            zoom = 1.0
            if not rec["shattered"] and overp > 0.0:
                zoom = 1.0 + 0.028 * (overp ** 1.4)
            elif rec["shattered"] and 0.0 <= rec["shatter_el"] < 0.30:
                recoil = 1.0 - rec["shatter_el"] / 0.30
                zoom = 1.0 + 0.026 * (recoil ** 2)

            canvas.save()
            if zoom != 1.0:
                canvas.translate(ARENA_CX, ARENA_CY)
                canvas.scale(zoom, zoom)
                canvas.translate(-ARENA_CX, -ARENA_CY)
            canvas.translate(ox, oy)

            if not rec["shattered"]:
                canvas.save()
                canvas.clipPath(contour_to_path(contour, ARENA_CX, ARENA_CY, bulge=bulge), doAntiAlias=True)

            if center_anvil is not None:
                ax, ay, aang = rec["anvil_pos"]
                canvas.save()
                canvas.translate(ax, ay)
                canvas.rotate(math.degrees(aang))
                r_a = center_anvil["r"]
                draw_brushed_steel_path(canvas, center_anvil["path"], (-r_a, -r_a), (r_a, r_a), st_base, st_hi, st_lo, stroke_w=2.6)
                draw_pivot_bearing(canvas, 0.0, 0.0, radius=20.0, accent_rgb=ring_glow)
                canvas.restore()

            for idx, tool in enumerate(tools):
                if tool["kind"] not in ("roller", "piston"):
                    continue
                tx, ty, tang = rec["tools"][idx]
                spec = palette[idx]
                canvas.save()
                canvas.translate(tx, ty)
                canvas.rotate(math.degrees(tang))
                if tool["kind"] == "roller":
                    rr = tool["roller_r"]
                    sh_r = skia.GradientShader.MakeRadial(center=(-rr * 0.28, -rr * 0.28), radius=rr * 1.45, colors=[skia_color(spec["hi"]), skia_color(spec["rgb"]), skia_color(spec["lo"])], positions=[0.0, 0.55, 1.0])
                    canvas.drawCircle(0.0, 0.0, rr, skia.Paint(AntiAlias=True, Shader=sh_r))
                    draw_pivot_bearing(canvas, 0.0, 0.0, radius=15.0, accent_rgb=spec["hi"])
                else:
                    for pth in tool["paths"]:
                        draw_brushed_steel_path(canvas, pth, (-210.0, -52.0), (30.0, 52.0), spec["rgb"], spec["hi"], spec["lo"], stroke_w=2.4)
                canvas.restore()

            for bx, by, tm, is_hot in rec["balls"]:
                img, h = team_hot[tm % 4] if is_hot else team_imgs[tm % 4]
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
                    draw_container_glass(canvas, contour, chosen_shape, ARENA_CX, ARENA_CY, ARENA_R, ring_core, ring_glow, thickness=GLASS_THICK, bulge=bulge, overpressure=overp, is_light=(background_style == "physical_desk"), render_style=eff_render_style)
                if rec["crack_p"] >= 0.75:
                    draw_glass_cracks(canvas, glass_cracks, rec["crack_p"], crack_rgb)
            else:
                draw_glass_shatter_shards(canvas, rec["shards"], ring_core, glow_rgb=ring_glow, render_style=eff_render_style)
                if lid_img is not None and rec["lid"] is not None:
                    lx, ly, lang = rec["lid"]
                    canvas.save()
                    canvas.translate(lx, ly)
                    canvas.rotate(math.degrees(lang))
                    canvas.drawImage(lid_img, -lid_img.width() * 0.5, -lid_img.height() * 0.5, samp)
                    canvas.restore()

            for idx, tool in enumerate(tools):
                if tool["kind"] not in ("j_hook", "gear"):
                    continue
                tx, ty, tang = rec["tools"][idx]
                spec = palette[idx]
                canvas.save()
                canvas.translate(tx, ty)
                canvas.rotate(math.degrees(tang))
                if tool["kind"] == "j_hook":
                    draw_brushed_steel_path(canvas, tool["path"], (0.0, -24.0), (130.0, 120.0), spec["rgb"], spec["hi"], spec["lo"], stroke_w=2.4, drop_shadow=True)
                else:
                    g_img = gear_imgs[idx]
                    canvas.drawImage(g_img, -g_img.width() * 0.5, -g_img.height() * 0.5, samp)
                canvas.restore()
            if not rec["shattered"] and pivots:
                for idx, (px, py) in enumerate(pivots):
                    draw_pivot_bearing(canvas, px, py, radius=14.0, accent_rgb=palette[idx]["hi"])

            draw_glitter_snapshot(canvas, rec["stars"], rec["rings"])
            canvas.restore()

            # ---- Sleek Apple-Editorial 9:16 Safe-Zone HUD (`y=14%..76%`, 5 rotating designer styles!) ----
            draw_editorial_top_header(canvas, texts, eyebrow=f"{SHAPE_LABELS[chosen_shape].upper()}  ·  4-COLOUR BATTLE", headline="Which Colour Wins?", top_y=252.0, hud_style=chosen_hud)

            counts = rec["counts"]
            leader_idx = max(range(4), key=lambda i: counts[i])
            sb_rr = skia.RRect.MakeRectXY(skia.Rect.MakeXYWH(210.0, 396.0, 660.0, 52.0), 26.0, 26.0)
            canvas.drawRRect(sb_rr, skia.Paint(AntiAlias=True, Color=skia_color((14, 17, 24), 158)))
            canvas.drawRRect(sb_rr, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=1.2, Color=skia_color((255, 255, 255), 50)))
            if counts[leader_idx] > 0:
                smooth_leader_x += (col_xs[leader_idx] - smooth_leader_x) * 0.22
                l_col = palette[leader_idx]["rgb"]
                bar_r = skia.RRect.MakeRectXY(skia.Rect.MakeLTRB(smooth_leader_x - 48, 444, smooth_leader_x + 48, 449), 3.0, 3.0)
                canvas.drawRRect(bar_r, skia.Paint(AntiAlias=True, Color=skia_color(l_col, 255)))

            for i, spec in enumerate(palette):
                cx_i = col_xs[i]
                t_img, _ = team_imgs[i]
                canvas.drawImageRect(t_img, skia.Rect.MakeXYWH(cx_i - 50, 408, 28, 28), samp)
                cnt_img = texts.get(f"{counts[i]}", "Inter-Bold.ttf", 30, title_rgb)
                canvas.drawImage(cnt_img, cx_i - 14, 422.0 - cnt_img.height() * 0.5)

            draw_editorial_hud_dock(
                canvas, texts, ball_count=rec["total"], fill_ratio=fill_r, overpressure=overp,
                pop_scale=rec["pop_scale"], t_sec=t_sec, dock_y=1336.0, accent_rgb=palette[leader_idx]["rgb"], watermark=watermark, hud_style=chosen_hud,
            )

            # Clean editorial winner callout (NO dark modal box!)
            sh_el = rec["shatter_el"]
            if sh_el >= 0.32:
                pop = min(1.0, (sh_el - 0.32) / 0.24)
                ease = 1.0 - (1.0 - pop) ** 3
                stat_sc = 0.88 + 0.12 * ease
                texts.draw_centered(canvas, f"{str(win_spec['name']).upper()} WINS!", VIDEO_WIDTH * 0.5, ARENA_CY - 68.0, "Inter-Bold.ttf", 76, win_spec["hi"], alpha=ease, drop_shadow=True, scale=stat_sc)
                texts.draw_centered(canvas, f"{final_counts[winner_team]:,} / {sim['final_balls']:,} MARBLES", VIDEO_WIDTH * 0.5, ARENA_CY + 28.0, "Inter-Bold.ttf", 34, (255, 255, 255), alpha=ease, drop_shadow=True, scale=stat_sc)

            if rec["flash"] > 0.02:
                canvas.drawRect(skia.Rect.MakeWH(VIDEO_WIDTH, VIDEO_HEIGHT), skia.Paint(Color=skia_color((255, 255, 255), int(min(1.0, rec["flash"]) * 135))))

            pipe.proc.stdin.write(surface_to_rgba_bytes(surf))

    if wav_path.exists():
        wav_path.unlink()

    return {
        "video_path": mp4_path,
        "format": "ball_race",
        "sub_engine": "colour_battle",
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
        "winner": f"{win_spec['emoji']} {win_spec['name']}",
        "winner_name": str(win_spec["name"]),
        "winner_emoji": str(win_spec["emoji"]),
        "fill_balls": sim["fill_balls"],
        "final_balls": sim["final_balls"],
        "final_counts": {str(palette[i]["name"]): final_counts[i] for i in range(4)},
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
