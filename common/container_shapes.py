"""
Call It Arena — 12 Iconic Everyday 3D Glass Object Containers (`common/container_shapes.py`).

Instantly recognizable everyday glass vessels with bespoke 3D studio hardware,
optical specular glass sheen, live outward overpressure bulging, contour-hugging
spiderweb cracks, and glass shard shatter:

  Exact-Circle Interior Everyday Objects (compatible with rim-mounted circular crushers):
    1. `snow_globe`       — Collector Crystal Snow Globe on turned ebony & brass base
    2. `glass_bauble`     — Hand-Blown Glass Ornament with fluted gold crown & wire loop
    3. `pocket_watch`     — Vintage Crystal Pocket Watch with gold bezel, crown & bow
    4. `magnifying_glass` — Brass-Rimmed Magnifying Glass with turned rosewood handle

  Shaped Everyday Glass Objects (compatible with industrial presses, rollers & jaws):
    5. `mason_jar`        — Classic Glass Mason Jar with ribbed brushed-steel screw lid
    6. `light_bulb`       — Hanging Edison Light Bulb with ribbed brass E27 screw socket
    7. `potion_flask`     — Round-Bottom Lab Flask with flared lip & textured cork stopper
    8. `milk_bottle`      — Vintage Glass Milk Bottle with crimped red-and-silver foil cap
    9. `perfume_bottle`   — Luxury Faceted Crystal Perfume Flacon with gold atomizer cap
   10. `bell_jar`         — Museum Glass Bell Jar Cloche with crystal finial & walnut base
   11. `honey_jar`        — Faceted Hexagonal Glass Honey Jar with brushed-gold lug lid
   12. `fishbowl`         — Wide Crystal Glass Fishbowl with weighted base & flared lip

Every shape guarantees:
- Exact Shoelace interior area calculation (for exact 100%-full zero-empty-space detection).
- Seamless 40px-thick outward-offset Pymunk backing seal (`escaped == 0` before burst).
- Fast O(1) inscribed-circle containment + pre-baked static glass image caching for 4x speed!
"""

import math
import random
from typing import Dict, List, Tuple

import pymunk
import skia

from .ball_race_gfx import Color, draw_brushed_steel_path, make_skia_surface, skia_color
from .branding import VIDEO_HEIGHT, VIDEO_WIDTH
from .stress_physics import CAT_BALL, CAT_WALL, StressBall, WALL_CTYPE

Point = Tuple[float, float]

CIRCULAR_EVERYDAY_SHAPES: List[str] = [
    "snow_globe",
    "glass_bauble",
    "pocket_watch",
    "magnifying_glass",
]

SHAPED_EVERYDAY_SHAPES: List[str] = [
    "mason_jar",
    "light_bulb",
    "potion_flask",
    "milk_bottle",
    "perfume_bottle",
    "bell_jar",
    "honey_jar",
    "fishbowl",
    "crystal_vase",
    "glass_bowl",
    "candy_jar",
    "coffee_pot",
    "glass_teapot",
    "lantern_jar",
]

CONTAINER_SHAPES: List[str] = CIRCULAR_EVERYDAY_SHAPES + SHAPED_EVERYDAY_SHAPES

SHAPE_LABELS: Dict[str, str] = {
    "snow_globe": "Snow Globe",
    "glass_bauble": "Glass Ornament",
    "pocket_watch": "Pocket Watch",
    "magnifying_glass": "Magnifying Glass",
    "mason_jar": "Mason Jar",
    "light_bulb": "Light Bulb",
    "potion_flask": "Lab Flask",
    "milk_bottle": "Milk Bottle",
    "perfume_bottle": "Perfume Bottle",
    "bell_jar": "Bell Jar",
    "honey_jar": "Honey Jar",
    "fishbowl": "Glass Fishbowl",
    "crystal_vase": "Crystal Vase",
    "glass_bowl": "Glass Bowl",
    "candy_jar": "Candy Jar",
    "coffee_pot": "Coffee Carafe",
    "glass_teapot": "Glass Teapot",
    "lantern_jar": "Glass Lantern",
}

_SHAPE_ALIASES: Dict[str, str] = {
    "circle": "snow_globe",
    "hexagon": "honey_jar",
    "rounded_square": "perfume_bottle",
    "octagon": "honey_jar",
    "diamond": "potion_flask",
}


def resolve_shape_key(shape_key: str) -> str:
    return _SHAPE_ALIASES.get(shape_key, shape_key if shape_key in SHAPE_LABELS else "mason_jar")


def _sample_symmetric_profile(right_profile: List[Tuple[float, float]]) -> List[Point]:
    """
    Converts a top-to-bottom right-half profile `[(x >= 0, y), ...]` into a smooth,
    strictly screen-CW closed contour `[(x, y), ...]`.
    """
    pts: List[Point] = []
    # Top flat lid/neck closure (left -> right)
    tx0, ty0 = right_profile[0]
    if tx0 > 4.0:
        for k in range(7):
            u = k / 7.0
            pts.append((-tx0 + 2.0 * tx0 * u, ty0))
    # Right side (top -> bottom)
    pts.extend(right_profile)
    # Bottom flat base closure (right -> left)
    bx0, by0 = right_profile[-1]
    if bx0 > 4.0:
        for k in range(1, 8):
            u = k / 8.0
            pts.append((bx0 - 2.0 * bx0 * u, by0))
    # Left side (bottom -> top, mirrored)
    for x, y in reversed(right_profile[1:-1]):
        pts.append((-x, y))
    return pts


def _mason_jar_contour(r: float) -> List[Point]:
    """Iconic Mason Jar: flat bottom, vertical body, smooth curved shoulder, wide screw neck."""
    hw = r * 0.88
    nk = r * 0.54
    top_y = -r * 0.94
    sh_y = -r * 0.62
    bot_y = r * 0.94
    cr = r * 0.22
    right: List[Point] = []
    for k in range(13):
        t = k / 12.0
        ease = 0.5 - 0.5 * math.cos(t * math.pi)
        right.append((nk + (hw - nk) * ease, top_y + (sh_y - top_y) * t))
    for k in range(1, 11):
        t = k / 10.0
        right.append((hw, sh_y + (bot_y - cr - sh_y) * t))
    for k in range(1, 11):
        ang = (k / 10.0) * (math.pi * 0.5)
        right.append((hw - cr + math.cos(ang) * cr, bot_y - cr + math.sin(ang) * cr))
    return _sample_symmetric_profile(right)


def _light_bulb_contour(r: float) -> List[Point]:
    """Iconic Hanging Edison Light Bulb: brass screw collar at top flaring smoothly into a round lower globe."""
    nk = r * 0.34
    top_y = -r * 0.92
    globe_cy = r * 0.14
    globe_r = r * 0.84
    # Tangent transition angle on upper hemisphere of bulb globe
    join_ang = -math.radians(52.0)
    jx = math.cos(join_ang) * globe_r
    jy = globe_cy + math.sin(join_ang) * globe_r

    right: List[Point] = []
    # Smooth S-flare neck from brass socket down to round globe tangent
    for k in range(14):
        t = k / 13.0
        # Cubic ease-in-out for classic incandescent pear neck
        ease = t * t * (3.0 - 2.0 * t)
        x = nk + (jx - nk) * ease
        y = top_y + (jy - top_y) * t
        right.append((x, y))
    # Round crystal bulb globe down to bottom pole
    for k in range(1, 30):
        ang = join_ang + (math.pi * 0.5 - join_ang) * (k / 29.0)
        right.append((math.cos(ang) * globe_r, globe_cy + math.sin(ang) * globe_r))
    return _sample_symmetric_profile(right)


def _potion_flask_contour(r: float) -> List[Point]:
    """Iconic Round-Bottom Chemistry / Alchemy Lab Flask with slender neck & generous spherical bulb."""
    nk = r * 0.25
    top_y = -r * 0.94
    neck_bot_y = -r * 0.56
    globe_cy = r * 0.14
    globe_r = r * 0.86
    join_ang = -math.radians(58.0)
    jx = math.cos(join_ang) * globe_r
    jy = globe_cy + math.sin(join_ang) * globe_r

    right: List[Point] = []
    # Straight glass neck down to shoulder curve
    for k in range(6):
        t = k / 5.0
        right.append((nk, top_y + (neck_bot_y - top_y) * t))
    # Smooth concave shoulder sweep into spherical belly
    for k in range(1, 10):
        t = k / 9.0
        ease = t * t
        right.append((nk + (jx - nk) * ease, neck_bot_y + (jy - neck_bot_y) * t))
    # Spherical round-bottom lab flask belly (slight flat resting dimple at very bottom)
    for k in range(1, 28):
        ang = join_ang + (math.pi * 0.45 - join_ang) * (k / 27.0)
        right.append((math.cos(ang) * globe_r, globe_cy + math.sin(ang) * globe_r))
    return _sample_symmetric_profile(right)


