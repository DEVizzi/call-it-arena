"""
Call It Arena — High-Definition 3D Obstacle, Pinball Bumper, Pivot Hub & Escape Beacon Renderer.

Upgrades all `ArenaKit` hurdles (rotating escape rings, polygon cages, funnels, zig-zag ramps,
windmills, spinners, pendulums, Plinko pegs, and bouncy bumpers) to match the 3D glass marbles:
- 6-pass 3D sculpted neon-chrome energy rails with grounded drop shadows, true alpha-blended
  multi-layer bloom, dark metallic bevel casing, and offset top-left cylindrical specular ridges
- Connected segment polyline batching (`joint="curve"`) for silky-smooth seam-free curved rings
- Pre-baked 2x premultiplied-alpha supersampled 3D glossy pinball bumpers & metallic Plinko pegs
- Pre-baked 3D machined titanium mechanical pivot hubs on spinners, windmills & pendulum hinges
- Pre-baked glowing escape-gap beacon end-caps framing every ring/cage exit opening
"""

from __future__ import annotations

import math
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np
from PIL import Image, ImageDraw

Color = Tuple[int, int, int]
Vec = Tuple[float, float]

_BUMPER_CACHE: Dict[Tuple[int, Color, Optional[Color], bool], Image.Image] = {}
_HUB_CACHE: Dict[Tuple[int, Color, bool], Image.Image] = {}
_BEACON_CACHE: Dict[Tuple[int, Color, bool], Image.Image] = {}


