"""
Call It Arena — Ultra-Lustrous 3D Skia Vector, Metallic Shader & Glitter FX Toolkit (`common/ball_race_gfx.py`).

Backed by `skia-python` (Chrome's C++ 2D/shader engine):
- 5-stop lustrous 3D metallic chrome/anodized gradients with specular ribbon highlights & cast shadows.
- Machined 3D rim bearings with concentric chamfers & specular rivets.
- Curved 3D keystone masonry/forged-iron bricks with radial bevel depth.
- Stunning `GlitterFx`: expanding luminous prism shockwave rings + twinkling 4-point diamond stars +
  iridescent crystal micro-dust on EVERY marble fracture and glass supernova burst!
"""

from dataclasses import dataclass
import math
from typing import Dict, List, Optional, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFilter
import skia

from .branding import VIDEO_HEIGHT, VIDEO_WIDTH, get_font

Color = Tuple[int, int, int]
Point = Tuple[float, float]


def skia_color(rgb: Color, alpha: int = 255) -> int:
    return skia.ColorSetARGB(int(max(0, min(255, alpha))), int(rgb[0]), int(rgb[1]), int(rgb[2]))


def make_skia_surface(width: int = VIDEO_WIDTH, height: int = VIDEO_HEIGHT) -> skia.Surface:
    info = skia.ImageInfo.Make(
        width,
        height,
        skia.ColorType.kRGBA_8888_ColorType,
        skia.AlphaType.kPremul_AlphaType,
    )
    return skia.Surface.MakeRaster(info)


def surface_to_rgba_bytes(surf: skia.Surface) -> bytes:
    return np.ascontiguousarray(surf.toarray()).tobytes()


def pil_to_skia_image(img: Image.Image) -> skia.Image:
    rgba = np.ascontiguousarray(np.array(img.convert("RGBA"), dtype=np.uint8))
    h, w, _ = rgba.shape
    return skia.Image.frombytes(
        rgba.tobytes(),
        (w, h),
        skia.kRGBA_8888_ColorType,
        skia.kUnpremul_AlphaType,
    )


def draw_brushed_steel_path(
    canvas: skia.Canvas,
    path: skia.Path,
    p1: Point,
    p2: Point,
    base_rgb: Color = (146, 162, 192),
    hi_rgb: Color = (238, 244, 255),
    lo_rgb: Color = (46, 56, 78),
    stroke_w: float = 2.6,
    drop_shadow: bool = True,
) -> None:
    """
    Lustrous 5-stop 3D metallic/chrome shader:
    - Soft elevated ambient cast shadow
    - Specular ribbon highlight + rich midtone + dark metallic valley + secondary bounce sheen
    - Inner bright specular chamfer + crisp dark bevel rim
    """
    if drop_shadow:
        p_sh = skia.Paint(AntiAlias=True, Color=skia_color((0, 0, 0), 135))
        p_sh.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, 8.5))
        canvas.save()
        canvas.translate(2.0, 7.0)
        canvas.drawPath(path, p_sh)
        canvas.restore()

    bounce_rgb = (
        min(255, int(base_rgb[0] * 0.78 + hi_rgb[0] * 0.35)),
        min(255, int(base_rgb[1] * 0.78 + hi_rgb[1] * 0.35)),
        min(255, int(base_rgb[2] * 0.78 + hi_rgb[2] * 0.35)),
    )
    white_glint = (
        min(255, int(hi_rgb[0] * 0.55 + 115)),
        min(255, int(hi_rgb[1] * 0.55 + 115)),
        min(255, int(hi_rgb[2] * 0.55 + 115)),
    )
    shader = skia.GradientShader.MakeLinear(
        points=[p1, p2],
        colors=[
            skia_color(hi_rgb),
            skia_color(white_glint),
            skia_color(base_rgb),
            skia_color(lo_rgb),
            skia_color(bounce_rgb),
        ],
        positions=[0.0, 0.22, 0.52, 0.84, 1.0],
    )
    canvas.drawPath(path, skia.Paint(AntiAlias=True, Dither=True, Shader=shader))

    if stroke_w > 0.0:
        p_hi = skia.Paint(
            AntiAlias=True,
            Style=skia.Paint.kStroke_Style,
            StrokeWidth=stroke_w * 1.15,
            StrokeJoin=skia.Paint.kRound_Join,
            StrokeCap=skia.Paint.kRound_Cap,
            Color=skia_color(white_glint, 165),
        )
        canvas.drawPath(path, p_hi)
        p_edge = skia.Paint(
            AntiAlias=True,
            Style=skia.Paint.kStroke_Style,
            StrokeWidth=max(1.2, stroke_w * 0.56),
            StrokeJoin=skia.Paint.kRound_Join,
            StrokeCap=skia.Paint.kRound_Cap,
            Color=skia_color(lo_rgb, 235),
        )
        canvas.drawPath(path, p_edge)


def make_curved_brick_path(
    cx: float,
    cy: float,
    r_in: float,
    r_out: float,
    a0_deg: float,
    a1_deg: float,
) -> skia.Path:
    sweep = a1_deg - a0_deg
    path = skia.Path()
    outer_rect = skia.Rect.MakeLTRB(cx - r_out, cy - r_out, cx + r_out, cy + r_out)
    inner_rect = skia.Rect.MakeLTRB(cx - r_in, cy - r_in, cx + r_in, cy + r_in)
    path.arcTo(outer_rect, a0_deg, sweep, True)
    path.arcTo(inner_rect, a1_deg, -sweep, False)
    path.close()
    return path


