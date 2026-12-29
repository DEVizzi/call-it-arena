"""
Call It Arena — 12 Lustrous 3D Visual Worlds, 6 Colour Palettes & 4 Pure-Colour 3D Marble Finishes (`common/ball_race_themes.py`).

Zero flags here (flags belong exclusively to Slot B Country Marble League).
Combines with 10 true-stress physics games & 5 drop-synced music styles to guarantee
> 120 consecutive days with ZERO scenario + visual world repetition on YouTube & Instagram!
"""

import math
import random
from typing import Dict, List, Optional, Tuple

import numpy as np
from PIL import Image
import skia

from .ball_race_gfx import Color, make_skia_surface, pil_to_skia_image, skia_color
from .branding import VIDEO_HEIGHT, VIDEO_WIDTH

# 12 Distinct Lustrous 3D Studio Worlds
WORLD_THEMES: Dict[str, Dict[str, object]] = {
    "midnight_crystal": {
        "label": "Midnight Crystal",
        "bg_outer": (4, 7, 18), "bg_inner": (18, 30, 66), "chamber_bg": (7, 13, 28),
        "ring_style": "glass", "ring_core": (238, 248, 255), "ring_glow": (118, 188, 255), "crack_rgb": (232, 248, 255),
        "steel_base": (146, 166, 200), "steel_hi": (238, 245, 255), "steel_lo": (46, 58, 86),
        "title_rgb": (255, 255, 255), "sub_rgb": (166, 188, 224), "is_light": False, "grid_rgb": None, "bokeh": (112, 178, 255),
    },
    "molten_forge": {
        "label": "Molten Forge",
        "bg_outer": (14, 6, 7), "bg_inner": (48, 17, 13), "chamber_bg": (18, 9, 10),
        "ring_style": "bricks", "ring_core": (255, 202, 126), "ring_glow": (255, 92, 32), "crack_rgb": (255, 174, 64),
        "steel_base": (132, 118, 126), "steel_hi": (234, 204, 188), "steel_lo": (44, 34, 38),
        "title_rgb": (255, 244, 232), "sub_rgb": (224, 168, 144), "is_light": False, "grid_rgb": None, "bokeh": (255, 118, 48),
    },
    "arctic_glacier": {
        "label": "Arctic Glacier",
        "bg_outer": (3, 14, 28), "bg_inner": (14, 52, 86), "chamber_bg": (6, 22, 42),
        "ring_style": "glass", "ring_core": (228, 254, 255), "ring_glow": (54, 222, 255), "crack_rgb": (214, 252, 255),
        "steel_base": (132, 178, 212), "steel_hi": (232, 250, 255), "steel_lo": (38, 72, 102),
        "title_rgb": (244, 253, 255), "sub_rgb": (148, 212, 238), "is_light": False, "grid_rgb": None, "bokeh": (72, 226, 255),
    },
    "cyber_prism": {
        "label": "Cyber Prism",
        "bg_outer": (8, 4, 20), "bg_inner": (34, 12, 66), "chamber_bg": (11, 6, 26),
        "ring_style": "glass", "ring_core": (252, 234, 255), "ring_glow": (220, 72, 255), "crack_rgb": (255, 198, 255),
        "steel_base": (152, 136, 196), "steel_hi": (242, 224, 255), "steel_lo": (54, 40, 88),
        "title_rgb": (255, 255, 255), "sub_rgb": (200, 172, 238), "is_light": False, "grid_rgb": (162, 56, 255), "bokeh": (226, 86, 255),
    },
    "royal_obsidian": {
        "label": "Royal Gold",
        "bg_outer": (9, 8, 12), "bg_inner": (34, 26, 18), "chamber_bg": (12, 11, 16),
        "ring_style": "glass", "ring_core": (255, 244, 208), "ring_glow": (250, 190, 54), "crack_rgb": (255, 234, 160),
        "steel_base": (220, 176, 82), "steel_hi": (255, 244, 192), "steel_lo": (108, 74, 20),
        "title_rgb": (255, 248, 230), "sub_rgb": (218, 194, 146), "is_light": False, "grid_rgb": None, "bokeh": (255, 206, 84),
    },
    "solar_studio": {
        "label": "Titanium Studio",
        "bg_outer": (206, 216, 232), "bg_inner": (244, 248, 255), "chamber_bg": (222, 230, 244),
        "ring_style": "glass", "ring_core": (40, 52, 78), "ring_glow": (72, 118, 204), "crack_rgb": (255, 255, 255),
        "steel_base": (68, 80, 108), "steel_hi": (152, 168, 202), "steel_lo": (24, 30, 46),
        "title_rgb": (18, 24, 42), "sub_rgb": (74, 88, 120), "is_light": True, "grid_rgb": None, "bokeh": (255, 255, 255),
    },
    "rose_quartz": {
        "label": "Rose Quartz",
        "bg_outer": (20, 7, 16), "bg_inner": (58, 20, 44), "chamber_bg": (24, 10, 20),
        "ring_style": "glass", "ring_core": (255, 232, 242), "ring_glow": (255, 112, 174), "crack_rgb": (255, 214, 234),
        "steel_base": (214, 168, 152), "steel_hi": (255, 236, 224), "steel_lo": (104, 68, 62),
        "title_rgb": (255, 242, 248), "sub_rgb": (228, 174, 198), "is_light": False, "grid_rgb": None, "bokeh": (255, 128, 186),
    },
    "emerald_vault": {
        "label": "Emerald Vault",
        "bg_outer": (4, 15, 13), "bg_inner": (12, 48, 40), "chamber_bg": (6, 20, 18),
        "ring_style": "glass", "ring_core": (224, 255, 242), "ring_glow": (36, 232, 156), "crack_rgb": (206, 255, 234),
        "steel_base": (146, 176, 168), "steel_hi": (232, 250, 244), "steel_lo": (40, 66, 58),
        "title_rgb": (240, 255, 248), "sub_rgb": (142, 214, 186), "is_light": False, "grid_rgb": None, "bokeh": (48, 238, 168),
    },
    "amethyst_abyss": {
        "label": "Amethyst Crystal",
        "bg_outer": (10, 6, 22), "bg_inner": (38, 20, 76), "chamber_bg": (14, 9, 30),
        "ring_style": "glass", "ring_core": (244, 232, 255), "ring_glow": (168, 92, 255), "crack_rgb": (234, 212, 255),
        "steel_base": (158, 148, 198), "steel_hi": (240, 234, 255), "steel_lo": (56, 48, 92),
        "title_rgb": (250, 244, 255), "sub_rgb": (188, 172, 228), "is_light": False, "grid_rgb": None, "bokeh": (176, 108, 255),
    },
    "copper_steampunk": {
        "label": "Bronze Foundry",
        "bg_outer": (15, 10, 8), "bg_inner": (46, 28, 18), "chamber_bg": (20, 14, 10),
        "ring_style": "bricks", "ring_core": (255, 216, 174), "ring_glow": (228, 132, 62), "crack_rgb": (255, 198, 126),
        "steel_base": (196, 128, 78), "steel_hi": (252, 214, 174), "steel_lo": (84, 48, 24),
        "title_rgb": (255, 244, 230), "sub_rgb": (214, 176, 144), "is_light": False, "grid_rgb": None, "bokeh": (242, 154, 78),
    },
    "ocean_biolum": {
        "label": "Bioluminescent Reef",
        "bg_outer": (3, 12, 20), "bg_inner": (8, 46, 62), "chamber_bg": (5, 18, 28),
        "ring_style": "glass", "ring_core": (216, 255, 252), "ring_glow": (20, 232, 218), "crack_rgb": (198, 255, 250),
        "steel_base": (124, 174, 184), "steel_hi": (226, 252, 255), "steel_lo": (34, 68, 78),
        "title_rgb": (238, 255, 254), "sub_rgb": (136, 216, 214), "is_light": False, "grid_rgb": None, "bokeh": (36, 242, 226),
    },
    "crimson_velvet": {
        "label": "Ruby Velvet",
        "bg_outer": (16, 4, 9), "bg_inner": (52, 12, 26), "chamber_bg": (20, 6, 12),
        "ring_style": "glass", "ring_core": (255, 228, 236), "ring_glow": (255, 48, 92), "crack_rgb": (255, 198, 212),
        "steel_base": (140, 134, 148), "steel_hi": (234, 226, 240), "steel_lo": (48, 42, 54),
        "title_rgb": (255, 242, 246), "sub_rgb": (220, 162, 180), "is_light": False, "grid_rgb": None, "bokeh": (255, 68, 112),
    },
}
WORLD_KEYS: List[str] = list(WORLD_THEMES.keys())

