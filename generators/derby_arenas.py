"""
Call It Arena — Five Visually & Physically Distinct Derby Arenas (`generators/derby_arenas.py`).

Each 5-match Derby season runs every arena once (shuffled deterministically per season) so every
one of the 5 fixed car designs gets one home-turf race driven by genuine Pymunk 2D physics:
  1. `volcano_pass`  -> Monster Truck (giant wheels + high clearance roll over rough boulder pits)
  2. `glacier_chute` -> Racer         (slick low-friction ice + height-scaled headwind aero drag)
  3. `scrapyard_run` -> Tank          (heaviest mass smashes through per-lane crate barricades)
  4. `canyon_jumps`  -> Buggy         (long wheelbase + balanced weight nail big ski-jump landings)
  5. `neon_zipway`   -> Mini          (lightest mass gets huge lift from fixed-force boost pads
                                       and shortest wheelbase hugs tight sharp rooftop crests)
"""

import hashlib
import math
import random
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
from PIL import Image, ImageDraw

from common.branding import (
    ACCENT_BLUE,
    ACCENT_GREEN,
    ACCENT_RED,
    ACCENT_YELLOW,
    TEXT_WHITE,
    get_font,
)
from common.physics_kit import rotate_point
from common.render import draw_centered_text
from common.season_theme import SeasonTheme, blend_rgb

Color = Tuple[int, int, int]
Vec = Tuple[float, float]

STEP_X = 30.0
X_MIN = -400.0

DERBY_ARENA_VARIANTS: Tuple[str, ...] = (
    "volcano_pass",
    "glacier_chute",
    "scrapyard_run",
    "canyon_jumps",
    "neon_zipway",
)


@dataclass(frozen=True)
class DerbyArenaSpec:
    key: str
    name: str
    short_name: str
    favored_car: str
    tagline: str
    edge_label: str
    spoken_intro: str
    sky_top: Color
    sky_mid: Color
    sky_bot: Color
    terrain_fill: Color
    terrain_rim: Color
    terrain_rim_hi: Color
    ground_friction: float
    ground_elasticity: float
    wheel_friction_scale: float
    base_gravity: float
    theme: SeasonTheme


def _make_theme(
    edition_key: str,
    edition_name: str,
    bg_outer: Color,
    bg_center: Color,
    panel_bg: Color,
    panel_bg_alt: Color,
    panel_win_row: Color,
    panel_border: Color,
    primary_accent: Color,
    secondary_accent: Color,
    win_accent: Color,
    text_muted: Color,
) -> SeasonTheme:
    return SeasonTheme(
        season=2,
        edition_key=edition_key,
        edition_name=edition_name,
        is_classic=False,
        bg_outer=bg_outer,
        bg_center=bg_center,
        court_line=panel_border,
        court_accent=primary_accent,
        panel_bg=panel_bg,
        panel_bg_alt=panel_bg_alt,
        panel_win_row=panel_win_row,
        panel_border=panel_border,
        primary_accent=primary_accent,
        secondary_accent=secondary_accent,
        win_accent=win_accent,
        text_muted=text_muted,
        marble_palette=(ACCENT_RED, ACCENT_BLUE, ACCENT_GREEN, ACCENT_YELLOW, (170, 92, 255)),
        obstacle_remap={},
        court_pattern="classic",
    )