def _milk_bottle_contour(r: float) -> List[Point]:
    """Classic Vintage Glass Milk Bottle: gently tapered tall body, graceful bottle shoulder, short neck."""
    nk = r * 0.36
    hw_top = r * 0.82
    hw_bot = r * 0.86
    top_y = -r * 0.94
    nk_y = -r * 0.72
    sh_y = -r * 0.30
    bot_y = r * 0.94
    cr = r * 0.16

    right: List[Point] = []
    for k in range(5):
        t = k / 4.0
        right.append((nk, top_y + (nk_y - top_y) * t))
    for k in range(1, 14):
        t = k / 13.0
        ease = 0.5 - 0.5 * math.cos(t * math.pi)
        right.append((nk + (hw_top - nk) * ease, nk_y + (sh_y - nk_y) * t))
    for k in range(1, 12):
        t = k / 11.0
        right.append((hw_top + (hw_bot - hw_top) * t, sh_y + (bot_y - cr - sh_y) * t))
    for k in range(1, 9):
        ang = (k / 8.0) * (math.pi * 0.5)
        right.append((hw_bot - cr + math.cos(ang) * cr, bot_y - cr + math.sin(ang) * cr))
    return _sample_symmetric_profile(right)


def _perfume_bottle_contour(r: float) -> List[Point]:
    """Luxury Faceted Crystal Perfume Flacon: beveled shoulders, wide architectural body, thick base."""
    nk = r * 0.30
    hw = r * 0.90
    top_y = -r * 0.84
    col_y = -r * 0.68
    sh_y = -r * 0.44
    bot_y = r * 0.92
    cr = r * 0.14

    right: List[Point] = []
    for k in range(4):
        t = k / 3.0
        right.append((nk, top_y + (col_y - top_y) * t))
    # Crisp luxury beveled crystal shoulder
    for k in range(1, 9):
        t = k / 8.0
        right.append((nk + (hw - nk) * (t ** 0.82), col_y + (sh_y - col_y) * t))
    # Straight faceted crystal sides
    for k in range(1, 12):
        t = k / 11.0
        right.append((hw, sh_y + (bot_y - cr - sh_y) * t))
    # Clean chamfered bottom corner
    for k in range(1, 7):
        ang = (k / 6.0) * (math.pi * 0.5)
        right.append((hw - cr + math.cos(ang) * cr, bot_y - cr + math.sin(ang) * cr))
    return _sample_symmetric_profile(right)


def _bell_jar_contour(r: float) -> List[Point]:
    """Museum Glass Bell Jar Cloche: semicircular crystal dome top + straight vertical walls to flat base."""
    hw = r * 0.88
    dome_cy = -r * 0.04
    bot_y = r * 0.92

    right: List[Point] = []
    # Semicircular glass arch from apex (0, dome_cy - hw) down to side (hw, dome_cy)
    for k in range(22):
        ang = -math.pi * 0.5 + (k / 21.0) * (math.pi * 0.5)
        right.append((math.cos(ang) * hw, dome_cy + math.sin(ang) * hw))
    # Straight vertical glass walls down to wooden pedestal seal
    for k in range(1, 14):
        t = k / 13.0
        right.append((hw, dome_cy + (bot_y - dome_cy) * t))
    return _sample_symmetric_profile(right)


def _honey_jar_contour(r: float) -> List[Point]:
    """Iconic 6-Sided Faceted Glass Honey / Jam Jar with flat lid neck & faceted walls."""
    nk = r * 0.56
    hw = r * 0.96
    top_y = -r * 0.90
    mid_top_y = -r * 0.56
    mid_bot_y = r * 0.52
    bot_y = r * 0.92
    bw = r * 0.68

    right: List[Point] = []
    for k in range(7):
        t = k / 6.0
        right.append((nk + (hw - nk) * t, top_y + (mid_top_y - top_y) * t))
    for k in range(1, 11):
        t = k / 10.0
        right.append((hw, mid_top_y + (mid_bot_y - mid_top_y) * t))
    for k in range(1, 8):
        t = k / 7.0
        right.append((hw + (bw - hw) * t, mid_bot_y + (bot_y - mid_bot_y) * t))
    return _sample_symmetric_profile(right)


def _fishbowl_contour(r: float) -> List[Point]:
    """Classic Wide Glass Fishbowl: generous squat crystal sphere with flat weighted bottom & flared top lip."""
    rim_x = r * 0.62
    nk_x = r * 0.56
    top_y = -r * 0.86
    nk_y = -r * 0.72
    bowl_rx = r * 0.98
    bowl_ry = r * 0.86
    bowl_cy = r * 0.08
    # Angle where bowl ellipse meets neck & flat bottom
    a_top = -math.radians(56.0)
    a_bot = math.radians(56.0)

    right: List[Point] = []
    # Flared rolled glass rim -> neck dip
    for k in range(5):
        t = k / 4.0
        right.append((rim_x + (nk_x - rim_x) * t, top_y + (nk_y - top_y) * t))
    # Smooth sweep into wide crystal fishbowl belly
    tx = math.cos(a_top) * bowl_rx
    ty = bowl_cy + math.sin(a_top) * bowl_ry
    for k in range(1, 6):
        t = k / 5.0
        right.append((nk_x + (tx - nk_x) * t, nk_y + (ty - nk_y) * t))
    for k in range(1, 26):
        ang = a_top + (a_bot - a_top) * (k / 25.0)
        right.append((math.cos(ang) * bowl_rx, bowl_cy + math.sin(ang) * bowl_ry))
    return _sample_symmetric_profile(right)


def _crystal_vase_contour(r: float) -> List[Point]:
    """Graceful Closed Crystal Flower Vase: flared lip, cinched neck, lush wide curved belly, weighted base."""
    lip_x = r * 0.48
    nk_x = r * 0.34
    belly_x = r * 0.92
    foot_x = r * 0.64
    top_y = -r * 0.94
    nk_y = -r * 0.62
    belly_y = r * 0.14
    bot_y = r * 0.94

    right: List[Point] = []
    # Flared rim -> pinched vase neck
    for k in range(8):
        t = k / 7.0
        ease = 0.5 - 0.5 * math.cos(t * math.pi)
        right.append((lip_x + (nk_x - lip_x) * ease, top_y + (nk_y - top_y) * t))
    # Pinched neck -> lush round vase shoulder & belly
    for k in range(1, 16):
        t = k / 15.0
        ease = 0.5 - 0.5 * math.cos(t * math.pi)
        right.append((nk_x + (belly_x - nk_x) * ease, nk_y + (belly_y - nk_y) * t))
    # Belly curving gracefully down into weighted crystal base
    for k in range(1, 16):
        t = k / 15.0
        ease = math.sin(t * math.pi * 0.5) ** 1.35
        right.append((belly_x + (foot_x - belly_x) * ease, belly_y + (bot_y - belly_y) * t))
    return _sample_symmetric_profile(right)


def _glass_bowl_contour(r: float) -> List[Point]:
    """Classic Lidded Crystal Mixing / Serving Bowl: wide domed lid top + generous deep curved bowl."""
    rim_x = r * 0.98
    rim_y = -r * 0.42
    lid_top_y = -r * 0.88
    bot_y = r * 0.90
    base_x = r * 0.58

    right: List[Point] = []
    # Smooth arched glass dome lid from center apex down to wide bowl rim
    for k in range(16):
        t = k / 15.0
        ang = -math.pi * 0.5 + t * (math.pi * 0.5)
        right.append((math.sin(t * math.pi * 0.5) * rim_x, lid_top_y + (rim_y - lid_top_y) * (1.0 - math.cos(t * math.pi * 0.5))))
    # Deep sweeping crystal bowl curve down to flat rested foot
    for k in range(1, 22):
        t = k / 21.0
        x = base_x + (rim_x - base_x) * (math.cos(t * math.pi * 0.5) ** 0.72)
        y = rim_y + (bot_y - rim_y) * (math.sin(t * math.pi * 0.5) ** 0.88)
        right.append((x, y))
    return _sample_symmetric_profile(right)


def _candy_jar_contour(r: float) -> List[Point]:
    """Apothecary Glass Candy / Cookie Jar: scalloped wide dome lid + generous bulbous glass jar body."""
    nk_x = r * 0.62
    belly_x = r * 0.94
    base_x = r * 0.68
    top_y = -r * 0.86
    nk_y = -r * 0.58
    bot_y = r * 0.88

    right: List[Point] = []
    # Arched glass dome lid into cinched collar neck
    for k in range(9):
        t = k / 8.0
        right.append((nk_x * math.sin(t * math.pi * 0.5), top_y + (nk_y - top_y) * (t ** 1.4)))
    # Bulbous curved apothecary belly
    for k in range(1, 24):
        t = k / 23.0
        bulge_k = math.sin(t * math.pi)
        x = nk_x + (base_x - nk_x) * t + (belly_x - (nk_x + (base_x - nk_x) * t)) * (bulge_k ** 0.78)
        y = nk_y + (bot_y - nk_y) * t
        right.append((x, y))
    return _sample_symmetric_profile(right)


def _coffee_pot_contour(r: float) -> List[Point]:
    """Borosilicate Glass Coffee Carafe: clean tapered conical-bell carafe with flat warming base."""
    nk_x = r * 0.56
    base_x = r * 0.90
    top_y = -r * 0.88
    nk_y = -r * 0.56
    bot_y = r * 0.92
    cr = r * 0.22

    right: List[Point] = []
    for k in range(6):
        t = k / 5.0
        right.append((nk_x, top_y + (nk_y - top_y) * t))
    # Graceful outward flare down to coffee pot belly
    for k in range(1, 16):
        t = k / 15.0
        ease = 0.5 - 0.5 * math.cos(t * math.pi)
        right.append((nk_x + (base_x - nk_x) * ease, nk_y + (bot_y - cr - nk_y) * t))
    # Rounded bottom glass corner to flat warming plate base
    for k in range(1, 10):
        ang = (k / 9.0) * (math.pi * 0.5)
        right.append((base_x - cr + math.cos(ang) * cr, bot_y - cr + math.sin(ang) * cr))
    return _sample_symmetric_profile(right)