# 4 Pure-Colour Lustrous 3D Marble Finishes (ZERO flags!)
MARBLE_FINISHES: List[str] = [
    "crystal_gem",
    "liquid_chrome",
    "nebula_pearl",
    "aurora_glass",
]

# 6 Distinct 4-Colour Faction Swatch Sets (so Colour Battles stay visually fresh!)
COLOUR_PALETTE_SETS: List[List[Dict[str, object]]] = [
    [
        {"key": "RED", "name": "Red", "emoji": "🔴", "rgb": (255, 56, 92), "hi": (255, 158, 178), "lo": (146, 20, 48)},
        {"key": "BLUE", "name": "Blue", "emoji": "🔵", "rgb": (42, 152, 255), "hi": (146, 212, 255), "lo": (16, 70, 154)},
        {"key": "YELLOW", "name": "Gold", "emoji": "🟡", "rgb": (252, 202, 28), "hi": (255, 242, 146), "lo": (148, 108, 10)},
        {"key": "GREEN", "name": "Green", "emoji": "🟢", "rgb": (30, 222, 132), "hi": (142, 252, 198), "lo": (12, 116, 64)},
    ],
    [
        {"key": "PINK", "name": "Pink", "emoji": "🩷", "rgb": (255, 74, 172), "hi": (255, 174, 222), "lo": (148, 22, 92)},
        {"key": "CYAN", "name": "Cyan", "emoji": "🩵", "rgb": (24, 224, 255), "hi": (162, 246, 255), "lo": (10, 108, 138)},
        {"key": "LIME", "name": "Lime", "emoji": "🟢", "rgb": (144, 242, 42), "hi": (212, 255, 148), "lo": (66, 128, 14)},
        {"key": "ORANGE", "name": "Amber", "emoji": "🟠", "rgb": (255, 146, 36), "hi": (255, 208, 132), "lo": (148, 68, 10)},
    ],
    [
        {"key": "RUBY", "name": "Ruby", "emoji": "🔴", "rgb": (236, 36, 72), "hi": (255, 138, 162), "lo": (124, 12, 34)},
        {"key": "VIOLET", "name": "Violet", "emoji": "🟣", "rgb": (176, 86, 255), "hi": (222, 174, 255), "lo": (84, 32, 148)},
        {"key": "TOPAZ", "name": "Topaz", "emoji": "🟡", "rgb": (255, 188, 44), "hi": (255, 232, 148), "lo": (146, 94, 12)},
        {"key": "TEAL", "name": "Teal", "emoji": "🩵", "rgb": (22, 214, 192), "hi": (142, 248, 236), "lo": (10, 106, 96)},
    ],
    [
        {"key": "CORAL", "name": "Coral", "emoji": "🔴", "rgb": (255, 104, 114), "hi": (255, 188, 194), "lo": (152, 42, 52)},
        {"key": "SKY", "name": "Sky", "emoji": "🔵", "rgb": (78, 178, 255), "hi": (176, 224, 255), "lo": (28, 86, 156)},
        {"key": "LEMON", "name": "Lemon", "emoji": "🟡", "rgb": (248, 222, 56), "hi": (255, 246, 168), "lo": (142, 124, 18)},
        {"key": "MINT", "name": "Mint", "emoji": "🟢", "rgb": (66, 236, 168), "hi": (172, 255, 222), "lo": (24, 124, 84)},
    ],
]