DERBY_ARENAS: Dict[str, DerbyArenaSpec] = {
    "volcano_pass": DerbyArenaSpec(
        key="volcano_pass",
        name="Volcano Boulder Pass",
        short_name="Volcano Pass",
        favored_car="Monster Truck",
        tagline="JAGGED BOULDERS  •  GIANT WHEELS RULE",
        edge_label="BIG WHEELS EDGE",
        spoken_intro="Volcano Boulder Pass! Giant wheels rule these rocks.",
        sky_top=(20, 8, 12),
        sky_mid=(78, 22, 16),
        sky_bot=(168, 56, 20),
        terrain_fill=(38, 26, 28),
        terrain_rim=(242, 102, 28),
        terrain_rim_hi=(255, 204, 88),
        ground_friction=1.2,
        ground_elasticity=0.14,
        wheel_friction_scale=1.05,
        base_gravity=640.0,
        theme=_make_theme(
            "volcano_pass", "VOLCANO PASS",
            (18, 8, 10), (54, 18, 16),
            (30, 14, 16), (44, 20, 22), (76, 30, 22), (118, 46, 32),
            (255, 132, 38), (236, 56, 48), (44, 224, 138), (214, 178, 166),
        ),
    ),
    "glacier_chute": DerbyArenaSpec(
        key="glacier_chute",
        name="Glacier Velocity Chute",
        short_name="Glacier Chute",
        favored_car="Racer",
        tagline="SLICK ICE  •  FIERCE ARCTIC HEADWIND",
        edge_label="LOW AERO EDGE",
        spoken_intro="Glacier Velocity Chute! Slick ice and brutal headwinds.",
        sky_top=(8, 18, 42),
        sky_mid=(18, 66, 112),
        sky_bot=(112, 206, 236),
        terrain_fill=(34, 88, 138),
        terrain_rim=(196, 244, 255),
        terrain_rim_hi=(255, 255, 255),
        ground_friction=0.24,
        ground_elasticity=0.05,
        wheel_friction_scale=0.38,
        base_gravity=620.0,
        theme=_make_theme(
            "glacier_chute", "GLACIER CHUTE",
            (8, 16, 32), (18, 44, 78),
            (14, 28, 52), (20, 40, 72), (24, 68, 112), (62, 128, 184),
            (86, 228, 255), (42, 148, 255), (52, 238, 172), (182, 212, 236),
        ),
    ),
    "scrapyard_run": DerbyArenaSpec(
        key="scrapyard_run",
        name="Scrapyard Demolition",
        short_name="Scrapyard Run",
        favored_car="Tank",
        tagline="CRATE BARRICADES  •  PURE MASS SMASHES",
        edge_label="HEAVY MASS EDGE",
        spoken_intro="Scrapyard Demolition! Smash straight through the barricades.",
        sky_top=(32, 20, 18),
        sky_mid=(116, 60, 26),
        sky_bot=(214, 138, 52),
        terrain_fill=(62, 42, 30),
        terrain_rim=(244, 188, 38),
        terrain_rim_hi=(255, 232, 132),
        ground_friction=1.05,
        ground_elasticity=0.12,
        wheel_friction_scale=1.0,
        base_gravity=600.0,
        theme=_make_theme(
            "scrapyard_run", "SCRAPYARD RUN",
            (22, 15, 12), (56, 36, 20),
            (34, 24, 18), (48, 34, 24), (78, 56, 22), (128, 92, 44),
            (255, 194, 42), (218, 96, 34), (56, 224, 132), (214, 192, 164),
        ),
    ),
    "canyon_jumps": DerbyArenaSpec(
        key="canyon_jumps",
        name="Canyon Sky Jumps",
        short_name="Canyon Jumps",
        favored_car="Buggy",
        tagline="MEGA KICKERS  •  BALANCE WINS LANDINGS",
        edge_label="AIR BALANCE EDGE",
        spoken_intro="Canyon Sky Jumps! Massive ramps and desert landings.",
        sky_top=(46, 32, 74),
        sky_mid=(186, 86, 56),
        sky_bot=(248, 186, 94),
        terrain_fill=(136, 62, 38),
        terrain_rim=(248, 202, 126),
        terrain_rim_hi=(255, 238, 194),
        ground_friction=1.0,
        ground_elasticity=0.14,
        wheel_friction_scale=1.0,
        base_gravity=560.0,
        theme=_make_theme(
            "canyon_jumps", "CANYON JUMPS",
            (24, 14, 20), (68, 34, 26),
            (38, 22, 24), (54, 30, 30), (92, 48, 28), (156, 86, 54),
            (255, 178, 72), (224, 88, 52), (56, 226, 146), (228, 194, 170),
        ),
    ),
    "neon_zipway": DerbyArenaSpec(
        key="neon_zipway",
        name="Neon Roof Zipway",
        short_name="Neon Zipway",
        favored_car="Mini",
        tagline="TURBO BOOST PADS  •  TIGHT ROLLERS",
        edge_label="LIGHTWEIGHT EDGE",
        spoken_intro="Neon Roof Zipway! Turbo pads launch the lightest ride.",
        sky_top=(8, 6, 24),
        sky_mid=(38, 12, 78),
        sky_bot=(132, 24, 136),
        terrain_fill=(20, 18, 42),
        terrain_rim=(0, 236, 255),
        terrain_rim_hi=(210, 252, 255),
        ground_friction=1.05,
        ground_elasticity=0.12,
        wheel_friction_scale=1.05,
        base_gravity=540.0,
        theme=_make_theme(
            "neon_zipway", "NEON ZIPWAY",
            (8, 6, 22), (32, 12, 62),
            (18, 12, 40), (28, 18, 58), (58, 22, 92), (108, 48, 168),
            (0, 236, 255), (252, 64, 196), (72, 248, 162), (196, 178, 228),
        ),
    ),
}


def _seed_to_int(seed_str: str) -> int:
    return int(hashlib.sha256(seed_str.encode("utf-8")).hexdigest()[:12], 16)


def season_arena_order(series_season: int) -> List[str]:
    """Returns all 5 arenas in a deterministic shuffled order for `series_season`."""
    order = list(DERBY_ARENA_VARIANTS)
    random.Random(_seed_to_int(f"derby-season-{int(series_season)}")).shuffle(order)
    return order


def arena_for_game(series_season: int, game: int) -> str:
    """Every arena appears exactly once in a 5-match Derby season."""
    order = season_arena_order(series_season)
    return order[(max(1, int(game)) - 1) % len(order)]