def draw_curved_brick(
    canvas: skia.Canvas,
    cx: float,
    cy: float,
    r_in: float,
    r_out: float,
    a0_deg: float,
    a1_deg: float,
    base_rgb: Color,
    hi_rgb: Color,
    lo_rgb: Color,
) -> None:
    path = make_curved_brick_path(cx, cy, r_in, r_out, a0_deg, a1_deg)
    mid_a = math.radians((a0_deg + a1_deg) * 0.5)
    p1 = (cx + math.cos(mid_a) * r_in, cy + math.sin(mid_a) * r_in)
    p2 = (cx + math.cos(mid_a) * r_out, cy + math.sin(mid_a) * r_out)

    shader = skia.GradientShader.MakeLinear(
        points=[p1, p2],
        colors=[skia_color(hi_rgb), skia_color(base_rgb), skia_color(lo_rgb)],
        positions=[0.0, 0.40, 1.0],
    )
    canvas.drawPath(path, skia.Paint(AntiAlias=True, Shader=shader))
    canvas.drawPath(
        path,
        skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=1.5, Color=skia_color(lo_rgb, 240)),
    )


def draw_pivot_bearing(
    canvas: skia.Canvas,
    x: float,
    y: float,
    radius: float = 18.0,
    accent_rgb: Color = (210, 224, 248),
) -> None:
    """Machined 3D lustrous bearing collar bolted onto the glass rim or axle."""
    p_sh = skia.Paint(AntiAlias=True, Color=skia_color((0, 0, 0), 165))
    p_sh.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, 7.0))
    canvas.drawCircle(x + 1.5, y + 4.5, radius + 4.0, p_sh)

    # Recessed dark mounting ring
    canvas.drawCircle(x, y, radius + 4.0, skia.Paint(AntiAlias=True, Color=skia_color((24, 30, 46))))

    # Chrome bevel collar
    collar = skia.GradientShader.MakeLinear(
        points=[(x - radius, y - radius), (x + radius, y + radius)],
        colors=[skia_color((252, 254, 255)), skia_color((162, 176, 204)), skia_color((48, 58, 80)), skia_color((185, 198, 224))],
        positions=[0.0, 0.35, 0.78, 1.0],
    )
    canvas.drawCircle(x, y, radius, skia.Paint(AntiAlias=True, Shader=collar))

    # Inner dark groove + jewel accent core + specular dot
    canvas.drawCircle(
        x, y, radius * 0.64,
        skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=2.4, Color=skia_color((32, 40, 58))),
    )
    core_sh = skia.GradientShader.MakeRadial(
        center=(x - radius * 0.2, y - radius * 0.2),
        radius=radius * 0.7,
        colors=[skia_color((255, 255, 255)), skia_color(accent_rgb), skia_color((36, 44, 64))],
        positions=[0.0, 0.55, 1.0],
    )
    canvas.drawCircle(x, y, radius * 0.48, skia.Paint(AntiAlias=True, Shader=core_sh))
    canvas.drawCircle(x - radius * 0.18, y - radius * 0.18, max(2.0, radius * 0.18), skia.Paint(AntiAlias=True, Color=skia_color((255, 255, 255), 240)))


def build_skia_gear_image(
    pitch_r: float,
    num_teeth: int,
    tooth_h: float,
    body_rgb: Color = (146, 160, 188),
    hi_rgb: Color = (234, 242, 255),
    lo_rgb: Color = (48, 56, 78),
) -> skia.Image:
    outer_r = pitch_r + tooth_h * 0.56
    inner_r = pitch_r - tooth_h * 0.50
    dim = int(math.ceil((outer_r + 18.0) * 2.0))
    cx = cy = dim * 0.5

    surf = make_skia_surface(dim, dim)
    c = surf.getCanvas()
    c.clear(skia.ColorTRANSPARENT)

    path = skia.Path()
    step = (2.0 * math.pi) / num_teeth
    first = True
    for i in range(num_teeth):
        a0 = i * step
        pts = [
            (cx + math.cos(a0 + step * 0.08) * inner_r, cy + math.sin(a0 + step * 0.08) * inner_r),
            (cx + math.cos(a0 + step * 0.22) * outer_r, cy + math.sin(a0 + step * 0.22) * outer_r),
            (cx + math.cos(a0 + step * 0.46) * outer_r, cy + math.sin(a0 + step * 0.46) * outer_r),
            (cx + math.cos(a0 + step * 0.60) * inner_r, cy + math.sin(a0 + step * 0.60) * inner_r),
        ]
        for px, py in pts:
            if first:
                path.moveTo(px, py)
                first = False
            else:
                path.lineTo(px, py)
    path.close()

    draw_brushed_steel_path(c, path, (cx - outer_r, cy - outer_r), (cx + outer_r, cy + outer_r), body_rgb, hi_rgb, lo_rgb, stroke_w=2.4, drop_shadow=True)

    dish_r = inner_r * 0.80
    dish_sh = skia.GradientShader.MakeRadial(
        center=(cx - dish_r * 0.25, cy - dish_r * 0.25),
        radius=dish_r * 1.4,
        colors=[skia_color(hi_rgb), skia_color(body_rgb), skia_color(lo_rgb)],
        positions=[0.0, 0.55, 1.0],
    )
    c.drawCircle(cx, cy, dish_r, skia.Paint(AntiAlias=True, Shader=dish_sh))
    c.drawCircle(cx, cy, dish_r, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=2.5, Color=skia_color(lo_rgb, 215)))

    hole_orbit = inner_r * 0.47
    hole_r = inner_r * 0.14
    for k in range(5):
        ang = k * (2.0 * math.pi / 5.0)
        hx, hy = cx + math.cos(ang) * hole_orbit, cy + math.sin(ang) * hole_orbit
        c.drawCircle(hx, hy, hole_r, skia.Paint(AntiAlias=True, Color=skia_color((12, 16, 28))))
        c.drawCircle(hx, hy, hole_r, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=2.0, Color=skia_color(lo_rgb, 225)))

    draw_pivot_bearing(c, cx, cy, radius=inner_r * 0.22, accent_rgb=hi_rgb)
    return surf.makeImageSnapshot()