OVERFLOW_PALETTES: List[List[Color]] = [
    [(255, 96, 148), (58, 232, 176), (255, 206, 62), (72, 184, 255), (255, 148, 88), (192, 128, 255)],
    [(255, 72, 118), (255, 176, 52), (255, 226, 92), (255, 122, 74), (242, 92, 184), (255, 204, 146)],
    [(42, 228, 255), (86, 152, 255), (146, 248, 232), (178, 122, 255), (92, 214, 255), (218, 246, 255)],
    [(255, 198, 72), (238, 168, 142), (246, 232, 188), (255, 122, 164), (176, 224, 255), (194, 148, 255)],
]


BACKGROUND_STYLES: List[str] = ["home_table", "dark_themed", "physical_desk"]


def build_world_backdrop(
    world_key: str,
    cx: float,
    cy: float,
    arena_r: float,
    seed: int = 42,
    chamber_path: Optional[skia.Path] = None,
    background_style: str = "dark_themed",
    shape_key: str = "mason_jar",
) -> skia.Image:
    """
    Configurable background theme system:
    1. `dark_themed` (default): Low-luminance (10-18% brightness) figure-ground contrast with
       heavily blurred (`sigma >= 20px`) container-matched environmental cues (workshop blueprint
       grid for bulbs/pistons, out-of-focus alchemist shelf silhouettes for flasks/jars, studio bokeh).
    2. `physical_desk` (optional A/B mode paired with `render_style="physical"`): Shallow-DOF
       warm walnut/oak workbench tabletop horizon, soft top-left studio key light, and grounded
       contact shadow beneath the container base.
    """
    spec = WORLD_THEMES.get(world_key, WORLD_THEMES["midnight_crystal"])
    bg_out: Color = spec["bg_outer"]  # type: ignore[assignment]
    bg_in: Color = spec["bg_inner"]  # type: ignore[assignment]
    ch_bg: Color = spec["chamber_bg"]  # type: ignore[assignment]
    grid_rgb: Optional[Color] = spec["grid_rgb"]  # type: ignore[assignment]
    bokeh_rgb: Color = spec["bokeh"]  # type: ignore[assignment]
    is_light: bool = bool(spec["is_light"])

    surf = make_skia_surface(VIDEO_WIDTH, VIDEO_HEIGHT)
    c = surf.getCanvas()
    rng = random.Random(seed ^ 0xB04E)

    if background_style == "physical_desk":
        # 1. Shallow-DOF warm studio wall backdrop (top-left key light)
        wall_sh = skia.GradientShader.MakeRadial(
            center=(cx - 260.0, 320.0),
            radius=1350.0,
            colors=[skia_color((226, 214, 198)), skia_color((178, 164, 148)), skia_color((116, 104, 92))],
            positions=[0.0, 0.55, 1.0],
        )
        c.drawRect(skia.Rect.MakeWH(VIDEO_WIDTH, VIDEO_HEIGHT), skia.Paint(AntiAlias=True, Dither=True, Shader=wall_sh))

        # Soft out-of-focus warm window bokeh on wall (`sigma = 32px`)
        p_wb = skia.Paint(AntiAlias=True, Color=skia_color((255, 246, 228), 55))
        p_wb.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, 32.0))
        c.drawRect(skia.Rect.MakeLTRB(40.0, 120.0, 380.0, 620.0), p_wb)

        # 2. Warm walnut/oak workbench tabletop horizon (`y = cy + arena_r - 20` -> bottom)
        desk_y = cy + arena_r - 22.0
        desk_sh = skia.GradientShader.MakeLinear(
            points=[(0.0, desk_y), (0.0, float(VIDEO_HEIGHT))],
            colors=[skia_color((136, 98, 66)), skia_color((96, 66, 42)), skia_color((58, 38, 24))],
            positions=[0.0, 0.45, 1.0],
        )
        c.drawRect(skia.Rect.MakeLTRB(0.0, desk_y, float(VIDEO_WIDTH), float(VIDEO_HEIGHT)), skia.Paint(AntiAlias=True, Dither=True, Shader=desk_sh))
        # Subtle blurred horizon edge & wood-grain streaks
        p_edge = skia.Paint(AntiAlias=True, Color=skia_color((188, 148, 108), 90))
        p_edge.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, 6.0))
        c.drawRect(skia.Rect.MakeLTRB(0.0, desk_y - 3.0, float(VIDEO_WIDTH), desk_y + 6.0), p_edge)
        p_grain = skia.Paint(AntiAlias=True, StrokeWidth=2.5, Color=skia_color((52, 32, 18), 38))
        p_grain.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, 3.0))
        for gi in range(18):
            gy = desk_y + 18.0 + gi * 36.0
            c.drawLine(0.0, gy, float(VIDEO_WIDTH), gy + rng.uniform(-8.0, 8.0), p_grain)

        # 3. Grounded contact shadow directly beneath the container base!
        p_gnd = skia.Paint(AntiAlias=True, Color=skia_color((24, 14, 8), 165))
        p_gnd.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, 24.0))
        c.drawOval(skia.Rect.MakeLTRB(cx - arena_r * 0.78, cy + arena_r - 12.0, cx + arena_r * 0.78, cy + arena_r + 52.0), p_gnd)
        p_core = skia.Paint(AntiAlias=True, Color=skia_color((14, 8, 4), 195))
        p_core.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, 10.0))
        c.drawOval(skia.Rect.MakeLTRB(cx - arena_r * 0.56, cy + arena_r + 2.0, cx + arena_r * 0.56, cy + arena_r + 32.0), p_core)

        # 4. Optical translucent glass interior bowl (subtle contrast-backing so balls pop on desk mode)
        if chamber_path is None:
            chamber_path = skia.Path()
            chamber_path.addCircle(cx, cy, arena_r + 2.0)
        bowl_sh = skia.GradientShader.MakeRadial(
            center=(cx - arena_r * 0.25, cy - arena_r * 0.25),
            radius=arena_r * 1.4,
            colors=[skia_color((238, 242, 246), 115), skia_color((206, 214, 224), 95), skia_color((144, 152, 166), 125)],
            positions=[0.0, 0.58, 1.0],
        )
        c.drawPath(chamber_path, skia.Paint(AntiAlias=True, Dither=True, Shader=bowl_sh))

        # Subtle outer vignette to keep focus dead-center
        vig = skia.GradientShader.MakeRadial(
            center=(cx, cy),
            radius=1160.0,
            colors=[skia_color((0, 0, 0), 0), skia_color((20, 14, 8), 88)],
            positions=[0.62, 1.0],
        )
        c.drawRect(skia.Rect.MakeWH(VIDEO_WIDTH, VIDEO_HEIGHT), skia.Paint(Shader=vig))
        return surf.makeImageSnapshot()

    # ---- DEFAULT: `dark_themed` (10-18% luminance contrast-safe + blurred container-matched cues) ----
    # Clamp outer/inner to dark contrast-safe luminance even if a bright theme key was passed
    if is_light:
        bg_out = (12, 16, 26)
        bg_in = (28, 36, 56)
        ch_bg = (14, 19, 32)
        is_light = False

    mid = (
        int(bg_out[0] * 0.58 + bg_in[0] * 0.42),
        int(bg_out[1] * 0.58 + bg_in[1] * 0.42),
        int(bg_out[2] * 0.58 + bg_in[2] * 0.42),
    )
    sh = skia.GradientShader.MakeRadial(
        center=(cx, cy),
        radius=1050.0,
        colors=[skia_color(bg_in), skia_color(mid), skia_color(bg_out)],
        positions=[0.0, 0.48, 1.0],
    )
    c.drawRect(skia.Rect.MakeWH(VIDEO_WIDTH, VIDEO_HEIGHT), skia.Paint(AntiAlias=True, Dither=True, Shader=sh))

    # Container-matched heavily blurred (`sigma >= 20px`) environmental storytelling cues!
    if shape_key in ("light_bulb", "bell_jar", "magnifying_glass", "lantern_jar"):
        # Faint technical blueprint grid (5% opacity) + warm dim workshop bokeh motes
        p_bp = skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=1.2, Color=skia_color(bokeh_rgb, 14))
        for gx in range(0, VIDEO_WIDTH + 1, 72):
            c.drawLine(float(gx), 0.0, float(gx), float(VIDEO_HEIGHT), p_bp)
        for gy in range(0, VIDEO_HEIGHT + 1, 72):
            c.drawLine(0.0, float(gy), float(VIDEO_WIDTH), float(gy), p_bp)
        p_bok = skia.Paint(AntiAlias=True)
        p_bok.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, 22.0))
        for _ in range(16):
            bx = rng.uniform(30.0, VIDEO_WIDTH - 30.0)
            by = rng.uniform(80.0, VIDEO_HEIGHT - 120.0)
            if math.hypot(bx - cx, by - cy) < arena_r + 45.0:
                continue
            p_bok.setColor(skia_color(bokeh_rgb, rng.randint(14, 34)))
            c.drawCircle(bx, by, rng.uniform(22.0, 62.0), p_bok)
    elif shape_key in ("potion_flask", "mason_jar", "honey_jar", "milk_bottle", "glass_bowl", "candy_jar", "coffee_pot", "glass_teapot"):
        # Dark out-of-focus kitchen/alchemist shelf silhouettes (`sigma = 24px`) + faint caustic mist
        p_shelf = skia.Paint(AntiAlias=True, Color=skia_color((0, 0, 0), 95))
        p_shelf.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, 22.0))
        for sy in (520.0, 1280.0):
            c.drawRect(skia.Rect.MakeLTRB(0.0, sy, float(VIDEO_WIDTH), sy + 28.0), p_shelf)
        # Blurred background bottle silhouettes on shelves
        for sx, sw, sh_h in ((95.0, 68.0, 145.0), (190.0, 52.0, 110.0), (885.0, 62.0, 138.0), (965.0, 54.0, 104.0)):
            c.drawRRect(skia.RRect.MakeRectXY(skia.Rect.MakeLTRB(sx, 520.0 - sh_h, sx + sw, 520.0), 18.0, 18.0), p_shelf)
        # Faint colored caustic mist glow
        p_mist = skia.Paint(AntiAlias=True, Color=skia_color(bokeh_rgb, 24))
        p_mist.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, 36.0))
        c.drawOval(skia.Rect.MakeLTRB(cx - arena_r * 1.1, cy - arena_r * 0.4, cx + arena_r * 1.1, cy + arena_r * 1.25), p_mist)
    else:
        # Soft blurred studio bokeh for collector objects (snow globe, pocket watch, ornament, perfume, fishbowl)
        p_bok = skia.Paint(AntiAlias=True)
        p_bok.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, 22.0))
        for _ in range(16):
            bx = rng.uniform(30.0, VIDEO_WIDTH - 30.0)
            by = rng.uniform(60.0, VIDEO_HEIGHT - 80.0)
            if math.hypot(bx - cx, by - cy) < arena_r + 50.0:
                continue
            p_bok.setColor(skia_color(bokeh_rgb, rng.randint(14, 34)))
            c.drawCircle(bx, by, rng.uniform(20.0, 56.0), p_bok)

    if grid_rgb is not None:
        p_g = skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=1.5, Color=skia_color(grid_rgb, 34))
        horizon_y = 1380.0
        for i in range(1, 12):
            t = (i / 11.0) ** 1.85
            y = horizon_y + t * (VIDEO_HEIGHT - horizon_y)
            c.drawLine(0.0, y, float(VIDEO_WIDTH), y, p_g)
        for k in range(-9, 10):
            c.drawLine(cx + k * 24.0, horizon_y, cx + k * 145.0, float(VIDEO_HEIGHT), p_g)

    p_gnd = skia.Paint(AntiAlias=True, Color=skia_color((0, 0, 0), 175))
    p_gnd.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, 36.0))
    c.drawOval(skia.Rect.MakeLTRB(cx - arena_r * 0.92, cy + arena_r - 36.0, cx + arena_r * 0.92, cy + arena_r + 68.0), p_gnd)

    if chamber_path is None:
        chamber_path = skia.Path()
        chamber_path.addCircle(cx, cy, arena_r + 2.0)

    p_ao = skia.Paint(AntiAlias=True, Color=skia_color((0, 0, 0), 165))
    p_ao.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, 28.0))
    c.save()
    c.translate(0.0, 12.0)
    c.drawPath(chamber_path, p_ao)
    c.restore()

    ch_hi = (min(255, ch_bg[0] + 20), min(255, ch_bg[1] + 24), min(255, ch_bg[2] + 32))
    ch_lo = (max(0, ch_bg[0] - 8), max(0, ch_bg[1] - 8), max(0, ch_bg[2] - 10))
    bowl_sh = skia.GradientShader.MakeRadial(
        center=(cx - arena_r * 0.24, cy - arena_r * 0.28),
        radius=arena_r * 1.38,
        colors=[skia_color(ch_hi), skia_color(ch_bg), skia_color(ch_lo)],
        positions=[0.0, 0.58, 1.0],
    )
    c.drawPath(chamber_path, skia.Paint(AntiAlias=True, Dither=True, Shader=bowl_sh))

    p_in = skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=16.0, StrokeJoin=skia.Paint.kRound_Join, Color=skia_color((0, 0, 0), 108))
    p_in.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, 11.0))
    c.drawPath(chamber_path, p_in)

    # Subtle outer vignette to keep focus dead-center & luminance low
    vig = skia.GradientShader.MakeRadial(
        center=(cx, cy),
        radius=1120.0,
        colors=[skia_color((0, 0, 0), 0), skia_color((0, 0, 0), 110)],
        positions=[0.58, 1.0],
    )
    c.drawRect(skia.Rect.MakeWH(VIDEO_WIDTH, VIDEO_HEIGHT), skia.Paint(Shader=vig))
    return surf.makeImageSnapshot()


