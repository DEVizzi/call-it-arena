"""
Call It Arena — Slot A Glass Break Physics (`ball_race`) Test Suite (`tests/test_ball_race.py`).

Fast headless unit & physics checks (no MP4 rendering, no live state mutation).
"""

import datetime
import math
from pathlib import Path
import random

import pymunk
import pytest
import yaml

from common.ball_race_audio import HitFoleyEvent, measure_wav_peak_dbfs, render_ball_race_audio
from common.ball_race_gfx import HUD_STYLES
from common.branding import ASSETS_DIR, FONTS_DIR
from common.container_shapes import (
    CONTAINER_SHAPES,
    SHAPE_LABELS,
    get_container_contour,
    make_contour_shatter_shards,
    point_inside_contour,
    polygon_area,
)
from common.realistic_glass import HOME_ROOM_KEYS, ROOMS_DIR
from common.seo import (
    FORMAT_IG_HASHTAG_POOLS,
    FORMAT_MAIN_KEYWORDS,
    FORMAT_YT_NICHE_HASHTAGS,
    FORMAT_YT_TAGS,
    build_title_candidates,
    generate_seo_package,
    select_best_non_repeating_title,
)
from common.stress_physics import (
    ANVIL_CTYPE,
    BALL_CTYPE,
    CAT_BALL,
    CAT_TOOL,
    StressBall,
    attach_global_stress_handler,
)
from generators.ball_race import ALL_10_GAMES, pick_ball_race_plan, validate_preset_headless
from generators.ball_race_overflow import ARENA_CX, ARENA_CY, RING_INNER_R, _build_overflow_trap
import main


def test_240_day_zero_repetition_schedule_and_recent_history():
    start = datetime.date(2026, 12, 29)
    seen = set()
    prev_game = prev_room = prev_hud = None
    games, rooms, huds = set(), set(), set()

    for offset in range(240):
        day = start + datetime.timedelta(days=offset)
        plan = pick_ball_race_plan(f"{day.strftime('%Y%m%d')}-A")
        triple = (plan["variant"], plan["container_shape"], plan["room_key"])
        assert triple not in seen, f"Duplicate triple on day {offset}: {triple}"
        seen.add(triple)
        assert plan["variant"] != prev_game, f"Consecutive game repeat on day {offset}"
        assert plan["room_key"] != prev_room, f"Consecutive room repeat on day {offset}"
        assert plan["hud_style"] != prev_hud, f"Consecutive HUD repeat on day {offset}"
        prev_game, prev_room, prev_hud = plan["variant"], plan["room_key"], plan["hud_style"]
        games.add(plan["variant"])
        rooms.add(plan["room_key"])
        huds.add(plan["hud_style"])

    assert len(seen) == 240
    assert len(games) == len(ALL_10_GAMES)
    assert len(rooms) == len(HOME_ROOM_KEYS)
    assert len(huds) == len(HUD_STYLES)

    # Anti-repeat history must steer away from an already-posted (variant, shape, room) triple
    base = pick_ball_race_plan("20270115-A")
    recent = [
        {
            "format": "ball_race",
            "variant": base["variant"],
            "container_shape": base["container_shape"],
            "room_key": base["room_key"],
        }
    ]
    avoided = pick_ball_race_plan("20270115-A", recent_posts=recent)
    assert (avoided["variant"], avoided["container_shape"], avoided["room_key"]) != (
        base["variant"],
        base["container_shape"],
        base["room_key"],
    )


def test_all_18_household_vessels_and_assets_valid():
    assert len(CONTAINER_SHAPES) == 18
    rng = random.Random(42)
    for shape_key in CONTAINER_SHAPES:
        assert shape_key in SHAPE_LABELS
        contour = get_container_contour(shape_key, ARENA_CX, ARENA_CY, RING_INNER_R)
        assert len(contour) >= 24
        assert polygon_area(contour) > 100_000.0
        assert point_inside_contour(ARENA_CX, ARENA_CY, contour, margin=20.0)
        shards = make_contour_shatter_shards(
            contour, ARENA_CX, ARENA_CY, 20, rng, core_rgb=(235, 246, 255), glow_rgb=(120, 190, 255)
        )
        assert len(shards) >= 16

    assert ROOMS_DIR.exists()
    for rk in HOME_ROOM_KEYS:
        jpg = ROOMS_DIR / f"{rk}.jpg"
        assert jpg.exists() and jpg.stat().st_size > 20_000

    for font_name in ("Inter-Bold.ttf", "Inter-Regular.ttf"):
        fp = FONTS_DIR / font_name
        assert fp.exists()
        header = fp.read_bytes()[:4]
        assert header in (b"\x00\x01\x00\x00", b"OTTO", b"true"), f"{font_name} is not a valid TTF/OTF"