class SkiaTextCache:
    """PIL-backed crisp anti-aliased text rendered once and cached as `skia.Image` (with drop shadow + tabular numerals)."""

    def __init__(self) -> None:
        self._cache: Dict[Tuple[str, str, int, Color, int, Optional[Color], bool], skia.Image] = {}

    def get(
        self,
        text: str,
        font_name: str = "Inter-Bold.ttf",
        size: int = 54,
        color: Color = (255, 255, 255),
        stroke_width: int = 0,
        stroke_color: Optional[Color] = None,
        drop_shadow: bool = False,
    ) -> skia.Image:
        key = (text, font_name, size, color, stroke_width, stroke_color, drop_shadow)
        img = self._cache.get(key)
        if img is not None:
            return img

        font = get_font(
            size=size,
            title=(font_name == "BebasNeue-Regular.ttf"),
            bold=("Bold" in font_name or font_name == "BebasNeue-Regular.ttf"),
        )
        tmp = Image.new("RGBA", (8, 8), (0, 0, 0, 0))
        td = ImageDraw.Draw(tmp)
        bbox = td.textbbox((0, 0), text, font=font, stroke_width=stroke_width)
        sh_blur = max(3, int(size * 0.10)) if drop_shadow else 0
        sh_off = max(2, int(size * 0.05)) if drop_shadow else 0
        pad = 6 + stroke_width + sh_blur * 2 + sh_off
        w = max(2, (bbox[2] - bbox[0]) + pad * 2)
        h = max(2, (bbox[3] - bbox[1]) + pad * 2)
        pil = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        ox = pad - bbox[0]
        oy = pad - bbox[1]
        if drop_shadow:
            # Genuine soft Gaussian-blurred editorial drop shadow (zero harsh cartoon border!)
            sh_layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
            sd = ImageDraw.Draw(sh_layer)
            sd.text((ox, oy + sh_off), text, font=font, fill=(6, 8, 14, 185))
            sh_layer = sh_layer.filter(ImageFilter.GaussianBlur(radius=sh_blur))
            pil = Image.alpha_composite(pil, sh_layer)
        d = ImageDraw.Draw(pil)
        d.text(
            (ox, oy),
            text,
            font=font,
            fill=(*color, 255),
            stroke_width=stroke_width,
            stroke_fill=(*stroke_color, 255) if (stroke_width > 0 and stroke_color) else None,
        )
        sk_img = pil_to_skia_image(pil)
        if len(self._cache) > 650:
            self._cache.clear()
        self._cache[key] = sk_img
        return sk_img

    def draw_centered(
        self,
        canvas: skia.Canvas,
        text: str,
        center_x: float,
        y: float,
        font_name: str = "Inter-Bold.ttf",
        size: int = 54,
        color: Color = (255, 255, 255),
        stroke_width: int = 0,
        stroke_color: Optional[Color] = None,
        alpha: float = 1.0,
        drop_shadow: bool = False,
        scale: float = 1.0,
    ) -> Tuple[int, int]:
        sk_img = self.get(text, font_name, size, color, stroke_width, stroke_color, drop_shadow=drop_shadow)
        paint = skia.Paint(Alphaf=max(0.0, min(1.0, alpha))) if alpha < 0.999 else None
        if abs(scale - 1.0) > 1e-3:
            canvas.save()
            cy_mid = y + sk_img.height() * 0.5
            canvas.translate(center_x, cy_mid)
            canvas.scale(scale, scale)
            canvas.drawImage(sk_img, -sk_img.width() * 0.5, -sk_img.height() * 0.5, skia.SamplingOptions(), paint)
            canvas.restore()
        else:
            canvas.drawImage(sk_img, center_x - sk_img.width() * 0.5, y, skia.SamplingOptions(), paint)
        return sk_img.width(), sk_img.height()

    def draw_tabular_counter(
        self,
        canvas: skia.Canvas,
        prefix: str,
        value_str: str,
        center_x: float,
        y: float,
        font_name: str = "Inter-Bold.ttf",
        size: int = 64,
        color: Color = (255, 255, 255),
        drop_shadow: bool = True,
        scale: float = 1.0,
        alpha: float = 1.0,
    ) -> None:
        """
        Renders `prefix + value_str` with fixed-width tabular digit cells so rapid counters
        NEVER jitter horizontally, supporting milestone scale-pop animation!
        """
        digit_w = size * 0.60
        comma_w = size * 0.26
        prefix_img = self.get(prefix, font_name, size, color, drop_shadow=drop_shadow) if prefix else None
        pad_trim = (max(3, int(size * 0.11)) * 2 + max(2, int(size * 0.05)) + 8) * 2 if drop_shadow else 16
        pre_w = max(0.0, float(prefix_img.width() - pad_trim + 10)) if prefix_img is not None else 0.0
        val_w = sum(digit_w if ch.isdigit() else comma_w for ch in value_str)
        total_w = pre_w + val_w
        ref_h = self.get("8", font_name, size, color, drop_shadow=drop_shadow).height()

        paint = skia.Paint(Alphaf=max(0.0, min(1.0, alpha))) if alpha < 0.999 else None
        canvas.save()
        if abs(scale - 1.0) > 1e-3:
            canvas.translate(center_x, y + ref_h * 0.5)
            canvas.scale(scale, scale)
            x_cur = -total_w * 0.5
            y_draw = -ref_h * 0.5
        else:
            x_cur = center_x - total_w * 0.5
            y_draw = y

        if prefix_img is not None:
            canvas.drawImage(prefix_img, x_cur - (pad_trim * 0.5 - 4.0), y_draw, skia.SamplingOptions(), paint)
            x_cur += pre_w
        for ch in value_str:
            cell_w = digit_w if ch.isdigit() else comma_w
            g_img = self.get(ch, font_name, size, color, drop_shadow=drop_shadow)
            canvas.drawImage(g_img, x_cur + (cell_w - g_img.width()) * 0.5, y_draw, skia.SamplingOptions(), paint)
            x_cur += cell_w
        canvas.restore()