def build_crystal_glass_ring_image(
    radius: float,
    core_rgb: Color,
    glow_rgb: Color,
    thickness: float = 24.0,
    pad: int = 74,
    is_light: bool = False,
) -> skia.Image:
    """Lustrous 3D double-walled refractive crystal-glass circle with curved specular sheen."""
    size = int(math.ceil((radius + thickness + pad) * 2))
    cx = cy = size * 0.5
    surf = make_skia_surface(size, size)
    c = surf.getCanvas()
    c.clear(skia.ColorTRANSPARENT)

    mid_r = radius + thickness * 0.5

    p_bloom = skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=thickness * 2.0, Color=skia_color(glow_rgb, 68 if is_light else 125))
    p_bloom.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, 24.0))
    c.drawCircle(cx, cy, mid_r, p_bloom)

    # Frosted refractive glass body
    c.drawCircle(cx, cy, mid_r, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=thickness, Color=skia_color(glow_rgb, 62 if is_light else 54)))
    c.drawCircle(cx, cy, mid_r, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=thickness * 0.55, Color=skia_color((255, 255, 255), 34)))

    # Double refractive glass rim edges
    c.drawCircle(cx, cy, radius + 1.6, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=4.0, Color=skia_color(core_rgb, 248)))
    c.drawCircle(cx, cy, radius + thickness - 1.6, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=2.8, Color=skia_color(core_rgb, 200)))

    # Wet 3D glass specular highlight crescents
    glint_rect = skia.Rect.MakeLTRB(cx - mid_r, cy - mid_r, cx + mid_r, cy + mid_r)
    p_glint = skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=thickness * 0.36, StrokeCap=skia.Paint.kRound_Cap, Color=skia_color((255, 255, 255), 165 if not is_light else 225))
    p_glint.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, 2.2))
    c.drawArc(glint_rect, 204.0, 62.0, False, p_glint)
    c.drawArc(glint_rect, 26.0, 36.0, False, p_glint)
    c.drawArc(glint_rect, 118.0, 18.0, False, p_glint)

    return surf.makeImageSnapshot()