def test_static_anvil_never_triggers_crush_split():
    space = pymunk.Space()
    space.gravity = (0.0, 900.0)
    anvil = pymunk.Segment(space.static_body, (-100.0, 200.0), (100.0, 200.0), 10.0)
    anvil.collision_type = ANVIL_CTYPE
    anvil.filter = pymunk.ShapeFilter(categories=CAT_TOOL, mask=CAT_BALL)
    space.add(anvil)

    body = pymunk.Body(1.0, pymunk.moment_for_circle(1.0, 0.0, 12.0))
    body.position = (0.0, 140.0)
    shape = pymunk.Circle(body, 12.0)
    shape.collision_type = BALL_CTYPE
    shape.filter = pymunk.ShapeFilter(categories=CAT_BALL, mask=CAT_TOOL | CAT_BALL)
    space.add(body, shape)

    ball = StressBall(body=body, shape=shape, team=0, radius=12.0)
    attach_global_stress_handler(space, {shape: ball})

    for _ in range(90):
        space.step(1.0 / 240.0)
        assert ball.pinch_tool == -1
        assert ball.tool_imp == 0.0


@pytest.mark.parametrize(
    "variant,shape_key",
    [
        ("hydraulic_v_press", "crystal_vase"),
        ("hydraulic_v_press", "light_bulb"),
        ("dual_crush_rollers", "potion_flask"),
        ("dual_crush_rollers", "glass_bowl"),
    ],
)
def test_internal_mechanisms_stay_inside_glass_contour(variant, shape_key):
    space = pymunk.Space()
    contour = get_container_contour(shape_key, ARENA_CX, ARENA_CY, RING_INNER_R)
    trap = _build_overflow_trap(space, variant, contour)

    for wedge in trap["static_parts"]:
        for vx, vy in wedge["world_pts"]:
            assert point_inside_contour(vx, vy, contour, margin=2.0), (
                f"{variant}:{shape_key} static wedge point ({vx:.1f}, {vy:.1f}) protrudes outside glass"
            )

    for part in trap["moving_parts"]:
        if part.get("mode") == "vertical_press":
            head_pts = part["polys"][0]
            for frac in (0.0, 0.5, 1.0):
                cy = float(part["top_y"]) + float(part["stroke"]) * frac
                for lx, ly in head_pts:
                    assert point_inside_contour(ARENA_CX + lx, cy + ly, contour, margin=2.0), (
                        f"{variant}:{shape_key} vertical press point ({ARENA_CX + lx:.1f}, {cy + ly:.1f}) protrudes outside glass"
                    )

    for gear in trap["gears"]:
        gx, gy = float(gear["pos"][0]), float(gear["pos"][1])
        outer_r = float(gear["drum_r"])
        for k in range(16):
            ang = 2.0 * math.pi * k / 16.0
            px, py = gx + math.cos(ang) * outer_r, gy + math.sin(ang) * outer_r
            assert point_inside_contour(px, py, contour, margin=2.0), (
                f"{variant}:{shape_key} gear tip ({px:.1f}, {py:.1f}) protrudes outside glass"
            )


@pytest.mark.parametrize(
    "variant,shape_key",
    [
        ("rim_j_hooks", "snow_globe"),
        ("hydraulic_v_press", "crystal_vase"),
        ("dual_crush_rollers", "potion_flask"),
        ("twin_scissors", "mason_jar"),
    ],
)
def test_headless_qa_validator_passes_both_sub_engines(variant, shape_key):
    res = validate_preset_headless("20270105-A", variant, shape_key, max_retries=4)
    assert res["status"] == "PASS", f"QA failed for {variant}:{shape_key}: {res}"
    assert res["escaped"] == 0
    assert res["final_balls"] >= 150
    assert 21.5 <= res["sim_duration_s"] <= 32.5
    assert res["total_stall_s"] <= 3.0