HUD_STYLES: List[str] = [
    "minimal_floating",
    "glass_ring_gauge",
    "split_capsules",
    "analog_pressure_meter",
    "kinetic_ticker",
]


def _draw_tight_centered(
    canvas: skia.Canvas,
    texts: SkiaTextCache,
    text: str,
    cx: float,
    cy: float,
    font_name: str,
    size: int,
    color: Color,
    drop_shadow: bool = False,
    alpha: float = 1.0,
    scale: float = 1.0,
) -> Tuple[float, float]:
    """Draws text strictly centered BOTH horizontally AND vertically around `(cx, cy)`."""
    img = texts.get(text, font_name, size, color, drop_shadow=drop_shadow)
    paint = skia.Paint(Alphaf=max(0.0, min(1.0, alpha))) if alpha < 0.999 else None
    w, h = float(img.width()), float(img.height())
    if abs(scale - 1.0) > 1e-3:
        canvas.save()
        canvas.translate(cx, cy)
        canvas.scale(scale, scale)
        canvas.drawImage(img, -w * 0.5, -h * 0.5, skia.SamplingOptions(), paint)
        canvas.restore()
    else:
        canvas.drawImage(img, cx - w * 0.5, cy - h * 0.5, skia.SamplingOptions(), paint)
    return w, h


def _draw_tight_tabular_centered(
    canvas: skia.Canvas,
    texts: SkiaTextCache,
    value_str: str,
    cx: float,
    cy: float,
    size: int,
    color: Color,
    drop_shadow: bool = False,
    scale: float = 1.0,
    alpha: float = 1.0,
) -> float:
    """Draws a crisp tabular number strictly centered at `(cx, cy)` with ZERO horizontal jitter."""
    digit_w = size * 0.62
    comma_w = size * 0.28
    total_w = sum(digit_w if ch.isdigit() else comma_w for ch in value_str)
    paint = skia.Paint(Alphaf=max(0.0, min(1.0, alpha))) if alpha < 0.999 else None
    canvas.save()
    canvas.translate(cx, cy)
    if abs(scale - 1.0) > 1e-3:
        canvas.scale(scale, scale)
    x_cur = -total_w * 0.5
    for ch in value_str:
        cw = digit_w if ch.isdigit() else comma_w
        img = texts.get(ch, "Inter-Bold.ttf", size, color, drop_shadow=drop_shadow)
        canvas.drawImage(img, x_cur + (cw - img.width()) * 0.5, -img.height() * 0.5, skia.SamplingOptions(), paint)
        x_cur += cw
    canvas.restore()
    return total_w


def _hot_counter_color(fill_ratio: float, overpressure: float, t_sec: float) -> Color:
    if overpressure > 0.0:
        return (255, 108, 102) if int(t_sec * 10) % 2 == 0 else (255, 228, 146)
    if fill_ratio >= 0.80:
        hot = (fill_ratio - 0.80) / 0.20
        return (255, int(252 - 78 * hot), int(246 - 134 * hot))
    return (255, 255, 255)


