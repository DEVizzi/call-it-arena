"""
Call It Arena / @oddlyburst — Photorealistic 3D Optical Glass & Home Tabletop Compositor (`common/realistic_glass.py`).

Replaces flat vector glass strokes with physically inspired 3D revolved optical glass rendering
composited onto photorealistic sunlit home tabletop photography (`assets/ball_race_rooms/*.jpg`):
1. **True 3D Revolved Surface Normals `(nx, ny, nz)`** computed per-pixel for ANY of the 18 closed
   household glass silhouettes (`crystal_vase`, `glass_bowl`, `glass_teapot`, `mason_jar`, `light_bulb`,
   `potion_flask`, `milk_bottle`, `perfume_bottle`, `bell_jar`, `honey_jar`, `fishbowl`, `candy_jar`,
   `coffee_pot`, `lantern_jar`, `snow_globe`, `glass_bauble`, `pocket_watch`, `magnifying_glass`).
2. **Optical Back Layer (behind marbles/gears):**
   - Grounded multi-layered dark contact shadow + warm refracted sunlight caustic light pool on the table.
   - Real background optical refraction distortion through the rear glass wall (`IOR ~ 1.52`).
3. **Optical Front Glass Shell (composited OVER marbles/gears so they sit genuinely INSIDE the glass):**
   - Schlick Fresnel reflection (`F0 + (1-F0)*(1-nz)^4`) — crystal-clear center, optical borosilicate
     wall-thickness refraction & specular rim along the curved 3D glass edges (ZERO cartoon strokes!).
   - Curved sunlit home window softbox reflection + secondary rim catchlight + warm wooden tabletop
     bounce reflection along the lower belly + thick heavy optical glass base meniscus.
4. **Photorealistic 3D Hardware:** Cylindrical/specular shaded lids, stoppers, corks, brass caps,
   glass teapot spout/handle, crystal bowl lid & knob with grounded contact occlusion seams.
"""

import math
from pathlib import Path
import random
from typing import Dict, List, Optional, Tuple

import numpy as np
from PIL import Image, ImageFilter
import skia

from .ball_race_gfx import Color, draw_brushed_steel_path, make_skia_surface, pil_to_skia_image, skia_color
from .branding import ASSETS_DIR, VIDEO_HEIGHT, VIDEO_WIDTH
from .container_shapes import Point, contour_to_path, offset_contour, resolve_shape_key

ROOMS_DIR = ASSETS_DIR / "ball_race_rooms"

HOME_ROOM_KEYS: List[str] = [
    "cozy_kitchen",
    "sunlit_living",
    "rustic_dining",
    "craft_study",
    "marble_island",
    "sunroom_table",
]


def _load_room_pil(room_key: str) -> Optional[Image.Image]:
    """Loads & center-crops a 9:16 photorealistic home room backplate to exact `1080x1920`."""
    if not ROOMS_DIR.exists():
        return None
    cand = ROOMS_DIR / f"{room_key}.jpg"
    if not cand.exists():
        jpgs = sorted(ROOMS_DIR.glob("*.jpg"))
        if not jpgs:
            return None
        cand = jpgs[abs(hash(room_key)) % len(jpgs)]
    img = Image.open(cand).convert("RGB")
    iw, ih = img.size
    target_ar = VIDEO_WIDTH / float(VIDEO_HEIGHT)
    cur_ar = iw / float(ih)
    if cur_ar > target_ar:
        nw = int(round(ih * target_ar))
        x0 = (iw - nw) // 2
        img = img.crop((x0, 0, x0 + nw, ih))
    elif cur_ar < target_ar:
        nh = int(round(iw / target_ar))
        y0 = (ih - nh) // 2
        img = img.crop((0, y0, iw, y0 + nh))
    return img.resize((VIDEO_WIDTH, VIDEO_HEIGHT), Image.Resampling.LANCZOS)


def _compute_revolved_spans(contour: List[Point], y0: int, y1: int) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """
    For each integer row `y` in `[y0, y1)`, computes exact smoothed `(mid_x, half_w, valid_mask)`
    from the closed container contour so 3D surface normals `(nx, ny, nz)` are silky smooth.
    """
    h = y1 - y0
    mid_x = np.zeros(h, dtype=np.float32)
    half_w = np.zeros(h, dtype=np.float32)
    valid = np.zeros(h, dtype=bool)
    n = len(contour)

    for ri in range(h):
        y = float(y0 + ri) + 0.5
        hits: List[float] = []
        for i in range(n):
            x1, y1_c = contour[i]
            x2, y2_c = contour[(i + 1) % n]
            if (y1_c > y) != (y2_c > y):
                hits.append(x1 + (x2 - x1) * (y - y1_c) / (y2_c - y1_c + 1e-12))
        if len(hits) >= 2:
            x_lo, x_hi = min(hits), max(hits)
            if x_hi - x_lo > 2.0:
                mid_x[ri] = 0.5 * (x_lo + x_hi)
                half_w[ri] = 0.5 * (x_hi - x_lo)
                valid[ri] = True

    # Smooth half-width profile gently (5-tap kernel) to remove polygon vertex creases
    if h >= 7:
        k = np.array([0.12, 0.22, 0.32, 0.22, 0.12], dtype=np.float32)
        hw_s = np.convolve(half_w, k, mode="same")
        half_w = np.where(valid, np.maximum(half_w * 0.85, hw_s), 0.0)
    return mid_x, half_w, valid