def generate_glass_cracks(
    cx: float,
    cy: float,
    inner_r: float,
    outer_r: float,
    seed: int,
    num_clusters: int = 20,
) -> List[Dict[str, object]]:
    rng = random.Random(seed ^ 0xC4AC)
    cracks: List[Dict[str, object]] = []
    for i in range(num_clusters):
        base_ang = (2.0 * math.pi * i) / num_clusters + rng.uniform(-0.12, 0.12)
        bottom_bias = 1.0 - abs(((base_ang - math.pi * 0.5 + math.pi) % (2.0 * math.pi)) - math.pi) / math.pi
        threshold = min(0.98, max(0.68, 0.70 + (1.0 - bottom_bias * 0.45) * 0.18 + rng.uniform(0.0, 0.12)))

        segs: List[Tuple[Tuple[float, float], Tuple[float, float], float]] = []
        p0 = (cx + math.cos(base_ang) * inner_r, cy + math.sin(base_ang) * inner_r)
        mid_ang = base_ang + rng.uniform(-0.04, 0.04)
        p1 = (cx + math.cos(mid_ang) * (inner_r + (outer_r - inner_r) * 0.55), cy + math.sin(mid_ang) * (inner_r + (outer_r - inner_r) * 0.55))
        p2 = (cx + math.cos(mid_ang + rng.uniform(-0.05, 0.05)) * (outer_r + 4.0), cy + math.sin(mid_ang + rng.uniform(-0.05, 0.05)) * (outer_r + 4.0))
        segs.append((p0, p1, 2.5))
        segs.append((p1, p2, 2.1))
        for sign in (-1.0, 1.0):
            fa = mid_ang + sign * rng.uniform(0.06, 0.16)
            fr = rng.uniform(inner_r + 2.0, outer_r - 2.0)
            segs.append((p1, (cx + math.cos(fa) * fr, cy + math.sin(fa) * fr), 1.6))
        cracks.append({"threshold": threshold, "segs": segs})
    cracks.sort(key=lambda c: float(c["threshold"]))
    return cracks


