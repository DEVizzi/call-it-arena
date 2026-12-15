"""
Call It Arena — Format 9: Downhill Derby (`generators/downhill_derby.py`).

"Which car reaches the finish first?"
- Five gravity-powered Pymunk cars (Monster Truck, Racer, Tank, Buggy, Mini — fixed letters A–E)
  with real wheel joints roll down one of 5 visually & physically distinct arenas
  (`generators/derby_arenas.py`). No engines — pure physics, so each arena naturally favors
  one car's dimensions (wheel size, aero height, mass, wheelbase, or low weight) while keeping
  upsets genuinely possible.
- Cars race in isolated collision layers (no car-to-car contact, each lane gets its own copy of
  dynamic props like Scrapyard crates) and are stacked in 5 coloured visual lanes so they never
  overlap on screen.
- Runs as a 5-match daily "Derby Series" (`common/series.py`): points 10/6/4/2/1, every arena
  appears once per season in shuffled order, equal 1x points across all 5 matches, standings
  card with next-arena teaser after every reveal, and a champion card after Match 5.
"""

import copy
import hashlib
import math
import os
import random
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pymunk
from PIL import Image, ImageDraw

from common.audio import SfxEvent
from common.branding import (
    ACCENT_BLUE,
    ACCENT_GREEN,
    ACCENT_RED,
    ACCENT_YELLOW,
    BG_COLOR,
    OUTPUT_DIR,
    PANEL_BG_COLOR,
    PANEL_BORDER_COLOR,
    TEXT_MUTED,
    TEXT_WHITE,
    VIDEO_HEIGHT,
    VIDEO_WIDTH,
    get_font,
)
from common.physics_kit import TimeRemap, attach_impulse_sfx, draw_checkered_line, sim_index
from common.physics_video import produce_physics_video
from common.render import draw_centered_text
from common.season_theme import draw_beveled_panel, render_radial_backdrop
from common.series import (
    draw_series_card,
    load_series_state,
    next_game_info,
    record_series_game,
    save_series_state,
)
from generators.derby_arenas import (
    DERBY_ARENAS,
    DERBY_ARENA_VARIANTS,
    arena_for_game,
    build_arena_course,
    draw_arena_backdrop,
    draw_arena_terrain,
    draw_crate,
    draw_derby_car,
    make_sky_gradient,
    terrain_y,
)

SIM_HZ = 120
X_START = 0.0
X_FINISH = 4700.0
X_END = 8200.0
VIEW_TOP, VIEW_BOTTOM = 368, 1352
LABELS = ["A", "B", "C", "D", "E"]
CAR_COLORS = [ACCENT_RED, ACCENT_BLUE, ACCENT_GREEN, ACCENT_YELLOW, (170, 92, 255)]
DERBY_POINTS = [10, 6, 4, 2, 1]
DERBY_SERIES_LENGTH = 5
DERBY_FINALE_MULTIPLIER = 1
SERIES_KEY = "downhill_derby"
LANE_DY = 62.0  # vertical spacing between the visual lanes
TERRAIN_CAT = 1 << 5

TOTAL_DURATION = 25.0
INTRO_SEC = 3.6  # Arena showcase + live points standings lineup
COUNTDOWN_START_SEC = 15.8
REVEAL_START_SEC = 18.8
OUTRO_START_SEC = 23.1
TARGET_DECISIVE = (COUNTDOWN_START_SEC - INTRO_SEC) + 0.6 + 0.2 * (REVEAL_START_SEC - COUNTDOWN_START_SEC)

CAR_DESIGNS: Dict[str, Dict[str, float]] = {
    "Monster Truck": {"w": 120.0, "h": 34.0, "m": 2.0, "r": 34.0, "wm": 0.8, "ax": 48.0, "ay": 24.0},
    "Racer": {"w": 150.0, "h": 22.0, "m": 1.4, "r": 19.0, "wm": 0.4, "ax": 60.0, "ay": 14.0},
    "Tank": {"w": 110.0, "h": 46.0, "m": 4.0, "r": 24.0, "wm": 1.0, "ax": 42.0, "ay": 24.0},
    "Buggy": {"w": 130.0, "h": 28.0, "m": 1.6, "r": 27.0, "wm": 0.6, "ax": 58.0, "ay": 22.0},
    "Mini": {"w": 84.0, "h": 26.0, "m": 1.0, "r": 22.0, "wm": 0.5, "ax": 30.0, "ay": 18.0},
}


