"""
Call It Arena — High-definition 3D glass marble, flag framing, motion FX & export tests.
"""

import math

import numpy as np
from PIL import Image, ImageDraw

from common.branding import (
    COUNTRIES_META,
    FLAGS_DIR,
    load_circular_flag_icon,
    load_flag_image,
    load_marble_sprite_cache,
)
from common.marble_fx import (
    ImpactSparkTracker,
    MetallicBallCache,
    draw_boost_aura,
    draw_comet_trail,
    prepare_flag_for_marble,
)
from common.render import FFmpegFramePipe


def test_all_country_flags_present_and_valid():
    for code in COUNTRIES_META:
        path = FLAGS_DIR / f"{code.lower()}.png"
        assert path.exists(), f"Missing flag PNG for {code}: {path}"
        assert path.stat().st_size > 500, f"Flag PNG unexpectedly tiny for {code}"
        im = load_flag_image(code)
        assert im.size[0] >= 320 and im.size[1] >= 200
        assert float(np.asarray(im.convert("RGB"), dtype=np.float32).std()) > 5.0


def test_circular_flag_icon_antialiased_and_exact_size():
    for code in ("IN", "US", "BR", "CA", "KR", "AR", "PH", "JP"):
        ic = load_circular_flag_icon(code, diameter=60, border_color=(255, 196, 46), border_width=4)
        assert ic.mode == "RGBA"
        assert ic.size == (60, 60)
        arr = np.asarray(ic)
        alpha = arr[:, :, 3]
        # Corners must be fully transparent, center opaque, and edge must have smooth AA alphas
        assert alpha[0, 0] == 0
        assert alpha[30, 30] == 255
        partial = np.count_nonzero((alpha > 0) & (alpha < 255))
        assert partial >= 40, f"{code} icon appears aliased (only {partial} partial-alpha pixels)"


def test_marble_sprite_cache_fixed_lighting_and_smooth_spin():
    cache = load_marble_sprite_cache("IN", diameter=60, border_color=(46, 144, 250), border_width=4, step_deg=5, glow=True)
    assert len(cache.frames) == 72
    assert cache.out_size == 60 + 2 * cache.pad

    f0 = np.asarray(cache.get(0.0), dtype=np.float32)
    f90 = np.asarray(cache.get(math.pi / 2.0), dtype=np.float32)
    f180 = np.asarray(cache.get(math.pi), dtype=np.float32)

    # Interior flag must visibly rotate between 0 and 90 degrees
    c = cache.out_size // 2
    diff_0_90 = float(np.abs(f0[c - 12:c + 12, c - 12:c + 12, :3] - f90[c - 12:c + 12, c - 12:c + 12, :3]).mean())
    assert diff_0_90 > 8.0, f"Flag texture did not rotate noticeably (diff={diff_0_90:.2f})"

    # Averaging 0° and 180° cancels flag stripe asymmetry, isolating the fixed world-space studio lighting
    avg = 0.5 * (f0 + f180)
    tl = float(avg[c - 16:c - 6, c - 16:c - 6, :3].mean())
    br = float(avg[c + 6:c + 16, c + 6:c + 16, :3].mean())
    assert tl > br + 25.0, f"Expected fixed top-left glass specular > bottom-right shadow (tl={tl:.1f}, br={br:.1f})"

    # paste_onto handles edge clipping cleanly without raising
    canvas = Image.new("RGB", (120, 120), (15, 15, 25))
    cache.paste_onto(canvas, 5.0, 5.0, 1.23)
    cache.paste_onto(canvas, 60.0, 60.0, 2.34)
    cache.paste_onto(canvas, 118.0, 118.0, 3.45)


def test_flag_framing_preserves_us_hoist_canton():
    us = load_flag_image("US")
    sq = prepare_flag_for_marble(us, "US", 128)
    arr = np.asarray(sq, dtype=np.float32)
    # Top-left quadrant must still contain the blue canton (blue > red)
    tl = arr[12:48, 12:48]
    assert float(tl[:, :, 2].mean()) > float(tl[:, :, 0].mean()), "US canton clipped out of marble frame"


def test_metallic_gold_ball_cache():
    gold = MetallicBallCache(diameter=48, rim_color=(255, 224, 118), border_width=3, step_deg=5, glow=True)
    assert len(gold.frames) == 72
    im = gold.get(0.4)
    assert im.mode == "RGBA"
    assert im.size == (gold.out_size, gold.out_size)
    canvas = Image.new("RGB", (120, 120), (15, 15, 25))
    gold.paste_onto(canvas, 60.0, 60.0, 0.9)


def test_comet_trail_boost_aura_and_impact_sparks():
    canvas = Image.new("RGB", (400, 400), (15, 15, 25))
    draw_rgba = ImageDraw.Draw(canvas, "RGBA")

    pts = [(60 + i * 22, 180 + math.sin(i * 0.5) * 20) for i in range(10)]
    draw_comet_trail(draw_rgba, pts, (46, 144, 250), max_radius=13.0, luminous=True)
    draw_boost_aura(draw_rgba, 260.0, 200.0, 30.0, (255, 196, 46), 1.5, target=canvas)

    tracker = ImpactSparkTracker(dv_threshold=8.0, cooldown_frames=3)
    colors = {"IN": (255, 153, 51)}
    # Simulate sudden bounce reversal at frame 2
    traj = [(100.0, 200.0), (120.0, 200.0), (105.0, 212.0), (92.0, 224.0)]
    for fi, pos in enumerate(traj):
        tracker.step_and_draw(draw_rgba, fi, {"IN": pos}, colors, marble_radius=30.0, y_bounds=(0.0, 400.0))
    assert len(tracker._sparks) > 0, "Expected bounce velocity jump to spawn impact sparks"
    # Slow-mo repeated frame index must not crash or double-trigger
    n_before = len(tracker._sparks)
    tracker.step_and_draw(draw_rgba, 3, {"IN": traj[-1]}, colors, marble_radius=30.0, y_bounds=(0.0, 400.0))
    assert len(tracker._sparks) == n_before

    arr = np.asarray(canvas, dtype=np.float32)
    assert float(arr.max()) > 180.0


def test_ffmpeg_pipe_defaults_to_high_quality():
    from pathlib import Path

    pipe = FFmpegFramePipe(Path("dummy.mp4"), Path("dummy.wav"))
    assert pipe.crf == 19
    assert pipe.preset == "fast"