def _glass_teapot_contour(r: float) -> List[Point]:
    """Iconic Round Borosilicate Glass Teapot: wide spherical body, flat base, fitted top lid opening."""
    lid_x = r * 0.54
    top_y = -r * 0.80
    bowl_rx = r * 0.96
    bowl_ry = r * 0.86
    bowl_cy = r * 0.08
    a_top = -math.radians(56.0)
    a_bot = math.radians(58.0)

    right: List[Point] = []
    tx = math.cos(a_top) * bowl_rx
    ty = bowl_cy + math.sin(a_top) * bowl_ry
    for k in range(6):
        t = k / 5.0
        right.append((lid_x + (tx - lid_x) * t, top_y + (ty - top_y) * t))
    for k in range(1, 28):
        ang = a_top + (a_bot - a_top) * (k / 27.0)
        right.append((math.cos(ang) * bowl_rx, bowl_cy + math.sin(ang) * bowl_ry))
    return _sample_symmetric_profile(right)


def _lantern_jar_contour(r: float) -> List[Point]:
    """Vintage Hurricane Glass Storm Lantern: bulging crystal chimney capped top & bottom with brass rings."""
    cap_x = r * 0.58
    belly_x = r * 0.96
    top_y = -r * 0.88
    bot_y = r * 0.88

    right: List[Point] = []
    for k in range(32):
        t = k / 31.0
        bulge_k = math.sin(t * math.pi)
        x = cap_x + (belly_x - cap_x) * (bulge_k ** 0.85)
        y = top_y + (bot_y - top_y) * t
        right.append((x, y))
    return _sample_symmetric_profile(right)


def get_container_contour(shape_key: str, cx: float, cy: float, radius: float) -> List[Point]:
    """Returns a smooth closed contour polygon `[(x, y), ...]` in world coordinates (screen CW order)."""
    key = resolve_shape_key(shape_key)
    if key == "mason_jar":
        local = _mason_jar_contour(radius)
    elif key == "light_bulb":
        local = _light_bulb_contour(radius)
    elif key == "potion_flask":
        local = _potion_flask_contour(radius)
    elif key == "milk_bottle":
        local = _milk_bottle_contour(radius)
    elif key == "perfume_bottle":
        local = _perfume_bottle_contour(radius)
    elif key == "bell_jar":
        local = _bell_jar_contour(radius)
    elif key == "honey_jar":
        local = _honey_jar_contour(radius)
    elif key == "fishbowl":
        local = _fishbowl_contour(radius)
    elif key == "crystal_vase":
        local = _crystal_vase_contour(radius)
    elif key == "glass_bowl":
        local = _glass_bowl_contour(radius)
    elif key == "candy_jar":
        local = _candy_jar_contour(radius)
    elif key == "coffee_pot":
        local = _coffee_pot_contour(radius)
    elif key == "glass_teapot":
        local = _glass_teapot_contour(radius)
    elif key == "lantern_jar":
        local = _lantern_jar_contour(radius)
    else:  # Exact circular everyday glass objects: snow_globe, glass_bauble, pocket_watch, magnifying_glass
        n = 96
        local = [(math.cos(2.0 * math.pi * i / n) * radius, math.sin(2.0 * math.pi * i / n) * radius) for i in range(n)]

    # Enforce strictly positive signed area (screen CW -> outward normal is (dy, -dx))
    area2 = sum(
        local[i][0] * local[(i + 1) % len(local)][1] - local[(i + 1) % len(local)][0] * local[i][1]
        for i in range(len(local))
    )
    if area2 < 0:
        local = list(reversed(local))
    return [(cx + x, cy + y) for x, y in local]


def polygon_area(pts: List[Point]) -> float:
    n = len(pts)
    return 0.5 * abs(sum(pts[i][0] * pts[(i + 1) % n][1] - pts[(i + 1) % n][0] * pts[i][1] for i in range(n)))


def point_inside_contour(x: float, y: float, pts: List[Point], margin: float = 0.0) -> bool:
    """Fast ray-cast + edge-clearance test for arbitrary closed contours."""
    inside = False
    n = len(pts)
    min_d2 = 1e18
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        if ((y1 > y) != (y2 > y)) and (x < (x2 - x1) * (y - y1) / (y2 - y1 + 1e-12) + x1):
            inside = not inside
        if margin > 0.0:
            dx, dy = x2 - x1, y2 - y1
            l2 = dx * dx + dy * dy + 1e-9
            t = max(0.0, min(1.0, ((x - x1) * dx + (y - y1) * dy) / l2))
            px, py = x1 + t * dx, y1 + t * dy
            d2 = (x - px) ** 2 + (y - py) ** 2
            if d2 < min_d2:
                min_d2 = d2
    if not inside:
        return False
    return (min_d2 >= margin * margin) if margin > 0.0 else True


def build_container_wall(
    space: pymunk.Space,
    contour: List[Point],
    thickness: float = 40.0,
    elasticity: float = 0.66,
    friction: float = 0.18,
) -> List[pymunk.Segment]:
    """Builds a seamless 40px-thick outward-offset Pymunk wall whose INNER face sits along `contour`."""
    n = len(contour)
    shapes: List[pymunk.Segment] = []
    for i in range(n):
        p1 = contour[i]
        p2 = contour[(i + 1) % n]
        dx, dy = p2[0] - p1[0], p2[1] - p1[1]
        seg_l = math.hypot(dx, dy)
        if seg_l < 1.0:
            continue
        nx, ny = dy / seg_l, -dx / seg_l
        a = (p1[0] + nx * thickness, p1[1] + ny * thickness)
        b = (p2[0] + nx * thickness, p2[1] + ny * thickness)
        seg = pymunk.Segment(space.static_body, a, b, thickness)
        seg.elasticity = elasticity
        seg.friction = friction
        seg.collision_type = WALL_CTYPE
        seg.filter = pymunk.ShapeFilter(categories=CAT_WALL, mask=CAT_BALL)
        space.add(seg)
        shapes.append(seg)
    return shapes


_SCANLINE_CACHE: Dict[int, Tuple[float, float, float, float, List[Tuple[float, float]]]] = {}


def _get_scanline_bounds(contour: List[Point]) -> Tuple[float, float, float, float, List[Tuple[float, float]]]:
    """
    Precomputes an O(1) per-1px-Y-row exact `[x_lo, x_hi]` span lookup table
    for any closed contour (works at full O(1) speed even for balls resting right on
    the floor or walls of narrow-necked bulbs & flasks!).
    """
    key = id(contour)
    cached = _SCANLINE_CACHE.get(key)
    if cached is not None:
        return cached

    xs = [p[0] for p in contour]
    ys = [p[1] for p in contour]
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    n = len(contour)
    rows = int(max_y - min_y) + 2
    spans: List[Tuple[float, float]] = []
    for ri in range(rows):
        y = min_y + ri + 0.5
        x_hits: List[float] = []
        for i in range(n):
            x1, y1 = contour[i]
            x2, y2 = contour[(i + 1) % n]
            if (y1 > y) != (y2 > y):
                x_hits.append(x1 + (x2 - x1) * (y - y1) / (y2 - y1 + 1e-12))
        if len(x_hits) == 2:
            x_lo, x_hi = (x_hits[0], x_hits[1]) if x_hits[0] < x_hits[1] else (x_hits[1], x_hits[0])
            spans.append((x_lo, x_hi))
        else:
            spans.append((1e9, -1e9))
    res = (min_x, max_x, min_y, max_y, spans)
    if len(_SCANLINE_CACHE) > 64:
        _SCANLINE_CACHE.clear()
    _SCANLINE_CACHE[key] = res
    return res


def enforce_container_containment(
    balls: List[StressBall],
    contour: List[Point],
    cx: float,
    cy: float,
    outer_pad: float = 28.0,
) -> int:
    """Guarantees ZERO marbles ever escape any container shape before burst, with O(1) scanline fast-path."""
    escaped = 0
    min_x, max_x, min_y, max_y, spans = _get_scanline_bounds(contour)
    n_rows = len(spans)

    for b in balls:
        bx, by = float(b.body.position.x), float(b.body.position.y)
        r_chk = b.radius - 3.5
        if min_y + r_chk <= by <= max_y - r_chk:
            ri = int(by - min_y)
            if 0 <= ri < n_rows:
                x_lo, x_hi = spans[ri]
                if x_lo + r_chk <= bx <= x_hi - r_chk:
                    continue
        if point_inside_contour(bx, by, contour, margin=max(0.0, b.radius - 2.5)):
            continue
        if not (min_x - outer_pad <= bx <= max_x + outer_pad and min_y - outer_pad <= by <= max_y + outer_pad):
            escaped += 1
        elif not point_inside_contour(bx, by, contour, margin=0.0):
            dx_c, dy_c = bx - cx, by - cy
            dist_c = max(1.0, math.hypot(dx_c, dy_c))
            step = 10.0
            nx_in, ny_in = -dx_c / dist_c, -dy_c / dist_c
            tx, ty = bx, by
            pulled = 0.0
            for _ in range(18):
                tx += nx_in * step
                ty += ny_in * step
                pulled += step
                if point_inside_contour(tx, ty, contour, margin=b.radius + 1.0):
                    break
            if pulled > outer_pad + 6.0:
                escaped += 1
            b.body.position = (tx, ty)
            vn = float(b.body.velocity.x) * (-nx_in) + float(b.body.velocity.y) * (-ny_in)
            if vn > 0.0:
                b.body.velocity = (
                    float(b.body.velocity.x) + 1.45 * vn * nx_in,
                    float(b.body.velocity.y) + 1.45 * vn * ny_in,
                )
    return escaped