def draw_editorial_hud_dock(
    canvas: skia.Canvas,
    texts: SkiaTextCache,
    ball_count: int,
    fill_ratio: float,
    overpressure: float,
    pop_scale: float,
    t_sec: float,
    dock_y: float = 1336.0,
    accent_rgb: Color = (242, 186, 86),
    watermark: str = "@oddlyburst",
    hud_style: str = "glass_ring_gauge",
) -> None:
    """
    5 Distinct, Pixel-Aligned Designer HUD & Counter Styles (rotated across days for zero repetition!),
    all strictly inside the 9:16 mobile safe zone (`y <= 76% = 1459px`, `x = 16%..84%`):
      1. `minimal_floating`      — Bare crisp high-contrast tabular numeral + hairline progress bar (no heavy box!)
      2. `glass_ring_gauge`      — Apple-Watch 360° circular pressure ring + crisp tabular marble counter
      3. `split_capsules`        — Balanced dual frosted-glass pills (`MARBLES` | `PRESSURE %`)
      4. `analog_pressure_meter` — 180° studio pressure dial gauge with live needle sweeping into crimson red
      5. `kinetic_ticker`        — Bold kinetic counter above a 10-segment glowing tension bar
    """
    cx = VIDEO_WIDTH * 0.5
    frac = max(0.0, min(1.0, fill_ratio))
    pct_int = min(100, int(round(frac * 100.0)))
    num_col = _hot_counter_color(frac, overpressure, t_sec)
    bar_col: Color = (255, 82, 82) if (overpressure > 0.0 or frac >= 0.92) else accent_rgb

    if hud_style == "minimal_floating":
        # Ultra-clean, box-free luxury editorial counter directly over the wooden table
        _draw_tight_tabular_centered(canvas, texts, f"{ball_count:,}", cx, dock_y + 24.0, 62, num_col, drop_shadow=True, scale=pop_scale)
        _draw_tight_centered(canvas, texts, f"MARBLES  •  {pct_int}% FULL", cx, dock_y + 68.0, "Inter-Bold.ttf", 19, (248, 248, 252), drop_shadow=True, alpha=0.90)
        bw = 380.0
        bx0 = cx - bw * 0.5
        by = dock_y + 88.0
        canvas.drawRRect(skia.RRect.MakeRectXY(skia.Rect.MakeXYWH(bx0, by, bw, 8.0), 4.0, 4.0), skia.Paint(AntiAlias=True, Color=skia_color((10, 12, 18), 130)))
        canvas.drawRRect(skia.RRect.MakeRectXY(skia.Rect.MakeXYWH(bx0, by, max(8.0, bw * frac), 8.0), 4.0, 4.0), skia.Paint(AntiAlias=True, Color=skia_color(bar_col, 252)))
        _draw_tight_centered(canvas, texts, watermark, cx, dock_y + 112.0, "Inter-Regular.ttf", 18, (255, 255, 255), drop_shadow=True, alpha=0.46)
        return

    if hud_style == "glass_ring_gauge":
        # Sleek translucent glass capsule with live Apple-Watch 360° circular pressure ring!
        dw, dh = 436.0, 104.0
        dx0 = cx - dw * 0.5
        dy0 = dock_y - 4.0
        rr = skia.RRect.MakeRectXY(skia.Rect.MakeXYWH(dx0, dy0, dw, dh), 52.0, 52.0)
        p_sh = skia.Paint(AntiAlias=True, Color=skia_color((8, 6, 4), 108))
        p_sh.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, 14.0))
        canvas.save(); canvas.translate(0.0, 5.0); canvas.drawRRect(rr, p_sh); canvas.restore()
        canvas.drawRRect(rr, skia.Paint(AntiAlias=True, Color=skia_color((14, 17, 24), 160)))
        canvas.drawRRect(rr, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=1.4, Color=skia_color((255, 255, 255), 62)))

        rx, ry, r_ring = dx0 + 62.0, dy0 + dh * 0.5, 35.0
        canvas.drawCircle(rx, ry, r_ring, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=7.5, Color=skia_color((255, 255, 255), 34)))
        if frac > 0.005:
            arc_p = skia.Path()
            arc_p.addArc(skia.Rect.MakeLTRB(rx - r_ring, ry - r_ring, rx + r_ring, ry + r_ring), -90.0, 360.0 * frac)
            canvas.drawPath(arc_p, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=7.5, StrokeCap=skia.Paint.kRound_Cap, Color=skia_color(bar_col, 252)))
        _draw_tight_centered(canvas, texts, f"{pct_int}%", rx, ry, "Inter-Bold.ttf", 18, num_col)

        tx = dx0 + 260.0
        _draw_tight_tabular_centered(canvas, texts, f"{ball_count:,}", tx, dy0 + 38.0, 46, num_col, scale=pop_scale)
        _draw_tight_centered(canvas, texts, "MARBLES", tx, dy0 + 76.0, "Inter-Bold.ttf", 15, (230, 236, 246), alpha=0.74)
        _draw_tight_centered(canvas, texts, watermark, cx, dy0 + dh + 16.0, "Inter-Regular.ttf", 18, (255, 255, 255), drop_shadow=True, alpha=0.46)
        return

    if hud_style == "split_capsules":
        # Balanced dual frosted-glass capsules side-by-side
        cw, ch, gap = 236.0, 96.0, 18.0
        lx0 = cx - cw - gap * 0.5
        rx0 = cx + gap * 0.5
        dy0 = dock_y
        for bx in (lx0, rx0):
            rr = skia.RRect.MakeRectXY(skia.Rect.MakeXYWH(bx, dy0, cw, ch), 26.0, 26.0)
            canvas.drawRRect(rr, skia.Paint(AntiAlias=True, Color=skia_color((14, 17, 24), 160)))
            canvas.drawRRect(rr, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=1.4, Color=skia_color((255, 255, 255), 58)))

        _draw_tight_tabular_centered(canvas, texts, f"{ball_count:,}", lx0 + cw * 0.5, dy0 + 36.0, 44, num_col, scale=pop_scale)
        _draw_tight_centered(canvas, texts, "MARBLES", lx0 + cw * 0.5, dy0 + 72.0, "Inter-Bold.ttf", 15, (228, 234, 244), alpha=0.74)

        _draw_tight_centered(canvas, texts, f"{pct_int}%", rx0 + cw * 0.5, dy0 + 32.0, "Inter-Bold.ttf", 34, num_col)
        pb_w = cw - 44.0
        pb_x = rx0 + 22.0
        pb_y = dy0 + 66.0
        canvas.drawRRect(skia.RRect.MakeRectXY(skia.Rect.MakeXYWH(pb_x, pb_y, pb_w, 9.0), 4.5, 4.5), skia.Paint(AntiAlias=True, Color=skia_color((255, 255, 255), 34)))
        canvas.drawRRect(skia.RRect.MakeRectXY(skia.Rect.MakeXYWH(pb_x, pb_y, max(9.0, pb_w * frac), 9.0), 4.5, 4.5), skia.Paint(AntiAlias=True, Color=skia_color(bar_col, 252)))
        _draw_tight_centered(canvas, texts, watermark, cx, dy0 + ch + 18.0, "Inter-Regular.ttf", 18, (255, 255, 255), drop_shadow=True, alpha=0.46)
        return

    if hud_style == "analog_pressure_meter":
        # Generous 180° studio pressure dial speedometer + glowing needle + roomy centered marble count!
        gy = dock_y + 92.0
        gr = 88.0
        arc_bg = skia.Path()
        arc_bg.moveTo(cx - gr - 26.0, gy + 10.0)
        arc_bg.arcTo(skia.Rect.MakeLTRB(cx - gr - 26.0, gy - gr - 26.0, cx + gr + 26.0, gy + gr + 26.0), 180.0, 180.0, False)
        arc_bg.close()
        canvas.drawPath(arc_bg, skia.Paint(AntiAlias=True, Color=skia_color((14, 17, 24), 156)))
        canvas.drawPath(arc_bg, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=1.4, Color=skia_color((255, 255, 255), 55)))

        rect_g = skia.Rect.MakeLTRB(cx - gr, gy - gr, cx + gr, gy + gr)
        p_tr = skia.Path(); p_tr.addArc(rect_g, 180.0, 180.0)
        canvas.drawPath(p_tr, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=10.5, StrokeCap=skia.Paint.kRound_Cap, Color=skia_color((255, 255, 255), 36)))
        p_red = skia.Path(); p_red.addArc(rect_g, 324.0, 36.0)
        canvas.drawPath(p_red, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=10.5, StrokeCap=skia.Paint.kRound_Cap, Color=skia_color((255, 76, 82), 95)))
        if frac > 0.005:
            p_act = skia.Path(); p_act.addArc(rect_g, 180.0, 180.0 * frac)
            canvas.drawPath(p_act, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=10.5, StrokeCap=skia.Paint.kRound_Cap, Color=skia_color(bar_col, 252)))

        n_ang = math.radians(180.0 + 180.0 * frac)
        nx, ny = cx + math.cos(n_ang) * gr, gy + math.sin(n_ang) * gr
        canvas.drawCircle(nx, ny, 9.0, skia.Paint(AntiAlias=True, Color=skia_color((255, 255, 255), 255)))
        canvas.drawCircle(nx, ny, 4.8, skia.Paint(AntiAlias=True, Color=skia_color(bar_col, 255)))

        _draw_tight_tabular_centered(canvas, texts, f"{ball_count:,}", cx, gy - 36.0, 46, num_col, scale=pop_scale)
        _draw_tight_centered(canvas, texts, f"MARBLES  •  {pct_int}%", cx, gy - 4.0, "Inter-Bold.ttf", 14, (230, 236, 246), alpha=0.82)
        _draw_tight_centered(canvas, texts, watermark, cx, gy + 24.0, "Inter-Regular.ttf", 18, (255, 255, 255), drop_shadow=True, alpha=0.46)
        return

    # "kinetic_ticker": Bold floating numeral + 10-segment sleek glowing tension meter!
    _draw_tight_tabular_centered(canvas, texts, f"{ball_count:,}", cx, dock_y + 24.0, 60, num_col, drop_shadow=True, scale=pop_scale)
    n_segs = 10
    seg_w, seg_h, seg_g = 34.0, 13.0, 6.0
    tot_w = n_segs * seg_w + (n_segs - 1) * seg_g
    sx0 = cx - tot_w * 0.5
    sy = dock_y + 62.0
    lit_f = frac * n_segs
    for si in range(n_segs):
        sx = sx0 + si * (seg_w + seg_g)
        rr = skia.RRect.MakeRectXY(skia.Rect.MakeXYWH(sx, sy, seg_w, seg_h), 4.0, 4.0)
        if si + 0.5 <= lit_f:
            scol: Color = (255, 78, 82) if si >= 8 else ((255, 198, 72) if si >= 6 else accent_rgb)
            canvas.drawRRect(rr, skia.Paint(AntiAlias=True, Color=skia_color(scol, 248)))
        else:
            canvas.drawRRect(rr, skia.Paint(AntiAlias=True, Color=skia_color((14, 17, 24), 135)))
            canvas.drawRRect(rr, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=1.0, Color=skia_color((255, 255, 255), 42)))
    _draw_tight_centered(canvas, texts, f"{pct_int}% FULL  •  {watermark}", cx, dock_y + 96.0, "Inter-Bold.ttf", 18, (246, 248, 252), drop_shadow=True, alpha=0.76)