def test_physics_audio_peak_ceiling_never_clips(tmp_path):
    events = [
        HitFoleyEvent(t_sec=0.05 + i * 0.012, kind="glitter_chime" if i % 2 == 0 else "glass_click", gain=0.95, intensity=min(1.0, i / 300.0))
        for i in range(320)
    ]
    events.append(HitFoleyEvent(t_sec=4.2, kind="glass_creak", gain=0.95, intensity=0.95))
    events.append(HitFoleyEvent(t_sec=4.8, kind="shatter_boom", gain=1.0, intensity=1.0))

    wav_out = tmp_path / "peak_check.wav"
    out_path, title = render_ball_race_audio(
        duration_sec=6.0,
        climax_sec=4.8,
        output_wav_path=wav_out,
        foley_events=events,
        bgm_enabled=False,
        seed=7,
    )
    assert out_path.exists() and title
    peak_dbfs = measure_wav_peak_dbfs(out_path)
    assert -18.0 <= peak_dbfs <= -1.0, f"Audio peak out of safe ceiling: {peak_dbfs} dBFS"


def test_slot_a_routes_to_ball_race_and_slot_b_stays_marble_league():
    sched = yaml.safe_load(main.SCHEDULE_FILE.read_text(encoding="utf-8"))
    assert sched["slots"]["A"]["mode"] == "ball_race"
    assert sched["slots"]["B"]["mode"] == "marble_league"
    assert "ball_race" in sched["format_weights"]
    assert "ball_race" in sched["playlists"]
    assert "ball_race" in main.ALL_FORMATS

    mon = datetime.datetime(2026, 12, 28, 3, 0, tzinfo=datetime.timezone.utc)
    sun = datetime.datetime(2027, 1, 3, 14, 0, tzinfo=datetime.timezone.utc)

    slot_a, fmt_a, recap_a = main.resolve_slot_and_format("A", "auto", sched, "20261228-A", now_utc=mon)
    assert (slot_a, fmt_a, recap_a) == ("A", "ball_race", False)

    slot_b, fmt_b, recap_b = main.resolve_slot_and_format("B", "auto", sched, "20270103-B", now_utc=sun)
    assert (slot_b, fmt_b, recap_b) == ("B", "marble_league", True)

    # Explicit format override remains supported
    _, fmt_override, _ = main.resolve_slot_and_format("A", "bucket_drop", sched, "20261228-A", now_utc=mon)
    assert fmt_override == "bucket_drop"


def test_ball_race_seo_package_titles_tags_and_localizations():
    assert "ball_race" in FORMAT_MAIN_KEYWORDS
    assert "ball_race" in FORMAT_YT_NICHE_HASHTAGS
    assert 10 <= len(FORMAT_YT_TAGS["ball_race"]) <= 15
    assert len(FORMAT_IG_HASHTAG_POOLS["ball_race"]) >= 5

    ctx = {
        "shape_label": "Corked Lab Flask",
        "variant_label": "Twin Crush Gears",
        "climax_sec": 24.5,
        "comment_question": "How many marbles to shatter the Corked Lab Flask? 👇",
    }
    candidates = build_title_candidates("ball_race", ctx)
    assert len(candidates) == 5
    for _, title in candidates:
        assert len(title) <= 70

    p0 = candidates[0][0]
    chosen_pid, chosen_title = select_best_non_repeating_title(
        candidates, FORMAT_MAIN_KEYWORDS["ball_race"], [p0, p0], seed="20261229-A"
    )
    assert chosen_pid != p0
    assert len(chosen_title) <= 70

    pkg = generate_seo_package(
        format_name="ball_race",
        seed="20261229-A",
        context=ctx,
        recent_patterns=[],
        allow_network=False,
    )
    yt = pkg["youtube"]
    ig = pkg["instagram"]
    assert len(yt["title"]) <= 70
    assert "#shorts #satisfying #physicssimulation" in yt["description"]
    assert "Race seed: 20261229-A" in yt["description"]
    assert set(yt["localizations"].keys()) == {"hi", "pt", "es", "id"}
    for loc in yt["localizations"].values():
        assert len(loc["title"]) <= 70
    assert len(ig["hashtags"]) == 5
    assert ig["thumb_offset_ms"] == 24000