def contour_to_path(pts: List[Point], cx: float = 0.0, cy: float = 0.0, bulge: float = 0.0) -> skia.Path:
    """Converts contour vertices into a closed Skia path, optionally bowing outward under overpressure."""
    path = skia.Path()
    if bulge > 1e-4:
        scale = 1.0 + bulge
        path.addPoly([(cx + (x - cx) * scale, cy + (y - cy) * scale) for x, y in pts], True)
    else:
        path.addPoly(pts, True)
    return path


def offset_contour(pts: List[Point], delta: float) -> List[Point]:
    """Offsets a screen-CW closed contour outward by `delta` pixels along averaged vertex normals."""
    n = len(pts)
    out: List[Point] = []
    for i in range(n):
        p0 = pts[(i - 1) % n]
        p1 = pts[i]
        p2 = pts[(i + 1) % n]
        d1x, d1y = p1[0] - p0[0], p1[1] - p0[1]
        d2x, d2y = p2[0] - p1[0], p2[1] - p1[1]
        l1, l2 = max(1e-5, math.hypot(d1x, d1y)), max(1e-5, math.hypot(d2x, d2y))
        n1x, n1y = d1y / l1, -d1x / l1
        n2x, n2y = d2y / l2, -d2x / l2
        nx, ny = n1x + n2x, n1y + n2y
        nl = max(1e-5, math.hypot(nx, ny))
        out.append((p1[0] + (nx / nl) * delta, p1[1] + (ny / nl) * delta))
    return out