def _draw_photoreal_hardware(
    canvas: skia.Canvas,
    shape_key: str,
    cx: float,
    cy: float,
    radius: float,
    bulge: float = 0.0,
) -> None:
    """
    Draws studio-lit 3D physical hardware (brushed stainless lids, natural cork, brass Edison socket,
    crystal vase stopper, glass bowl dome knob, borosilicate teapot spout/handle, coffee pot handle)
    with grounded contact ambient occlusion seams where each piece meets the glass!
    """
    key = resolve_shape_key(shape_key)
    s = 1.0 + bulge
    r = radius * s

    def _ao_seam(x0: float, y: float, x1: float, w: float = 10.0) -> None:
        p = skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=w, StrokeCap=skia.Paint.kRound_Cap, Color=skia_color((16, 12, 8), 115))
        p.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, 5.0))
        canvas.drawLine(x0, y, x1, y, p)

    if key == "mason_jar":
        nk = r * 0.58
        lid_y = cy - r * 0.94 - 28.0
        lid_h = 44.0
        _ao_seam(cx - nk * 0.92, lid_y + lid_h + 2.0, cx + nk * 0.92, 10.0)
        # Brushed pewter/steel ribbed mason jar screw band
        lid_path = skia.Path()
        lid_path.addRRect(skia.RRect.MakeRectXY(skia.Rect.MakeLTRB(cx - nk, lid_y, cx + nk, lid_y + lid_h), 10.0, 10.0))
        draw_brushed_steel_path(canvas, lid_path, (cx - nk, lid_y), (cx + nk, lid_y), (168, 174, 182), (244, 246, 250), (62, 68, 76), stroke_w=1.8)
        for ry in (lid_y + 13.0, lid_y + 27.0):
            canvas.drawLine(cx - nk + 10.0, ry, cx + nk - 10.0, ry, skia.Paint(AntiAlias=True, StrokeWidth=2.0, Color=skia_color((42, 46, 54), 150)))
            canvas.drawLine(cx - nk + 10.0, ry - 2.0, cx + nk - 10.0, ry - 2.0, skia.Paint(AntiAlias=True, StrokeWidth=1.4, Color=skia_color((255, 255, 255), 140)))

    elif key == "light_bulb":
        nk = r * 0.36
        sock_bot = cy - r * 0.92 + 6.0
        sock_top = sock_bot - 84.0
        _ao_seam(cx - nk * 0.95, sock_bot + 2.0, cx + nk * 0.95, 9.0)
        canvas.drawLine(cx, sock_top - 48.0, cx, sock_top - 10.0, skia.Paint(AntiAlias=True, StrokeWidth=8.0, StrokeCap=skia.Paint.kRound_Cap, Color=skia_color((32, 30, 34), 240)))
        ins = skia.Path()
        ins.addPoly([(cx - nk * 0.56, sock_top - 16.0), (cx + nk * 0.56, sock_top - 16.0), (cx + nk * 0.84, sock_top + 6.0), (cx - nk * 0.84, sock_top + 6.0)], True)
        draw_brushed_steel_path(canvas, ins, (cx - nk, sock_top), (cx + nk, sock_top), (42, 42, 48), (94, 96, 108), (14, 14, 18), stroke_w=1.6)
        sock = skia.Path()
        sock.addRRect(skia.RRect.MakeRectXY(skia.Rect.MakeLTRB(cx - nk, sock_top + 2.0, cx + nk, sock_bot), 10.0, 10.0))
        draw_brushed_steel_path(canvas, sock, (cx - nk, sock_top), (cx + nk, sock_top), (206, 162, 74), (255, 240, 188), (96, 66, 20), stroke_w=1.8)
        for i in range(4):
            y1 = sock_top + 16.0 + i * 16.5
            canvas.drawLine(cx - nk + 5.0, y1, cx + nk - 5.0, y1 + 6.5, skia.Paint(AntiAlias=True, StrokeWidth=4.5, StrokeCap=skia.Paint.kRound_Cap, Color=skia_color((86, 56, 14), 185)))
            canvas.drawLine(cx - nk + 5.0, y1 - 2.0, cx + nk - 5.0, y1 + 4.5, skia.Paint(AntiAlias=True, StrokeWidth=2.0, StrokeCap=skia.Paint.kRound_Cap, Color=skia_color((255, 246, 204), 195)))

    elif key == "potion_flask":
        nk = r * 0.27
        lip_y = cy - r * 0.94
        _ao_seam(cx - nk * 0.95, lip_y + 10.0, cx + nk * 0.95, 8.0)
        # Tapered natural cork stopper with cylindrical warm lighting + organic cork grain
        cork = skia.Path()
        cork.addPoly([(cx - nk * 0.94, lip_y - 52.0), (cx + nk * 0.94, lip_y - 52.0), (cx + nk * 0.78, lip_y + 14.0), (cx - nk * 0.78, lip_y + 14.0)], True)
        draw_brushed_steel_path(canvas, cork, (cx - nk, lip_y - 20.0), (cx + nk, lip_y - 20.0), (176, 128, 82), (228, 186, 138), (92, 58, 30), stroke_w=1.6)
        rng_c = random.Random(42)
        for _ in range(24):
            px = cx + rng_c.uniform(-nk * 0.72, nk * 0.72)
            py = rng_c.uniform(lip_y - 46.0, lip_y + 6.0)
            canvas.drawCircle(px, py, rng_c.uniform(1.3, 2.8), skia.Paint(AntiAlias=True, Color=skia_color((84, 48, 22), 115)))
        # Optical rolled glass rim lip
        lip = skia.Path()
        lip.addRRect(skia.RRect.MakeRectXY(skia.Rect.MakeLTRB(cx - nk * 1.24, lip_y - 8.0, cx + nk * 1.24, lip_y + 12.0), 10.0, 10.0))
        canvas.drawPath(lip, skia.Paint(AntiAlias=True, Color=skia_color((236, 246, 248), 110)))
        canvas.drawPath(lip, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=2.6, Color=skia_color((255, 255, 255), 220)))
        canvas.drawPath(lip, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=1.2, Color=skia_color((48, 64, 68), 140)))

    elif key == "crystal_vase":
        lip_w = r * 0.52
        top_y = cy - r * 0.94
        _ao_seam(cx - lip_w * 0.85, top_y + 12.0, cx + lip_w * 0.85, 8.0)
        # Sculpted brushed-gold & crystal faceted vase stopper
        stop = skia.Path()
        stop.addPoly([(cx - lip_w * 0.46, top_y - 44.0), (cx + lip_w * 0.46, top_y - 44.0), (cx + lip_w * 0.68, top_y - 16.0), (cx + lip_w * 0.42, top_y + 8.0), (cx - lip_w * 0.42, top_y + 8.0), (cx - lip_w * 0.68, top_y - 16.0)], True)
        draw_brushed_steel_path(canvas, stop, (cx - lip_w * 0.68, top_y - 20.0), (cx + lip_w * 0.68, top_y - 20.0), (218, 182, 102), (255, 248, 220), (112, 80, 26), stroke_w=1.8)
        # Delicate gold rim band on crystal vase mouth
        rim = skia.Path()
        rim.addRRect(skia.RRect.MakeRectXY(skia.Rect.MakeLTRB(cx - lip_w, top_y - 6.0, cx + lip_w, top_y + 12.0), 9.0, 9.0))
        draw_brushed_steel_path(canvas, rim, (cx - lip_w, top_y), (cx + lip_w, top_y), (222, 188, 114), (255, 250, 224), (118, 86, 32), stroke_w=1.4, drop_shadow=False)

    elif key == "glass_bowl":
        rim_x = r * 1.00
        rim_y = cy - r * 0.42
        # Subtle optical glass lid/bowl seam lip (translucent glass, NOT heavy cartoon bar)
        flange = skia.Path()
        flange.addRRect(skia.RRect.MakeRectXY(skia.Rect.MakeLTRB(cx - rim_x - 8.0, rim_y - 6.0, cx + rim_x + 8.0, rim_y + 8.0), 7.0, 7.0))
        canvas.drawPath(flange, skia.Paint(AntiAlias=True, Color=skia_color((232, 242, 246), 115)))
        canvas.drawPath(flange, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=2.0, Color=skia_color((255, 255, 255), 225)))
        canvas.drawPath(flange, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=1.0, Color=skia_color((46, 62, 68), 145)))
        # Brushed stainless lid handle knob on top of crystal dome lid
        ky = cy - r * 0.88 - 22.0
        _ao_seam(cx - 20.0, ky + 24.0, cx + 20.0, 8.0)
        stem = skia.Path()
        stem.addRRect(skia.RRect.MakeRectXY(skia.Rect.MakeLTRB(cx - 15.0, ky + 6.0, cx + 15.0, ky + 28.0), 5.0, 5.0))
        draw_brushed_steel_path(canvas, stem, (cx - 15.0, ky + 14.0), (cx + 15.0, ky + 14.0), (174, 180, 190), (248, 250, 254), (58, 64, 74), stroke_w=1.4)
        knob = skia.Path()
        knob.addRRect(skia.RRect.MakeRectXY(skia.Rect.MakeLTRB(cx - 42.0, ky - 12.0, cx + 42.0, ky + 10.0), 11.0, 11.0))
        draw_brushed_steel_path(canvas, knob, (cx - 42.0, ky), (cx + 42.0, ky), (186, 192, 202), (255, 255, 255), (62, 68, 78), stroke_w=1.8)

    elif key == "glass_teapot":
        # Optical blown-glass arched handle (left) + graceful curved pouring spout (right) + brushed steel lid!
        lh = skia.Path()
        lh.moveTo(cx - r * 0.86, cy - r * 0.34)
        lh.cubicTo(cx - r * 1.28, cy - r * 0.34, cx - r * 1.28, cy + r * 0.42, cx - r * 0.84, cy + r * 0.42)
        canvas.drawPath(lh, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=18.0, StrokeCap=skia.Paint.kRound_Cap, Color=skia_color((42, 60, 64), 110)))
        canvas.drawPath(lh, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=13.0, StrokeCap=skia.Paint.kRound_Cap, Color=skia_color((226, 238, 242), 145)))
        canvas.drawPath(lh, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=4.5, StrokeCap=skia.Paint.kRound_Cap, Color=skia_color((255, 255, 255), 225)))

        sp = skia.Path()
        sp.moveTo(cx + r * 0.86, cy + r * 0.12)
        sp.cubicTo(cx + r * 1.16, cy + r * 0.02, cx + r * 1.22, cy - r * 0.36, cx + r * 1.26, cy - r * 0.54)
        canvas.drawPath(sp, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=20.0, StrokeCap=skia.Paint.kRound_Cap, Color=skia_color((42, 60, 64), 115)))
        canvas.drawPath(sp, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=14.0, StrokeCap=skia.Paint.kRound_Cap, Color=skia_color((226, 238, 242), 150)))
        canvas.drawPath(sp, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=4.5, StrokeCap=skia.Paint.kRound_Cap, Color=skia_color((255, 255, 255), 225)))

        lid_w = r * 0.56
        top_y = cy - r * 0.80
        _ao_seam(cx - lid_w * 0.92, top_y + 12.0, cx + lid_w * 0.92, 8.0)
        lid = skia.Path()
        lid.addRRect(skia.RRect.MakeRectXY(skia.Rect.MakeLTRB(cx - lid_w, top_y - 18.0, cx + lid_w, top_y + 12.0), 10.0, 10.0))
        draw_brushed_steel_path(canvas, lid, (cx - lid_w, top_y), (cx + lid_w, top_y), (182, 188, 198), (250, 252, 255), (62, 68, 78), stroke_w=1.8)
        sh_k = skia.GradientShader.MakeRadial(center=(cx - 6.0, top_y - 38.0), radius=24.0, colors=[skia_color((255, 255, 255), 245), skia_color((196, 206, 214), 210), skia_color((64, 74, 84), 220)], positions=[0.0, 0.55, 1.0])
        canvas.drawCircle(cx, top_y - 32.0, 16.0, skia.Paint(AntiAlias=True, Shader=sh_k))

    elif key == "coffee_pot":
        nk = r * 0.58
        top_y = cy - r * 0.88
        h_path = skia.Path()
        hx0 = cx + r * 0.62
        h_path.moveTo(hx0, top_y + 40.0)
        h_path.cubicTo(hx0 + 120.0, top_y + 28.0, hx0 + 132.0, cy + r * 0.24, cx + r * 0.84, cy + r * 0.40)
        canvas.drawPath(h_path, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=22.0, StrokeCap=skia.Paint.kRound_Cap, Color=skia_color((26, 26, 30), 248)))
        canvas.drawPath(h_path, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=6.5, StrokeCap=skia.Paint.kRound_Cap, Color=skia_color((94, 96, 108), 165)))
        band = skia.Path()
        band.addRRect(skia.RRect.MakeRectXY(skia.Rect.MakeLTRB(cx - nk * 1.05, top_y + 22.0, cx + nk * 1.05, top_y + 46.0), 5.0, 5.0))
        draw_brushed_steel_path(canvas, band, (cx - nk, top_y + 34.0), (cx + nk, top_y + 34.0), (178, 184, 194), (250, 252, 255), (58, 64, 74), stroke_w=1.6)
        lid = skia.Path()
        lid.addRRect(skia.RRect.MakeRectXY(skia.Rect.MakeLTRB(cx - nk * 1.02, top_y - 24.0, cx + nk * 1.02, top_y + 10.0), 9.0, 9.0))
        draw_brushed_steel_path(canvas, lid, (cx - nk, top_y - 8.0), (cx + nk, top_y - 8.0), (42, 44, 52), (96, 102, 114), (14, 15, 20), stroke_w=1.8)
        knob = skia.Path()
        knob.addRRect(skia.RRect.MakeRectXY(skia.Rect.MakeLTRB(cx - 24.0, top_y - 42.0, cx + 24.0, top_y - 20.0), 8.0, 8.0))
        draw_brushed_steel_path(canvas, knob, (cx - 24.0, top_y - 30.0), (cx + 24.0, top_y - 30.0), (186, 192, 204), (255, 255, 255), (60, 66, 76), stroke_w=1.5)

    elif key == "candy_jar":
        ky = cy - r * 0.86 - 24.0
        sh_k = skia.GradientShader.MakeRadial(center=(cx - 8.0, ky - 8.0), radius=32.0, colors=[skia_color((255, 255, 255), 245), skia_color((210, 224, 232), 180), skia_color((58, 74, 80), 170)], positions=[0.0, 0.55, 1.0])
        canvas.drawCircle(cx, ky, 22.0, skia.Paint(AntiAlias=True, Shader=sh_k))
        canvas.drawCircle(cx, ky, 22.0, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=1.8, Color=skia_color((255, 255, 255), 220)))
        nk_w = r * 0.64
        nk_y = cy - r * 0.58
        canvas.drawLine(cx - nk_w, nk_y, cx + nk_w, nk_y, skia.Paint(AntiAlias=True, StrokeWidth=5.0, StrokeCap=skia.Paint.kRound_Cap, Color=skia_color((245, 252, 255), 185)))

    elif key == "milk_bottle":
        nk = r * 0.40
        top_y = cy - r * 0.94
        _ao_seam(cx - nk * 0.96, top_y + 14.0, cx + nk * 0.96, 8.0)
        cap = skia.Path()
        cap.addRRect(skia.RRect.MakeRectXY(skia.Rect.MakeLTRB(cx - nk, top_y - 24.0, cx + nk, top_y + 14.0), 10.0, 10.0))
        draw_brushed_steel_path(canvas, cap, (cx - nk, top_y), (cx + nk, top_y), (196, 44, 62), (248, 138, 152), (96, 16, 28), stroke_w=1.8)

    elif key == "perfume_bottle":
        nk = r * 0.32
        top_y = cy - r * 0.84
        _ao_seam(cx - nk * 1.02, top_y + 6.0, cx + nk * 1.02, 8.0)
        col = skia.Path()
        col.addRRect(skia.RRect.MakeRectXY(skia.Rect.MakeLTRB(cx - nk * 1.05, top_y - 22.0, cx + nk * 1.05, top_y + 6.0), 5.0, 5.0))
        draw_brushed_steel_path(canvas, col, (cx - nk, top_y - 8.0), (cx + nk, top_y - 8.0), (218, 178, 88), (255, 246, 206), (108, 76, 24), stroke_w=1.6)
        cap_w = nk * 1.32
        cap = skia.Path()
        cap.addRRect(skia.RRect.MakeRectXY(skia.Rect.MakeLTRB(cx - cap_w, top_y - 88.0, cx + cap_w, top_y - 20.0), 8.0, 8.0))
        draw_brushed_steel_path(canvas, cap, (cx - cap_w, top_y - 54.0), (cx + cap_w, top_y - 54.0), (226, 186, 96), (255, 248, 214), (104, 72, 20), stroke_w=2.0)

    elif key == "bell_jar":
        knob_y = cy - r * 0.92 - 22.0
        sh_k = skia.GradientShader.MakeRadial(center=(cx - 8.0, knob_y - 8.0), radius=32.0, colors=[skia_color((255, 255, 255), 245), skia_color((210, 224, 232), 185), skia_color((58, 74, 80), 175)], positions=[0.0, 0.55, 1.0])
        canvas.drawCircle(cx, knob_y, 22.0, skia.Paint(AntiAlias=True, Shader=sh_k))
        base_y = cy + r * 0.92
        bw = r * 0.96
        plinth = skia.Path()
        plinth.addRRect(skia.RRect.MakeRectXY(skia.Rect.MakeLTRB(cx - bw, base_y - 2.0, cx + bw, base_y + 42.0), 12.0, 12.0))
        draw_brushed_steel_path(canvas, plinth, (cx - bw, base_y + 20.0), (cx + bw, base_y + 20.0), (96, 60, 36), (154, 106, 68), (36, 20, 10), stroke_w=2.0)

    elif key == "honey_jar":
        nk = r * 0.60
        lid_y = cy - r * 0.90 - 26.0
        lid_h = 40.0
        _ao_seam(cx - nk * 0.92, lid_y + lid_h + 2.0, cx + nk * 0.92, 9.0)
        lid = skia.Path()
        lid.addRRect(skia.RRect.MakeRectXY(skia.Rect.MakeLTRB(cx - nk, lid_y, cx + nk, lid_y + lid_h), 10.0, 10.0))
        draw_brushed_steel_path(canvas, lid, (cx - nk, lid_y + 20.0), (cx + nk, lid_y + 20.0), (222, 178, 74), (255, 246, 202), (112, 76, 16), stroke_w=2.0)

    elif key == "lantern_jar":
        cap_w = r * 0.64
        top_y = cy - r * 0.88
        bot_y = cy + r * 0.88
        bail = skia.Path()
        bail.addArc(skia.Rect.MakeLTRB(cx - cap_w * 0.86, top_y - 90.0, cx + cap_w * 0.86, top_y + 20.0), 180.0, 180.0)
        canvas.drawPath(bail, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=6.5, StrokeCap=skia.Paint.kRound_Cap, Color=skia_color((216, 172, 74), 235)))
        tcap = skia.Path()
        tcap.addRRect(skia.RRect.MakeRectXY(skia.Rect.MakeLTRB(cx - cap_w, top_y - 24.0, cx + cap_w, top_y + 12.0), 9.0, 9.0))
        draw_brushed_steel_path(canvas, tcap, (cx - cap_w, top_y), (cx + cap_w, top_y), (212, 168, 72), (255, 244, 196), (104, 70, 18), stroke_w=2.0)
        bcap = skia.Path()
        bcap.addRRect(skia.RRect.MakeRectXY(skia.Rect.MakeLTRB(cx - cap_w * 1.08, bot_y - 4.0, cx + cap_w * 1.08, bot_y + 32.0), 10.0, 10.0))
        draw_brushed_steel_path(canvas, bcap, (cx - cap_w, bot_y + 14.0), (cx + cap_w, bot_y + 14.0), (208, 164, 68), (255, 242, 192), (100, 66, 16), stroke_w=2.0)

    elif key == "snow_globe":
        base_top = cy + r - 4.0
        top_w = r * 0.56
        bot_w = r * 0.72
        base_h = 52.0
        base = skia.Path()
        base.addPoly([(cx - top_w, base_top), (cx + top_w, base_top), (cx + bot_w, base_top + base_h), (cx - bot_w, base_top + base_h)], True)
        draw_brushed_steel_path(canvas, base, (cx - bot_w, base_top + 26.0), (cx + bot_w, base_top + 26.0), (62, 42, 32), (122, 88, 66), (22, 14, 10), stroke_w=2.0)
        canvas.drawLine(cx - top_w + 4.0, base_top + 3.0, cx + top_w - 4.0, base_top + 3.0, skia.Paint(AntiAlias=True, StrokeWidth=3.5, Color=skia_color((238, 196, 98), 235)))

    elif key == "fishbowl":
        rim_w = r * 0.66
        rim_y = cy - r * 0.86 - 4.0
        lip = skia.Path()
        lip.addRRect(skia.RRect.MakeRectXY(skia.Rect.MakeLTRB(cx - rim_w, rim_y - 10.0, cx + rim_w, rim_y + 12.0), 11.0, 11.0))
        canvas.drawPath(lip, skia.Paint(AntiAlias=True, Color=skia_color((232, 244, 248), 110)))
        canvas.drawPath(lip, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=2.6, Color=skia_color((255, 255, 255), 225)))
        canvas.drawPath(lip, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=1.2, Color=skia_color((48, 66, 70), 145)))

    elif key == "glass_bauble":
        cap_bot = cy - r + 4.0
        canvas.drawCircle(cx, cap_bot - 56.0, 19.0, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=4.5, Color=skia_color((236, 196, 102), 240)))
        crown = skia.Path()
        crown.addRRect(skia.RRect.MakeRectXY(skia.Rect.MakeLTRB(cx - 48.0, cap_bot - 40.0, cx + 48.0, cap_bot), 9.0, 9.0))
        draw_brushed_steel_path(canvas, crown, (cx - 48.0, cap_bot - 20.0), (cx + 48.0, cap_bot - 20.0), (222, 178, 76), (255, 246, 200), (112, 74, 18), stroke_w=2.0)

    elif key == "pocket_watch":
        outer_r = r + 14.0
        canvas.drawCircle(cx, cy, outer_r, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=8.0, Color=skia_color((216, 174, 82), 235)))
        top_y = cy - outer_r
        canvas.drawOval(skia.Rect.MakeLTRB(cx - 48.0, top_y - 74.0, cx + 48.0, top_y - 12.0), skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=7.0, Color=skia_color((228, 186, 92), 240)))
        knob = skia.Path()
        knob.addRRect(skia.RRect.MakeRectXY(skia.Rect.MakeLTRB(cx - 28.0, top_y - 46.0, cx + 28.0, top_y - 18.0), 7.0, 7.0))
        draw_brushed_steel_path(canvas, knob, (cx - 28.0, top_y - 32.0), (cx + 28.0, top_y - 32.0), (226, 182, 84), (255, 246, 202), (108, 72, 18), stroke_w=1.8)

    elif key == "magnifying_glass":
        outer_r = r + 14.0
        canvas.drawCircle(cx, cy, outer_r, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=9.0, Color=skia_color((208, 168, 78), 238)))
        canvas.save()
        canvas.translate(cx, cy)
        canvas.rotate(46.0)
        grip = skia.Path()
        grip.addRRect(skia.RRect.MakeRectXY(skia.Rect.MakeLTRB(outer_r + 22.0, -24.0, outer_r + 195.0, 24.0), 18.0, 18.0))
        draw_brushed_steel_path(canvas, grip, (outer_r + 22.0, -24.0), (outer_r + 22.0, 24.0), (108, 54, 34), (172, 98, 64), (36, 16, 10), stroke_w=2.0)
        canvas.restore()