def draw_editorial_top_header(
    canvas: skia.Canvas,
    texts: SkiaTextCache,
    eyebrow: str,
    headline: str,
    top_y: float = 266.0,
    hud_style: str = "glass_ring_gauge",
) -> None:
    """
    Clean, well-proportioned luxury editorial top header strictly inside the 9:16 mobile safe zone (`y >= 14%`).
    Uses real TrueType Poppins Bold with generous vertical rhythm and zero overlap.
    """
    cx = VIDEO_WIDTH * 0.5
    if hud_style in ("minimal_floating", "kinetic_ticker"):
        _draw_tight_centered(canvas, texts, headline, cx, top_y + 34.0, "Inter-Bold.ttf", 58, (255, 255, 255), drop_shadow=True)
        _draw_tight_centered(canvas, texts, eyebrow, cx, top_y + 88.0, "Inter-Bold.ttf", 20, (246, 244, 238), drop_shadow=True, alpha=0.86)
        return

    eb_img = texts.get(eyebrow, "Inter-Bold.ttf", 19, (246, 248, 252))
    pw = eb_img.width() + 28.0
    ph = 38.0
    pill = skia.RRect.MakeRectXY(skia.Rect.MakeXYWH(cx - pw * 0.5, top_y, pw, ph), 19.0, 19.0)
    canvas.drawRRect(pill, skia.Paint(AntiAlias=True, Color=skia_color((12, 15, 22), 150)))
    canvas.drawRRect(pill, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=1.3, Color=skia_color((255, 255, 255), 60)))
    canvas.drawImage(eb_img, cx - eb_img.width() * 0.5, top_y + (ph - eb_img.height()) * 0.5)

    _draw_tight_centered(canvas, texts, headline, cx, top_y + 82.0, "Inter-Bold.ttf", 58, (255, 255, 255), drop_shadow=True)


# ---- Stunning Glittery Fracture FX ----