def _draw_everyday_hardware(
    canvas: skia.Canvas,
    shape_key: str,
    cx: float,
    cy: float,
    radius: float,
    thickness: float,
    bulge: float,
    core_rgb: Color,
    glow_rgb: Color,
) -> None:
    """Draws iconic 3D studio hardware (lids, brass sockets, corks, pedestals, handles) for each glass object."""
    s = 1.0 + bulge
    r = radius * s

    if shape_key == "mason_jar":
        nk = r * 0.60
        lid_y = cy - r * 0.94 - 30.0
        lid_h = 44.0
        # Embossed glass neck collar ring right below lid
        collar = skia.Path()
        collar.addRRect(skia.RRect.MakeRectXY(skia.Rect.MakeLTRB(cx - nk * 0.94, lid_y + lid_h - 4.0, cx + nk * 0.94, lid_y + lid_h + 14.0), 6.0, 6.0))
        canvas.drawPath(collar, skia.Paint(AntiAlias=True, Color=skia_color(core_rgb, 110)))
        # 3D Ribbed Brushed-Steel Mason Screw Lid
        lid_path = skia.Path()
        lid_path.addRRect(skia.RRect.MakeRectXY(skia.Rect.MakeLTRB(cx - nk, lid_y, cx + nk, lid_y + lid_h), 10.0, 10.0))
        draw_brushed_steel_path(canvas, lid_path, (cx - nk, lid_y), (cx + nk, lid_y + lid_h), (176, 188, 212), (248, 252, 255), (56, 68, 92), stroke_w=2.4)
        for ry in (lid_y + 13.0, lid_y + 27.0):
            canvas.drawLine(cx - nk + 14.0, ry, cx + nk - 14.0, ry, skia.Paint(AntiAlias=True, StrokeWidth=2.2, Color=skia_color((42, 52, 74), 175)))
        # Subtle vertical knurling ticks on lid edge
        for kx in range(-7, 8):
            x_t = cx + kx * (nk * 0.12)
            canvas.drawLine(x_t, lid_y + 4.0, x_t, lid_y + lid_h - 4.0, skia.Paint(AntiAlias=True, StrokeWidth=1.4, Color=skia_color((255, 255, 255), 55)))

    elif shape_key == "light_bulb":
        # Hanging Edison Bulb: braided ceiling wire + dark insulator + 3D ribbed brass E27 screw socket!
        nk = r * 0.37
        sock_bot = cy - r * 0.92 + 6.0
        sock_top = sock_bot - 92.0
        # Braided pendant cord rising up cleanly
        canvas.drawLine(cx, sock_top - 42.0, cx, sock_top - 12.0, skia.Paint(AntiAlias=True, StrokeWidth=9.0, StrokeCap=skia.Paint.kRound_Cap, Color=skia_color((36, 34, 42), 240)))
        # Dark bakelite insulator cap
        ins = skia.Path()
        ins.addPoly([(cx - nk * 0.56, sock_top - 18.0), (cx + nk * 0.56, sock_top - 18.0), (cx + nk * 0.84, sock_top + 6.0), (cx - nk * 0.84, sock_top + 6.0)], True)
        draw_brushed_steel_path(canvas, ins, (cx - nk, sock_top - 18.0), (cx + nk, sock_top + 6.0), (42, 44, 56), (92, 96, 118), (14, 16, 22), stroke_w=2.0)
        # Main 3D Brushed-Brass E27 Screw Socket Body
        sock = skia.Path()
        sock.addRRect(skia.RRect.MakeRectXY(skia.Rect.MakeLTRB(cx - nk, sock_top + 2.0, cx + nk, sock_bot), 12.0, 12.0))
        draw_brushed_steel_path(canvas, sock, (cx - nk, sock_top), (cx + nk, sock_bot), (214, 168, 72), (255, 242, 184), (104, 72, 18), stroke_w=2.4)
        # Helical brass screw threads (4 slanted gleaming ribs!)
        for i in range(4):
            y1 = sock_top + 18.0 + i * 18.0
            y2 = y1 + 8.0
            canvas.drawLine(cx - nk + 6.0, y1, cx + nk - 6.0, y2, skia.Paint(AntiAlias=True, StrokeWidth=5.0, StrokeCap=skia.Paint.kRound_Cap, Color=skia_color((92, 62, 14), 195)))
            canvas.drawLine(cx - nk + 6.0, y1 - 2.0, cx + nk - 6.0, y2 - 2.0, skia.Paint(AntiAlias=True, StrokeWidth=2.4, StrokeCap=skia.Paint.kRound_Cap, Color=skia_color((255, 246, 198), 210)))

    elif shape_key == "potion_flask":
        # Round-Bottom Lab Flask: rolled crystal rim lip + tapered 3D natural cork stopper!
        nk = r * 0.27
        lip_y = cy - r * 0.94
        # 3D Tapered Warm Cork Stopper sticking out of the flask mouth
        cork = skia.Path()
        cork.addPoly([(cx - nk * 0.96, lip_y - 54.0), (cx + nk * 0.96, lip_y - 54.0), (cx + nk * 0.80, lip_y + 16.0), (cx - nk * 0.80, lip_y + 16.0)], True)
        draw_brushed_steel_path(canvas, cork, (cx - nk, lip_y - 54.0), (cx + nk, lip_y + 16.0), (178, 126, 78), (228, 182, 128), (94, 58, 28), stroke_w=2.2)
        # Subtle cork grain pores
        rng_c = random.Random(42)
        for _ in range(18):
            px = cx + rng_c.uniform(-nk * 0.72, nk * 0.72)
            py = rng_c.uniform(lip_y - 46.0, lip_y + 6.0)
            canvas.drawCircle(px, py, rng_c.uniform(1.6, 3.2), skia.Paint(AntiAlias=True, Color=skia_color((88, 52, 24), 125)))
        # Flared crystal glass rolled lip ring at neck top
        lip = skia.Path()
        lip.addRRect(skia.RRect.MakeRectXY(skia.Rect.MakeLTRB(cx - nk * 1.24, lip_y - 10.0, cx + nk * 1.24, lip_y + 14.0), 12.0, 12.0))
        canvas.drawPath(lip, skia.Paint(AntiAlias=True, Color=skia_color(glow_rgb, 85)))
        canvas.drawPath(lip, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=3.8, Color=skia_color(core_rgb, 245)))

    elif shape_key == "milk_bottle":
        # Vintage Glass Milk Bottle: embossed glass rim + crimped 3D ruby-red & silver foil dairy cap!
        nk = r * 0.42
        top_y = cy - r * 0.94
        cap_h = 40.0
        cap = skia.Path()
        cap.addRRect(skia.RRect.MakeRectXY(skia.Rect.MakeLTRB(cx - nk, top_y - 26.0, cx + nk, top_y - 26.0 + cap_h), 12.0, 12.0))
        draw_brushed_steel_path(canvas, cap, (cx - nk, top_y - 26.0), (cx + nk, top_y + 14.0), (218, 42, 68), (255, 146, 162), (112, 16, 32), stroke_w=2.4)
        # Silver foil crimp skirt band at bottom of dairy cap
        skirt = skia.Path()
        skirt.addRRect(skia.RRect.MakeRectXY(skia.Rect.MakeLTRB(cx - nk * 1.04, top_y + 2.0, cx + nk * 1.04, top_y + 16.0), 6.0, 6.0))
        draw_brushed_steel_path(canvas, skirt, (cx - nk, top_y + 2.0), (cx + nk, top_y + 16.0), (196, 206, 224), (252, 254, 255), (84, 94, 114), stroke_w=1.8)

    elif shape_key == "perfume_bottle":
        # Luxury Faceted Perfume Bottle: thick optical base block + brushed-gold collar & rectangular cap!
        nk = r * 0.34
        top_y = cy - r * 0.84
        # Brushed-gold neck collar
        col = skia.Path()
        col.addRRect(skia.RRect.MakeRectXY(skia.Rect.MakeLTRB(cx - nk * 1.08, top_y - 24.0, cx + nk * 1.08, top_y + 6.0), 6.0, 6.0))
        draw_brushed_steel_path(canvas, col, (cx - nk, top_y - 24.0), (cx + nk, top_y + 6.0), (222, 178, 84), (255, 246, 198), (114, 80, 22), stroke_w=2.0)
        # Sculptural square luxury perfume cap
        cap_w = nk * 1.38
        cap = skia.Path()
        cap.addRRect(skia.RRect.MakeRectXY(skia.Rect.MakeLTRB(cx - cap_w, top_y - 98.0, cx + cap_w, top_y - 22.0), 10.0, 10.0))
        draw_brushed_steel_path(canvas, cap, (cx - cap_w, top_y - 98.0), (cx + cap_w, top_y - 22.0), (228, 186, 94), (255, 248, 212), (110, 76, 20), stroke_w=2.6)
        # Subtle inner crystal glass base refraction bar
        bw = r * 0.78
        by_base = cy + r * 0.92 + 12.0
        canvas.drawLine(cx - bw, by_base, cx + bw, by_base, skia.Paint(AntiAlias=True, StrokeWidth=10.0, StrokeCap=skia.Paint.kRound_Cap, Color=skia_color(core_rgb, 105)))

    elif shape_key == "bell_jar":
        # Museum Bell Jar Cloche: crystal finial knob on top + 3D dark-walnut & brass circular pedestal base!
        knob_y = cy - r * 0.92 - thickness - 24.0
        # Glass neck stem + crystal sphere finial
        canvas.drawRRect(skia.RRect.MakeRectXY(skia.Rect.MakeLTRB(cx - 16.0, knob_y + 12.0, cx + 16.0, knob_y + 34.0), 6.0, 6.0), skia.Paint(AntiAlias=True, Color=skia_color(core_rgb, 180)))
        sh_k = skia.GradientShader.MakeRadial(center=(cx - 10.0, knob_y - 10.0), radius=36.0, colors=[skia_color((255, 255, 255), 245), skia_color(glow_rgb, 175), skia_color(core_rgb, 120)], positions=[0.0, 0.55, 1.0])
        canvas.drawCircle(cx, knob_y, 26.0, skia.Paint(AntiAlias=True, Shader=sh_k))
        canvas.drawCircle(cx, knob_y, 26.0, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=2.6, Color=skia_color(core_rgb, 235)))
        # Turned dark walnut & brass pedestal base below flat bottom
        base_y = cy + r * 0.92 + thickness * 0.5
        bw = r * 0.98
        # Brass lip ring
        brass = skia.Path()
        brass.addRRect(skia.RRect.MakeRectXY(skia.Rect.MakeLTRB(cx - bw * 0.96, base_y - 4.0, cx + bw * 0.96, base_y + 12.0), 6.0, 6.0))
        draw_brushed_steel_path(canvas, brass, (cx - bw, base_y - 4.0), (cx + bw, base_y + 12.0), (212, 168, 76), (255, 240, 180), (98, 66, 18), stroke_w=2.0)
        # Turned dark-walnut wooden plinth
        plinth = skia.Path()
        plinth.addRRect(skia.RRect.MakeRectXY(skia.Rect.MakeLTRB(cx - bw, base_y + 10.0, cx + bw, base_y + 52.0), 14.0, 14.0))
        draw_brushed_steel_path(canvas, plinth, (cx - bw, base_y + 10.0), (cx + bw, base_y + 52.0), (96, 58, 34), (156, 104, 66), (34, 18, 10), stroke_w=2.4)

    elif shape_key == "honey_jar":
        # Hexagonal Honey Jar: gleaming 3D brushed-gold twist-off lug lid!
        nk = r * 0.62
        lid_y = cy - r * 0.90 - 28.0
        lid_h = 42.0
        lid = skia.Path()
        lid.addRRect(skia.RRect.MakeRectXY(skia.Rect.MakeLTRB(cx - nk, lid_y, cx + nk, lid_y + lid_h), 12.0, 12.0))
        draw_brushed_steel_path(canvas, lid, (cx - nk, lid_y), (cx + nk, lid_y + lid_h), (232, 184, 68), (255, 246, 192), (124, 82, 14), stroke_w=2.6)
        # Subtle gold dome crown highlight & lug notches
        canvas.drawLine(cx - nk + 24.0, lid_y + 11.0, cx + nk - 24.0, lid_y + 11.0, skia.Paint(AntiAlias=True, StrokeWidth=3.0, StrokeCap=skia.Paint.kRound_Cap, Color=skia_color((255, 252, 224), 190)))
        for lx in (-0.65, -0.22, 0.22, 0.65):
            canvas.drawLine(cx + nk * lx, lid_y + lid_h - 14.0, cx + nk * lx, lid_y + lid_h - 3.0, skia.Paint(AntiAlias=True, StrokeWidth=3.5, StrokeCap=skia.Paint.kRound_Cap, Color=skia_color((112, 72, 12), 175)))

    elif shape_key == "fishbowl":
        # Wide Glass Fishbowl: signature glossy flared rolled glass top rim collar!
        rim_w = r * 0.68
        rim_y = cy - r * 0.86 - 6.0
        lip = skia.Path()
        lip.addRRect(skia.RRect.MakeRectXY(skia.Rect.MakeLTRB(cx - rim_w, rim_y - 12.0, cx + rim_w, rim_y + 16.0), 14.0, 14.0))
        canvas.drawPath(lip, skia.Paint(AntiAlias=True, Color=skia_color(glow_rgb, 75)))
        canvas.drawPath(lip, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=4.2, Color=skia_color(core_rgb, 248)))
        canvas.drawLine(cx - rim_w + 34.0, rim_y - 2.0, cx + rim_w - 34.0, rim_y - 2.0, skia.Paint(AntiAlias=True, StrokeWidth=3.2, StrokeCap=skia.Paint.kRound_Cap, Color=skia_color((255, 255, 255), 185)))

    elif shape_key == "snow_globe":
        # Collector Snow Globe: sleek curved dark-ebony & brushed-gold pedestal base seated below the glass globe!
        base_top = cy + r + thickness - 10.0
        top_w = r * 0.56
        bot_w = r * 0.72
        base_h = 56.0
        base = skia.Path()
        base.addPoly([(cx - top_w, base_top), (cx + top_w, base_top), (cx + bot_w, base_top + base_h), (cx - bot_w, base_top + base_h)], True)
        draw_brushed_steel_path(canvas, base, (cx - bot_w, base_top), (cx + bot_w, base_top + base_h), (48, 36, 44), (108, 86, 98), (16, 12, 18), stroke_w=2.4)
        # Gold trim rim + collector nameplate plaque
        canvas.drawLine(cx - top_w + 6.0, base_top + 4.0, cx + top_w - 6.0, base_top + 4.0, skia.Paint(AntiAlias=True, StrokeWidth=4.0, Color=skia_color((248, 206, 102), 235)))
        plaque = skia.Path()
        plaque.addRRect(skia.RRect.MakeRectXY(skia.Rect.MakeLTRB(cx - 72.0, base_top + 16.0, cx + 72.0, base_top + 42.0), 6.0, 6.0))
        draw_brushed_steel_path(canvas, plaque, (cx - 72.0, base_top + 16.0), (cx + 72.0, base_top + 42.0), (222, 178, 78), (255, 244, 192), (112, 78, 18), stroke_w=1.8)

    elif shape_key == "glass_bauble":
        # Hand-Blown Glass Ornament: fluted gold crown cap + delicate hanging wire ring at 12 o'clock!
        cap_bot = cy - r - thickness + 8.0
        cap_w = 56.0
        cap_h = 44.0
        # Wire hanging ring
        canvas.drawCircle(cx, cap_bot - cap_h - 20.0, 22.0, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=5.0, Color=skia_color((248, 212, 114), 240)))
        # Fluted gold crown cap
        crown = skia.Path()
        crown.addRRect(skia.RRect.MakeRectXY(skia.Rect.MakeLTRB(cx - cap_w, cap_bot - cap_h, cx + cap_w, cap_bot), 10.0, 10.0))
        draw_brushed_steel_path(canvas, crown, (cx - cap_w, cap_bot - cap_h), (cx + cap_w, cap_bot), (228, 182, 74), (255, 246, 198), (118, 78, 16), stroke_w=2.4)
        for fx in (-32.0, -16.0, 0.0, 16.0, 32.0):
            canvas.drawLine(cx + fx, cap_bot - cap_h + 5.0, cx + fx, cap_bot - 5.0, skia.Paint(AntiAlias=True, StrokeWidth=2.4, Color=skia_color((118, 78, 16), 175)))

    elif shape_key == "pocket_watch":
        # Vintage Crystal Pocket Watch: outer brushed-gold bezel + fluted winding crown + oval bow ring at 12 o'clock!
        outer_r = r + thickness + 4.0
        # Fine brushed-gold metallic outer bezel accent
        canvas.drawCircle(cx, cy, outer_r, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=7.5, Color=skia_color((226, 184, 88), 225)))
        canvas.drawCircle(cx, cy, outer_r + 3.0, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=2.0, Color=skia_color((255, 244, 198), 210)))
        top_y = cy - outer_r
        # Oval gold bow ring
        canvas.drawOval(skia.Rect.MakeLTRB(cx - 56.0, top_y - 84.0, cx + 56.0, top_y - 16.0), skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=8.0, Color=skia_color((236, 194, 96), 245)))
        # Neck stem + fluted winding crown knob
        stem = skia.Path()
        stem.addRRect(skia.RRect.MakeRectXY(skia.Rect.MakeLTRB(cx - 20.0, top_y - 34.0, cx + 20.0, top_y + 4.0), 6.0, 6.0))
        draw_brushed_steel_path(canvas, stem, (cx - 20.0, top_y - 34.0), (cx + 20.0, top_y + 4.0), (218, 174, 74), (255, 242, 184), (108, 72, 16), stroke_w=2.0)
        knob = skia.Path()
        knob.addRRect(skia.RRect.MakeRectXY(skia.Rect.MakeLTRB(cx - 34.0, top_y - 54.0, cx + 34.0, top_y - 26.0), 8.0, 8.0))
        draw_brushed_steel_path(canvas, knob, (cx - 34.0, top_y - 54.0), (cx + 34.0, top_y - 26.0), (232, 188, 84), (255, 248, 204), (112, 74, 16), stroke_w=2.2)

    elif shape_key == "magnifying_glass":
        # Brass-Rimmed Magnifying Glass: gleaming brass bezel + angled turned rosewood handle at 4:30 o'clock!
        outer_r = r + thickness + 3.0
        canvas.drawCircle(cx, cy, outer_r, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=8.5, Color=skia_color((216, 174, 82), 230)))
        canvas.save()
        canvas.translate(cx, cy)
        canvas.rotate(46.0)
        ferr = skia.Path()
        ferr.addRRect(skia.RRect.MakeRectXY(skia.Rect.MakeLTRB(outer_r - 4.0, -24.0, outer_r + 36.0, 24.0), 8.0, 8.0))
        draw_brushed_steel_path(canvas, ferr, (outer_r - 4.0, -24.0), (outer_r + 36.0, 24.0), (222, 178, 82), (255, 244, 192), (108, 72, 16), stroke_w=2.2)
        grip = skia.Path()
        grip.addRRect(skia.RRect.MakeRectXY(skia.Rect.MakeLTRB(outer_r + 32.0, -28.0, outer_r + 220.0, 28.0), 22.0, 22.0))
        draw_brushed_steel_path(canvas, grip, (outer_r + 32.0, -28.0), (outer_r + 220.0, 28.0), (112, 54, 34), (178, 98, 64), (38, 16, 10), stroke_w=2.4)
        canvas.restore()

    elif shape_key == "crystal_vase":
        # Crystal Flower Vase: gleaming gold-rimmed glass stopper + flared crystal lip + weighted crystal pedestal foot!
        lip_w = r * 0.54
        top_y = cy - r * 0.94
        # Faceted crystal teardrop stopper sealing the vase mouth
        stop = skia.Path()
        stop.addPoly([(cx - lip_w * 0.52, top_y - 46.0), (cx + lip_w * 0.52, top_y - 46.0), (cx + lip_w * 0.72, top_y - 16.0), (cx + lip_w * 0.44, top_y + 10.0), (cx - lip_w * 0.44, top_y + 10.0), (cx - lip_w * 0.72, top_y - 16.0)], True)
        draw_brushed_steel_path(canvas, stop, (cx - lip_w * 0.7, top_y - 46.0), (cx + lip_w * 0.7, top_y + 10.0), (224, 186, 98), (255, 248, 214), (116, 82, 24), stroke_w=2.2)
        # Flared crystal collar rim
        lip = skia.Path()
        lip.addRRect(skia.RRect.MakeRectXY(skia.Rect.MakeLTRB(cx - lip_w, top_y - 8.0, cx + lip_w, top_y + 16.0), 12.0, 12.0))
        canvas.drawPath(lip, skia.Paint(AntiAlias=True, Color=skia_color(glow_rgb, 80)))
        canvas.drawPath(lip, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=3.8, Color=skia_color(core_rgb, 248)))
        # Heavy optical crystal foot base
        foot_w = r * 0.72
        bot_y = cy + r * 0.94 + thickness * 0.45
        foot = skia.Path()
        foot.addRRect(skia.RRect.MakeRectXY(skia.Rect.MakeLTRB(cx - foot_w, bot_y - 6.0, cx + foot_w, bot_y + 24.0), 12.0, 12.0))
        canvas.drawPath(foot, skia.Paint(AntiAlias=True, Color=skia_color(glow_rgb, 90)))
        canvas.drawPath(foot, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=3.6, Color=skia_color(core_rgb, 240)))

    elif shape_key == "glass_bowl":
        # Sealed Lidded Crystal Bowl: prominent horizontal glass seam lip + sculpted chrome/crystal lid handle knob!
        rim_x = r * 1.02
        rim_y = cy - r * 0.42
        # Horizontal interlocking lid/bowl rim flange
        flange = skia.Path()
        flange.addRRect(skia.RRect.MakeRectXY(skia.Rect.MakeLTRB(cx - rim_x - 14.0, rim_y - 10.0, cx + rim_x + 14.0, rim_y + 12.0), 10.0, 10.0))
        canvas.drawPath(flange, skia.Paint(AntiAlias=True, Color=skia_color(glow_rgb, 75)))
        canvas.drawPath(flange, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=3.6, Color=skia_color(core_rgb, 242)))
        canvas.drawLine(cx - rim_x + 28.0, rim_y - 1.0, cx + rim_x - 28.0, rim_y - 1.0, skia.Paint(AntiAlias=True, StrokeWidth=2.6, Color=skia_color((255, 255, 255), 170)))
        # Top chrome/crystal lid handle knob
        ky = cy - r * 0.88 - thickness - 20.0
        knob_stem = skia.Path()
        knob_stem.addRRect(skia.RRect.MakeRectXY(skia.Rect.MakeLTRB(cx - 18.0, ky + 6.0, cx + 18.0, ky + 34.0), 6.0, 6.0))
        draw_brushed_steel_path(canvas, knob_stem, (cx - 18.0, ky + 6.0), (cx + 18.0, ky + 34.0), (178, 190, 214), (248, 252, 255), (58, 68, 92), stroke_w=1.8)
        knob_top = skia.Path()
        knob_top.addRRect(skia.RRect.MakeRectXY(skia.Rect.MakeLTRB(cx - 46.0, ky - 14.0, cx + 46.0, ky + 14.0), 14.0, 14.0))
        draw_brushed_steel_path(canvas, knob_top, (cx - 46.0, ky - 14.0), (cx + 46.0, ky + 14.0), (192, 204, 226), (255, 255, 255), (62, 72, 96), stroke_w=2.2)

    elif shape_key == "candy_jar":
        # Apothecary Candy Jar: faceted crystal lid finial + glass neck lip + sculpted glass pedestal foot!
        ky = cy - r * 0.86 - thickness - 24.0
        # Crystal ball finial knob on top of dome lid
        sh_k = skia.GradientShader.MakeRadial(center=(cx - 9.0, ky - 9.0), radius=34.0, colors=[skia_color((255, 255, 255), 250), skia_color(glow_rgb, 185), skia_color(core_rgb, 130)], positions=[0.0, 0.55, 1.0])
        canvas.drawCircle(cx, ky, 24.0, skia.Paint(AntiAlias=True, Shader=sh_k))
        canvas.drawCircle(cx, ky, 24.0, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=2.6, Color=skia_color(core_rgb, 240)))
        # Lid seating collar band at neck
        nk_w = r * 0.66
        nk_y = cy - r * 0.58
        canvas.drawLine(cx - nk_w, nk_y, cx + nk_w, nk_y, skia.Paint(AntiAlias=True, StrokeWidth=7.0, StrokeCap=skia.Paint.kRound_Cap, Color=skia_color(core_rgb, 210)))
        # Sculpted glass pedestal foot below jar
        bot_y = cy + r * 0.88 + thickness * 0.5
        ped = skia.Path()
        ped.addPoly([(cx - r * 0.34, bot_y - 4.0), (cx + r * 0.34, bot_y - 4.0), (cx + r * 0.64, bot_y + 34.0), (cx - r * 0.64, bot_y + 34.0)], True)
        canvas.drawPath(ped, skia.Paint(AntiAlias=True, Color=skia_color(glow_rgb, 85)))
        canvas.drawPath(ped, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=3.4, Color=skia_color(core_rgb, 235)))

    elif shape_key == "coffee_pot":
        # Glass Coffee Carafe: brushed-chrome collar + black bakelite hinged lid & curved side handle!
        nk = r * 0.60
        top_y = cy - r * 0.88
        # Curved black bakelite handle on the right side
        h_path = skia.Path()
        hx0 = cx + r * 0.64
        h_path.moveTo(hx0, top_y + 42.0)
        h_path.cubicTo(hx0 + 135.0, top_y + 30.0, hx0 + 150.0, cy + r * 0.25, cx + r * 0.86, cy + r * 0.42)
        canvas.drawPath(h_path, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=24.0, StrokeCap=skia.Paint.kRound_Cap, Color=skia_color((28, 30, 38), 245)))
        canvas.drawPath(h_path, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=8.0, StrokeCap=skia.Paint.kRound_Cap, Color=skia_color((92, 98, 118), 165)))
        # Chrome retaining neck band
        band = skia.Path()
        band.addRRect(skia.RRect.MakeRectXY(skia.Rect.MakeLTRB(cx - nk * 1.06, top_y + 24.0, cx + nk * 1.06, top_y + 52.0), 6.0, 6.0))
        draw_brushed_steel_path(canvas, band, (cx - nk, top_y + 24.0), (cx + nk, top_y + 52.0), (180, 192, 214), (250, 252, 255), (56, 66, 88), stroke_w=2.0)
        # Black bakelite lid + silver plunger knob on top
        lid = skia.Path()
        lid.addRRect(skia.RRect.MakeRectXY(skia.Rect.MakeLTRB(cx - nk * 1.04, top_y - 26.0, cx + nk * 1.04, top_y + 12.0), 10.0, 10.0))
        draw_brushed_steel_path(canvas, lid, (cx - nk, top_y - 26.0), (cx + nk, top_y + 12.0), (44, 48, 60), (96, 104, 126), (14, 16, 22), stroke_w=2.2)
        knob = skia.Path()
        knob.addRRect(skia.RRect.MakeRectXY(skia.Rect.MakeLTRB(cx - 28.0, top_y - 46.0, cx + 28.0, top_y - 22.0), 10.0, 10.0))
        draw_brushed_steel_path(canvas, knob, (cx - 28.0, top_y - 46.0), (cx + 28.0, top_y - 22.0), (192, 204, 226), (255, 255, 255), (62, 72, 96), stroke_w=1.8)

    elif shape_key == "glass_teapot":
        # Borosilicate Glass Teapot: arched crystal handle (left), graceful glass pouring spout (right), brushed-steel lid!
        # Left arched glass handle
        lh = skia.Path()
        lh.moveTo(cx - r * 0.88, cy - r * 0.34)
        lh.cubicTo(cx - r * 1.32, cy - r * 0.34, cx - r * 1.32, cy + r * 0.44, cx - r * 0.86, cy + r * 0.44)
        canvas.drawPath(lh, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=20.0, StrokeCap=skia.Paint.kRound_Cap, Color=skia_color(glow_rgb, 85)))
        canvas.drawPath(lh, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=6.0, StrokeCap=skia.Paint.kRound_Cap, Color=skia_color(core_rgb, 240)))
        # Right curved glass pouring spout
        sp = skia.Path()
        sp.moveTo(cx + r * 0.88, cy + r * 0.14)
        sp.cubicTo(cx + r * 1.18, cy + r * 0.04, cx + r * 1.24, cy - r * 0.38, cx + r * 1.30, cy - r * 0.56)
        canvas.drawPath(sp, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=22.0, StrokeCap=skia.Paint.kRound_Cap, Color=skia_color(glow_rgb, 85)))
        canvas.drawPath(sp, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=6.5, StrokeCap=skia.Paint.kRound_Cap, Color=skia_color(core_rgb, 242)))
        # Fitted brushed-steel teapot lid + crystal top knob
        lid_w = r * 0.58
        top_y = cy - r * 0.80
        lid = skia.Path()
        lid.addRRect(skia.RRect.MakeRectXY(skia.Rect.MakeLTRB(cx - lid_w, top_y - 20.0, cx + lid_w, top_y + 14.0), 12.0, 12.0))
        draw_brushed_steel_path(canvas, lid, (cx - lid_w, top_y - 20.0), (cx + lid_w, top_y + 14.0), (186, 198, 220), (252, 254, 255), (60, 70, 92), stroke_w=2.2)
        canvas.drawCircle(cx, top_y - 34.0, 17.0, skia.Paint(AntiAlias=True, Color=skia_color(core_rgb, 235)))

    elif shape_key == "lantern_jar":
        # Vintage Hurricane Glass Lantern: gleaming brushed-brass top cap + bottom reservoir + arched brass bail handle!
        cap_w = r * 0.66
        top_y = cy - r * 0.88
        bot_y = cy + r * 0.88
        # Arched brass carry bail loop over top
        bail = skia.Path()
        bail.addArc(skia.Rect.MakeLTRB(cx - cap_w * 0.88, top_y - 102.0, cx + cap_w * 0.88, top_y + 22.0), 180.0, 180.0)
        canvas.drawPath(bail, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=7.5, StrokeCap=skia.Paint.kRound_Cap, Color=skia_color((232, 186, 82), 235)))
        # Brass top ventilator hood cap
        tcap = skia.Path()
        tcap.addRRect(skia.RRect.MakeRectXY(skia.Rect.MakeLTRB(cx - cap_w, top_y - 26.0, cx + cap_w, top_y + 14.0), 10.0, 10.0))
        draw_brushed_steel_path(canvas, tcap, (cx - cap_w, top_y - 26.0), (cx + cap_w, top_y + 14.0), (222, 176, 74), (255, 246, 196), (112, 74, 18), stroke_w=2.4)
        # Brass bottom fuel base rim
        bcap = skia.Path()
        bcap.addRRect(skia.RRect.MakeRectXY(skia.Rect.MakeLTRB(cx - cap_w * 1.12, bot_y - 6.0, cx + cap_w * 1.12, bot_y + 36.0), 12.0, 12.0))
        draw_brushed_steel_path(canvas, bcap, (cx - cap_w, bot_y - 6.0), (cx + cap_w, bot_y + 36.0), (218, 172, 72), (255, 244, 190), (108, 70, 16), stroke_w=2.4)