def terrain_y(pts: Sequence[Vec], x: float) -> float:
    i = max(0, min(len(pts) - 2, int((x - pts[0][0]) // STEP_X)))
    (x0, y0), (x1, y1) = pts[i], pts[i + 1]
    return y0 + (y1 - y0) * ((x - x0) / (x1 - x0))


def terrain_slope(pts: Sequence[Vec], x: float) -> float:
    return (terrain_y(pts, x + STEP_X) - terrain_y(pts, x - STEP_X)) / (2.0 * STEP_X)


def build_arena_course(seed: str, arena_key: str, x_finish: float = 4700.0, x_end: float = 8200.0) -> Dict[str, Any]:
    """Generates terrain polyline and arena-specific physical props (boulders, crates, boost pads, wind)."""
    key = arena_key if arena_key in DERBY_ARENAS else "canyon_jumps"
    rng = random.Random(_seed_to_int(f"{seed}|arena|{key}"))

    pts: List[Vec] = []
    boulders: List[Tuple[float, float, float]] = []  # (x, radius, sink_frac)
    crate_gates: List[Dict[str, Any]] = []
    boost_pads: List[Tuple[float, float, float, float]] = []  # (x0, x1, fx, fy)
    kickers: List[Tuple[float, float, float]] = []  # (x0, x1, height)
    headwind_drag = 0.0

    if key == "volcano_pass":
        # Rough jagged basalt cobbles + embedded half-buried boulders favor giant wheels (Monster Truck r=34)
        slope = rng.uniform(0.255, 0.285)
        waves = [
            (rng.uniform(12.0, 17.0), rng.uniform(340.0, 440.0), rng.uniform(0, math.tau)),
            (rng.uniform(8.5, 11.5), rng.uniform(115.0, 148.0), rng.uniform(0, math.tau)),
        ]
        bx = rng.uniform(600.0, 740.0)
        while bx < x_finish - 240.0:
            boulders.append((bx, rng.uniform(15.5, 20.0), rng.uniform(0.36, 0.46)))
            bx += rng.uniform(210.0, 300.0)
        y_finish = 0.0
        x = X_MIN
        while x <= x_end:
            if x < 240.0:
                y = 0.10 * (x - 240.0)
            elif x <= x_finish + 150.0:
                d = x - 240.0
                ramp = min(1.0, d / 500.0)
                jagged = ramp * rng.uniform(-3.0, 3.0)
                y = slope * d + ramp * sum(a * math.sin(math.tau * x / wl + ph) for a, wl, ph in waves) + jagged
                y_finish = y
            else:
                y = y_finish - 0.07 * (x - x_finish - 150.0)
            pts.append((x, y))
            x += STEP_X

    elif key == "glacier_chute":
        # Ultra-smooth slick ice highway + steady arctic headwind favors low-profile Racer (h=22)
        slope = rng.uniform(0.25, 0.28)
        waves = [
            (rng.uniform(14.0, 26.0), rng.uniform(580.0, 860.0), rng.uniform(0, math.tau)),
            (rng.uniform(5.0, 10.0), rng.uniform(200.0, 290.0), rng.uniform(0, math.tau)),
        ]
        headwind_drag = rng.uniform(0.00003, 0.00018)
        y_finish = 0.0
        x = X_MIN
        while x <= x_end:
            if x < 240.0:
                y = 0.12 * (x - 240.0)
            elif x <= x_finish + 150.0:
                d = x - 240.0
                ramp = min(1.0, d / 650.0)
                y = slope * d + ramp * sum(a * math.sin(math.tau * x / wl + ph) for a, wl, ph in waves)
                y_finish = y
            else:
                y = y_finish - 0.09 * (x - x_finish - 150.0)
            pts.append((x, y))
            x += STEP_X

    elif key == "scrapyard_run":
        # Steady industrial ramp lined with knockable crate/barrel barricades favors heavy Tank (m=6.0)
        slope = rng.uniform(0.25, 0.28)
        waves = [
            (rng.uniform(11.0, 17.0), rng.uniform(400.0, 540.0), rng.uniform(0, math.tau)),
        ]
        max_gates = rng.choice([3, 4])
        gx = rng.uniform(820.0, 1020.0)
        while gx < x_finish - 360.0 and len(crate_gates) < max_gates:
            crate_gates.append({
                "x": gx,
                "cols": 2,
                "rows": 2,
                "cw": 24.0,
                "ch": 22.0,
                "mass": rng.uniform(0.06, 0.11),
                "barrel_top": rng.random() < 0.55,
            })
            gx += rng.uniform(760.0, 960.0)
        y_finish = 0.0
        x = X_MIN
        while x <= x_end:
            if x < 240.0:
                y = 0.11 * (x - 240.0)
            elif x <= x_finish + 150.0:
                d = x - 240.0
                ramp = min(1.0, d / 550.0)
                y = slope * d + ramp * sum(a * math.sin(math.tau * x / wl + ph) for a, wl, ph in waves)
                y_finish = y
            else:
                y = y_finish - 0.07 * (x - x_finish - 150.0)
            pts.append((x, y))
            x += STEP_X

    elif key == "canyon_jumps":
        # Rolling desert dunes + 4 angled ski-jump kickers favor balanced long-wheelbase Buggy
        slope = rng.uniform(0.25, 0.28)
        waves = [
            (rng.uniform(11.0, 16.0), rng.uniform(420.0, 520.0), rng.uniform(0, math.tau)),
            (rng.uniform(3.0, 5.0), rng.uniform(170.0, 215.0), rng.uniform(0, math.tau)),
        ]
        kx = rng.uniform(1060.0, 1260.0)
        while kx < x_finish - 520.0 and len(kickers) < 4:
            kw = rng.uniform(130.0, 160.0)
            kh = rng.uniform(30.0, 40.0)
            kickers.append((kx - kw, kx, kh))
            kx += rng.uniform(760.0, 900.0)
        y_finish = 0.0
        x = X_MIN
        while x <= x_end:
            if x < 240.0:
                y = 0.10 * (x - 240.0)
            elif x <= x_finish + 150.0:
                d = x - 240.0
                ramp = min(1.0, d / 650.0)
                y = slope * d + ramp * sum(a * math.sin(math.tau * x / wl + ph) for a, wl, ph in waves)
                for k0, k1, kh in kickers:
                    if k0 <= x <= k1:
                        u = (x - k0) / (k1 - k0)
                        y -= kh * (u * u * 0.55 + u * 0.45)
                    elif k1 < x <= k1 + 60.0:
                        # Clean drop ramp back onto the downhill line (no uphill trap wall)
                        u = (x - k1) / 60.0
                        y -= kh * (1.0 - u)
                y_finish = y
            else:
                y = y_finish - 0.07 * (x - x_finish - 150.0)
            pts.append((x, y))
            x += STEP_X

    else:  # neon_zipway
        # Tight sharp rooftop moguls + 6 fixed-force turbo pads favor featherweight compact Mini (m=2.0, ax=30)
        slope = rng.uniform(0.20, 0.23)
        waves = [
            (rng.uniform(10.0, 14.0), rng.uniform(185.0, 225.0), rng.uniform(0, math.tau)),
            (rng.uniform(8.0, 12.0), rng.uniform(420.0, 520.0), rng.uniform(0, math.tau)),
        ]
        px = rng.uniform(580.0, 700.0)
        while px < x_finish - 340.0 and len(boost_pads) < 7:
            pw = 205.0
            boost_pads.append((px, px + pw, rng.uniform(1550.0, 1880.0), -75.0))
            px += rng.uniform(510.0, 600.0)
        y_finish = 0.0
        x = X_MIN
        while x <= x_end:
            if x < 240.0:
                y = 0.09 * (x - 240.0)
            elif x <= x_finish + 150.0:
                d = x - 240.0
                ramp = min(1.0, d / 550.0)
                y = slope * d + ramp * sum(a * math.sin(math.tau * x / wl + ph) for a, wl, ph in waves)
                y_finish = y
            else:
                y = y_finish - 0.08 * (x - x_finish - 150.0)
            pts.append((x, y))
            x += STEP_X

    return {
        "arena_key": key,
        "terrain": pts,
        "boulders": boulders,
        "crate_gates": crate_gates,
        "boost_pads": boost_pads,
        "kickers": kickers,
        "headwind_drag": headwind_drag,
    }


def make_sky_gradient(spec: DerbyArenaSpec, width: int, height: int) -> Image.Image:
    """Pre-renders a smooth 3-stop vertical sky gradient with micro-dither (once per video)."""
    t = np.linspace(0.0, 1.0, height, dtype=np.float32)[:, None]
    c0 = np.array(spec.sky_top, dtype=np.float32)[None, :]
    c1 = np.array(spec.sky_mid, dtype=np.float32)[None, :]
    c2 = np.array(spec.sky_bot, dtype=np.float32)[None, :]
    upper = c0 + (c1 - c0) * np.clip(t / 0.55, 0.0, 1.0)
    lower = c1 + (c2 - c1) * np.clip((t - 0.55) / 0.45, 0.0, 1.0)
    col = np.where(t <= 0.55, upper, lower)
    rgb = np.broadcast_to(col[:, None, :], (height, width, 3)).copy()
    dither = (((np.arange(height)[:, None] * 3 + np.arange(width)[None, :] * 5) % 4) - 1.5) * 0.35
    rgb = np.clip(rgb + dither[:, :, None], 0.0, 255.0).astype(np.uint8)
    return Image.fromarray(rgb)


def draw_arena_backdrop(
    vd: ImageDraw.ImageDraw,
    spec: DerbyArenaSpec,
    width: int,
    height: int,
    cam_x: float,
    t_sec: float,
) -> None:
    """Draws rich multi-layer parallax landmarks and weather specific to each arena."""
    key = spec.key
    horizon = int(height * 0.72)

    if key == "volcano_pass":
        # Glowing molten haze glow behind peaks
        for r, col in ((290, (112, 34, 18)), (210, (156, 48, 20)), (135, (214, 78, 24))):
            vd.ellipse([width * 0.72 - r, 230 - r, width * 0.72 + r, 230 + r], fill=col)
        # Far erupting volcanoes with glowing craters and lava streams
        span = 2600.0
        for k in range(5):
            vx = (k * 520.0 - cam_x * 0.14) % span - 380.0
            peak_y = 225 + (k % 3) * 58
            vd.polygon([(vx, horizon + 120), (vx + 220, peak_y), (vx + 290, peak_y), (vx + 510, horizon + 120)],
                       fill=(42, 16, 16))
            if k % 2 == 0:
                # Crater glow + dripping lava ribbon
                glow_r = 28 + int(6 * math.sin(t_sec * 5.0 + k))
                vd.ellipse([vx + 255 - glow_r, peak_y - 16, vx + 255 + glow_r, peak_y + 16], fill=(255, 138, 32))
                vd.ellipse([vx + 236, peak_y - 8, vx + 274, peak_y + 8], fill=(255, 224, 96))
                vd.line([(vx + 252, peak_y + 2), (vx + 230, peak_y + 95), (vx + 264, peak_y + 190),
                         (vx + 236, peak_y + 300)], fill=(255, 108, 24), width=8)
                vd.line([(vx + 252, peak_y + 2), (vx + 232, peak_y + 95), (vx + 262, peak_y + 190)],
                        fill=(255, 208, 72), width=3)
        # Mid jagged obsidian ridges
        for k in range(6):
            rx = (k * 360.0 - cam_x * 0.28) % 2160.0 - 280.0
            vd.polygon([(rx, height), (rx + 90, 410 + (k % 2) * 45), (rx + 170, 470),
                        (rx + 250, 385 + (k % 3) * 35), (rx + 360, height)], fill=(28, 13, 14))
        # Rising glowing embers
        for i in range(28):
            ex = ((i * 197.0 - cam_x * 0.55) + math.sin(t_sec * 2.4 + i) * 28.0) % (width + 40) - 20
            ey = (height - ((t_sec * (75.0 + (i % 5) * 24.0) + i * 83.0) % height))
            er = 3 if i % 3 else 5
            ec = (255, 218, 84) if i % 2 == 0 else (255, 102, 28)
            vd.ellipse([ex - er, ey - er, ex + er, ey + er], fill=ec)

    elif key == "glacier_chute":
        # Shimmering aurora borealis ribbons
        for band, base_y, col in ((0, 125, (38, 228, 182)), (1, 168, (64, 198, 255)), (2, 102, (118, 146, 255))):
            pts_a = []
            for sx in range(0, width + 60, 60):
                wy = base_y + math.sin(sx * 0.0055 + t_sec * (0.9 + band * 0.3) + band * 2.0) * 34.0
                pts_a.append((sx, wy))
            vd.line(pts_a, fill=blend_rgb(spec.sky_mid, col, 0.55), width=26)
            vd.line([(p[0], p[1] - 4) for p in pts_a], fill=col, width=7)
        # Pale glowing arctic sun/moon
        vd.ellipse([130, 88, 246, 204], fill=(226, 248, 255))
        # Far faceted snow-capped peaks
        for k in range(5):
            mx = (k * 480.0 - cam_x * 0.14) % 2400.0 - 340.0
            py = 250 + (k % 3) * 52
            vd.polygon([(mx, height), (mx + 230, py), (mx + 470, height)], fill=(44, 118, 168))
            vd.polygon([(mx + 230, py), (mx + 285, height), (mx + 470, height)], fill=(28, 86, 134))
            vd.polygon([(mx + 230, py), (mx + 148, py + 115), (mx + 236, py + 95), (mx + 305, py + 125)],
                       fill=(228, 248, 255))
        # Mid crystalline icebergs
        for k in range(6):
            ix = (k * 340.0 - cam_x * 0.28) % 2040.0 - 240.0
            iy = 415 + (k % 3) * 40
            vd.polygon([(ix, height), (ix + 70, iy + 25), (ix + 145, iy - 18), (ix + 215, iy + 35), (ix + 290, height)],
                       fill=(86, 178, 218))
            vd.polygon([(ix + 145, iy - 18), (ix + 175, height), (ix + 290, height), (ix + 215, iy + 35)],
                       fill=(52, 134, 182))
        # Driving arctic headwind streaks (right -> left) + snowflakes
        for i in range(16):
            wx = width - ((t_sec * (780.0 + (i % 4) * 180.0) + i * 213.0) % (width + 260)) + 60
            wy = 190 + ((i * 117) % (height - 260))
            wlen = 90 + (i % 4) * 45
            vd.line([(wx, wy), (wx + wlen, wy + 8)], fill=(214, 246, 255), width=3)
        for i in range(26):
            sx = width - ((t_sec * (240.0 + (i % 5) * 45.0) + i * 139.0) % (width + 40))
            sy = (t_sec * (95.0 + (i % 3) * 35.0) + i * 71.0) % height
            sr = 2 + (i % 3)
            vd.ellipse([sx - sr, sy - sr, sx + sr, sy + sr], fill=(242, 252, 255))

    elif key == "scrapyard_run":
        # Big hazy amber industrial sun
        vd.ellipse([width * 0.56, 120, width * 0.56 + 220, 340], fill=(252, 188, 78))
        vd.ellipse([width * 0.56 + 26, 146, width * 0.56 + 194, 314], fill=(255, 224, 134))
        # Far factory silhouettes & smokestacks
        for k in range(6):
            fx = (k * 360.0 - cam_x * 0.14) % 2160.0 - 240.0
            fy = 390 + (k % 2) * 36
            vd.rectangle([fx, fy, fx + 210, height], fill=(56, 30, 22))
            if k % 2 == 0:
                vd.rectangle([fx + 32, fy - 135, fx + 62, fy], fill=(56, 30, 22))
                vd.rectangle([fx + 88, fy - 105, fx + 112, fy], fill=(56, 30, 22))
                for p in range(3):
                    px = fx + 46 + p * 34 + (t_sec * 18.0 + k * 15) % 45
                    py = fy - 152 - p * 24
                    pr = 18 + p * 10
                    vd.ellipse([px - pr, py - pr, px + pr, py + pr], fill=(96, 56, 34))
        # Mid lattice gantry cranes
        for k in range(4):
            cx = (k * 580.0 - cam_x * 0.28) % 2320.0 - 260.0
            top_y = 210 + (k % 2) * 48
            cc = (36, 20, 16)
            vd.rectangle([cx, top_y, cx + 22, height], fill=cc)
            vd.rectangle([cx - 110, top_y, cx + 210, top_y + 18], fill=cc)
            vd.line([(cx + 11, top_y - 36), (cx + 195, top_y + 6)], fill=cc, width=5)
            vd.line([(cx + 11, top_y - 36), (cx - 102, top_y + 6)], fill=cc, width=5)
            # Swinging hook cable
            sway = math.sin(t_sec * 1.8 + k) * 14.0
            hx, hy = cx + 160 + sway, top_y + 125
            vd.line([(cx + 160, top_y + 18), (hx, hy)], fill=cc, width=4)
            vd.rectangle([hx - 16, hy, hx + 16, hy + 18], fill=cc)
        # Warm floating sparks/dust
        for i in range(20):
            dx = (i * 173.0 - cam_x * 0.42 + t_sec * 25.0) % width
            dy = (i * 97.0 + math.sin(t_sec * 1.5 + i) * 18.0) % (height - 160)
            vd.ellipse([dx - 3, dy - 3, dx + 3, dy + 3], fill=(255, 208, 104))

    elif key == "canyon_jumps":
        # Huge blazing desert sun
        vd.ellipse([width * 0.36, 130, width * 0.36 + 290, 420], fill=(255, 212, 118))
        vd.ellipse([width * 0.36 + 38, 168, width * 0.36 + 252, 382], fill=(255, 240, 186))
        # Far flat-topped Monument Valley mesas
        for k in range(5):
            mx = (k * 480.0 - cam_x * 0.13) % 2400.0 - 320.0
            my = 305 + (k % 3) * 44
            mw = 210 + (k % 2) * 90
            vd.polygon([(mx, height), (mx + 58, my), (mx + mw - 58, my), (mx + mw, height)], fill=(122, 50, 38))
            vd.line([(mx + 58, my), (mx + mw - 58, my)], fill=(238, 152, 86), width=5)
        # Mid terracotta plateaus & saguaro silhouettes
        for k in range(6):
            px = (k * 390.0 - cam_x * 0.27) % 2340.0 - 260.0
            py = 440 + (k % 3) * 32
            vd.polygon([(px, height), (px + 42, py), (px + 250, py), (px + 310, height)], fill=(88, 36, 26))
            if k % 2 == 1:
                sx, sy = px + 145, py
                vd.rectangle([sx - 6, sy - 64, sx + 6, sy], fill=(54, 22, 18))
                vd.line([(sx, sy - 38), (sx - 20, sy - 38), (sx - 20, sy - 58)], fill=(54, 22, 18), width=8)
                vd.line([(sx, sy - 28), (sx + 20, sy - 28), (sx + 20, sy - 50)], fill=(54, 22, 18), width=8)
        # Golden dust motes
        for i in range(18):
            dx = (i * 211.0 - cam_x * 0.45) % width
            dy = (200 + i * 67 + math.sin(t_sec * 1.4 + i) * 16) % (height - 120)
            vd.ellipse([dx - 3, dy - 3, dx + 3, dy + 3], fill=(255, 224, 152))

    else:  # neon_zipway
        # Starfield
        for i in range(36):
            sx = (i * 193 - int(cam_x * 0.04)) % width
            sy = (i * 59) % 300
            sc = (224, 244, 255) if (i + int(t_sec * 3)) % 4 else (255, 118, 228)
            vd.ellipse([sx - 2, sy - 2, sx + 2, sy + 2], fill=sc)
        # Retro synthwave sliced sun
        sun_cx, sun_cy, sun_r = width // 2, 340, 155
        vd.ellipse([sun_cx - sun_r, sun_cy - sun_r, sun_cx + sun_r, sun_cy + sun_r], fill=(255, 86, 178))
        vd.chord([sun_cx - sun_r, sun_cy - sun_r, sun_cx + sun_r, sun_cy + sun_r], 180, 360, fill=(255, 186, 68))
        for sy in range(sun_cy + 18, sun_cy + sun_r, 18):
            vd.rectangle([sun_cx - sun_r, sy, sun_cx + sun_r, sy + 6], fill=spec.sky_mid)
        # Far skyscrapers with glowing neon windows
        for k in range(10):
            bx = (k * 170.0 - cam_x * 0.14) % 1700.0 - 160.0
            bw = 118 + (k % 3) * 26
            by = 230 + (k * 53) % 210
            vd.rectangle([bx, by, bx + bw, height], fill=(16, 10, 38), outline=(72, 32, 128), width=2)
            wcol = (0, 232, 255) if k % 3 == 0 else ((255, 72, 204) if k % 3 == 1 else (255, 212, 68))
            for wy in range(int(by) + 18, height - 180, 26):
                for wx in range(int(bx) + 16, int(bx + bw) - 18, 26):
                    if ((wx * 7 + wy * 3 + k) % 5) < 2:
                        vd.rectangle([wx, wy, wx + 12, wy + 12], fill=wcol)
        # Neon rain/speed streaks
        for i in range(18):
            rx = (i * 157.0 - cam_x * 0.55 - t_sec * 180.0) % (width + 60) - 30
            ry = (t_sec * 520.0 + i * 113.0) % height
            rc = (0, 236, 255) if i % 2 == 0 else (255, 72, 204)
            vd.line([(rx, ry), (rx - 14, ry + 34)], fill=rc, width=2)


def draw_arena_terrain(
    vd: ImageDraw.ImageDraw,
    spec: DerbyArenaSpec,
    course: Dict[str, Any],
    vis: List[Vec],
    vis_world: List[Vec],
    ox: float,
    oy_view: float,
    width: int,
    n_cars: int,
    lane_dy_fn,
    car_colors: Sequence[Color],
    t_sec: float,
) -> None:
    """Draws textured arena ground, strata, lane ribbons, boulders, kickers, and boost pads."""
    if len(vis) < 2:
        return
    key = spec.key
    top_lane = [(x, y + lane_dy_fn(n_cars - 1)) for x, y in vis]
    poly = top_lane + [(vis[-1][0], 2000), (vis[0][0], 2000)]
    vd.polygon(poly, fill=spec.terrain_fill)

    # Arena-specific subsurface strata / texture anchored to world x
    if key == "volcano_pass":
        first_wx = int(vis_world[0][0] // 260) * 260
        last_wx = int(vis_world[-1][0]) + 260
        for wx in range(first_wx, last_wx, 260):
            sx = wx + ox
            gy = terrain_y(course["terrain"], wx) + oy_view + lane_dy_fn(n_cars - 1)
            vd.line([(sx, gy + 18), (sx + 38, gy + 115), (sx - 18, gy + 230), (sx + 46, gy + 360)],
                    fill=(235, 78, 18), width=7)
            vd.line([(sx, gy + 18), (sx + 38, gy + 115), (sx - 18, gy + 230)],
                    fill=(255, 198, 66), width=2)
    elif key == "glacier_chute":
        for dy_s, col_s in ((70, (54, 128, 178)), (175, (24, 68, 114)), (300, (16, 48, 86))):
            vd.line([(x, y + dy_s) for x, y in top_lane], fill=col_s, width=18)
        first_wx = int(vis_world[0][0] // 240) * 240
        for wx in range(first_wx, int(vis_world[-1][0]) + 240, 240):
            sx = wx + ox
            gy = terrain_y(course["terrain"], wx) + oy_view + lane_dy_fn(n_cars - 1)
            vd.polygon([(sx, gy), (sx + 48, gy), (sx - 24, gy + 160), (sx - 60, gy + 140)], fill=(122, 212, 242))
    elif key == "scrapyard_run":
        # Steel hazard embankment band
        first_wx = int(vis_world[0][0] // 90) * 90
        for wx in range(first_wx, int(vis_world[-1][0]) + 90, 90):
            sx = wx + ox
            gy = terrain_y(course["terrain"], wx) + oy_view + lane_dy_fn(0) + 14
            stripe_col = (242, 186, 36) if (wx // 90) % 2 == 0 else (28, 24, 22)
            vd.polygon([(sx, gy), (sx + 48, gy + 10), (sx + 26, gy + 48), (sx - 22, gy + 38)], fill=stripe_col)
    elif key == "canyon_jumps":
        for dy_s, col_s, w_s in ((65, (168, 84, 48), 26), (145, (108, 44, 28), 32), (240, (206, 134, 78), 22)):
            vd.line([(x, y + dy_s) for x, y in top_lane], fill=col_s, width=w_s)
    else:  # neon_zipway
        # Subtle glowing vertical cyber grid girders beneath rooftop
        first_wx = int(vis_world[0][0] // 180) * 180
        for wx in range(first_wx, int(vis_world[-1][0]) + 180, 180):
            sx = wx + ox
            gy = terrain_y(course["terrain"], wx) + oy_view + lane_dy_fn(n_cars - 1)
            vd.line([(sx, gy), (sx, 2000)], fill=(48, 28, 96), width=3)
        vd.line([(x, y + 8) for x, y in top_lane], fill=(176, 38, 218), width=10)

    # Top glowing arena rim
    vd.line(top_lane, fill=spec.terrain_rim, width=9)
    vd.line([(x, y - 3) for x, y in top_lane], fill=spec.terrain_rim_hi, width=3)

    # 5 color-coded lane ribbons (back lanes first)
    for ci in reversed(range(n_cars)):
        dy = lane_dy_fn(ci)
        lane = [(x, y + dy) for x, y in vis]
        shadow = blend_rgb(spec.terrain_fill, (0, 0, 0), 0.35)
        vd.line([(x, y + 6) for x, y in lane], fill=shadow, width=8)
        vd.line(lane, fill=blend_rgb(car_colors[ci], spec.terrain_rim_hi, 0.18), width=5)

    # Volcano embedded boulders (drawn on every lane matching real collision radius)
    if course["boulders"]:
        for bx, br, sink in course["boulders"]:
            sx = bx + ox
            if -60 <= sx <= width + 60:
                base_gy = terrain_y(course["terrain"], bx) + oy_view + br * sink
                for ci in reversed(range(n_cars)):
                    cy = base_gy + lane_dy_fn(ci)
                    vd.ellipse([sx - br, cy - br, sx + br, cy + br],
                               fill=(68, 44, 42), outline=(248, 128, 44), width=3)
                    vd.arc([sx - br + 4, cy - br + 4, sx + br - 4, cy + br - 4],
                           start=200, end=330, fill=(255, 204, 112), width=3)

    # Canyon launch ramp chevron markers
    if course["kickers"]:
        for k0, k1, _kh in course["kickers"]:
            sx1 = k1 + ox
            if -180 <= sx1 <= width + 180:
                gy1 = terrain_y(course["terrain"], k1) + oy_view
                for ci in reversed(range(n_cars)):
                    dy = lane_dy_fn(ci)
                    for step in (0, 1, 2):
                        mx = k1 - 24 - step * 34
                        msx = mx + ox
                        mgy = terrain_y(course["terrain"], mx) + oy_view + dy
                        vd.line([(msx - 10, mgy - 10), (msx + 4, mgy - 2), (msx - 8, mgy + 8)],
                                fill=(255, 240, 120) if step == 0 else (255, 92, 56), width=4)
                # Little jump lip flag at topmost lane
                top_gy = gy1 + lane_dy_fn(n_cars - 1)
                vd.line([(sx1, top_gy), (sx1, top_gy - 42)], fill=TEXT_WHITE, width=3)
                vd.polygon([(sx1, top_gy - 42), (sx1 + 26, top_gy - 34), (sx1, top_gy - 26)], fill=(255, 204, 58))

    # Neon pulsing turbo boost pads
    if course["boost_pads"]:
        pulse = (t_sec * 6.0) % 3.0
        for p0, p1, _fx, _fy in course["boost_pads"]:
            if p1 + ox < -40 or p0 + ox > width + 40:
                continue
            for ci in reversed(range(n_cars)):
                dy = lane_dy_fn(ci)
                strip = [(px + ox, terrain_y(course["terrain"], px) + oy_view + dy - 2)
                         for px in range(int(p0), int(p1) + 1, 20)]
                if len(strip) >= 2:
                    vd.line(strip, fill=(255, 56, 208), width=12)
                    vd.line(strip, fill=(0, 248, 255), width=5)
                for c_idx in range(4):
                    cx_w = p0 + 24 + c_idx * 38
                    csx = cx_w + ox
                    csy = terrain_y(course["terrain"], cx_w) + oy_view + dy - 6
                    lit = abs(((pulse) - (c_idx % 3))) < 0.7
                    ccol = TEXT_WHITE if lit else (255, 236, 92)
                    vd.line([(csx - 8, csy - 9), (csx + 5, csy), (csx - 8, csy + 9)], fill=ccol, width=3)


def draw_crate(vd: ImageDraw.ImageDraw, cx: float, cy: float, angle: float, w: float, h: float, is_barrel: bool) -> None:
    """Draws a flying wooden crate or steel hazard barrel in Scrapyard Demolition."""
    hw, hh = w * 0.5, h * 0.5
    corners = [(cx + p[0], cy + p[1]) for p in (rotate_point(q, angle) for q in ((-hw, -hh), (hw, -hh), (hw, hh), (-hw, hh)))]
    if is_barrel:
        vd.polygon(corners, fill=(214, 62, 42), outline=(255, 218, 128), width=2)
        m1 = rotate_point((-hw, 0.0), angle)
        m2 = rotate_point((hw, 0.0), angle)
        vd.line([(cx + m1[0], cy + m1[1]), (cx + m2[0], cy + m2[1])], fill=(255, 212, 62), width=4)
    else:
        vd.polygon(corners, fill=(186, 126, 62), outline=(88, 52, 22), width=2)
        vd.line([corners[0], corners[2]], fill=(122, 76, 34), width=2)
        vd.line([corners[1], corners[3]], fill=(122, 76, 34), width=2)


def draw_derby_car(
    vd: ImageDraw.ImageDraw,
    name: str,
    label: str,
    col: Color,
    design: Dict[str, float],
    cx: float,
    cy: float,
    ca: float,
    wheels: Sequence[Tuple[float, float, float]],
    scale: float = 1.0,
) -> None:
    """Draws a distinct stylized silhouette for each of the 5 Derby cars."""
    hw = design["w"] * 0.5 * scale
    hh = design["h"] * 0.5 * scale
    light = blend_rgb(col, TEXT_WHITE, 0.42)
    dark = blend_rgb(col, (12, 14, 22), 0.45)

    def xf(pts: Sequence[Vec]) -> List[Vec]:
        return [(cx + r[0], cy + r[1]) for r in (rotate_point((x * scale, y * scale), ca) for x, y in pts)]

    w, h = design["w"] * 0.5, design["h"] * 0.5

    # Suspension struts connecting chassis to wheel centers (except Tank skirt)
    if name in ("Monster Truck", "Buggy"):
        for side, (wx, wy, _wa) in zip((-1.0, 1.0), wheels):
            ax, ay = rotate_point((side * design["ax"] * 0.72 * scale, hh * 0.45), ca)
            vd.line([(cx + ax, cy + ay), (wx, wy)], fill=(210, 218, 232), width=max(2, int(4 * scale)))

    if name == "Monster Truck":
        # Lifted pickup body with truck bed + chrome exhaust + rollbar
        body = [(-w, -h * 0.1), (-w * 0.25, -h * 0.1), (-w * 0.15, -h - 14),
                (w * 0.45, -h - 14), (w * 0.62, -h * 0.35), (w, -h * 0.2), (w, h), (-w, h)]
        vd.polygon(xf(body), fill=col, outline=TEXT_WHITE, width=2)
        win = [(-w * 0.08, -h - 10), (w * 0.40, -h - 10), (w * 0.52, -h * 0.25), (-w * 0.08, -h * 0.25)]
        vd.polygon(xf(win), fill=(192, 234, 255), outline=dark)
        vd.line(xf([(-w * 0.28, -h * 0.1), (-w * 0.52, -h - 12)]), fill=(230, 236, 244), width=max(2, int(4 * scale)))
        vd.line(xf([(-w * 0.22, -h * 0.1), (-w * 0.22, -h - 19)]), fill=(200, 208, 220), width=max(2, int(4 * scale)))

    elif name == "Racer":
        # Sleek wedge supercar/F1 nose + rear wing + teardrop canopy
        body = [(-w, -h * 0.8), (-w * 0.3, -h), (w * 0.35, -h * 0.85), (w, h * 0.15), (w, h), (-w, h)]
        vd.polygon(xf(body), fill=col, outline=TEXT_WHITE, width=2)
        canopy = [(-w * 0.22, -h * 0.9), (w * 0.24, -h * 0.85), (w * 0.06, -h - 15), (-w * 0.20, -h - 12)]
        vd.polygon(xf(canopy), fill=(196, 240, 255), outline=TEXT_WHITE)
        # Rear spoiler wing
        vd.line(xf([(-w * 0.86, -h * 0.8), (-w * 0.96, -h - 18)]), fill=TEXT_WHITE, width=max(2, int(3 * scale)))
        vd.line(xf([(-w * 1.08, -h - 18), (-w * 0.72, -h - 14)]), fill=light, width=max(3, int(5 * scale)))
        # White racing stripe
        vd.line(xf([(-w * 0.88, h * 0.2), (w * 0.86, h * 0.45)]), fill=TEXT_WHITE, width=max(2, int(3 * scale)))

    elif name == "Tank":
        # Heavy angled armored hull + domed turret + forward cannon
        hull = [(-w, 0), (-w * 0.82, -h), (w * 0.74, -h), (w, -h * 0.15), (w * 0.84, h), (-w * 0.86, h)]
        vd.polygon(xf(hull), fill=col, outline=TEXT_WHITE, width=2)
        turret = [(-w * 0.44, -h), (-w * 0.30, -h - 20), (w * 0.30, -h - 20), (w * 0.42, -h)]
        vd.polygon(xf(turret), fill=dark, outline=TEXT_WHITE, width=2)
        # Cannon barrel
        vd.line(xf([(w * 0.34, -h - 11), (w * 1.05, -h - 15)]), fill=(214, 224, 214), width=max(4, int(7 * scale)))
        # Armored track belt silhouette linking wheels
        if len(wheels) == 2:
            rr = design["r"] * scale
            (x0, y0, _), (x1, y1, _) = wheels[0], wheels[1]
            vd.line([(x0, y0 - rr * 0.82), (x1, y1 - rr * 0.82)], fill=(34, 38, 42), width=max(4, int(7 * scale)))
            vd.line([(x0, y0 + rr * 0.82), (x1, y1 + rr * 0.82)], fill=(34, 38, 42), width=max(4, int(7 * scale)))

    elif name == "Buggy":
        # Open desert dune-buggy with angled nose + tubular roll cage + rear engine
        body = [(-w, -h * 0.55), (w * 0.45, -h * 0.55), (w, h * 0.25), (w * 0.85, h), (-w * 0.9, h)]
        vd.polygon(xf(body), fill=col, outline=TEXT_WHITE, width=2)
        cage = xf([(-w * 0.52, -h * 0.55), (-w * 0.26, -h - 19), (w * 0.28, -h - 19), (w * 0.56, -h * 0.35)])
        vd.line(cage, fill=TEXT_WHITE, width=max(2, int(4 * scale)))
        vd.line(xf([(0.0, -h * 0.55), (0.0, -h - 19)]), fill=TEXT_WHITE, width=max(2, int(3 * scale)))
        # Exposed rear engine block
        vd.polygon(xf([(-w * 0.92, -h * 0.55), (-w * 0.58, -h * 0.55), (-w * 0.62, -h - 10), (-w * 0.90, -h - 10)]),
                   fill=(176, 184, 198), outline=dark)

    else:  # Mini
        # Compact boxy hot-hatch with crisp white roof cap & round headlight
        body = [(-w, -h * 0.25), (-w * 0.78, -h - 16), (w * 0.32, -h - 16),
                (w * 0.56, -h * 0.3), (w, -h * 0.12), (w, h), (-w, h)]
        vd.polygon(xf(body), fill=col, outline=TEXT_WHITE, width=2)
        vd.line(xf([(-w * 0.76, -h - 15), (w * 0.30, -h - 15)]), fill=TEXT_WHITE, width=max(3, int(5 * scale)))
        win = [(-w * 0.60, -h - 11), (w * 0.24, -h - 11), (w * 0.42, -h * 0.22), (-w * 0.60, -h * 0.22)]
        vd.polygon(xf(win), fill=(210, 240, 255), outline=dark)
        hx, hy = xf([(w * 0.92, h * 0.18)])[0]
        hr = max(3, int(5 * scale))
        vd.ellipse([hx - hr, hy - hr, hx + hr, hy + hr], fill=(255, 246, 168))

    # Wheels (knobby outline + crisp rotating spoke)
    rr = design["r"] * scale
    for wx, wy, wa in wheels:
        vd.ellipse([wx - rr, wy - rr, wx + rr, wy + rr], fill=(26, 28, 34), outline=col, width=max(2, int(4 * scale)))
        hub = rr * 0.44
        vd.ellipse([wx - hub, wy - hub, wx + hub, wy + hub], fill=(72, 76, 90), outline=TEXT_WHITE, width=1)
        for off in (0.0, math.pi * 0.5):
            a = wa + off
            vd.line([(wx - math.cos(a) * rr * 0.78, wy - math.sin(a) * rr * 0.78),
                     (wx + math.cos(a) * rr * 0.78, wy + math.sin(a) * rr * 0.78)],
                    fill=TEXT_WHITE, width=max(1, int(2 * scale)))

    # High-contrast centered letter badge
    br = max(9, int(14 * scale))
    vd.ellipse([cx - br, cy - br, cx + br, cy + br], fill=(12, 14, 22), outline=TEXT_WHITE, width=2)
    fnt = get_font(max(14, int(21 * scale)), bold=True)
    bb = vd.textbbox((0, 0), label, font=fnt)
    draw_centered_text(vd, label, int(cx), int(cy - (bb[3] - bb[1]) / 2 - bb[1]), fnt, fill=TEXT_WHITE)