@dataclass
class GlitterStar:
    x: float
    y: float
    vx: float
    vy: float
    color: Color
    size: float
    rot: float
    vrot: float
    phase: float
    life: float
    max_life: float


@dataclass
class ShockRing:
    x: float
    y: float
    color: Color
    max_r: float
    life: float
    max_life: float


@dataclass
class MarbleShard:
    """Glossy colored glass marble fragment flying out when a marble visibly breaks under a crusher."""
    x: float
    y: float
    vx: float
    vy: float
    color: Color
    size: float
    rot: float
    vrot: float
    life: float
    max_life: float


def draw_marble_shard(canvas: skia.Canvas, x: float, y: float, size: float, rot: float, color: Color, alpha: int) -> None:
    """Crisp faceted glossy glass fragment from a shattered marble with bright white specular edge."""
    if alpha <= 8 or size < 1.5:
        return
    canvas.save()
    canvas.translate(x, y)
    canvas.rotate(math.degrees(rot))
    pts = [(-size * 0.82, -size * 0.28), (size * 0.88, -size * 0.10), (size * 0.22, size * 0.56), (-size * 0.52, size * 0.34)]
    path = skia.Path()
    path.addPoly(pts, True)
    canvas.drawPath(path, skia.Paint(AntiAlias=True, Color=skia_color(color, alpha)))
    canvas.drawPath(path, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=1.4, Color=skia_color((255, 255, 255), min(255, int(alpha * 1.1)))))
    canvas.restore()


def draw_diamond_star(canvas: skia.Canvas, x: float, y: float, size: float, rot: float, color: Color, alpha: int) -> None:
    """Crisp 4-point twinkling diamond glitter star with bright white core."""
    if alpha <= 8 or size < 1.2:
        return
    canvas.save()
    canvas.translate(x, y)
    canvas.rotate(math.degrees(rot))
    inner = size * 0.24
    pts = [
        (0.0, -size),
        (inner, -inner),
        (size, 0.0),
        (inner, inner),
        (0.0, size),
        (-inner, inner),
        (-size, 0.0),
        (-inner, -inner),
    ]
    path = skia.Path()
    path.addPoly(pts, True)
    canvas.drawPath(path, skia.Paint(AntiAlias=True, Color=skia_color(color, alpha)))
    # Piercing white diamond pinpoint center
    canvas.drawCircle(0.0, 0.0, max(1.0, size * 0.24), skia.Paint(AntiAlias=True, Color=skia_color((255, 255, 255), min(255, int(alpha * 1.1)))))
    canvas.restore()