def draw_container_glass(
    canvas: skia.Canvas,
    contour: List[Point],
    shape_key: str,
    cx: float,
    cy: float,
    radius: float,
    core_rgb: Color,
    glow_rgb: Color,
    thickness: float = 24.0,
    bulge: float = 0.0,
    overpressure: float = 0.0,
    is_light: bool = False,
    render_style: str = "neon",
) -> None:
    """
    Draws a lustrous 3D studio-lit crystal glass vessel along ANY everyday container shape:
    - `render_style="neon"` (default for `dark_themed`): glowing refractive double-walled crystal glass.
    - `render_style="physical"` (for `physical_desk`): optical realistic borosilicate glass with
      dark refractive edge definition and soft studio specular reflections (NO neon bloom!).
    """
    key = resolve_shape_key(shape_key)
    inner_pts = [(cx + (x - cx) * (1.0 + bulge), cy + (y - cy) * (1.0 + bulge)) for x, y in contour]
    mid_pts = offset_contour(inner_pts, thickness * 0.5)
    outer_pts = offset_contour(inner_pts, thickness)

    p_inner = contour_to_path(inner_pts)
    p_mid = contour_to_path(mid_pts)
    p_outer = contour_to_path(outer_pts)

    if render_style == "physical":
        # Realistic optical borosilicate glass for physical workbench mode (NO neon outer glow!)
        glass_tint = (214, 232, 240)
        rim_dark = (52, 68, 78)
        rim_bright = (252, 254, 255)
        # Soft drop shadow under glass wall thickness
        p_sh = skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=thickness * 1.15, StrokeJoin=skia.Paint.kRound_Join, Color=skia_color((24, 18, 12), 42))
        p_sh.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, 8.0))
        canvas.save()
        canvas.translate(3.0, 6.0)
        canvas.drawPath(p_mid, p_sh)
        canvas.restore()

        # Translucent physical glass thickness band
        canvas.drawPath(p_mid, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=thickness, StrokeJoin=skia.Paint.kRound_Join, Color=skia_color(glass_tint, 88)))
        canvas.drawPath(p_mid, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=thickness * 0.44, StrokeJoin=skia.Paint.kRound_Join, Color=skia_color(rim_bright, 115 + int(50 * overpressure))))

        # Crisp optical dark-refraction outer edge + bright inner specular bevel
        canvas.drawPath(p_outer, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=3.6, StrokeJoin=skia.Paint.kRound_Join, Color=skia_color(rim_dark, 185)))
        canvas.drawPath(p_inner, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=3.2, StrokeJoin=skia.Paint.kRound_Join, Color=skia_color(rim_bright, 235)))

        # Bright top-left studio window specular reflection crescent
        canvas.save()
        canvas.clipPath(p_inner, doAntiAlias=True)
        sh_gloss = skia.GradientShader.MakeLinear(
            points=[(cx - radius * 0.90, cy - radius * 0.78), (cx - radius * 0.15, cy - radius * 0.05)],
            colors=[skia_color((255, 255, 255), 88), skia_color((255, 255, 255), 0)],
        )
        canvas.drawOval(skia.Rect.MakeLTRB(cx - radius * 0.92, cy - radius * 0.82, cx - radius * 0.28, cy + radius * 0.42), skia.Paint(AntiAlias=True, Shader=sh_gloss))
        canvas.restore()

        _draw_everyday_hardware(canvas, key, cx, cy, radius, thickness, bulge, rim_bright, glass_tint)
        return

    g_col = (
        min(255, int(glow_rgb[0] + (255 - glow_rgb[0]) * overpressure * 0.65)),
        min(255, int(glow_rgb[1] + (245 - glow_rgb[1]) * overpressure * 0.50)),
        min(255, int(glow_rgb[2] + (255 - glow_rgb[2]) * overpressure * 0.65)),
    )

    # 1. Outer atmospheric crystal bloom
    p_bloom = skia.Paint(
        AntiAlias=True,
        Style=skia.Paint.kStroke_Style,
        StrokeWidth=thickness * (1.9 + 0.6 * overpressure),
        StrokeJoin=skia.Paint.kRound_Join,
        Color=skia_color(g_col, int((72 if is_light else 125) + 85 * overpressure)),
    )
    p_bloom.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, 20.0 + 10.0 * overpressure))
    canvas.drawPath(p_mid, p_bloom)

    # 2. Translucent frosted refractive glass body band + glossy white core specular ribbon
    canvas.drawPath(
        p_mid,
        skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=thickness, StrokeJoin=skia.Paint.kRound_Join, Color=skia_color(g_col, 62 if is_light else 56)),
    )
    canvas.drawPath(
        p_mid,
        skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=thickness * 0.42, StrokeJoin=skia.Paint.kRound_Join, Color=skia_color((255, 255, 255), 42 + int(45 * overpressure))),
    )

    # 3. Sharp double-refraction inner & outer glass edges
    canvas.drawPath(p_inner, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=4.0, StrokeJoin=skia.Paint.kRound_Join, Color=skia_color(core_rgb, 248)))
    canvas.drawPath(p_outer, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=2.8, StrokeJoin=skia.Paint.kRound_Join, Color=skia_color(core_rgb, 208)))

    # 4. Dual studio softbox curved glass reflections (left key sheen + right rim catchlight + lower caustic!)
    canvas.save()
    canvas.clipPath(p_inner, doAntiAlias=True)
    sh_gloss = skia.GradientShader.MakeLinear(
        points=[(cx - radius * 0.88, cy - radius * 0.74), (cx - radius * 0.16, cy - radius * 0.08)],
        colors=[skia_color((255, 255, 255), 48), skia_color((255, 255, 255), 0)],
    )
    canvas.drawOval(
        skia.Rect.MakeLTRB(cx - radius * 0.90, cy - radius * 0.80, cx - radius * 0.30, cy + radius * 0.38),
        skia.Paint(AntiAlias=True, Shader=sh_gloss),
    )
    sh_rim = skia.GradientShader.MakeLinear(
        points=[(cx + radius * 0.92, cy - radius * 0.30), (cx + radius * 0.42, cy + radius * 0.25)],
        colors=[skia_color((255, 255, 255), 32), skia_color((255, 255, 255), 0)],
    )
    canvas.drawOval(
        skia.Rect.MakeLTRB(cx + radius * 0.48, cy - radius * 0.56, cx + radius * 0.96, cy + radius * 0.52),
        skia.Paint(AntiAlias=True, Shader=sh_rim),
    )
    canvas.restore()

    # 5. Authentic 3D everyday glass object hardware
    _draw_everyday_hardware(canvas, key, cx, cy, radius, thickness, bulge, core_rgb, g_col)