def _draw_attached_glass_details(
    canvas: skia.Canvas,
    shape_key: str,
    cx: float,
    cy: float,
    radius: float,
) -> None:
    """Glass-only vessel parts that shatter with the vessel (teapot glass spout/handle, bowl rim lip, fishbowl rim)."""
    key = resolve_shape_key(shape_key)
    r = radius
    if key == "glass_bowl":
        rim_x = r * 1.00
        rim_y = cy - r * 0.42
        flange = skia.Path()
        flange.addRRect(skia.RRect.MakeRectXY(skia.Rect.MakeLTRB(cx - rim_x - 8.0, rim_y - 6.0, cx + rim_x + 8.0, rim_y + 8.0), 7.0, 7.0))
        canvas.drawPath(flange, skia.Paint(AntiAlias=True, Color=skia_color((232, 242, 246), 115)))
        canvas.drawPath(flange, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=2.0, Color=skia_color((255, 255, 255), 225)))
        canvas.drawPath(flange, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=1.0, Color=skia_color((46, 62, 68), 145)))
    elif key == "glass_teapot":
        lh = skia.Path()
        lh.moveTo(cx - r * 0.86, cy - r * 0.34)
        lh.cubicTo(cx - r * 1.28, cy - r * 0.34, cx - r * 1.28, cy + r * 0.42, cx - r * 0.84, cy + r * 0.42)
        canvas.drawPath(lh, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=18.0, StrokeCap=skia.Paint.kRound_Cap, Color=skia_color((42, 60, 64), 110)))
        canvas.drawPath(lh, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=13.0, StrokeCap=skia.Paint.kRound_Cap, Color=skia_color((226, 238, 242), 145)))
        canvas.drawPath(lh, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=4.5, StrokeCap=skia.Paint.kRound_Cap, Color=skia_color((255, 255, 255), 225)))
        sp = skia.Path()
        sp.moveTo(cx + r * 0.86, cy + r * 0.12)
        sp.cubicTo(cx + r * 1.16, cy + r * 0.02, cx + r * 1.22, cy - r * 0.36, cx + r * 1.26, cy - r * 0.54)
        canvas.drawPath(sp, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=20.0, StrokeCap=skia.Paint.kRound_Cap, Color=skia_color((42, 60, 64), 115)))
        canvas.drawPath(sp, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=14.0, StrokeCap=skia.Paint.kRound_Cap, Color=skia_color((226, 238, 242), 150)))
        canvas.drawPath(sp, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=4.5, StrokeCap=skia.Paint.kRound_Cap, Color=skia_color((255, 255, 255), 225)))
    elif key == "fishbowl":
        rim_w = r * 0.66
        rim_y = cy - r * 0.86 - 4.0
        lip = skia.Path()
        lip.addRRect(skia.RRect.MakeRectXY(skia.Rect.MakeLTRB(cx - rim_w, rim_y - 10.0, cx + rim_w, rim_y + 12.0), 11.0, 11.0))
        canvas.drawPath(lip, skia.Paint(AntiAlias=True, Color=skia_color((232, 244, 248), 110)))
        canvas.drawPath(lip, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=2.6, Color=skia_color((255, 255, 255), 225)))
        canvas.drawPath(lip, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=1.2, Color=skia_color((48, 66, 70), 145)))