def draw_glass_cracks(canvas: skia.Canvas, cracks: List[Dict[str, object]], pressure: float, crack_rgb: Color) -> None:
    if pressure < 0.66:
        return
    p_glow = skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeCap=skia.Paint.kRound_Cap)
    p_glow.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, 4.0))
    p_core = skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeCap=skia.Paint.kRound_Cap)
    for cr in cracks:
        th = float(cr["threshold"])
        if pressure < th:
            continue
        vis = min(1.0, (pressure - th) / 0.07)
        p_glow.setColor(skia_color(crack_rgb, int(190 * vis)))
        p_core.setColor(skia_color((255, 255, 255), int(250 * vis)))
        for p0, p1, w in cr["segs"]:  # type: ignore[attr-defined]
            p_glow.setStrokeWidth(w * 2.4)
            p_core.setStrokeWidth(w)
            canvas.drawLine(p0[0], p0[1], p1[0], p1[1], p_glow)
            canvas.drawLine(p0[0], p0[1], p1[0], p1[1], p_core)


def make_glass_shatter_shards(
    cx: float,
    cy: float,
    inner_r: float,
    outer_r: float,
    count: int,
    rng: random.Random,
    accent_rgb: Color,
) -> List[Dict[str, object]]:
    shards: List[Dict[str, object]] = []
    step = (2.0 * math.pi) / count
    for i in range(count):
        ang = i * step + rng.uniform(-0.04, 0.04)
        rad = rng.uniform(inner_r, outer_r)
        spd = rng.uniform(360.0, 880.0)
        sz = rng.uniform(18.0, 42.0)
        poly = [(-sz * 0.68, -sz * 0.24), (sz * 0.74, -sz * 0.08), (sz * 0.24, sz * 0.36), (-sz * 0.44, sz * 0.28)]
        shards.append({
            "x": cx + math.cos(ang) * rad, "y": cy + math.sin(ang) * rad,
            "vx": math.cos(ang) * spd + rng.uniform(-90.0, 90.0), "vy": math.sin(ang) * spd - rng.uniform(80.0, 280.0),
            "rot": ang + math.pi * 0.5, "vrot": rng.uniform(-11.0, 11.0),
            "poly": poly, "tinted": (i % 3 == 0), "accent": accent_rgb,
        })
    return shards