class GlitterFx:
    """
    Luxurious glittery fracture particle engine:
    - Expanding luminous prism shockwave rings on marble breaks
    - Twinkling 4-point diamond stars + iridescent crystal flecks catching light
    - Camera shake + flash decay
    """

    def __init__(self) -> None:
        self.stars: List[GlitterStar] = []
        self.rings: List[ShockRing] = []
        self.mshards: List[MarbleShard] = []
        self.shake_mag: float = 0.0
        self.flash_alpha: float = 0.0

    def burst_glitter(
        self,
        x: float,
        y: float,
        color: Color,
        count: int = 10,
        speed: float = 285.0,
        ring_r: float = 44.0,
        rng=None,
        ring_life: float = 0.15,
        shatter_marble: bool = True,
    ) -> None:
        """
        Visually dramatic marble-break explosion right at the crush contact point:
        - Crisp short-lived (150ms) luminous impact ring
        - 6 glossy colored glass marble-shell shards bursting outward so viewers literally SEE the marble break!
        - Twinkling 4-point diamond glitter stars & white core flash
        """
        if len(self.rings) < 52:
            self.rings.append(ShockRing(x=x, y=y, color=color, max_r=ring_r, life=ring_life, max_life=ring_life))

        if shatter_marble and len(self.mshards) < 220:
            n_sh = 6 if count >= 7 else 4
            for si in range(n_sh):
                ang = (2.0 * math.pi * si / float(n_sh)) + (rng.uniform(-0.28, 0.28) if rng else 0.0)
                spd = speed * (rng.uniform(0.55, 1.38) if rng else 1.0)
                life = rng.uniform(0.18, 0.36) if rng else 0.26
                self.mshards.append(
                    MarbleShard(
                        x=x + math.cos(ang) * 4.0,
                        y=y + math.sin(ang) * 4.0,
                        vx=math.cos(ang) * spd,
                        vy=math.sin(ang) * spd - (rng.uniform(25.0, 95.0) if rng else 50.0),
                        color=color,
                        size=rng.uniform(4.8, 8.6) if rng else 6.4,
                        rot=ang,
                        vrot=rng.uniform(-14.0, 14.0) if rng else 8.0,
                        life=life,
                        max_life=life,
                    )
                )

        if len(self.stars) > 340:
            return
        white: Color = (255, 255, 255)
        hi_col: Color = (min(255, color[0] + 72), min(255, color[1] + 72), min(255, color[2] + 72))
        palette = (color, hi_col, white)
        for i in range(count):
            ang = (2.0 * math.pi * i / max(1, count)) + (rng.uniform(-0.32, 0.32) if rng else 0.0)
            spd = speed * (rng.uniform(0.35, 1.30) if rng else 1.0)
            life = rng.uniform(0.14, 0.36) if rng else 0.24
            self.stars.append(
                GlitterStar(
                    x=x,
                    y=y,
                    vx=math.cos(ang) * spd,
                    vy=math.sin(ang) * spd - (rng.uniform(15.0, 65.0) if rng else 30.0),
                    color=palette[i % len(palette)],
                    size=rng.uniform(3.8, 8.8) if rng else 6.0,
                    rot=rng.uniform(0.0, math.pi) if rng else 0.0,
                    vrot=rng.uniform(-7.0, 7.0) if rng else 3.0,
                    phase=rng.uniform(0.0, 6.28) if rng else 0.0,
                    life=life,
                    max_life=life,
                )
            )

    def burst_supernova(self, cx: float, cy: float, radius: float, color: Color, rng) -> None:
        """Cohesive theme-matched radial shockwave ring + crystalline burst on container shatter."""
        self.rings.append(ShockRing(x=cx, y=cy, color=color, max_r=radius * 1.48, life=0.46, max_life=0.46))
        white: Color = (255, 255, 255)
        hi: Color = (min(255, color[0] + 85), min(255, color[1] + 85), min(255, color[2] + 85))
        for i in range(110):
            ang = rng.uniform(0.0, 2.0 * math.pi)
            rr = rng.uniform(radius * 0.72, radius * 1.04)
            spd = rng.uniform(220.0, 740.0)
            life = rng.uniform(0.45, 1.25)
            self.stars.append(
                GlitterStar(
                    x=cx + math.cos(ang) * rr,
                    y=cy + math.sin(ang) * rr,
                    vx=math.cos(ang) * spd,
                    vy=math.sin(ang) * spd - rng.uniform(40.0, 180.0),
                    color=(white, hi, color)[i % 3],
                    size=rng.uniform(4.5, 11.5),
                    rot=rng.uniform(0.0, math.pi),
                    vrot=rng.uniform(-8.0, 8.0),
                    phase=rng.uniform(0.0, 6.28),
                    life=life,
                    max_life=life,
                )
            )

    def trigger_shake(self, magnitude: float = 16.0, flash: float = 0.0) -> None:
        self.shake_mag = max(self.shake_mag, magnitude)
        self.flash_alpha = max(self.flash_alpha, flash)

    def step(self, dt: float, gravity: float = 340.0) -> None:
        self.shake_mag *= max(0.0, 1.0 - dt * 9.5)
        if self.shake_mag < 0.25:
            self.shake_mag = 0.0
        self.flash_alpha = max(0.0, self.flash_alpha - dt * 3.8)

        self.rings = [
            ShockRing(r.x, r.y, r.color, r.max_r, r.life - dt, r.max_life)
            for r in self.rings
            if r.life - dt > 0.0
        ]
        self.mshards = [
            MarbleShard(
                m.x + m.vx * dt,
                m.y + m.vy * dt,
                m.vx * 0.94,
                (m.vy + gravity * dt * 0.65) * 0.94,
                m.color,
                m.size,
                m.rot + m.vrot * dt,
                m.vrot,
                m.life - dt,
                m.max_life,
            )
            for m in self.mshards
            if m.life - dt > 0.0
        ]
        self.stars = [
            GlitterStar(
                s.x + s.vx * dt,
                s.y + s.vy * dt,
                s.vx * 0.96,
                (s.vy + gravity * dt * 0.35) * 0.96,
                s.color,
                s.size,
                s.rot + s.vrot * dt,
                s.vrot,
                s.phase + 26.0 * dt,
                s.life - dt,
                s.max_life,
            )
            for s in self.stars
            if s.life - dt > 0.0
        ]

    def snapshot(self) -> Tuple[List[Tuple[float, float, Color, float, float, int]], List[Tuple[float, float, Color, float, int]]]:
        stars_s = []
        for s in self.stars:
            k = s.life / s.max_life
            twinkle = 0.55 + 0.45 * math.sin(s.phase)
            alpha = int(min(255, 255 * (k ** 0.75) * twinkle))
            sz = s.size * (0.45 + 0.65 * k) * (0.75 + 0.35 * twinkle)
            stars_s.append((s.x, s.y, s.color, sz, s.rot, alpha))
        # Pack broken glossy marble shards with negative size sentinel so draw_glitter_snapshot renders them cleanly!
        for m in self.mshards:
            k = m.life / m.max_life
            alpha = int(min(255, 240 * (k ** 0.7)))
            sz = m.size * (0.55 + 0.45 * k)
            stars_s.append((m.x, m.y, m.color, -sz, m.rot, alpha))
        rings_s = []
        for r in self.rings:
            prog = 1.0 - (r.life / r.max_life)
            rad = 8.0 + (r.max_r - 8.0) * (1.0 - (1.0 - prog) ** 2.2)
            alpha = int(230 * (1.0 - prog) ** 1.4)
            rings_s.append((r.x, r.y, r.color, rad, alpha))
        return stars_s, rings_s


def draw_glitter_snapshot(
    canvas: skia.Canvas,
    stars_s: List[Tuple[float, float, Color, float, float, int]],
    rings_s: List[Tuple[float, float, Color, float, int]],
) -> None:
    """Draws smooth glowing impact rings, broken marble glass shards, and twinkling 4-point diamond stars."""
    for rx, ry, rcol, rad, alpha in rings_s:
        if alpha <= 6:
            continue
        is_big = rad > 110.0
        if is_big:
            p_glow = skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=14.0, Color=skia_color(rcol, int(alpha * 0.55)))
            p_glow.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, 10.0))
            canvas.drawCircle(rx, ry, rad, p_glow)
        p = skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=5.0 if is_big else 3.2, Color=skia_color(rcol, alpha))
        canvas.drawCircle(rx, ry, rad, p)
        p_in = skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=2.0 if is_big else 1.4, Color=skia_color((255, 255, 255), int(alpha * 0.88)))
        canvas.drawCircle(rx, ry, max(2.0, rad - 2.2), p_in)

    for sx, sy, scol, sz, rot, alpha in stars_s:
        if sz < 0.0:
            draw_marble_shard(canvas, sx, sy, -sz, rot, scol, alpha)
        else:
            draw_diamond_star(canvas, sx, sy, sz, rot, scol, alpha)