def _build_detachable_lid_sprite(
    shape_key: str,
    cx: float,
    cy: float,
    radius: float,
) -> Optional[Dict[str, object]]:
    """
    Renders the vessel's solid metal/cork/lid hardware onto a cropped transparent `skia.Image`
    centered on its exact physical centroid `(lid_cx, lid_cy)` so when the glass shatters,
    the lid/cork/metal cap converts into a REAL DYNAMIC rigid body that falls onto the wooden table!
    """
    key = resolve_shape_key(shape_key)
    if key in ("fishbowl",):
        return None
    full_s = make_skia_surface(VIDEO_WIDTH, VIDEO_HEIGHT)
    fc = full_s.getCanvas()
    fc.clear(skia.Color4f(0, 0, 0, 0))
    # Draw ONLY detachable solid metal/cork/lid hardware (skip glass-attached teapot spout/handle & bowl flange)
    if key == "glass_bowl":
        r = radius
        ky = cy - r * 0.88 - 22.0
        stem = skia.Path()
        stem.addRRect(skia.RRect.MakeRectXY(skia.Rect.MakeLTRB(cx - 15.0, ky + 6.0, cx + 15.0, ky + 28.0), 5.0, 5.0))
        draw_brushed_steel_path(fc, stem, (cx - 15.0, ky + 14.0), (cx + 15.0, ky + 14.0), (174, 180, 190), (248, 250, 254), (58, 64, 74), stroke_w=1.4)
        knob = skia.Path()
        knob.addRRect(skia.RRect.MakeRectXY(skia.Rect.MakeLTRB(cx - 42.0, ky - 12.0, cx + 42.0, ky + 10.0), 11.0, 11.0))
        draw_brushed_steel_path(fc, knob, (cx - 42.0, ky), (cx + 42.0, ky), (186, 192, 202), (255, 255, 255), (62, 68, 78), stroke_w=1.8)
    elif key == "glass_teapot":
        r = radius
        lid_w = r * 0.56
        top_y = cy - r * 0.80
        lid = skia.Path()
        lid.addRRect(skia.RRect.MakeRectXY(skia.Rect.MakeLTRB(cx - lid_w, top_y - 18.0, cx + lid_w, top_y + 12.0), 10.0, 10.0))
        draw_brushed_steel_path(fc, lid, (cx - lid_w, top_y), (cx + lid_w, top_y), (182, 188, 198), (250, 252, 255), (62, 68, 78), stroke_w=1.8)
        sh_k = skia.GradientShader.MakeRadial(center=(cx - 6.0, top_y - 38.0), radius=24.0, colors=[skia_color((255, 255, 255), 245), skia_color((196, 206, 214), 210), skia_color((64, 74, 84), 220)], positions=[0.0, 0.55, 1.0])
        fc.drawCircle(cx, top_y - 32.0, 16.0, skia.Paint(AntiAlias=True, Shader=sh_k))
    else:
        _draw_photoreal_hardware(fc, key, cx, cy, radius, bulge=0.0)

    arr = np.array(full_s.toarray(), dtype=np.uint8)
    alpha = arr[:, :, 3]
    ys_nz, xs_nz = np.where(alpha > 12)
    if len(xs_nz) == 0:
        return None
    x0 = max(0, int(xs_nz.min()) - 4)
    x1 = min(VIDEO_WIDTH, int(xs_nz.max()) + 5)
    y0 = max(0, int(ys_nz.min()) - 4)
    y1 = min(VIDEO_HEIGHT, int(ys_nz.max()) + 5)
    crop = np.ascontiguousarray(arr[y0:y1, x0:x1])
    # Convert premul RGBA back safely via PIL
    lid_img = skia.Image.frombytes(crop.tobytes(), (x1 - x0, y1 - y0), skia.kRGBA_8888_ColorType, skia.kPremul_AlphaType)
    return {
        "img": lid_img,
        "cx": 0.5 * (x0 + x1),
        "cy": 0.5 * (y0 + y1),
        "w": float(x1 - x0),
        "h": float(y1 - y0),
        "is_top": (0.5 * (y0 + y1)) < cy,
    }