def draw_glass_shatter_shards(
    canvas: skia.Canvas,
    shards: List[Dict[str, object]],
    core_rgb: Color,
    glow_rgb: Optional[Color] = None,
    render_style: str = "neon",
) -> None:
    """
    Renders actual container wall-segment shards inheriting exact container neon stroke /
    optical glass tint, specular highlight edge, and clean alpha fade!
    """
    for sh in shards:
        x, y = float(sh["x"]), float(sh["y"])
        alpha_f = max(0.0, min(1.0, float(sh.get("alpha", 1.0))))
        if alpha_f <= 0.02 or not (-120.0 <= x <= VIDEO_WIDTH + 120.0 and -120.0 <= y <= VIDEO_HEIGHT + 120.0):
            continue
        sh_core: Color = sh.get("core", core_rgb)  # type: ignore[assignment]
        sh_glow: Color = sh.get("glow", glow_rgb or core_rgb)  # type: ignore[assignment]
        canvas.save()
        canvas.translate(x, y)
        canvas.rotate(math.degrees(float(sh["rot"])))
        path = skia.Path()
        path.addPoly(sh["poly"], True)  # type: ignore[arg-type]
        if render_style == "physical":
            canvas.drawPath(path, skia.Paint(AntiAlias=True, Color=skia_color((216, 232, 240), int(120 * alpha_f))))
            canvas.drawPath(path, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=2.6, Color=skia_color((255, 255, 255), int(235 * alpha_f))))
            canvas.drawPath(path, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=1.2, Color=skia_color((56, 72, 82), int(165 * alpha_f))))
        else:
            # Subtle theme glow + frosted glass fill + exact container core specular rim
            canvas.drawPath(path, skia.Paint(AntiAlias=True, Color=skia_color(sh_glow, int(115 * alpha_f))))
            canvas.drawPath(path, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=3.0, StrokeJoin=skia.Paint.kRound_Join, Color=skia_color(sh_core, int(245 * alpha_f))))
            canvas.drawPath(path, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=1.4, StrokeJoin=skia.Paint.kRound_Join, Color=skia_color((255, 255, 255), int(215 * alpha_f))))
        canvas.restore()