def _seed_to_int(seed_str: str) -> int:
    return int(hashlib.sha256(seed_str.encode("utf-8")).hexdigest()[:12], 16)


def pick_cars(seed: str) -> List[str]:
    """All 5 designs race every time with FIXED letters/colours so a 5-match season is easy to follow."""
    return list(CAR_DESIGNS.keys())


def build_terrain(seed: str, arena_key: str = "canyon_jumps") -> List[Tuple[float, float]]:
    """Builds the downhill polyline for `arena_key`."""
    return build_arena_course(seed, arena_key, x_finish=X_FINISH, x_end=X_END)["terrain"]


def _terrain_y(pts: List[Tuple[float, float]], x: float) -> float:
    return terrain_y(pts, x)


def simulate_derby(
    seed: str,
    cars: List[str],
    terrain: List[Tuple[float, float]],
    g: float,
    attempt: int,
    arena_key: str = "canyon_jumps",
    course: Optional[Dict[str, Any]] = None,
    record_crates: bool = True,
    max_t: float = 40.0,
) -> Dict[str, Any]:
    spec = DERBY_ARENAS.get(arena_key, DERBY_ARENAS["canyon_jumps"])
    if course is None:
        course = build_arena_course(seed, spec.key, x_finish=X_FINISH, x_end=X_END)
        course["terrain"] = terrain

    rng_tag = f"{seed}|derby|{spec.key}" if attempt == 0 else f"{seed}|derby|{spec.key}|{attempt}"
    rng = random.Random(_seed_to_int(rng_tag))
    space = pymunk.Space()
    space.gravity = (0.0, g)
    space.iterations = 20

    all_cars_mask = (1 << len(cars)) - 1
    terrain_filter = pymunk.ShapeFilter(categories=TERRAIN_CAT, mask=all_cars_mask)

    for (a, b) in zip(terrain[:-1], terrain[1:]):
        seg = pymunk.Segment(space.static_body, a, b, 6.0)
        seg.friction = spec.ground_friction
        seg.elasticity = spec.ground_elasticity
        seg.filter = terrain_filter
        space.add(seg)

    # Embedded static boulders (Volcano Boulder Pass)
    for bx, br, sink in course.get("boulders", ()):
        by = _terrain_y(terrain, bx) + br * sink
        rock = pymunk.Circle(space.static_body, br, (bx, by))
        rock.friction = spec.ground_friction
        rock.elasticity = 0.22
        rock.filter = terrain_filter
        space.add(rock)

    built: List[Dict[str, Any]] = []
    lane_crates: List[List[Tuple[pymunk.Body, float, float, bool]]] = []
    for ci, name in enumerate(cars):
        d = CAR_DESIGNS[name]
        lane_mask = TERRAIN_CAT | (1 << ci)
        car_filter = pymunk.ShapeFilter(categories=1 << ci, mask=lane_mask)
        start_x = 40.0 + rng.uniform(-2.0, 2.0)
        ground = _terrain_y(terrain, start_x)
        cy = ground - d["ay"] - d["r"] - 8.0
        chassis = pymunk.Body(d["m"], pymunk.moment_for_box(d["m"], (d["w"], d["h"])))
        chassis.position = (start_x, cy)
        cs = pymunk.Poly.create_box(chassis, (d["w"], d["h"]), radius=2.0)
        cs.friction = 0.55 if spec.key != "glacier_chute" else 0.14
        cs.filter = car_filter
        cs.collision_type = 1
        space.add(chassis, cs)
        wheels = []
        for side in (-1.0, 1.0):
            wb = pymunk.Body(d["wm"], pymunk.moment_for_circle(d["wm"], 0, d["r"]))
            wb.position = (start_x + side * d["ax"], cy + d["ay"])
            ws = pymunk.Circle(wb, d["r"])
            ws.friction = 1.3 * spec.wheel_friction_scale
            ws.elasticity = 0.18 if spec.key != "glacier_chute" else 0.04
            ws.filter = car_filter
            ws.collision_type = 1
            space.add(wb, ws)
            joint = pymunk.PivotJoint(chassis, wb, wb.position)
            joint.collide_bodies = False
            space.add(joint)
            wheels.append(wb)
        built.append({
            "name": name,
            "design": d,
            "chassis": chassis,
            "wheels": wheels,
            "finish_t": None,
            "flipped_sec": 0.0,
        })

        # Private dynamic crate/barrel barricades per lane (Scrapyard Demolition)
        my_crates: List[Tuple[pymunk.Body, float, float, bool]] = []
        for gate in course.get("crate_gates", ()):
            gx = float(gate["x"])
            cw, ch = float(gate["cw"]), float(gate["ch"])
            cmass = float(gate["mass"])
            rows, cols = int(gate["rows"]), int(gate["cols"])
            barrel_top = bool(gate.get("barrel_top", False))
            for col_i in range(cols):
                cx_pos = gx + (col_i - (cols - 1) * 0.5) * (cw + 4.0)
                gy = _terrain_y(terrain, cx_pos)
                for row_i in range(rows):
                    cy_pos = gy - 12.0 - ch * 0.5 - row_i * (ch + 1.5)
                    cb = pymunk.Body(cmass, pymunk.moment_for_box(cmass, (cw, ch)))
                    cb.position = (cx_pos, cy_pos)
                    cshape = pymunk.Poly.create_box(cb, (cw, ch), radius=1.5)
                    cshape.friction = 0.32
                    cshape.elasticity = 0.28
                    cshape.filter = car_filter
                    cshape.collision_type = 2
                    space.add(cb, cshape)
                    my_crates.append((cb, cw, ch, barrel_top and row_i == rows - 1 and col_i == 0))
        lane_crates.append(my_crates)

    has_crates = record_crates and any(lane_crates)
    boost_pads = course.get("boost_pads", ())
    headwind_drag = float(course.get("headwind_drag", 0.0))

    sfx: List[SfxEvent] = []
    clock = {"t": 0.0}
    attach_impulse_sfx(space, sfx, lambda: clock["t"], cutoff_sec=1e9, min_impulse=340.0, min_frame_gap=4)

    dt = 1.0 / SIM_HZ
    t = 0.0
    step_i = 0
    crate_stride = 4  # 30 Hz snapshot for visual crates
    order: List[int] = []
    records: List[List[Tuple[float, ...]]] = []
    crate_records: List[List[List[Tuple[float, float, float, float, float, bool]]]] = []

    while t < max_t:
        records.append([
            (c["chassis"].position.x, c["chassis"].position.y, c["chassis"].angle,
             c["wheels"][0].position.x, c["wheels"][0].position.y, c["wheels"][0].angle,
             c["wheels"][1].position.x, c["wheels"][1].position.y, c["wheels"][1].angle)
            for c in built
        ])
        if has_crates and (step_i % crate_stride == 0):
            crate_records.append([
                [(cb.position.x, cb.position.y, cb.angle, cw, ch, is_b) for (cb, cw, ch, is_b) in my_crates]
                for my_crates in lane_crates
            ])

        # Arena forces (headwind aerodynamic drag, turbo boost pads, gentle anti-turtle righting)
        for c in built:
            ch_body = c["chassis"]
            d = c["design"]
            px, py = ch_body.position.x, ch_body.position.y
            vx = ch_body.velocity.x

            if headwind_drag > 0.0 and vx > 0.0 and px < X_FINISH + 100.0:
                # Aerodynamic drag scales with frontal profile squared (favors sleek low Racer)
                frontal = d["h"] + 0.35 * d["r"]
                drag_f = headwind_drag * (frontal * frontal) * (vx ** 1.35)
                ch_body.apply_force_at_world_point((-drag_f, 0.0), (px, py))

            if boost_pads:
                for p0, p1, fx, fy in boost_pads:
                    if p0 <= px <= p1:
                        gy = _terrain_y(terrain, px)
                        if (gy - py) <= (d["ay"] + d["r"] + 46.0):
                            # Fixed world-space force accelerates the lightest car (Mini) fastest via a = F/m
                            ch_body.apply_force_at_world_point((fx, fy), (px, py))
                        break

            # Recover only if truly upside-down and nearly stalled (keeps flip penalty while avoiding deadlocks)
            norm_a = math.atan2(math.sin(ch_body.angle), math.cos(ch_body.angle))
            if abs(norm_a) > 2.25 and vx < 45.0:
                c["flipped_sec"] += dt
                if c["flipped_sec"] > 0.75:
                    ch_body.angular_velocity = -4.5 if norm_a > 0 else 4.5
                    ch_body.apply_impulse_at_world_point((0.0, -90.0 * d["m"]), (px, py))
                    c["flipped_sec"] = 0.0
            else:
                c["flipped_sec"] = 0.0

        clock["t"] = t
        space.step(dt)
        t += dt
        step_i += 1
        for ci, c in enumerate(built):
            if c["finish_t"] is None and c["chassis"].position.x >= X_FINISH:
                c["finish_t"] = t
                order.append(ci)
                sfx.append(SfxEvent(timestamp_sec=t, kind="tick", gain=0.85, pitch_shift=1.2))
                if len(order) == 1:
                    max_t = t + 6.0

    rest = [ci for ci in range(len(built)) if ci not in order]
    rest.sort(key=lambda ci: built[ci]["chassis"].position.x, reverse=True)
    return {
        "cars": built,
        "records": records,
        "crate_records": crate_records,
        "crate_stride": crate_stride,
        "order": order,
        "full_order": order + rest,
        "sfx": sfx,
        "g": g,
        "attempt": attempt,
        "arena_key": spec.key,
    }