def build_home_table_scene_layers(
    contour: List[Point],
    shape_key: str,
    cx: float,
    cy: float,
    radius: float,
    room_key: str = "cozy_kitchen",
    seed: int = 42,
) -> Tuple[skia.Image, skia.Image, skia.Image, Optional[Dict[str, object]]]:
    """
    Builds THREE cinema-grade photorealistic compositing layers once per video (~0.35s):
      1. `clean_room_img` (`1080x1920` RGB): 100% EMPTY sunlit home table photograph + subtle top
         scrim ONLY (ZERO vessel silhouette, ZERO shadow, ZERO caustic — displayed cleanly the
         instant the vessel shatters so NO ghost shadow remains on the table!).
      2. `intact_bg_img` (`1080x1920` RGB): `clean_room_img` + grounded soft contact shadow + warm
         refracted sunlight caustic on the wooden table + optical rear-glass refraction distortion.
      3. `front_glass_img` (`1080x1920` RGBA): True 3D revolved Schlick Fresnel optical borosilicate
         glass shell + curved window reflection + thick optical base + 3D hardware (drawn OVER marbles).
    """
    key = resolve_shape_key(shape_key)
    room_pil = _load_room_pil(room_key)
    if room_pil is None:
        surf_fb = make_skia_surface(VIDEO_WIDTH, VIDEO_HEIGHT)
        cfb = surf_fb.getCanvas()
        cfb.drawRect(skia.Rect.MakeWH(VIDEO_WIDTH, VIDEO_HEIGHT), skia.Paint(Color=skia_color((168, 152, 134))))
        room_pil = Image.fromarray(np.array(surf_fb.toarray())[:, :, :3], mode="RGB")

    room_np = np.array(room_pil, dtype=np.float32)

    # Layer 1: 100% CLEAN empty tabletop photo (used immediately after shatter -> ZERO ghost shadow!)
    clean_surf = make_skia_surface(VIDEO_WIDTH, VIDEO_HEIGHT)
    cc = clean_surf.getCanvas()
    cc.drawImage(pil_to_skia_image(room_pil), 0, 0)
    top_scrim = skia.GradientShader.MakeLinear(
        points=[(0.0, 0.0), (0.0, 440.0)],
        colors=[skia_color((8, 10, 14), 122), skia_color((8, 10, 14), 48), skia_color((8, 10, 14), 0)],
        positions=[0.0, 0.55, 1.0],
    )
    cc.drawRect(skia.Rect.MakeLTRB(0.0, 0.0, float(VIDEO_WIDTH), 440.0), skia.Paint(Shader=top_scrim))
    clean_room_img = clean_surf.makeImageSnapshot()

    xs = [p[0] for p in contour]
    ys = [p[1] for p in contour]
    x0 = max(0, int(math.floor(min(xs))) - 36)
    x1 = min(VIDEO_WIDTH, int(math.ceil(max(xs))) + 36)
    y0 = max(0, int(math.floor(min(ys))) - 36)
    y1 = min(VIDEO_HEIGHT, int(math.ceil(max(ys))) + 36)
    bw, bh = x1 - x0, y1 - y0
    bot_y = max(ys)
    base_half_w = max(90.0, (max(p[0] for p in contour if p[1] >= bot_y - 35.0) - min(p[0] for p in contour if p[1] >= bot_y - 35.0)) * 0.52)

    # 1. Compute exact 3D revolved surface normals (nx, ny, nz) inside the vessel!
    mid_x, half_w, valid_row = _compute_revolved_spans(contour, y0, y1)
    dR_dy = np.gradient(half_w)
    dR_dy = np.clip(dR_dy, -1.6, 1.6)

    xx = np.arange(x0, x1, dtype=np.float32)[None, :]  # (1, bw)
    mx = mid_x[:, None]
    hw = np.maximum(1.0, half_w[:, None])
    dx = xx - mx
    u = dx / hw  # [-1, 1] across vessel width
    inside = valid_row[:, None] & (np.abs(u) <= 1.0)
    u_cl = np.clip(u, -0.9995, 0.9995)
    z_cyl = np.sqrt(np.clip(1.0 - u_cl * u_cl, 0.0, 1.0))

    # Revolved 3D normal vector
    nx_raw = u_cl
    ny_raw = -dR_dy[:, None] * (0.45 + 0.55 * z_cyl)
    nz_raw = z_cyl
    n_len = np.sqrt(nx_raw * nx_raw + ny_raw * ny_raw + nz_raw * nz_raw) + 1e-6
    nx = nx_raw / n_len
    ny = ny_raw / n_len
    nz = nz_raw / n_len

    # Normalized vertical position inside vessel (0 = top, 1 = bottom base)
    v_norm = np.clip((np.arange(y0, y1, dtype=np.float32)[:, None] - min(ys)) / max(1.0, (bot_y - min(ys))), 0.0, 1.0)

    # ---- BACK LAYER: Refract the real room photo subtly through the rear glass wall ----
    bg_out = room_np.copy()
    sub_bg = bg_out[y0:y1, x0:x1]
    # Optical refraction displacement (IOR 1.52 bends background near curved edges!)
    ref_x = np.clip((xx + nx * 24.0 * (1.0 - nz * 0.55)).astype(np.int32), 0, VIDEO_WIDTH - 1)
    yy_idx = np.arange(y0, y1, dtype=np.int32)[:, None]
    ref_y = np.clip((yy_idx + ny * 14.0).astype(np.int32), 0, VIDEO_HEIGHT - 1)
    refracted = room_np[ref_y, ref_x]

    # Subtle optical contrast & cool borosilicate tint near glass edges (center stays clean & clear!)
    edge_t = np.clip(1.0 - nz, 0.0, 1.0)
    # Darken interior slightly (12%) so colorful gleaming marbles inside have crisp real-world contrast!
    back_tint = refracted * (0.86 - 0.24 * (edge_t ** 2.0))[:, :, None]
    # Subtle borosilicate green-slate tint strictly in thick edge walls
    back_tint[:, :, 0] -= 10.0 * (edge_t ** 2.4)
    back_tint[:, :, 1] += 2.0 * (edge_t ** 2.4)
    back_tint[:, :, 2] += 4.0 * (edge_t ** 2.4)
    sub_bg[inside] = np.clip(back_tint[inside], 0.0, 255.0)
    bg_out[y0:y1, x0:x1] = sub_bg

    # Composite Back Layer onto Skia surface + add grounded contact shadow & sunlit caustic on wooden table!
    bg_surf = make_skia_surface(VIDEO_WIDTH, VIDEO_HEIGHT)
    bc = bg_surf.getCanvas()
    bg_base_img = pil_to_skia_image(Image.fromarray(np.clip(bg_out, 0, 255).astype(np.uint8), mode="RGB"))
    bc.drawImage(bg_base_img, 0, 0)

    # Subtle top & bottom photographic vignette scrim so white editorial typography is effortless to read!
    top_scrim = skia.GradientShader.MakeLinear(
        points=[(0.0, 0.0), (0.0, 440.0)],
        colors=[skia_color((8, 10, 14), 125), skia_color((8, 10, 14), 52), skia_color((8, 10, 14), 0)],
        positions=[0.0, 0.55, 1.0],
    )
    bc.drawRect(skia.Rect.MakeLTRB(0.0, 0.0, float(VIDEO_WIDTH), 440.0), skia.Paint(Shader=top_scrim))

    # Grounded multi-layer contact shadow directly under vessel on the wooden table (shifted right-down away from top-left window!)
    sh_y = bot_y + 12.0
    p_amb = skia.Paint(AntiAlias=True, Color=skia_color((18, 11, 6), 135))
    p_amb.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, 26.0))
    bc.drawOval(skia.Rect.MakeLTRB(cx - base_half_w * 1.15 + 16.0, sh_y - 26.0, cx + base_half_w * 1.35 + 26.0, sh_y + 42.0), p_amb)

    p_tight = skia.Paint(AntiAlias=True, Color=skia_color((10, 6, 3), 185))
    p_tight.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, 9.0))
    bc.drawOval(skia.Rect.MakeLTRB(cx - base_half_w * 0.96, sh_y - 12.0, cx + base_half_w * 0.98, sh_y + 18.0), p_tight)

    # Warm sunlit refracted glass CAUSTIC pool projected onto the wooden table to the lower-right!
    p_caus = skia.Paint(AntiAlias=True, Color=skia_color((255, 236, 188), 78))
    p_caus.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, 14.0))
    bc.drawOval(skia.Rect.MakeLTRB(cx - base_half_w * 0.10, sh_y - 10.0, cx + base_half_w * 1.18, sh_y + 26.0), p_caus)
    p_caus2 = skia.Paint(AntiAlias=True, Color=skia_color((255, 250, 232), 62))
    p_caus2.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, 6.0))
    bc.drawOval(skia.Rect.MakeLTRB(cx + base_half_w * 0.15, sh_y - 4.0, cx + base_half_w * 0.85, sh_y + 14.0), p_caus2)

    bg_img = bg_surf.makeImageSnapshot()

    # ---- FRONT LAYER: True 3D Raytraced Optical Glass Shell (composited OVER marbles/gears!) ----
    # Schlick Fresnel (glass IOR=1.52 -> F0=0.043)
    fresnel = 0.043 + 0.957 * (edge_t ** 3.8)

    # Primary curved sunlit window reflection (upper-left studio/home window with subtle pane mullion!)
    # Specular half-vector for top-left sunlit window
    lx, ly, lz = -0.56, -0.44, 0.70
    ndotl_w = np.clip(nx * lx + ny * ly + nz * lz, 0.0, 1.0)
    win_broad = (ndotl_w ** 9.0) * 0.42
    win_sharp = (ndotl_w ** 44.0) * 0.92
    # Vertical curved window reflection band along the left glass curve (`u in [-0.86..-0.42]`)
    win_band = np.exp(-((u_cl + 0.68) / 0.14) ** 2) * np.clip(1.0 - np.abs(v_norm - 0.42) * 1.55, 0.0, 1.0) * 0.36
    # Subtle window pane mullion gap for photorealism!
    mullion = 1.0 - 0.65 * np.exp(-((v_norm - 0.44) / 0.018) ** 2)
    win_refl = (win_broad + win_sharp + win_band * mullion) * (0.45 + 0.55 * fresnel)

    # Secondary crisp right-side bounce reflection from room fill light
    r_band = np.exp(-((u_cl - 0.84) / 0.085) ** 2) * np.clip(1.0 - np.abs(v_norm - 0.46) * 1.6, 0.0, 1.0) * 0.34
    # Warm wooden tabletop bounce reflection on lower glass curvature
    table_bounce = np.clip((ny - 0.12) * 1.8, 0.0, 1.0) * np.clip((v_norm - 0.62) * 2.6, 0.0, 1.0) * (0.35 + 0.65 * fresnel)

    # Optical wall-thickness total-internal-reflection dark glass band right near silhouette edge (`0.89 < |u| < 0.985`)
    abs_u = np.abs(u_cl)
    wall_dark = np.exp(-((abs_u - 0.945) / 0.036) ** 2) * 0.78
    # Razor-sharp outer glass specular edge catchlight (`|u| > 0.965`)
    rim_glint = np.exp(-((abs_u - 0.982) / 0.016) ** 2) * (0.72 + 0.28 * np.clip(-nx * 0.5 - ny * 0.4 + 0.6, 0.0, 1.0))
    # Heavy thick clear optical glass base meniscus at very bottom (`v_norm > 0.91`)
    base_meniscus = np.clip((v_norm - 0.91) / 0.09, 0.0, 1.0) * (0.55 + 0.45 * np.cos(u_cl * 1.2))
    base_line = np.exp(-((v_norm - 0.955) / 0.015) ** 2) * 0.68

    # Compose front glass RGBA (Premul/Unpremul cleanly!)
    fg_rgba = np.zeros((bh, bw, 4), dtype=np.float32)

    # Base color of the optical glass reflections:
    # Dark cool-emerald borosilicate refraction in wall_dark, crisp warm-white window speculars, warm wood bounce!
    r_col = (
        28.0 * wall_dark
        + 255.0 * (win_refl + r_band + rim_glint + base_line * 0.85)
        + 215.0 * table_bounce * 0.65
        + 210.0 * base_meniscus * 0.35
    )
    g_col = (
        46.0 * wall_dark
        + 252.0 * (win_refl + r_band + rim_glint + base_line * 0.90)
        + 176.0 * table_bounce * 0.65
        + 226.0 * base_meniscus * 0.38
    )
    b_col = (
        50.0 * wall_dark
        + 244.0 * (win_refl + r_band + rim_glint + base_line * 0.95)
        + 134.0 * table_bounce * 0.65
        + 232.0 * base_meniscus * 0.42
    )
    alpha = (
        0.04 * (1.0 - edge_t)                 # crystal clear center so marbles pop!
        + 0.48 * wall_dark                    # real borosilicate glass thickness!
        + 0.88 * win_refl                     # real sunlit home window reflection!
        + 0.45 * r_band                       # right-side room fill reflection
        + 0.78 * rim_glint                    # razor-sharp glass rim specular
        + 0.32 * table_bounce                 # warm wood table bounce
        + 0.42 * base_meniscus                # thick optical glass base
        + 0.65 * base_line
    )
    alpha = np.where(inside, np.clip(alpha, 0.0, 0.92), 0.0)
    # Normalize color by weight so bright highlights stay pure crisp white instead of muddying
    w_sum = np.maximum(0.25, wall_dark + win_refl + r_band + rim_glint + table_bounce * 0.65 + base_meniscus * 0.38 + base_line)
    fg_rgba[:, :, 0] = np.clip(r_col / w_sum, 0.0, 255.0)
    fg_rgba[:, :, 1] = np.clip(g_col / w_sum, 0.0, 255.0)
    fg_rgba[:, :, 2] = np.clip(b_col / w_sum, 0.0, 255.0)
    fg_rgba[:, :, 3] = np.clip(alpha * 255.0, 0.0, 255.0)

    fg_pil = Image.fromarray(fg_rgba.astype(np.uint8), mode="RGBA")
    fg_sk = pil_to_skia_image(fg_pil)

    front_surf = make_skia_surface(VIDEO_WIDTH, VIDEO_HEIGHT)
    fc = front_surf.getCanvas()
    fc.clear(skia.Color4f(0, 0, 0, 0))
    fc.drawImage(fg_sk, float(x0), float(y0))

    # Crisp thin optical rim anti-aliasing outline (`1.8px` outer dark refraction + `1.6px` inner white specular)
    p_inner = contour_to_path(contour)
    p_outer = contour_to_path(offset_contour(contour, 5.0))
    fc.drawPath(p_outer, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=2.0, StrokeJoin=skia.Paint.kRound_Join, Color=skia_color((32, 46, 50), 145)))
    fc.drawPath(p_inner, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=1.8, StrokeJoin=skia.Paint.kRound_Join, Color=skia_color((255, 255, 255), 185)))

    # Glass-attached visual details (teapot spout/handle, bowl lip) shatter with the glass;
    # Solid metal/cork/lid hardware is returned separately so it falls down with real gravity on shatter!
    _draw_attached_glass_details(fc, key, cx, cy, radius)
    front_glass_img = front_surf.makeImageSnapshot()
    lid_info = _build_detachable_lid_sprite(key, cx, cy, radius)
    return clean_room_img, bg_img, front_glass_img, lid_info
