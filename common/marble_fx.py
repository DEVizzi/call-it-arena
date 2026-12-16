"""
Call It Arena — High-Definition 3D Glass Marble, Metallic Sphere & Motion FX Engine.

Upgrades country flag marbles, leaderboard medallions, and the Bucket Drop golden sphere
from flat 2D circular cutouts into studio-lit 3D polished spheres with:
- Aspect-preserving, hoist-aware flag framing (no horizontal flag squishing)
- Convex spherical lens curvature mapped directly from high-res flag textures
- Fixed world-space studio glass lighting (Lambertian depth, inner bezel AO, curved
  top-left specular crescent, pinpoint glint, bottom-right internal glass caustic,
  and Fresnel rim reflection) while only the flag rotates inside
- Beveled metallic/luminous outer ring + soft ambient drop shadow & subtle neon halo
- 2x premultiplied-alpha supersampling (zero-fringe antialiased edges)
- Smooth alpha-blended tapered comet trails, multi-ring boost halos, and deterministic
  velocity-derived collision impact sparks & shockwave rings (read-only on physics)
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np
from PIL import Image, ImageDraw

Color = Tuple[int, int, int]

# Per-country circular framing: (horizontal_anchor [0=left..0.5=center], max_aspect_ratio).
# Keeps hoist emblems (US canton, PH sun, PK white band) intact while keeping circular
# center emblems (IN Ashoka Chakra, JP sun, AR Sun of May) geometrically round.
_FLAG_FRAMING: Dict[str, Tuple[float, float]] = {
    "US": (0.10, 1.18),
    "PH": (0.04, 1.18),
    "PK": (0.04, 1.18),
    "TR": (0.34, 1.06),
    "BD": (0.42, 1.04),
    "BR": (0.50, 1.14),
    "CA": (0.50, 1.12),
    "KR": (0.50, 1.14),
    "NG": (0.50, 1.12),
    "FR": (0.50, 1.12),
    "IT": (0.50, 1.12),
    "MX": (0.50, 1.12),
}

# Module-level caches so multi-race renders (e.g. Season Recap) reuse pre-baked sprites.
_RIG_CACHE: Dict[Tuple[int, int, int, int], "_SphereRig"] = {}
_SPRITE_CACHE: Dict[Tuple[str, int, Color, int, int, int, bool], "MarbleSpriteCache"] = {}
_SPRITE_CACHE_MAX = 64


def _smoothstep(edge0: float, edge1: float, x: np.ndarray) -> np.ndarray:
    t = np.clip((x - edge0) / max(1e-6, edge1 - edge0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def prepare_flag_for_marble(flag_img: Image.Image, code: str, size: int) -> Image.Image:
    """
    Frames a rectangular flag into a crisp `size x size` square tailored for spherical
    marble wrapping: avoids severe horizontal squishing while preserving hoist emblems.
    """
    src = flag_img.convert("RGB")
    w, h = src.size
    if w > h:
        anchor_x, max_aspect = _FLAG_FRAMING.get(code.upper(), (0.50, 1.02))
        crop_w = min(w, max(h, int(round(h * max_aspect))))
        x0 = int(round((w - crop_w) * anchor_x))
        x0 = max(0, min(w - crop_w, x0))
        src = src.crop((x0, 0, x0 + crop_w, h))
    elif h > w:
        y0 = (h - w) // 2
        src = src.crop((0, y0, w, y0 + w))
    return src.resize((size, size), Image.Resampling.LANCZOS)


@dataclass(frozen=True)
class _SphereRig:
    out_size: int
    hi_size: int
    ssaa: int
    pad: int
    # Masks & static lighting geometry at supersampled resolution
    marble_alpha: np.ndarray      # (H, W) float32
    glass_alpha: np.ndarray       # (H, W) float32
    sh_alpha: np.ndarray          # (H, W) float32
    halo_alpha: np.ndarray        # (H, W) float32
    ring_gain: np.ndarray         # (H, W) float32
    ring_spec: np.ndarray         # (H, W) float32
    # Compact 1D arrays for pixels inside the glass interior (glass_alpha > 1e-3)
    mask_idx: np.ndarray          # (N,) intp
    u_src: np.ndarray             # (N,) float32
    v_src: np.ndarray             # (N,) float32
    shade_m: np.ndarray           # (N,) float32
    spec_m: np.ndarray            # (N,) float32
    caustic_m: np.ndarray         # (N,) float32
    ga_m: np.ndarray              # (N,) float32


def _get_sphere_rig(diameter: int, border_width: int, pad: int, ssaa: int = 2) -> _SphereRig:
    key = (int(diameter), int(border_width), int(pad), int(ssaa))
    cached = _RIG_CACHE.get(key)
    if cached is not None:
        return cached

    diam = max(8, int(diameter))
    bw_px = max(0, min(diam // 3, int(border_width)))
    pad_px = max(0, int(pad))
    out_size = diam + 2 * pad_px
    hi_size = out_size * ssaa
    center = (hi_size - 1) * 0.5
    radius = (diam * ssaa) * 0.5
    bw = bw_px * ssaa
    r_inner = max(2.0, radius - bw)

    coords = np.arange(hi_size, dtype=np.float32) - center
    gx, gy = np.meshgrid(coords, coords)
    dist = np.sqrt(gx * gx + gy * gy)

    # Smooth antialiased silhouettes
    marble_alpha = 1.0 - _smoothstep(radius - 0.65, radius + 0.65, dist)
    glass_alpha = 1.0 - _smoothstep(r_inner - 0.65, r_inner + 0.65, dist)

    # Soft ambient drop shadow & colored outer glow halo (only when padded)
    if pad_px > 0:
        edge_fade = 1.0 - _smoothstep(radius + pad_px * ssaa * 0.68, radius + pad_px * ssaa * 0.98, dist)
        sh_dist = np.sqrt((gx - 0.08 * radius) ** 2 + (gy - 0.12 * radius) ** 2)
        sh_spread = max(2.0, pad_px * ssaa * 0.58)
        sh_alpha = (
            0.46
            * np.exp(-0.5 * (np.maximum(0.0, sh_dist - radius * 0.76) / sh_spread) ** 2)
            * edge_fade
        ).astype(np.float32)

        glow_spread = max(2.0, pad_px * ssaa * 0.50)
        halo_alpha = (
            0.30
            * np.exp(-0.5 * (np.maximum(0.0, dist - radius * 0.94) / glow_spread) ** 2)
            * edge_fade
        ).astype(np.float32)
    else:
        sh_alpha = np.zeros_like(dist, dtype=np.float32)
        halo_alpha = np.zeros_like(dist, dtype=np.float32)

    # 3D beveled metallic outer ring shading
    safe_d = np.maximum(dist, 1e-5)
    nx = gx / safe_d
    ny = gy / safe_d
    t_ring = np.clip((dist - r_inner) / max(1.0, float(bw)), 0.0, 1.0)
    s_torus = (t_ring - 0.5) * 2.0
    tz = np.sqrt(np.maximum(0.05, 1.0 - 0.72 * s_torus * s_torus))
    lx, ly, lz = -0.42, -0.50, 0.757
    ring_ndotl = np.clip((nx * s_torus * 0.55) * lx + (ny * s_torus * 0.55) * ly + tz * lz, 0.0, 1.0)
    ring_side = np.clip(0.5 - 0.5 * (nx * 0.64 + ny * 0.77), 0.0, 1.0)
    inner_lip = 0.80 + 0.20 * _smoothstep(0.0, 0.24, t_ring)
    ring_gain = ((0.64 + 0.40 * ring_ndotl + 0.24 * ring_side) * inner_lip).astype(np.float32)
    ring_spec = (np.power(ring_side, 3.5) * np.maximum(0.0, 1.0 - s_torus * s_torus) * 0.65).astype(np.float32)

    # Spherical interior coordinates & fixed world-space studio glass lighting
    u = gx / r_inner
    v = gy / r_inner
    r = np.sqrt(u * u + v * v)
    r_clamped = np.clip(r, 0.0, 0.9999)
    z = np.sqrt(np.maximum(0.0, 1.0 - r_clamped * r_clamped))

    # Convex spherical lens mapping (45% linear + 55% azimuthal dome)
    r_safe = np.maximum(r_clamped, 1e-6)
    r_sphere = (2.0 / math.pi) * np.arcsin(r_clamped)
    r_src = (0.45 * r_clamped + 0.55 * r_sphere) * 0.96
    center_scale = (0.45 + 0.55 * (2.0 / math.pi)) * 0.96
    scale = np.where(r_clamped > 1e-6, r_src / r_safe, center_scale)
    u_src_2d = (u * scale).astype(np.float32)
    v_src_2d = (v * scale).astype(np.float32)

    # Diffuse depth + limb darkening + recessed bezel inner AO
    ndotl = np.clip(u * lx + v * ly + z * lz, 0.0, 1.0)
    limb = np.power(np.maximum(z, 1e-4), 0.38)
    diffuse = 0.44 + 0.64 * (0.55 * ndotl + 0.45 * limb)
    inner_ao = 1.0 - 0.30 * _smoothstep(0.86, 1.00, r_clamped)
    shade_2d = (diffuse * inner_ao).astype(np.float32)

    # Fixed world-space studio glass specular: broad coat + curved crescent + pinpoint + Fresnel
    hx, hy, hz = lx, ly, lz + 1.0
    h_len = math.sqrt(hx * hx + hy * hy + hz * hz)
    hx, hy, hz = hx / h_len, hy / h_len, hz / h_len
    ndoth = np.clip(u * hx + v * hy + z * hz, 0.0, 1.0)
    broad_sheen = 0.15 * np.power(ndoth, 5.0)
    pinpoint = 0.68 * np.power(ndoth, 76.0)

    # Curved studio softbox crescent nestled in upper-left quadrant (keeps center emblem crisp)
    p_tl = -u * 0.68 - v * 0.73
    q_tl = u * 0.73 - v * 0.68
    cres_p = (p_tl - (0.52 - 0.24 * q_tl * q_tl)) / 0.125
    cres_q = q_tl / 0.36
    crescent = (
        0.80
        * np.exp(-0.5 * (cres_p * cres_p + cres_q * cres_q) * 1.75)
        * (1.0 - _smoothstep(0.76, 0.90, r_clamped))
    )

    # Subtle Fresnel grazing rim reflection
    fresnel = 0.24 * np.power(1.0 - z, 2.8) * (0.42 + 0.58 * np.clip(p_tl * 0.5 + 0.5, 0.0, 1.0))
    spec_2d = np.clip(broad_sheen + crescent + pinpoint + fresnel, 0.0, 0.92).astype(np.float32)

    # Bottom-right internal refracted caustic glow (signature of solid polished glass)
    p_br = -p_tl
    caus_p = (p_br - (0.60 - 0.20 * q_tl * q_tl)) / 0.19
    caus_q = q_tl / 0.46
    caustic_2d = (
        0.30
        * np.exp(-0.5 * (caus_p * caus_p + caus_q * caus_q) * 1.40)
        * (1.0 - _smoothstep(0.84, 0.97, r_clamped))
    ).astype(np.float32)

    mask_idx = np.flatnonzero(glass_alpha.ravel() > 1e-3)
    rig = _SphereRig(
        out_size=out_size,
        hi_size=hi_size,
        ssaa=ssaa,
        pad=pad_px,
        marble_alpha=marble_alpha.astype(np.float32),
        glass_alpha=glass_alpha.astype(np.float32),
        sh_alpha=sh_alpha,
        halo_alpha=halo_alpha,
        ring_gain=ring_gain,
        ring_spec=ring_spec,
        mask_idx=mask_idx,
        u_src=u_src_2d.ravel()[mask_idx],
        v_src=v_src_2d.ravel()[mask_idx],
        shade_m=shade_2d.ravel()[mask_idx],
        spec_m=spec_2d.ravel()[mask_idx],
        caustic_m=caustic_2d.ravel()[mask_idx],
        ga_m=glass_alpha.ravel()[mask_idx],
    )
    if len(_RIG_CACHE) > 24:
        _RIG_CACHE.clear()
    _RIG_CACHE[key] = rig
    return rig


def _build_static_shell(
    rig: _SphereRig,
    border_color: Color,
    glow: bool,
) -> Tuple[np.ndarray, np.ndarray]:
    """
    Pre-composites all non-rotating outer elements (drop shadow, optional neon rim halo,
    and 3D beveled metallic ring) in premultiplied RGB + alpha at supersampled resolution.
    """
    hi = rig.hi_size
    pre = np.zeros((hi, hi, 3), dtype=np.float32)
    alp = np.zeros((hi, hi), dtype=np.float32)
    bc = np.array(border_color, dtype=np.float32)

    if rig.pad > 0:
        # 1. Soft ambient drop shadow
        sa = rig.sh_alpha
        sh_rgb = np.array([4.0, 6.0, 14.0], dtype=np.float32)
        pre = sh_rgb[None, None, :] * sa[:, :, None]
        alp = sa.copy()

        # 2. Optional luminous outer rim halo
        if glow:
            ha = rig.halo_alpha
            inv_ha = 1.0 - ha
            pre = bc[None, None, :] * ha[:, :, None] + pre * inv_ha[:, :, None]
            alp = ha + alp * inv_ha

    # 3. 3D beveled metallic/luminous outer ring over the full marble silhouette
    ring_rgb = np.clip(bc[None, None, :] * rig.ring_gain[:, :, None], 0.0, 255.0)
    rs = rig.ring_spec[:, :, None]
    ring_rgb = ring_rgb * (1.0 - rs) + 255.0 * rs

    ma = rig.marble_alpha
    inv_ma = 1.0 - ma
    pre = ring_rgb * ma[:, :, None] + pre * inv_ma[:, :, None]
    alp = ma + alp * inv_ma
    return pre.reshape(-1, 3), alp.reshape(-1)


def _render_angle_frame(
    rig: _SphereRig,
    flag_arr: np.ndarray,
    shell_pre_flat: np.ndarray,
    shell_alp_flat: np.ndarray,
    caustic_col: np.ndarray,
    angle_deg: float,
) -> Image.Image:
    """Renders one 3D glass marble frame at `angle_deg` (clockwise in y-down screen coords)."""
    tex_s = flag_arr.shape[0]
    rad = math.radians(angle_deg)
    ca = math.cos(rad)
    sa = math.sin(rad)

    # Inverse-rotate sample coords so positive angle_deg rotates flag clockwise
    u_s = rig.u_src * ca + rig.v_src * sa
    v_s = -rig.u_src * sa + rig.v_src * ca

    max_idx = float(tex_s - 1) - 1e-3
    fx = np.clip((u_s * 0.5 + 0.5) * (tex_s - 1), 0.0, max_idx)
    fy = np.clip((v_s * 0.5 + 0.5) * (tex_s - 1), 0.0, max_idx)
    x0 = fx.astype(np.int32)
    y0 = fy.astype(np.int32)
    wx = (fx - x0)[:, None]
    wy = (fy - y0)[:, None]

    c00 = flag_arr[y0, x0]
    c10 = flag_arr[y0, x0 + 1]
    c01 = flag_arr[y0 + 1, x0]
    c11 = flag_arr[y0 + 1, x0 + 1]
    rgb = (c00 * (1.0 - wx) + c10 * wx) * (1.0 - wy) + (c01 * (1.0 - wx) + c11 * wx) * wy

    # Apply fixed world-space 3D shading + bottom-right glass caustic + top-left glass specular
    rgb = np.clip(rgb * rig.shade_m[:, None], 0.0, 255.0)
    rgb = rgb + (caustic_col[None, :] - rgb) * rig.caustic_m[:, None]
    rgb = rgb * (1.0 - rig.spec_m[:, None]) + 255.0 * rig.spec_m[:, None]

    # Composite glass interior over static outer shell in premultiplied alpha
    pre_flat = shell_pre_flat.copy()
    alp_flat = shell_alp_flat.copy()
    idx = rig.mask_idx
    ga = rig.ga_m
    inv_ga = 1.0 - ga
    pre_flat[idx] = rgb * ga[:, None] + pre_flat[idx] * inv_ga[:, None]
    alp_flat[idx] = ga + alp_flat[idx] * inv_ga

    # Premultiplied-alpha box downsample -> zero-fringe antialiased edges
    out_s = rig.out_size
    ss = rig.ssaa
    pre_ds = pre_flat.reshape(out_s, ss, out_s, ss, 3).mean(axis=(1, 3))
    alp_ds = alp_flat.reshape(out_s, ss, out_s, ss).mean(axis=(1, 3))
    safe_a = np.maximum(alp_ds, 1e-5)[:, :, None]
    rgb_ds = np.where(alp_ds[:, :, None] > 1e-4, pre_ds / safe_a, 0.0)

    rgba = np.empty((out_s, out_s, 4), dtype=np.uint8)
    rgba[:, :, :3] = np.clip(rgb_ds + 0.5, 0.0, 255.0).astype(np.uint8)
    rgba[:, :, 3] = np.clip(alp_ds * 255.0 + 0.5, 0.0, 255.0).astype(np.uint8)
    return Image.fromarray(rgba)


def render_glass_marble_icon(
    flag_img: Image.Image,
    code: str,
    diameter: int,
    border_color: Color = (255, 255, 255),
    border_width: int = 3,
    pad: int = 0,
    glow: bool = False,
    angle_deg: float = 0.0,
) -> Image.Image:
    """
    Renders a single high-definition 3D glossy glass country medallion of exact size
    `(diameter + 2*pad, diameter + 2*pad)` RGBA.
    """
    diam = max(8, int(round(diameter)))
    rig = _get_sphere_rig(diam, border_width, pad, ssaa=2)
    tex_size = max(128, min(256, diam * 4))
    sq = prepare_flag_for_marble(flag_img, code, tex_size)
    flag_arr = np.asarray(sq, dtype=np.float32)
    shell_pre, shell_alp = _build_static_shell(rig, border_color, glow=glow)
    caustic_col = np.array(
        [
            0.70 * 255.0 + 0.30 * border_color[0],
            0.70 * 255.0 + 0.30 * border_color[1],
            0.70 * 255.0 + 0.30 * border_color[2],
        ],
        dtype=np.float32,
    )
    return _render_angle_frame(rig, flag_arr, shell_pre, shell_alp, caustic_col, angle_deg)


class MarbleSpriteCache:
    """
    Pre-baked 3D glass marble sprites at every `step_deg` (default 5° -> 72 smooth frames).
    Only the flag texture spins inside; studio specular gloss, Fresnel rim, internal glass
    caustic, beveled metallic border, glow halo, and drop shadow remain fixed in world space.
    """

    def __init__(
        self,
        flag_img: Image.Image,
        code: str,
        diameter: int,
        border_color: Color,
        border_width: int = 4,
        step_deg: int = 5,
        pad: Optional[int] = None,
        glow: bool = True,
    ) -> None:
        self.diameter = max(8, int(round(diameter)))
        self.radius = self.diameter * 0.5
        self.pad = max(6, int(round(self.diameter * 0.16))) if pad is None else max(0, int(pad))
        self.out_size = self.diameter + 2 * self.pad
        self.half = self.out_size * 0.5
        self.step = max(1, int(step_deg))

        rig = _get_sphere_rig(self.diameter, border_width, self.pad, ssaa=2)
        tex_size = max(160, min(256, self.diameter * 4))
        sq = prepare_flag_for_marble(flag_img, code, tex_size)
        flag_arr = np.asarray(sq, dtype=np.float32)
        shell_pre, shell_alp = _build_static_shell(rig, border_color, glow=glow)
        caustic_col = np.array(
            [
                0.70 * 255.0 + 0.30 * border_color[0],
                0.70 * 255.0 + 0.30 * border_color[1],
                0.70 * 255.0 + 0.30 * border_color[2],
            ],
            dtype=np.float32,
        )
        self.frames: List[Image.Image] = [
            _render_angle_frame(rig, flag_arr, shell_pre, shell_alp, caustic_col, float(a))
            for a in range(0, 360, self.step)
        ]

    def get(self, angle_rad: float) -> Image.Image:
        deg = math.degrees(angle_rad) % 360.0
        return self.frames[int(round(deg / self.step)) % len(self.frames)]

    def paste_onto(self, target: Image.Image, cx: float, cy: float, angle_rad: float) -> None:
        sprite = self.get(angle_rad)
        target.paste(sprite, (int(round(cx - self.half)), int(round(cy - self.half))), sprite)


def get_marble_sprite_cache(
    flag_img: Image.Image,
    code: str,
    diameter: int,
    border_color: Color,
    border_width: int = 4,
    step_deg: int = 5,
    pad: Optional[int] = None,
    glow: bool = True,
) -> MarbleSpriteCache:
    """Cached factory for `MarbleSpriteCache` (avoids re-baking across multi-race recaps)."""
    diam = max(8, int(round(diameter)))
    pad_val = max(6, int(round(diam * 0.16))) if pad is None else max(0, int(pad))
    key = (code.upper(), diam, tuple(int(c) for c in border_color), int(border_width), int(step_deg), pad_val, bool(glow))
    cached = _SPRITE_CACHE.get(key)
    if cached is not None:
        return cached
    cache = MarbleSpriteCache(
        flag_img=flag_img,
        code=code,
        diameter=diam,
        border_color=border_color,
        border_width=border_width,
        step_deg=step_deg,
        pad=pad_val,
        glow=glow,
    )
    if len(_SPRITE_CACHE) >= _SPRITE_CACHE_MAX:
        # Evict oldest entry (Python dict preserves insertion order)
        _SPRITE_CACHE.pop(next(iter(_SPRITE_CACHE)))
    _SPRITE_CACHE[key] = cache
    return cache


def _make_metallic_gold_texture(size: int = 200) -> Image.Image:
    """
    Procedural brushed championship-gold texture with subtle radial starburst & equatorial
    engraved sheen bands so the Bucket Drop ball visibly gleams and spins in 3D.
    """
    coords = np.linspace(-1.0, 1.0, size, dtype=np.float32)
    gx, gy = np.meshgrid(coords, coords)
    r = np.sqrt(gx * gx + gy * gy)
    ang = np.arctan2(gy, gx)

    # Rich warm gold gradient + subtle metallic starburst + engraved meridian cross-bands
    base_r = 250.0 - 26.0 * np.clip(r, 0.0, 1.0)
    base_g = 194.0 - 46.0 * np.clip(r, 0.0, 1.0)
    base_b = 46.0 - 24.0 * np.clip(r, 0.0, 1.0)

    # Rotating brushed metallic facets (visible spin cue!)
    rays = 0.5 + 0.5 * np.cos(ang * 4.0)
    band = np.exp(-((gy) / 0.11) ** 2) * 0.24 + np.exp(-((gx) / 0.11) ** 2) * 0.16
    ring = np.exp(-((r - 0.54) / 0.065) ** 2) * 0.26
    crest_dot = np.exp(-(((gx - 0.42) ** 2 + (gy + 0.02) ** 2) / 0.025)) * 0.42
    boost = 0.88 + 0.16 * rays + band + ring + crest_dot

    rgb = np.empty((size, size, 3), dtype=np.uint8)
    rgb[:, :, 0] = np.clip(base_r * boost + 22.0 * crest_dot, 0.0, 255.0).astype(np.uint8)
    rgb[:, :, 1] = np.clip(base_g * boost + 38.0 * crest_dot, 0.0, 255.0).astype(np.uint8)
    rgb[:, :, 2] = np.clip(base_b * boost + 95.0 * crest_dot, 0.0, 255.0).astype(np.uint8)
    return Image.fromarray(rgb)


class MetallicBallCache(MarbleSpriteCache):
    """Pre-baked 3D metallic championship-gold spinning sphere (used by Bucket Drop)."""

    def __init__(
        self,
        diameter: int,
        rim_color: Color = (255, 224, 118),
        border_width: int = 3,
        step_deg: int = 5,
        pad: Optional[int] = None,
        glow: bool = True,
    ) -> None:
        tex = _make_metallic_gold_texture(max(160, min(240, diameter * 4)))
        super().__init__(
            flag_img=tex,
            code="__GOLD__",
            diameter=diameter,
            border_color=rim_color,
            border_width=border_width,
            step_deg=step_deg,
            pad=pad,
            glow=glow,
        )


# --------------------------------------------------------------------------- motion & impact FX
def _blend_white(col: Color, amount: float) -> Color:
    return (
        int(round(col[0] + (255 - col[0]) * amount)),
        int(round(col[1] + (255 - col[1]) * amount)),
        int(round(col[2] + (255 - col[2]) * amount)),
    )


def _sample_subrun(run: List[Tuple[float, float]], start_frac: float) -> List[Tuple[float, float]]:
    """Extracts the trailing sub-polyline starting at fractional arc progress `start_frac` in [0, 1)."""
    if start_frac <= 0.0 or len(run) <= 2:
        return run
    m = len(run)
    pos = start_frac * (m - 1)
    idx = min(m - 2, int(pos))
    t = pos - idx
    p0, p1 = run[idx], run[idx + 1]
    start_pt = (p0[0] + (p1[0] - p0[0]) * t, p0[1] + (p1[1] - p0[1]) * t)
    return [start_pt] + run[idx + 1:]


def _ribbon_polygon(sub: List[Tuple[float, float]], head_radius: float) -> List[Tuple[float, float]]:
    """Builds one continuous tapered teardrop ribbon polygon from tail point to `head_radius`."""
    m = len(sub)
    left: List[Tuple[float, float]] = []
    right: List[Tuple[float, float]] = []
    denom = float(max(1, m - 1))
    for i in range(m):
        if i == 0:
            dx, dy = sub[1][0] - sub[0][0], sub[1][1] - sub[0][1]
        elif i == m - 1:
            dx, dy = sub[-1][0] - sub[-2][0], sub[-1][1] - sub[-2][1]
        else:
            dx1, dy1 = sub[i][0] - sub[i - 1][0], sub[i][1] - sub[i - 1][1]
            dx2, dy2 = sub[i + 1][0] - sub[i][0], sub[i + 1][1] - sub[i][1]
            l1 = math.hypot(dx1, dy1) or 1.0
            l2 = math.hypot(dx2, dy2) or 1.0
            dx, dy = dx1 / l1 + dx2 / l2, dy1 / l1 + dy2 / l2
            if math.hypot(dx, dy) < 0.25:
                dx, dy = dx2, dy2
        ln = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / ln, dx / ln
        frac = i / denom
        rad = head_radius * (frac ** 1.25)
        px, py = sub[i]
        left.append((px + nx * rad, py + ny * rad))
        right.append((px - nx * rad, py - ny * rad))
    return left + list(reversed(right))


def draw_comet_trail(
    draw_rgba: ImageDraw.ImageDraw,
    points: Sequence[Tuple[float, float]],
    color: Color,
    max_radius: float,
    luminous: bool = True,
) -> None:
    """
    Draws a seam-free, alpha-blended tapered comet ribbon using nested continuous polygons
    (wide atmospheric tail -> mid glow -> bright luminous core -> hot head core).
    """
    n = len(points)
    if n < 2:
        return

    # Break into continuous sub-runs if a jump > 180px occurred (e.g. wrap/reset)
    runs: List[List[Tuple[float, float]]] = [[points[0]]]
    for pt in points[1:]:
        prev = runs[-1][-1]
        d = math.hypot(pt[0] - prev[0], pt[1] - prev[1])
        if d > 180.0:
            if len(runs[-1]) >= 2:
                runs.append([pt])
            else:
                runs[-1] = [pt]
        elif d >= 0.75:
            runs[-1].append(pt)

    mid_col = _blend_white(color, 0.30 if luminous else 0.15)
    hot_col = _blend_white(color, 0.65 if luminous else 0.38)
    layers = (
        (0.00, 1.00, color, 40 if luminous else 26),
        (0.28, 0.78, color, 56 if luminous else 38),
        (0.50, 0.48, mid_col, 88 if luminous else 60),
        (0.70, 0.26, hot_col, 128 if luminous else 84),
    )

    for run in runs:
        if len(run) < 2:
            continue
        for start_f, w_mult, col, alpha in layers:
            sub = _sample_subrun(run, start_f)
            if len(sub) < 2:
                continue
            poly = _ribbon_polygon(sub, max_radius * w_mult)
            draw_rgba.polygon(poly, fill=(col[0], col[1], col[2], alpha))


_AURA_SPRITE_CACHE: Dict[Tuple[int, Color, int], Image.Image] = {}


def _get_boost_aura_sprite(marble_radius: float, color: Color, pulse_step: int) -> Image.Image:
    """Pre-rendered antialiased radiant aura ring (avoids Pillow thick-ellipse stipple notches)."""
    r_int = max(8, int(round(marble_radius)))
    bc = (int(color[0]), int(color[1]), int(color[2]))
    key = (r_int, bc, pulse_step)
    cached = _AURA_SPRITE_CACHE.get(key)
    if cached is not None:
        return cached

    pulse = pulse_step / 8.0
    pad = 20
    out_s = (r_int + pad) * 2
    c = (out_s - 1) * 0.5
    coords = np.arange(out_s, dtype=np.float32) - c
    gx, gy = np.meshgrid(coords, coords)
    dist = np.sqrt(gx * gx + gy * gy)

    edge_fade = 1.0 - _smoothstep(r_int + pad - 4.0, r_int + pad - 0.5, dist)
    # Soft outer radiant bloom ring
    r_bloom = r_int + 8.5 + 2.5 * pulse
    a_bloom = (0.46 + 0.18 * pulse) * np.exp(-0.5 * ((dist - r_bloom) / 3.2) ** 2) * edge_fade

    # Crisp antialiased bright inner ring
    r_crisp = r_int + 5.2 + 1.5 * pulse
    a_crisp = (0.78 + 0.18 * pulse) * np.exp(-0.5 * ((dist - r_crisp) / 1.15) ** 2) * edge_fade

    col_base = np.array(bc, dtype=np.float32)
    col_bright = np.array(_blend_white(bc, 0.62), dtype=np.float32)

    pre = col_base[None, None, :] * a_bloom[:, :, None]
    alp = a_bloom.copy()
    inv_c = 1.0 - a_crisp
    pre = col_bright[None, None, :] * a_crisp[:, :, None] + pre * inv_c[:, :, None]
    alp = a_crisp + alp * inv_c

    safe_a = np.maximum(alp, 1e-5)[:, :, None]
    rgb = np.where(alp[:, :, None] > 1e-4, pre / safe_a, 0.0)
    rgba = np.empty((out_s, out_s, 4), dtype=np.uint8)
    rgba[:, :, :3] = np.clip(rgb + 0.5, 0.0, 255.0).astype(np.uint8)
    rgba[:, :, 3] = np.clip(alp * 255.0 + 0.5, 0.0, 255.0).astype(np.uint8)
    sprite = Image.fromarray(rgba)
    if len(_AURA_SPRITE_CACHE) > 64:
        _AURA_SPRITE_CACHE.clear()
    _AURA_SPRITE_CACHE[key] = sprite
    return sprite


def draw_boost_aura(
    draw_rgba: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    marble_radius: float,
    color: Color,
    t_sec: float,
    target: Optional[Image.Image] = None,
) -> None:
    """Antialiased radiant pulsing aura + orbiting glints around the Crowd Boost marble."""
    pulse = abs(math.sin(t_sec * 6.0))
    if target is not None:
        pulse_step = int(round(pulse * 8.0))
        sprite = _get_boost_aura_sprite(marble_radius, color, pulse_step)
        half = sprite.size[0] * 0.5
        target.paste(sprite, (int(round(cx - half)), int(round(cy - half))), sprite)
    else:
        bright = _blend_white(color, 0.55)
        for dr, col, alpha in (
            (9.5 + 2.5 * pulse, color, int(75 + 35 * pulse)),
            (7.5 + 2.0 * pulse, color, int(115 + 45 * pulse)),
            (5.2 + 1.5 * pulse, bright, int(185 + 55 * pulse)),
        ):
            rr = marble_radius + dr
            draw_rgba.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], outline=(col[0], col[1], col[2], alpha), width=1)

    # 4 subtle orbiting sparkle diamonds
    orbit_r = marble_radius + 8.5 + 1.5 * pulse
    base_ang = t_sec * 3.2
    for k in range(4):
        a = base_ang + k * (math.pi * 0.5)
        sx = cx + math.cos(a) * orbit_r
        sy = cy + math.sin(a) * orbit_r
        d = 3.2 if k % 2 == 0 else 2.4
        draw_rgba.polygon(
            [(sx, sy - d), (sx + d, sy), (sx, sy + d), (sx - d, sy)],
            fill=(255, 255, 255, 220),
        )


@dataclass
class _Spark:
    x: float
    y: float
    vx: float
    vy: float
    color: Color
    age: int
    ttl: int


@dataclass
class _Ring:
    x: float
    y: float
    r0: float
    r1: float
    color: Color
    age: int
    ttl: int


class ImpactSparkTracker:
    """
    Purely visual collision spark & shockwave tracker inferred from per-frame velocity jumps.
    Completely read-only on physics (zero impact on Pymunk simulation or saved replays) and
    handles repeated slow-motion frame indices cleanly.
    """

    def __init__(self, dv_threshold: float = 9.5, cooldown_frames: int = 4) -> None:
        self.dv_threshold = dv_threshold
        self.cooldown_frames = cooldown_frames
        self._prev_pos: Dict[str, Tuple[float, float]] = {}
        self._prev_vel: Dict[str, Tuple[float, float]] = {}
        self._last_spawn: Dict[str, int] = {}
        self._sparks: List[_Spark] = []
        self._rings: List[_Ring] = []
        self._last_f_idx: Optional[int] = None

    def reset(self) -> None:
        self._prev_pos.clear()
        self._prev_vel.clear()
        self._last_spawn.clear()
        self._sparks.clear()
        self._rings.clear()
        self._last_f_idx = None

    @staticmethod
    def _det_unit(seed_int: int) -> float:
        x = ((seed_int * 1103515245 + 12345) & 0x7FFFFFFF) / float(0x7FFFFFFF)
        return x

    def step_and_draw(
        self,
        draw_rgba: ImageDraw.ImageDraw,
        f_idx: int,
        positions: Dict[str, Tuple[float, float]],
        colors: Dict[str, Color],
        marble_radius: float,
        y_bounds: Tuple[float, float] = (320.0, 1520.0),
        x_bounds: Tuple[float, float] = (0.0, 1080.0),
        offset_y: float = 0.0,
    ) -> None:
        advance = self._last_f_idx is None or f_idx != self._last_f_idx
        if advance:
            if self._last_f_idx is not None and abs(f_idx - self._last_f_idx) > 4:
                self.reset()
            self._last_f_idx = f_idx

            # Detect hard bounce impulses from velocity delta
            for code, (x, y) in positions.items():
                prev = self._prev_pos.get(code)
                if prev is not None:
                    vx, vy = x - prev[0], y - prev[1]
                    pvel = self._prev_vel.get(code)
                    if pvel is not None:
                        dvx, dvy = vx - pvel[0], vy - pvel[1]
                        dv = math.hypot(dvx, dvy)
                        in_view = (x_bounds[0] <= x <= x_bounds[1]) and (y_bounds[0] <= y <= y_bounds[1])
                        last_f = self._last_spawn.get(code, -999)
                        if (
                            in_view
                            and self.dv_threshold <= dv <= 125.0
                            and (f_idx - last_f) >= self.cooldown_frames
                        ):
                            self._last_spawn[code] = f_idx
                            col = colors.get(code, (255, 220, 120))
                            strength = min(1.0, (dv - self.dv_threshold + 1.5) / 22.0)
                            ix = x - (dvx / dv) * marble_radius * 0.90
                            iy = y - (dvy / dv) * marble_radius * 0.90
                            if len(self._rings) < 16:
                                self._rings.append(
                                    _Ring(
                                        x=ix,
                                        y=iy,
                                        r0=4.0,
                                        r1=15.0 + 13.0 * strength,
                                        color=_blend_white(col, 0.55),
                                        age=0,
                                        ttl=6,
                                    )
                                )
                            base_ang = math.atan2(dvy, dvx)
                            n_sparks = 4 + int(3 * strength)
                            code_h = sum(ord(ch) * (k + 1) for k, ch in enumerate(code))
                            for si in range(n_sparks):
                                if len(self._sparks) >= 84:
                                    break
                                u1 = self._det_unit(f_idx * 97 + code_h * 31 + si * 17)
                                u2 = self._det_unit(f_idx * 53 + code_h * 19 + si * 29 + 7)
                                spread = (u1 - 0.5) * 2.5
                                spd = (3.8 + 6.8 * u2) * (0.75 + 0.55 * strength)
                                ang = base_ang + spread
                                self._sparks.append(
                                    _Spark(
                                        x=ix,
                                        y=iy,
                                        vx=math.cos(ang) * spd,
                                        vy=math.sin(ang) * spd,
                                        color=col,
                                        age=0,
                                        ttl=7,
                                    )
                                )
                    self._prev_vel[code] = (vx, vy)
                self._prev_pos[code] = (x, y)

            # Advance active particles
            next_rings: List[_Ring] = []
            for rg in self._rings:
                rg.age += 1
                if rg.age <= rg.ttl:
                    next_rings.append(rg)
            self._rings = next_rings

            next_sparks: List[_Spark] = []
            for sp in self._sparks:
                sp.age += 1
                if sp.age <= sp.ttl:
                    sp.x += sp.vx
                    sp.y += sp.vy
                    sp.vx *= 0.82
                    sp.vy *= 0.82
                    next_sparks.append(sp)
            self._sparks = next_sparks

        # Draw active shockwave rings
        for rg in self._rings:
            frac = rg.age / float(rg.ttl)
            rr = rg.r0 + (rg.r1 - rg.r0) * (1.0 - (1.0 - frac) ** 2)
            alpha = int(175 * (1.0 - frac))
            if alpha > 6:
                ry = rg.y + offset_y
                draw_rgba.ellipse(
                    [rg.x - rr, ry - rr, rg.x + rr, ry + rr],
                    outline=(rg.color[0], rg.color[1], rg.color[2], alpha),
                    width=2,
                )

        # Draw active sparks
        for sp in self._sparks:
            frac = sp.age / float(sp.ttl)
            fade = 1.0 - frac
            a_col = int(215 * fade)
            a_hot = int(245 * fade)
            if a_col <= 8:
                continue
            sy = sp.y + offset_y
            tx = sp.x - sp.vx * 1.35
            ty = sy - sp.vy * 1.35
            draw_rgba.line([(tx, ty), (sp.x, sy)], fill=(sp.color[0], sp.color[1], sp.color[2], a_col), width=3)
            sr = max(1.2, 2.6 * fade)
            draw_rgba.ellipse([sp.x - sr, sy - sr, sp.x + sr, sy + sr], fill=(255, 255, 255, a_hot))