def build_static_container_glass_image(
    contour: List[Point],
    shape_key: str,
    cx: float,
    cy: float,
    radius: float,
    core_rgb: Color,
    glow_rgb: Color,
    thickness: float = 24.0,
    is_light: bool = False,
    render_style: str = "neon",
) -> skia.Image:
    """Pre-bakes the intact glass container + 3D hardware into a cached transparent Skia image."""
    surf = make_skia_surface(VIDEO_WIDTH, VIDEO_HEIGHT)
    c = surf.getCanvas()
    c.clear(skia.Color4f(0, 0, 0, 0))
    draw_container_glass(c, contour, shape_key, cx, cy, radius, core_rgb, glow_rgb, thickness=thickness, bulge=0.0, overpressure=0.0, is_light=is_light, render_style=render_style)
    return surf.makeImageSnapshot()


def generate_contour_cracks(
    contour: List[Point],
    cx: float,
    cy: float,
    thickness: float,
    seed: int,
    num_clusters: int = 24,
) -> List[Dict[str, object]]:
    """
    Generates realistic progressive spiderweb cracks radiating INWARD along ANY container contour.
    Explicitly staged at 75%, 85%, 93%, and 98% fill/pressure for clear visual tension buildup!
    """
    rng = random.Random(seed ^ 0xC4AC)
    n = len(contour)
    outer = offset_contour(contour, thickness)
    cracks: List[Dict[str, object]] = []
    # 4 progressive tension stages: 75%, 85%, 93%, 98%
    stage_thresholds = (0.75, 0.85, 0.93, 0.98)
    for i in range(num_clusters):
        stage_idx = i % len(stage_thresholds)
        threshold = stage_thresholds[stage_idx] + rng.uniform(0.0, 0.025)
        # Distribute each stage evenly around the full silhouette
        idx = int(((i / float(num_clusters)) + 0.13 * stage_idx) * n + rng.uniform(-1.5, 1.5)) % n
        p_in = contour[idx]
        p_out = outer[idx]
        p_next = contour[(idx + 2) % n]
        p_prev = contour[(idx - 2) % n]

        p_mid = ((p_in[0] + p_out[0]) * 0.5, (p_in[1] + p_out[1]) * 0.5)
        dx_i, dy_i = cx - p_in[0], cy - p_in[1]
        di = max(1.0, math.hypot(dx_i, dy_i))
        ux, uy = dx_i / di, dy_i / di
        tx, ty = -uy, ux

        # Deeper inward spiderweb fracture forks on higher stress stages!
        depth = rng.uniform(22.0, 48.0) * (1.0 + 0.25 * stage_idx)
        p_web1 = (p_in[0] + ux * depth * 0.55 + tx * rng.uniform(-12.0, 12.0), p_in[1] + uy * depth * 0.55 + ty * rng.uniform(-12.0, 12.0))
        p_web2 = (p_web1[0] + ux * depth * 0.55 + tx * rng.uniform(-18.0, 18.0), p_web1[1] + uy * depth * 0.55 + ty * rng.uniform(-18.0, 18.0))
        p_fork = (p_web1[0] + ux * depth * 0.35 - tx * rng.uniform(10.0, 22.0), p_web1[1] + uy * depth * 0.35 - ty * rng.uniform(10.0, 22.0))

        segs = [
            (p_out, p_mid, 2.4),
            (p_mid, p_in, 2.9),
            (p_in, p_web1, 2.3),
            (p_web1, p_web2, 1.7),
            (p_web1, p_fork, 1.5),
            (p_mid, ((p_mid[0] + p_next[0]) * 0.5, (p_mid[1] + p_next[1]) * 0.5), 1.8),
            (p_mid, ((p_mid[0] + p_prev[0]) * 0.5, (p_mid[1] + p_prev[1]) * 0.5), 1.8),
        ]
        cracks.append({"threshold": threshold, "segs": segs})
    cracks.sort(key=lambda c: float(c["threshold"]))
    return cracks