def _smoothstep(edge0: float, edge1: float, x: np.ndarray) -> np.ndarray:
    t = np.clip((x - edge0) / max(1e-6, edge1 - edge0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def _blend(c1: Color, c2: Color, t: float) -> Color:
    return (
        int(round(c1[0] + (c2[0] - c1[0]) * t)),
        int(round(c1[1] + (c2[1] - c1[1]) * t)),
        int(round(c1[2] + (c2[2] - c1[2]) * t)),
    )


def _darken(col: Color, factor: float) -> Color:
    return (
        max(0, int(round(col[0] * factor))),
        max(0, int(round(col[1] * factor))),
        max(0, int(round(col[2] * factor))),
    )


def _premul_downsample(pre: np.ndarray, alp: np.ndarray, out_s: int, ssaa: int) -> Image.Image:
    pre_ds = pre.reshape(out_s, ssaa, out_s, ssaa, 3).mean(axis=(1, 3))
    alp_ds = alp.reshape(out_s, ssaa, out_s, ssaa).mean(axis=(1, 3))
    safe_a = np.maximum(alp_ds, 1e-5)[:, :, None]
    rgb_ds = np.where(alp_ds[:, :, None] > 1e-4, pre_ds / safe_a, 0.0)
    rgba = np.empty((out_s, out_s, 4), dtype=np.uint8)
    rgba[:, :, :3] = np.clip(rgb_ds + 0.5, 0.0, 255.0).astype(np.uint8)
    rgba[:, :, 3] = np.clip(alp_ds * 255.0 + 0.5, 0.0, 255.0).astype(np.uint8)
    return Image.fromarray(rgba)


# --------------------------------------------------------------------------- 3D Bumpers & Pegs
def get_bumper_sprite(
    radius: float,
    color: Color,
    outline: Optional[Color] = (255, 255, 255),
    neon_glow: bool = True,
) -> Image.Image:
    """
    Pre-baked 2x supersampled 3D glossy pinball bumper (`r > 20`) or metallic Plinko peg (`r <= 20`).
    """
    r_px = max(4, int(round(radius)))
    c_key = (int(color[0]), int(color[1]), int(color[2]))
    o_key = None if outline is None else (int(outline[0]), int(outline[1]), int(outline[2]))
    key = (r_px, c_key, o_key, bool(neon_glow))
    cached = _BUMPER_CACHE.get(key)
    if cached is not None:
        return cached

    ssaa = 2
    pad = max(8, int(round(r_px * (0.45 if neon_glow else 0.28))))
    pad = min(pad, 26)
    out_s = (r_px + pad) * 2
    hi_s = out_s * ssaa
    center = (hi_s - 1) * 0.5
    R = r_px * ssaa

    coords = np.arange(hi_s, dtype=np.float32) - center
    gx, gy = np.meshgrid(coords, coords)
    dist = np.sqrt(gx * gx + gy * gy)
    rn = dist / max(1.0, float(R))
    rn_c = np.clip(rn, 0.0, 0.9999)
    u = gx / max(1.0, float(R))
    v = gy / max(1.0, float(R))
    z = np.sqrt(np.maximum(0.0, 1.0 - rn_c * rn_c))

    lx, ly, lz = -0.42, -0.50, 0.757
    ndotl = np.clip(u * lx + v * ly + z * lz, 0.0, 1.0)
    hx, hy, hz = lx, ly, lz + 1.0
    hl = math.sqrt(hx * hx + hy * hy + hz * hz)
    ndoth = np.clip(u * (hx / hl) + v * (hy / hl) + z * (hz / hl), 0.0, 1.0)

    col_arr = np.array(c_key, dtype=np.float32)
    rim_col = np.array(o_key if o_key is not None else _blend(c_key, (255, 255, 255), 0.7), dtype=np.float32)

    edge_fade = 1.0 - _smoothstep(R + pad * ssaa * 0.65, R + pad * ssaa * 0.96, dist)

    # 1. Grounded ambient drop shadow
    sh_dist = np.sqrt((gx - 0.14 * R) ** 2 + (gy - 0.20 * R) ** 2)
    sh_spread = max(2.5, pad * ssaa * 0.45)
    sh_a = 0.48 * np.exp(-0.5 * (np.maximum(0.0, sh_dist - R * 0.72) / sh_spread) ** 2) * edge_fade
    pre = np.array([4.0, 6.0, 14.0], dtype=np.float32)[None, None, :] * sh_a[:, :, None]
    alp = sh_a.copy()

    # 2. Soft translucent outer neon cushion glow
    if neon_glow:
        g_spread = max(3.0, pad * ssaa * 0.46)
        ga = 0.44 * np.exp(-0.5 * (np.maximum(0.0, dist - R * 0.90) / g_spread) ** 2) * edge_fade
        inv_g = 1.0 - ga
        pre = col_arr[None, None, :] * ga[:, :, None] + pre * inv_g[:, :, None]
        alp = ga + alp * inv_g

    # 3. Main 3D bumper / peg body
    body_a = 1.0 - _smoothstep(R - 0.7, R + 0.7, dist)
    is_large = r_px > 20

    # Directional metallic rim lighting
    safe_d = np.maximum(dist, 1e-5)
    nx, ny = gx / safe_d, gy / safe_d
    side_tl = np.clip(0.5 - 0.5 * (nx * 0.64 + ny * 0.77), 0.0, 1.0)

    # Glossy dome base color
    limb = np.power(np.maximum(z, 1e-4), 0.42)
    dome_shade = 0.38 + 0.72 * (0.58 * ndotl + 0.42 * limb)
    body_rgb = np.clip(col_arr[None, None, :] * dome_shade[:, :, None], 0.0, 255.0)

    if is_large:
        # Arcade pinball bumper: radial energy star facets + glowing neon ring + chrome outer flange
        ang = np.arctan2(gy, gx)
        facets = 0.92 + 0.14 * np.cos(ang * 8.0) * (1.0 - _smoothstep(0.55, 0.74, rn_c))
        body_rgb = np.clip(body_rgb * facets[:, :, None], 0.0, 255.0)

        # Bright recessed neon energy ring at rn in [0.68, 0.80]
        ring_band = np.exp(-0.5 * ((rn_c - 0.74) / 0.045) ** 2)
        ring_glow_col = np.clip(col_arr * 0.45 + 255.0 * 0.55, 0.0, 255.0)
        body_rgb = body_rgb * (1.0 - ring_band[:, :, None] * 0.88) + ring_glow_col[None, None, :] * (ring_band[:, :, None] * 0.88)

        # Outer machined chrome collar at rn in [0.85, 1.00]
        collar = _smoothstep(0.83, 0.88, rn_c)
        chrome_gain = 0.35 + 0.72 * side_tl
        chrome_rgb = np.clip(rim_col[None, None, :] * chrome_gain[:, :, None], 0.0, 255.0)
        # Subtle dark bevel groove right outside the neon ring
        groove = np.exp(-0.5 * ((rn_c - 0.83) / 0.025) ** 2)
        body_rgb = body_rgb * (1.0 - collar[:, :, None]) + chrome_rgb * collar[:, :, None]
        body_rgb *= (1.0 - 0.45 * groove[:, :, None])
    else:
        # Compact Plinko peg: sleek metallic bevel collar + bright glossy neon dome cap
        collar = _smoothstep(0.76, 0.84, rn_c)
        collar_gain = 0.38 + 0.70 * side_tl
        collar_rgb = np.clip((col_arr * 0.45 + rim_col * 0.55)[None, None, :] * collar_gain[:, :, None], 0.0, 255.0)
        body_rgb = body_rgb * (1.0 - collar[:, :, None]) + collar_rgb * collar[:, :, None]

    # Top-left studio glass specular crescent + crisp pinpoint glint + bottom-right caustic
    p_tl = -u * 0.68 - v * 0.73
    q_tl = u * 0.73 - v * 0.68
    cres_p = (p_tl - (0.44 - 0.22 * q_tl * q_tl)) / 0.16
    cres_q = q_tl / 0.36
    crescent = 0.78 * np.exp(-0.5 * (cres_p * cres_p + cres_q * cres_q) * 1.7) * (1.0 - _smoothstep(0.72, 0.88, rn_c))
    pinpoint = 0.68 * np.power(ndoth, 56.0)
    fresnel = 0.24 * np.power(1.0 - z, 2.5) * side_tl
    spec = np.clip(crescent + pinpoint + fresnel, 0.0, 0.92)

    p_br = -p_tl
    caus_p = (p_br - (0.56 - 0.18 * q_tl * q_tl)) / 0.20
    caus_q = q_tl / 0.42
    caustic = 0.34 * np.exp(-0.5 * (caus_p * caus_p + caus_q * caus_q) * 1.4) * (1.0 - _smoothstep(0.80, 0.94, rn_c))
    caus_col = np.clip(col_arr * 0.35 + 255.0 * 0.65, 0.0, 255.0)
    body_rgb = body_rgb + (caus_col[None, None, :] - body_rgb) * caustic[:, :, None]
    body_rgb = body_rgb * (1.0 - spec[:, :, None]) + 255.0 * spec[:, :, None]

    inv_b = 1.0 - body_a
    pre = body_rgb * body_a[:, :, None] + pre * inv_b[:, :, None]
    alp = body_a + alp * inv_b

    sprite = _premul_downsample(pre, alp, out_s, ssaa)
    if len(_BUMPER_CACHE) > 96:
        _BUMPER_CACHE.clear()
    _BUMPER_CACHE[key] = sprite
    return sprite


def paste_bumper(
    target: Image.Image,
    cx: float,
    cy: float,
    radius: float,
    color: Color,
    outline: Optional[Color] = (255, 255, 255),
    neon_glow: bool = True,
) -> None:
    sprite = get_bumper_sprite(radius, color, outline=outline, neon_glow=neon_glow)
    half = sprite.size[0] * 0.5
    target.paste(sprite, (int(round(cx - half)), int(round(cy - half))), sprite)


# --------------------------------------------------------------------------- 3D Mechanical Pivot Hubs
def get_hub_sprite(radius: float, color: Color, neon_glow: bool = True) -> Image.Image:
    """
    Pre-baked 2x supersampled machined titanium bearing hub for spinners, windmills & pendulums.
    """
    r_px = max(9, int(round(radius)))
    c_key = (int(color[0]), int(color[1]), int(color[2]))
    key = (r_px, c_key, bool(neon_glow))
    cached = _HUB_CACHE.get(key)
    if cached is not None:
        return cached

    ssaa = 2
    pad = max(6, int(round(r_px * 0.45)))
    out_s = (r_px + pad) * 2
    hi_s = out_s * ssaa
    center = (hi_s - 1) * 0.5
    R = r_px * ssaa

    coords = np.arange(hi_s, dtype=np.float32) - center
    gx, gy = np.meshgrid(coords, coords)
    dist = np.sqrt(gx * gx + gy * gy)
    rn = np.clip(dist / max(1.0, float(R)), 0.0, 0.9999)
    safe_d = np.maximum(dist, 1e-5)
    nx, ny = gx / safe_d, gy / safe_d
    side_tl = np.clip(0.5 - 0.5 * (nx * 0.64 + ny * 0.77), 0.0, 1.0)
    edge_fade = 1.0 - _smoothstep(R + pad * ssaa * 0.60, R + pad * ssaa * 0.96, dist)

    # Drop shadow
    sh_d = np.sqrt((gx - 0.16 * R) ** 2 + (gy - 0.22 * R) ** 2)
    sh_a = 0.55 * np.exp(-0.5 * (np.maximum(0.0, sh_d - R * 0.78) / max(2.5, pad * ssaa * 0.45)) ** 2) * edge_fade
    pre = np.array([4.0, 6.0, 14.0], dtype=np.float32)[None, None, :] * sh_a[:, :, None]
    alp = sh_a.copy()

    col_arr = np.array(c_key, dtype=np.float32)
    if neon_glow:
        ga = 0.30 * np.exp(-0.5 * (np.maximum(0.0, dist - R * 0.90) / max(2.5, pad * ssaa * 0.48)) ** 2) * edge_fade
        inv_g = 1.0 - ga
        pre = col_arr[None, None, :] * ga[:, :, None] + pre * inv_g[:, :, None]
        alp = ga + alp * inv_g

    # Dark anodized gunmetal outer bearing casing + luminous accent collar + chrome center bolt
    body_a = 1.0 - _smoothstep(R - 0.7, R + 0.7, dist)
    gunmetal = np.array([34.0, 40.0, 58.0], dtype=np.float32)
    casing_rgb = np.clip(gunmetal[None, None, :] * (0.65 + 0.85 * side_tl)[:, :, None], 0.0, 255.0)
    # Bright outer metallic edge highlight
    outer_bevel = np.exp(-0.5 * ((rn - 0.91) / 0.055) ** 2) * (0.25 + 0.75 * side_tl)
    casing_rgb = casing_rgb + (210.0 - casing_rgb) * (outer_bevel[:, :, None] * 0.55)

    # Glowing recessed accent energy ring at rn ~ 0.62
    energy_ring = np.exp(-0.5 * ((rn - 0.62) / 0.085) ** 2)
    energy_col = np.clip(col_arr * 0.60 + 255.0 * 0.40, 0.0, 255.0)
    hub_rgb = casing_rgb * (1.0 - energy_ring[:, :, None]) + energy_col[None, None, :] * energy_ring[:, :, None]

    # Brushed steel center cap bolt (rn < 0.42)
    bolt = 1.0 - _smoothstep(0.36, 0.44, rn)
    bolt_rgb = np.clip(np.array([150.0, 162.0, 188.0], dtype=np.float32)[None, None, :] * (0.55 + 0.75 * side_tl)[:, :, None], 0.0, 255.0)
    glint = np.exp(-(((gx + 0.14 * R) ** 2 + (gy + 0.16 * R) ** 2) / max(2.0, (0.14 * R) ** 2))) * 0.85
    bolt_rgb = bolt_rgb * (1.0 - glint[:, :, None]) + 255.0 * glint[:, :, None]
    hub_rgb = hub_rgb * (1.0 - bolt[:, :, None]) + bolt_rgb * bolt[:, :, None]

    inv_b = 1.0 - body_a
    pre = hub_rgb * body_a[:, :, None] + pre * inv_b[:, :, None]
    alp = body_a + alp * inv_b

    sprite = _premul_downsample(pre, alp, out_s, ssaa)
    if len(_HUB_CACHE) > 64:
        _HUB_CACHE.clear()
    _HUB_CACHE[key] = sprite
    return sprite


def paste_hub(target: Image.Image, cx: float, cy: float, radius: float, color: Color, neon_glow: bool = True) -> None:
    sprite = get_hub_sprite(radius, color, neon_glow=neon_glow)
    half = sprite.size[0] * 0.5
    target.paste(sprite, (int(round(cx - half)), int(round(cy - half))), sprite)


# --------------------------------------------------------------------------- Escape-Gap Beacons
def get_beacon_sprite(radius: float, color: Color, neon_glow: bool = True) -> Image.Image:
    """
    Pre-baked glowing escape-gap beacon end-cap framing openings in rotating rings & cages.
    """
    r_px = max(7, int(round(radius)))
    c_key = (int(color[0]), int(color[1]), int(color[2]))
    key = (r_px, c_key, bool(neon_glow))
    cached = _BEACON_CACHE.get(key)
    if cached is not None:
        return cached

    ssaa = 2
    pad = max(10, int(round(r_px * (1.15 if neon_glow else 0.55))))
    out_s = (r_px + pad) * 2
    hi_s = out_s * ssaa
    center = (hi_s - 1) * 0.5
    R = r_px * ssaa

    coords = np.arange(hi_s, dtype=np.float32) - center
    gx, gy = np.meshgrid(coords, coords)
    dist = np.sqrt(gx * gx + gy * gy)
    rn = np.clip(dist / max(1.0, float(R)), 0.0, 0.9999)
    edge_fade = 1.0 - _smoothstep(R + pad * ssaa * 0.58, R + pad * ssaa * 0.96, dist)

    col_arr = np.array(c_key, dtype=np.float32)
    flare_col = np.clip(col_arr * 0.55 + 255.0 * 0.45, 0.0, 255.0)

    # Outer luminous flare bloom so escape openings jump off the screen
    bloom_a = (0.58 if neon_glow else 0.28) * np.exp(-0.5 * (dist / max(3.0, R * 1.15)) ** 2) * edge_fade
    pre = flare_col[None, None, :] * bloom_a[:, :, None]
    alp = bloom_a.copy()

    # Crisp metallic collar + bright white-hot energy node core
    node_a = 1.0 - _smoothstep(R * 0.86 - 0.7, R * 0.86 + 0.7, dist)
    collar_col = np.clip(col_arr * 0.42, 0.0, 255.0)
    core_t = 1.0 - _smoothstep(0.28, 0.68, rn)
    node_rgb = collar_col[None, None, :] * (1.0 - core_t[:, :, None]) + 255.0 * core_t[:, :, None]

    inv_n = 1.0 - node_a
    pre = node_rgb * node_a[:, :, None] + pre * inv_n[:, :, None]
    alp = node_a + alp * inv_n

    sprite = _premul_downsample(pre, alp, out_s, ssaa)
    if len(_BEACON_CACHE) > 64:
        _BEACON_CACHE.clear()
    _BEACON_CACHE[key] = sprite
    return sprite


def paste_beacon(target: Image.Image, cx: float, cy: float, radius: float, color: Color, neon_glow: bool = True) -> None:
    sprite = get_beacon_sprite(radius, color, neon_glow=neon_glow)
    half = sprite.size[0] * 0.5
    target.paste(sprite, (int(round(cx - half)), int(round(cy - half))), sprite)


# --------------------------------------------------------------------------- 3D Sculpted Rails
def _chain_segments(
    segs: Sequence[Tuple[Vec, Vec, int, Color]],
) -> List[Tuple[List[Vec], int, Color]]:
    """
    Groups consecutive connected segments of matching `(width, color)` into single continuous
    polylines so Pillow draws smooth `joint="curve"` arcs with ZERO translucent overlap seams.
    """
    chains: List[Tuple[List[Vec], int, Color]] = []
    for a, b, width, col in segs:
        if chains:
            pts, cw, cc = chains[-1]
            if cw == width and cc == col:
                last = pts[-1]
                if abs(last[0] - a[0]) <= 1.5 and abs(last[1] - a[1]) <= 1.5:
                    pts.append(b)
                    continue
        chains.append(([a, b], width, col))
    return chains


def _offset_pts(pts: Sequence[Vec], dx: float, dy: float) -> List[Vec]:
    return [(p[0] + dx, p[1] + dy) for p in pts]


def _draw_endcaps(draw: ImageDraw.ImageDraw, pts: Sequence[Vec], radius: float, fill) -> None:
    if radius < 1.0 or not pts:
        return
    # Cap start & end (skip redundant endcap when polyline is closed)
    endpoints = (pts[0],) if (len(pts) > 2 and math.hypot(pts[-1][0] - pts[0][0], pts[-1][1] - pts[0][1]) <= 2.0) else (pts[0], pts[-1])
    for px, py in endpoints:
        draw.ellipse([px - radius, py - radius, px + radius, py + radius], fill=fill)


def draw_rails_3d(
    target: Image.Image,
    segs: Sequence[Tuple[Vec, Vec, int, Color]],
    neon_glow: bool = True,
) -> None:
    """
    Renders segment obstacles as 3D sculpted neon-chrome tubes using a 6-pass painter's
    algorithm over true RGBA alpha blending (drop shadow -> wide bloom -> tight halo ->
    dark metallic casing -> saturated body -> top-left 3D cylindrical chrome ridge).
    """
    if not segs:
        return
    chains = _chain_segments(segs)
    draw_rgba = ImageDraw.Draw(target, "RGBA")

    # Pass 1: Soft grounded 3D drop shadow (lifts obstacles off the arena floor)
    sh_dx, sh_dy = 4.0, 6.0
    sh_fill = (4, 6, 14, 108 if neon_glow else 84)
    for pts, w, _col in chains:
        s_pts = _offset_pts(pts, sh_dx, sh_dy)
        sw = w + 6
        draw_rgba.line(s_pts, fill=sh_fill, width=sw, joint="curve")

    # Pass 2 & 3: True alpha-blended multi-layer neon atmospheric bloom (preserves court grid)
    if neon_glow:
        for pts, w, col in chains:
            draw_rgba.line(pts, fill=(col[0], col[1], col[2], 28), width=w + 18, joint="curve")
        for pts, w, col in chains:
            draw_rgba.line(pts, fill=(col[0], col[1], col[2], 66), width=w + 9, joint="curve")

    # Pass 4: Dark machined metallic outer bevel casing
    for pts, w, col in chains:
        casing = _darken(col, 0.34)
        cw = w + 3
        c_rgba = (casing[0], casing[1], casing[2], 255)
        draw_rgba.line(pts, fill=c_rgba, width=cw, joint="curve")
        _draw_endcaps(draw_rgba, pts, cw * 0.5, c_rgba)

    # Pass 5: Crisp saturated neon-tube body
    for pts, w, col in chains:
        b_rgba = (col[0], col[1], col[2], 255)
        draw_rgba.line(pts, fill=b_rgba, width=w, joint="curve")
        _draw_endcaps(draw_rgba, pts, w * 0.5, b_rgba)

    # Pass 6: Offset top-left 3D cylindrical specular ridge + fine crystal core glint
    for pts, w, col in chains:
        if w < 5:
            continue
        hi_col = _blend(col, (255, 255, 255), 0.62 if neon_glow else 0.48)
        off_mag = min(2.2, max(1.0, w * 0.14))
        h_pts = _offset_pts(pts, -off_mag, -off_mag * 1.1)
        hw = max(2, int(round(w * 0.36)))
        h_rgba = (hi_col[0], hi_col[1], hi_col[2], 230)
        draw_rgba.line(h_pts, fill=h_rgba, width=hw, joint="curve")
        _draw_endcaps(draw_rgba, h_pts, hw * 0.5, h_rgba)

        if w >= 10:
            g_pts = _offset_pts(pts, -off_mag * 1.25, -off_mag * 1.35)
            gw = max(1, int(round(w * 0.15)))
            draw_rgba.line(g_pts, fill=(255, 255, 255, 190), width=gw, joint="curve")