def run_tuned_derby(
    seed: str,
    cars: List[str],
    terrain: List[Tuple[float, float]],
    arena_key: str = "canyon_jumps",
    course: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    spec = DERBY_ARENAS.get(arena_key, DERBY_ARENAS["canyon_jumps"])
    if course is None:
        course = build_arena_course(seed, spec.key, x_finish=X_FINISH, x_end=X_END)
        course["terrain"] = terrain
    has_crates = bool(course.get("crate_gates"))
    g = spec.base_gravity
    fallback_gs = [380.0, 520.0, 720.0, 960.0, 1280.0, 280.0, 1650.0, 2100.0]
    fb_i = 0
    best: Optional[Tuple[float, Dict[str, Any]]] = None
    for attempt in range(12):
        sim = simulate_derby(
            seed, cars, terrain, g, attempt,
            arena_key=spec.key, course=course, record_crates=False, max_t=32.0,
        )
        if sim["order"]:
            t1 = sim["cars"][sim["order"][0]]["finish_t"]
            err = abs(t1 - TARGET_DECISIVE) / TARGET_DECISIVE
            if best is None or err < best[0]:
                best = (err, sim)
            if err < 0.12:
                break
            g = max(180.0, min(2200.0, g * (t1 / TARGET_DECISIVE) ** 1.75))
        else:
            g = fallback_gs[fb_i % len(fallback_gs)]
            fb_i += 1
    if best is None:
        raise RuntimeError(f"Downhill derby ({spec.key}): no car finished in any attempt")
    chosen = best[1]
    if has_crates:
        chosen = simulate_derby(
            seed, cars, terrain, chosen["g"], chosen["attempt"],
            arena_key=spec.key, course=course, record_crates=True, max_t=36.0,
        )
    return chosen


def generate_downhill_derby_video(
    seed: str,
    output_dir: Path = OUTPUT_DIR,
    wildcard: Optional[Dict[str, str]] = None,
    update_state: bool = True,
    force_game: Optional[int] = None,
    arena_override: Optional[str] = None,
) -> Dict[str, Any]:
    if force_game and update_state:
        raise ValueError("force_game is a preview mode and requires update_state=False")
    if arena_override and arena_override not in DERBY_ARENAS:
        raise ValueError(f"Unknown derby arena: {arena_override} (valid: {', '.join(DERBY_ARENA_VARIANTS)})")

    cars = pick_cars(seed)
    series_state = load_series_state()
    pre_table = copy.deepcopy(((series_state.get(SERIES_KEY) or {}).get("table") or {}))
    pre_ranks = {
        k: idx + 1
        for idx, (k, _v) in enumerate(
            sorted(
                ((name, pre_table.get(name, {"points": 0, "wins": 0})) for name in cars),
                key=lambda item: (int(item[1].get("points", 0)), int(item[1].get("wins", 0))),
                reverse=True,
            )
        )
    }
    has_prior_points = any(int((pre_table.get(name) or {}).get("points", 0)) > 0 for name in cars)

    series_season, game_no, _is_fin, _mult = next_game_info(
        series_state,
        SERIES_KEY,
        force_game=force_game,
        series_length=DERBY_SERIES_LENGTH,
        finale_multiplier=DERBY_FINALE_MULTIPLIER,
    )
    arena_key = arena_override or arena_for_game(series_season, game_no)
    spec = DERBY_ARENAS[arena_key]
    fav_idx = cars.index(spec.favored_car)
    fav_letter = LABELS[fav_idx]

    course = build_arena_course(seed, arena_key, x_finish=X_FINISH, x_end=X_END)
    terrain = course["terrain"]
    sim = run_tuned_derby(seed, cars, terrain, arena_key=arena_key, course=course)
    records = sim["records"]
    crate_records = sim["crate_records"]
    crate_stride = int(sim.get("crate_stride", 1))
    winner_idx = sim["order"][0]
    t1 = sim["cars"][winner_idx]["finish_t"]
    remap = TimeRemap(t1, INTRO_SEC, COUNTDOWN_START_SEC, REVEAL_START_SEC, slowmo=0.2, post=0.6)
    finish_video_t = {ci: remap.inverse(sim["cars"][ci]["finish_t"]) for ci in sim["order"]}
    winner_name = f"Car {LABELS[winner_idx]} ({cars[winner_idx]})"
    is_upset = cars[winner_idx] != spec.favored_car

    # 5-match Derby Series (equal 1x points across all 5 arenas). Only persisted when update_state=True.
    awards = {cars[ci]: DERBY_POINTS[pos] for pos, ci in enumerate(sim["full_order"][:len(DERBY_POINTS)])}
    series = record_series_game(
        series_state,
        SERIES_KEY,
        awards,
        cars[winner_idx],
        seed,
        all_keys=cars,
        force_game=force_game,
        series_length=DERBY_SERIES_LENGTH,
        finale_multiplier=DERBY_FINALE_MULTIPLIER,
    )
    if update_state:
        save_series_state(series_state)

    next_arena_spec = (
        DERBY_ARENAS[arena_for_game(series_season, game_no + 1)]
        if not series["is_finale"]
        else None
    )
    series_labels = {name: f"{LABELS[i]}: {name}" for i, name in enumerate(cars)}
    series_colors = {name: CAR_COLORS[i] for i, name in enumerate(cars)}
    sfx = [SfxEvent(remap.inverse(e.timestamp_sec), e.kind, min(0.7, e.gain), e.pitch_shift) for e in sim["sfx"]]

    view_h = VIEW_BOTTOM - VIEW_TOP
    sky_base = make_sky_gradient(spec, VIDEO_WIDTH, view_h)
    outer_base = render_radial_backdrop(spec.theme, VIDEO_WIDTH, VIDEO_HEIGHT)

    y_finish = _terrain_y(terrain, X_FINISH)
    cam: Dict[str, Optional[float]] = {"x": None, "y": None}
    view_cx, view_cy = VIDEO_WIDTH / 2.0, 910.0
    n_cars = len(cars)
    lane_center = (n_cars - 1) / 2.0

    def lane_dy(ci: int) -> float:
        return -ci * LANE_DY

    def camera_target(rec: List[Tuple[float, ...]]) -> Tuple[float, float]:
        xs = sorted(((r[0], r[1]) for r in rec), reverse=True)[:2]
        return (
            sum(p[0] for p in xs) / len(xs) + 125.0,
            sum(p[1] for p in xs) / len(xs) - lane_center * LANE_DY,
        )

    def car_traits(name: str) -> str:
        d = CAR_DESIGNS[name]
        wheels = "Giant" if d["r"] >= 32 else ("Med" if d["r"] >= 22 else "Small")
        total = d["m"] + 2 * d["wm"]
        weight = "Heavy" if total >= 3.8 else ("Mid" if total >= 2.5 else "Light")
        base = "Long" if d["ax"] >= 50 else ("Short" if d["ax"] <= 36 else "Mid")
        return f"{wheels} wheels • {weight} • {base} base"

    def draw_lineup(frame: Image.Image) -> None:
        """Pre-race arena showcase + 5-car live championship grid."""
        draw = ImageDraw.Draw(frame)
        cx = VIDEO_WIDTH // 2
        draw_beveled_panel(
            draw,
            (48, VIEW_TOP + 10, VIDEO_WIDTH - 48, VIEW_BOTTOM - 10),
            radius=30,
            fill=spec.theme.panel_bg,
            outer_border=spec.theme.primary_accent,
            outer_width=5,
            inner_border=spec.theme.panel_border,
            top_accent=spec.theme.primary_accent,
        )
        draw_centered_text(draw, spec.name.upper(), cx, VIEW_TOP + 28, get_font(56, title=True), fill=spec.theme.primary_accent)
        draw_centered_text(draw, spec.tagline, cx, VIEW_TOP + 92, get_font(25, bold=True), fill=TEXT_WHITE)
        # Home turf pill
        turf_txt = f"HOME TURF: CAR {fav_letter} ({spec.favored_car.upper()})  •  {spec.edge_label}"
        draw.rounded_rectangle([118, VIEW_TOP + 130, VIDEO_WIDTH - 118, VIEW_TOP + 168], radius=14,
                               fill=spec.theme.panel_win_row, outline=CAR_COLORS[fav_idx], width=2)
        draw_centered_text(draw, turf_txt, cx, VIEW_TOP + 136, get_font(22, bold=True), fill=TEXT_WHITE)

        row_h = 152
        for ci, name in enumerate(cars):
            y0 = VIEW_TOP + 184 + ci * row_h
            col = CAR_COLORS[ci]
            is_fav = ci == fav_idx
            draw.rounded_rectangle(
                [80, y0, VIDEO_WIDTH - 80, y0 + row_h - 14],
                radius=20,
                fill=spec.theme.panel_win_row if is_fav else spec.theme.panel_bg_alt,
                outline=col,
                width=4 if is_fav else 3,
            )
            d = CAR_DESIGNS[name]
            sc = 0.86
            car_cx, car_cy = 206.0, y0 + 62.0
            wy = car_cy + d["ay"] * sc
            draw_derby_car(
                draw, name, LABELS[ci], col, d, car_cx, car_cy, 0.0,
                [(car_cx - d["ax"] * sc, wy, 0.0), (car_cx + d["ax"] * sc, wy, 0.0)],
                scale=sc,
            )
            draw.text((346, y0 + 18), f"CAR {LABELS[ci]}: {name.upper()}", font=get_font(40, title=True), fill=TEXT_WHITE)
            draw.text((346, y0 + 70), car_traits(name), font=get_font(23, bold=True), fill=col)

            # Live season points pill (right side)
            pts_val = int((pre_table.get(name) or {}).get("points", 0))
            badge_x0, badge_x1 = VIDEO_WIDTH - 252, VIDEO_WIDTH - 102
            draw.rounded_rectangle([badge_x0, y0 + 22, badge_x1, y0 + 114], radius=14,
                                   fill=spec.theme.bg_outer, outline=col if is_fav else spec.theme.panel_border, width=2)
            top_lbl = "FAVORED" if is_fav else (f"RANK #{pre_ranks[name]}" if has_prior_points else "MATCH 1")
            draw_centered_text(draw, top_lbl, (badge_x0 + badge_x1) // 2, y0 + 30,
                               get_font(19, bold=True), fill=spec.theme.primary_accent if is_fav else TEXT_MUTED)
            draw_centered_text(draw, f"{pts_val} PTS", (badge_x0 + badge_x1) // 2, y0 + 58,
                               get_font(34, title=True), fill=TEXT_WHITE)

    def draw_frame(t_sec: float) -> Image.Image:
        idx = sim_index(remap(t_sec), SIM_HZ, len(records))
        rec = records[idx]
        tx, ty = camera_target(rec)
        if cam["x"] is None or cam["y"] is None:
            cam["x"], cam["y"] = tx, ty
        else:
            cam["x"] += (tx - cam["x"]) * 0.25
            cam["y"] += (ty - cam["y"]) * 0.25
        ox, oy = view_cx - cam["x"], view_cy - cam["y"]
        oy_view = oy - VIEW_TOP

        frame = outer_base.copy()
        view = sky_base.copy()
        vd = ImageDraw.Draw(view)

        draw_arena_backdrop(vd, spec, VIDEO_WIDTH, view_h, cam["x"], t_sec)

        vis_pairs = [((x + ox, y + oy_view), (x, y)) for x, y in terrain if -60 <= x + ox <= VIDEO_WIDTH + 60]
        vis = [p[0] for p in vis_pairs]
        vis_world = [p[1] for p in vis_pairs]
        draw_arena_terrain(vd, spec, course, vis, vis_world, ox, oy_view, VIDEO_WIDTH, n_cars, lane_dy, CAR_COLORS, t_sec)

        # Distance markers + finish arch
        span = lane_dy(n_cars - 1)
        for mark in range(500, int(X_FINISH), 500):
            sx = mark + ox
            if -20 <= sx <= VIDEO_WIDTH + 20:
                gy = _terrain_y(terrain, mark) + oy_view
                vd.line([(sx, gy), (sx, gy + span - 52)], fill=TEXT_WHITE, width=2)
                vd.rounded_rectangle([sx + 4, gy + span - 58, sx + 74, gy + span - 30], radius=6, fill=spec.theme.bg_outer)
                vd.text((sx + 11, gy + span - 55), f"{mark // 10}m", font=get_font(20, bold=True), fill=spec.theme.primary_accent)

        fx = X_FINISH + ox
        if -60 <= fx <= VIDEO_WIDTH + 60:
            gy = y_finish + oy_view
            vd.line([(fx, gy), (fx, gy + span - 240)], fill=TEXT_WHITE, width=7)
            for row in range(6):
                for col_i in range(4):
                    c = TEXT_WHITE if (row + col_i) % 2 == 0 else (20, 20, 30)
                    top = gy + span - 240
                    vd.rectangle([fx + col_i * 18, top + row * 18, fx + col_i * 18 + 18, top + row * 18 + 18], fill=c)

        # Per-lane speed trails, dynamic crates, and custom car silhouettes (back lanes first)
        prev_idx = max(0, idx - 6)
        prev_rec = records[prev_idx]
        cur_crates = crate_records[min(len(crate_records) - 1, idx // crate_stride)] if crate_records else None
        for ci in reversed(range(n_cars)):
            dy = lane_dy(ci)
            if cur_crates is not None:
                for crx, cry, cra, cw, ch, is_b in cur_crates[ci]:
                    scx = crx + ox
                    if -60 <= scx <= VIDEO_WIDTH + 60:
                        draw_crate(vd, scx, cry + oy_view + dy, cra, cw, ch, is_b)
            r = rec[ci]
            pr = prev_rec[ci]
            sx, sy = r[0] + ox, r[1] + oy_view + dy
            psx, psy = pr[0] + ox, pr[1] + oy_view + dy
            if math.hypot(r[0] - pr[0], r[1] - pr[1]) > 14.0:
                vd.line([(psx, psy), (sx, sy)], fill=CAR_COLORS[ci], width=8)
                vd.line([(psx, psy), (sx, sy)], fill=TEXT_WHITE, width=3)
            wheels = [(r[wi] + ox, r[wi + 1] + oy_view + dy, r[wi + 2]) for wi in (3, 6)]
            draw_derby_car(vd, cars[ci], LABELS[ci], CAR_COLORS[ci], CAR_DESIGNS[cars[ci]], sx, sy, r[2], wheels)

        frame.paste(view, (0, VIEW_TOP))
        draw = ImageDraw.Draw(frame)
        draw.line([(0, VIEW_TOP), (VIDEO_WIDTH, VIEW_TOP)], fill=spec.theme.primary_accent, width=4)
        draw.line([(0, VIEW_BOTTOM), (VIDEO_WIDTH, VIEW_BOTTOM)], fill=spec.theme.primary_accent, width=4)

        if t_sec < INTRO_SEC - 0.25:
            draw_lineup(frame)
        if t_sec >= finish_video_t[winner_idx] + 1.5:
            if next_arena_spec is not None:
                prefix = "NEXT: FINALE — " if series["game"] == DERBY_SERIES_LENGTH - 1 else "TOMORROW: "
                footer = f"{prefix}{next_arena_spec.short_name.upper()} ({next_arena_spec.favored_car.upper()}'S TURF)"
            else:
                footer = f"SEASON {series['season']} COMPLETE · 5 ARENAS DECIDED IT!"
            draw_series_card(
                frame,
                f"Derby S{series['season']}",
                series,
                "PTS",
                series_labels,
                series_colors,
                cars[winner_idx],
                top=392,
                bottom=1328,
                footer_text=footer,
            )

        revealed = t_sec >= finish_video_t[winner_idx] + 0.3
        draw_beveled_panel(
            draw,
            (60, 1385, VIDEO_WIDTH - 60, 1495),
            radius=22,
            fill=(16, 62, 42) if revealed else spec.theme.panel_bg,
            outer_border=ACCENT_GREEN if revealed else spec.theme.panel_border,
            outer_width=3,
            inner_border=spec.theme.panel_border,
        )
        if revealed:
            tag = "HUGE UPSET!" if is_upset else "HOME-TURF WIN!"
            draw_centered_text(
                draw,
                f"CAR {LABELS[winner_idx]} WINS!  (+{DERBY_POINTS[0]} PTS)",
                VIDEO_WIDTH // 2,
                1392,
                get_font(62, title=True),
                fill=TEXT_WHITE,
            )
            draw_centered_text(
                draw,
                f"{tag}  •  {cars[winner_idx]} finished in {t1:.1f}s",
                VIDEO_WIDTH // 2,
                1459,
                get_font(25, bold=True),
                fill=ACCENT_YELLOW,
            )
        else:
            x0, x1 = 110, VIDEO_WIDTH - 110
            draw.line([(x0, 1452), (x1, 1452)], fill=TEXT_MUTED, width=4)
            draw_checkered_line(draw, x1 - 4, x1 + 14, 1454, cell=9)
            names = "   ".join(f"{LABELS[i]}={cars[i]}" for i in range(len(cars)))
            draw_centered_text(draw, names, VIDEO_WIDTH // 2, 1397, get_font(22, bold=True), fill=TEXT_WHITE)
            for ci in range(len(rec)):
                p = max(0.0, min(1.0, rec[ci][0] / X_FINISH))
                px = x0 + (x1 - x0) * p
                draw.ellipse([px - 14, 1438, px + 14, 1466], fill=CAR_COLORS[ci], outline=TEXT_WHITE, width=2)
                draw_centered_text(draw, LABELS[ci], int(px), 1441, get_font(18, bold=True), fill=BG_COLOR)
        return frame

    badge = (
        f"DERBY S{series['season']} · SEASON FINALE {series['game']}/{DERBY_SERIES_LENGTH}"
        if series["is_finale"]
        else f"DERBY S{series['season']} · MATCH {series['game']}/{DERBY_SERIES_LENGTH}"
    )
    upset_spoken = "Huge upset! " if is_upset else ""
    outro_spoken = (
        f"{next_arena_spec.short_name} is tomorrow! Back your car below!"
        if next_arena_spec is not None
        else f"{series['champion']} is the Season {series['season']} champion!"
    )

    video_path = produce_physics_video(
        file_stem=f"downhill_derby_{seed}",
        output_dir=output_dir,
        total_duration=TOTAL_DURATION,
        countdown_start_sec=COUNTDOWN_START_SEC,
        reveal_start_sec=REVEAL_START_SEC,
        outro_start_sec=OUTRO_START_SEC,
        hook_spoken=f"{spec.spoken_intro} Who takes the win?",
        reveal_spoken=f"{upset_spoken}Car {LABELS[winner_idx]}, the {cars[winner_idx]}, wins ten points!",
        outro_spoken=outro_spoken,
        sfx_events=sfx,
        draw_frame=draw_frame,
        series_badge=badge,
        hook_title=f"{spec.short_name.upper()}: WHO WINS?",
        subtitle_line=f"Favored: Car {fav_letter} ({spec.favored_car})  •  10/6/4/2/1 PTS",
        footer_credit=f"Arena: {spec.name} • Seed: {seed} • Pymunk 2D",
        wildcard=wildcard,
        theme=spec.theme,
    )

    next_q = (
        f"Tomorrow is {next_arena_spec.name} ({next_arena_spec.favored_car}'s turf) — who takes it? 👇"
        if next_arena_spec is not None
        else f"Season {series['season']} ends with {series['champion']} on top! Which car wins Season {series['season'] + 1}? 👇"
    )
    return {
        "format": "downhill_derby",
        "seed": seed,
        "video_path": video_path,
        "duration_sec": TOTAL_DURATION,
        "winner": winner_name,
        "winner_car": LABELS[winner_idx],
        "cars": cars,
        "arena": arena_key,
        "arena_name": spec.name,
        "arena_short": spec.short_name,
        "favored_car": spec.favored_car,
        "is_upset": is_upset,
        "finish_order": [f"{LABELS[i]}:{cars[i]}" for i in sim["full_order"]],
        "points_awarded": awards,
        "series_short": f"S{series['season']}·M{series['game']}/{DERBY_SERIES_LENGTH}",
        "series_season": series["season"],
        "series_game": series["game"],
        "series_length": DERBY_SERIES_LENGTH,
        "series_finale": series["is_finale"],
        "series_champion": series["champion"],
        "topic_short": spec.short_name,
        "reveal_timestamp_sec": REVEAL_START_SEC,
        "comment_question": f"{winner_name} won {spec.name}! 🏁 {next_q}",
    }