def make_contour_shatter_shards(
    contour: List[Point],
    cx: float,
    cy: float,
    count: int,
    rng: random.Random,
    core_rgb: Color,
    glow_rgb: Color,
    thickness: float = 24.0,
) -> List[Dict[str, object]]:
    """
    Slices REAL wall-segment shards directly from the container's `(inner, outer)` contour polygon!
    Every shard inherits the exact container neon/glass stroke color, glass tint, and specular highlight —
    eliminating mismatched pink/rainbow triangles completely.
    """
    shards: List[Dict[str, object]] = []
    n = len(contour)
    outer = offset_contour(contour, thickness)
    step = max(1, n // max(18, min(n, count)))
    for i in range(0, n, step):
        j = (i + step) % n
        p_in0, p_in1 = contour[i], contour[j]
        p_out0, p_out1 = outer[i], outer[j]
        # Centroid of this real glass wall slice
        mx = (p_in0[0] + p_in1[0] + p_out0[0] + p_out1[0]) * 0.25
        my = (p_in0[1] + p_in1[1] + p_out0[1] + p_out1[1]) * 0.25
        # Local jagged glass shard polygon matching the exact wall segment thickness & curvature
        mid_in = ((p_in0[0] + p_in1[0]) * 0.5 + rng.uniform(-4.0, 4.0), (p_in0[1] + p_in1[1]) * 0.5 + rng.uniform(-4.0, 4.0))
        poly = [
            (p_in0[0] - mx, p_in0[1] - my),
            (mid_in[0] - mx, mid_in[1] - my),
            (p_in1[0] - mx, p_in1[1] - my),
            (p_out1[0] - mx, p_out1[1] - my),
            (p_out0[0] - mx, p_out0[1] - my),
        ]
        dx, dy = mx - cx, my - cy
        d = max(1.0, math.hypot(dx, dy))
        spd = rng.uniform(340.0, 860.0)
        shards.append({
            "x": mx,
            "y": my,
            "vx": (dx / d) * spd + rng.uniform(-85.0, 85.0),
            "vy": (dy / d) * spd - rng.uniform(70.0, 240.0),
            "rot": 0.0,
            "vrot": rng.uniform(-9.5, 9.5),
            "poly": poly,
            "core": core_rgb,
            "glow": glow_rgb,
            "alpha": 1.0,
        })
    return shards