class LustrousMarbleCache:
    """
    Pre-bakes 2x supersampled cinema-grade 3D pure-colour marble sprites with 4 lustrous finishes:
    - `crystal_gem`: deep refractive jewel sphere + wet specular crescent + caustic core + Fresnel rim
    - `liquid_chrome`: mirror-anodized chrome sphere with dual studio horizon reflection bands
    - `nebula_pearl`: swirling opalescent pearl clear-coat glass sphere
    - `aurora_glass`: luminous candy-glass orb with glowing inner gradient & radiant rim
    Every sprite includes a subtle grounded contact shadow crescent for genuine 3D pop!
    """

    def __init__(self, finish: str = "crystal_gem") -> None:
        self.finish = finish if finish in MARBLE_FINISHES else "crystal_gem"
        self._cache: Dict[Tuple[Color, int, bool], Tuple[skia.Image, float]] = {}

    def get(self, color: Color, radius: float, stressed: bool = False) -> Tuple[skia.Image, float]:
        r = max(4, int(round(radius)))
        key = (color, r, stressed)
        hit = self._cache.get(key)
        if hit is not None:
            return hit

        scale = 2
        sr = r * scale
        pad = 3 * scale
        dim = (sr + pad) * 2
        yy, xx = np.mgrid[0:dim, 0:dim].astype(np.float32)
        c = (dim - 1) * 0.5
        nx = (xx - c) / float(sr)
        ny = (yy - c) / float(sr)
        r2 = nx * nx + ny * ny
        inside = r2 <= 1.0
        nz = np.sqrt(np.clip(1.0 - r2, 0.0, 1.0))

        # Base colour surface modulation per finish
        base_rgb = np.zeros((dim, dim, 3), dtype=np.float32)
        for ch in range(3):
            base_rgb[:, :, ch] = float(color[ch])

        if self.finish == "nebula_pearl":
            swirl = np.sin((ny * 4.5 + nx * 2.2) * np.pi) * 0.5 + 0.5
            for ch in range(3):
                hi = min(255.0, color[ch] * 1.30 + 48.0)
                lo = max(0.0, color[ch] * 0.58)
                base_rgb[:, :, ch] = lo + (hi - lo) * swirl
        elif self.finish == "aurora_glass":
            core_g = np.clip(1.0 - np.sqrt(r2), 0.0, 1.0) ** 1.3
            for ch in range(3):
                base_rgb[:, :, ch] = np.clip(color[ch] * (0.72 + 0.52 * core_g) + 32.0 * core_g, 0, 255)

        # Dual studio softbox key lights + piercing wet specular + secondary rim dot + Fresnel + caustic
        ndotl = np.clip(nx * (-0.45) + ny * (-0.52) + nz * 0.72, 0.0, 1.0)
        spec_pin = np.clip(nx * (-0.28) + ny * (-0.32) + nz * 0.90, 0.0, 1.0) ** 56.0
        spec_rim2 = np.clip(nx * 0.42 + ny * (-0.38) + nz * 0.82, 0.0, 1.0) ** 34.0 * 0.42
        spec_glaze = np.clip(nx * (-0.24) + ny * (-0.30) + nz * 0.92, 0.0, 1.0) ** 10.0
        fresnel = np.clip(1.0 - nz, 0.0, 1.0) ** 2.3 * np.clip(ny * 0.50 + 0.58, 0.0, 1.0)
        caustic = np.clip(1.0 - np.hypot(nx - 0.30, ny - 0.34) * 1.55, 0.0, 1.0) ** 2.0 * 0.38

        if self.finish == "liquid_chrome":
            env_band = np.exp(-((ny + 0.18 + 0.15 * nx * nx) * 4.2) ** 2) * 0.78
            env_bot = np.exp(-((ny - 0.58) * 3.8) ** 2) * 0.40
            diffuse = 0.30 + 0.78 * ndotl
            spec_add = 0.98 * spec_pin + spec_rim2 + 0.28 * spec_glaze + 0.45 * env_band + 0.24 * env_bot + 0.34 * fresnel
        else:
            diffuse = 0.42 + 0.68 * ndotl
            spec_add = 0.96 * spec_pin + spec_rim2 + 0.20 * spec_glaze + 0.30 * fresnel + caustic

        rgba = np.zeros((dim, dim, 4), dtype=np.uint8)
        for ch in range(3):
            v = base_rgb[:, :, ch] * diffuse + 255.0 * spec_add
            if stressed:
                v = v * 0.38 + 255.0 * 0.62
            rgba[:, :, ch] = np.clip(v, 0, 255).astype(np.uint8)

        # Subtle lower-right ambient contact shadow beneath the sphere
        sh_dist = np.hypot(nx - 0.10, ny - 0.14) * sr
        sh_alpha = np.clip((sr + 1.8 - sh_dist) / 3.2, 0.0, 1.0) * 90.0

        dist_px = np.sqrt(r2) * sr
        sphere_alpha = np.clip((sr + 0.75 - dist_px) / 1.5, 0.0, 1.0) * 255.0
        final_a = np.where(inside | (dist_px <= sr + 0.95), sphere_alpha, sh_alpha)
        rgba[:, :, 3] = np.clip(final_a, 0, 255).astype(np.uint8)
        # Keep shadow pixels dark
        shadow_only = ~(inside | (dist_px <= sr + 0.95))
        rgba[shadow_only, 0] = 0
        rgba[shadow_only, 1] = 0
        rgba[shadow_only, 2] = 0

        out_dim = dim // scale
        pil_img = Image.fromarray(rgba, mode="RGBA").resize((out_dim, out_dim), Image.Resampling.LANCZOS)
        sk_img = pil_to_skia_image(pil_img)
        res = (sk_img, sk_img.width() * 0.5)
        self._cache[key] = res
        return res
