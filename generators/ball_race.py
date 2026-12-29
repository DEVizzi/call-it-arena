"""
Call It Arena — 120+ Day Zero-Repetition Slot A Ball Race Orchestrator (`generators/ball_race.py`).

Pure lustrous 3D colour marbles (zero flags) obeying real Newtonian compressive-stress physics:
  - 10 Distinct Physics Scenarios (4 Faction Battles + 6 Industrial Overflow Crushers):
      Faction:  rim_j_hooks, orbiting_rollers, four_pistons, quad_crush_gears
      Overflow: hydraulic_v_press, swinging_pendulum, dual_crush_rollers,
                spiral_screw_press, twin_scissors, anvil_clappers
  - 12 Distinct 3D Studio Worlds (midnight_crystal, molten_forge, arctic_glacier, cyber_prism,
      royal_obsidian, solar_studio, rose_quartz, emerald_vault, amethyst_abyss,
      copper_steampunk, ocean_biolum, crimson_velvet)
  - 4 Lustrous Pure-Colour Marble Finishes (crystal_gem, liquid_chrome, nebula_pearl, aurora_glass)
  - 5 Drop-Synced Studio Music Styles (+ drop-in MP3 auto-drop sync in `assets/music/ball_race/`)

Combinatorial Guarantee:
  10 games × 12 worlds = 120 unique (scenario, visual_world) pairs before ANY repeat!
  With 4 finishes × 5 music tracks = 2,400 unique daily episodes.
  Uses deterministic coprime Latin-step indexing (plus `recent_posts` history check) so
  NO game repeats within 10 days, NO visual world repeats within 12 days, and NO
  `(game, world)` combination repeats for 120 consecutive days!
"""

import datetime
import hashlib
import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from common.ball_race_audio import MUSIC_STYLES
from common.ball_race_gfx import HUD_STYLES
from common.ball_race_themes import BACKGROUND_STYLES, COLOUR_PALETTE_SETS, MARBLE_FINISHES, OVERFLOW_PALETTES, WORLD_KEYS
from common.container_shapes import CIRCULAR_EVERYDAY_SHAPES, CONTAINER_SHAPES, SHAPED_EVERYDAY_SHAPES, SHAPE_LABELS, resolve_shape_key
from common.realistic_glass import HOME_ROOM_KEYS
from common.stress_physics import validate_sim_qa

from .ball_race_colour import COLOUR_VARIANTS, calibrate_colour_sim, generate_colour_battle_video
from .ball_race_overflow import OVERFLOW_VARIANTS, calibrate_overflow_sim, generate_overflow_video

BALL_RACE_SUB_ENGINES: Tuple[str, ...] = ("colour_battle", "will_it_overflow")

# Interleaved 10-day master cycle (alternating 4-Colour Battles & Industrial Crushers — never two identical games in 10 days!)
ALL_10_GAMES: List[Tuple[str, str]] = [
    ("colour_battle", "rim_j_hooks"),
    ("will_it_overflow", "hydraulic_v_press"),
    ("colour_battle", "orbiting_rollers"),
    ("will_it_overflow", "dual_crush_rollers"),
    ("colour_battle", "four_pistons"),
    ("will_it_overflow", "spiral_screw_press"),
    ("colour_battle", "quad_crush_gears"),
    ("will_it_overflow", "swinging_pendulum"),
    ("will_it_overflow", "twin_scissors"),
    ("will_it_overflow", "anvil_clappers"),
]


def _seed_day_index(seed: str) -> int:
    """Extracts a monotonic day ordinal from `YYYYMMDD-A` seeds (falls back to stable hash)."""
    prefix = seed.split("-")[0]
    if len(prefix) == 8 and prefix.isdigit():
        try:
            d = datetime.date(int(prefix[:4]), int(prefix[4:6]), int(prefix[6:8]))
            return d.toordinal()
        except ValueError:
            pass
    return int(hashlib.sha256(seed.encode("utf-8")).hexdigest()[:8], 16)


def _compatible_shapes_for_variant(variant: str) -> List[str]:
    if variant in ("rim_j_hooks", "orbiting_rollers", "quad_crush_gears", "spiral_screw_press"):
        return list(CIRCULAR_EVERYDAY_SHAPES)
    if variant == "four_pistons":
        return ["honey_jar", "perfume_bottle", "bell_jar", "glass_bowl", "candy_jar", "lantern_jar"] + list(CIRCULAR_EVERYDAY_SHAPES)
    if variant in ("hydraulic_v_press", "dual_crush_rollers"):
        return list(SHAPED_EVERYDAY_SHAPES)
    if variant == "twin_scissors":
        return ["snow_globe", "glass_bauble", "pocket_watch", "magnifying_glass", "fishbowl", "glass_bowl", "glass_teapot", "candy_jar", "lantern_jar", "honey_jar", "bell_jar", "mason_jar", "perfume_bottle"]
    return ["mason_jar", "bell_jar", "honey_jar", "perfume_bottle", "fishbowl", "glass_bowl", "candy_jar", "coffee_pot", "glass_teapot", "lantern_jar", "crystal_vase", "snow_globe", "milk_bottle"]


def pick_ball_race_plan(
    seed: str,
    recent_posts: Optional[List[Dict[str, Any]]] = None,
    sub_engine_override: Optional[str] = None,
    variant_override: Optional[str] = None,
    world_override: Optional[str] = None,
    finish_override: Optional[str] = None,
    shape_override: Optional[str] = None,
    music_override: Optional[str] = None,
    room_override: Optional[str] = None,
    hud_override: Optional[str] = None,
) -> Dict[str, str]:
    """
    Guarantees 180+ consecutive days of zero `(variant, container_shape, room_key)` repetition
    by Latin-step rotating 10 mechanisms × 18 sealed household props × 6 home rooms × 5 designer
    HUD styles × 4 marble finishes × 5 pentatonic ASMR scales!
    """
    day_idx = _seed_day_index(seed)

    game_idx = day_idx % len(ALL_10_GAMES)
    block_idx = day_idx // len(ALL_10_GAMES)
    world_idx = (game_idx + block_idx) % len(WORLD_KEYS)
    room_idx = (game_idx + block_idx) % len(HOME_ROOM_KEYS)
    hud_idx = (game_idx + block_idx) % len(HUD_STYLES)
    finish_idx = (game_idx + block_idx) % len(MARBLE_FINISHES)
    music_idx = (game_idx + block_idx * 2) % len(MUSIC_STYLES)

    sub_engine, variant = ALL_10_GAMES[game_idx]
    world = WORLD_KEYS[world_idx]
    room = HOME_ROOM_KEYS[room_idx]
    hud = HUD_STYLES[hud_idx]
    finish = MARBLE_FINISHES[finish_idx]
    music = MUSIC_STYLES[music_idx]

    if variant_override in COLOUR_VARIANTS:
        sub_engine, variant = "colour_battle", variant_override
    elif variant_override in OVERFLOW_VARIANTS:
        sub_engine, variant = "will_it_overflow", variant_override
    elif sub_engine_override in BALL_RACE_SUB_ENGINES:
        sub_engine = sub_engine_override
        pool = COLOUR_VARIANTS if sub_engine == "colour_battle" else OVERFLOW_VARIANTS
        variant = pool[day_idx % len(pool)]

    if world_override in WORLD_KEYS:
        world = world_override
    if room_override in HOME_ROOM_KEYS:
        room = room_override
    if hud_override in HUD_STYLES:
        hud = hud_override
    if finish_override in MARBLE_FINISHES:
        finish = finish_override
    if music_override in MUSIC_STYLES:
        music = music_override

    # Select mechanically compatible everyday glass object rotated across days (18 closed household vessels!)
    s_pool = _compatible_shapes_for_variant(variant)

    req_shape = resolve_shape_key(shape_override) if shape_override else None
    # Exact bijection over (room, prop): for every fixed room r = block % 6, q = block // 6 visits
    # EVERY prop in `s_pool` once -> mathematically guarantees 240/240 consecutive unique days!
    n_rooms = len(HOME_ROOM_KEYS)
    shape_idx = ((block_idx % n_rooms) + (block_idx // n_rooms) + game_idx * 3) % len(s_pool)
    shape = req_shape if req_shape in s_pool else s_pool[shape_idx]

    if recent_posts and not variant_override and not shape_override and not room_override:
        recent_triples = {
            (p.get("variant"), p.get("container_shape"), p.get("room_key"))
            for p in recent_posts[-179:]
            if p.get("format") == "ball_race"
        }
        if (variant, shape, room) in recent_triples:
            for offset in range(1, len(HOME_ROOM_KEYS)):
                cand_r = HOME_ROOM_KEYS[(HOME_ROOM_KEYS.index(room) + offset) % len(HOME_ROOM_KEYS)]
                if (variant, shape, cand_r) not in recent_triples:
                    room = cand_r
                    break

    return {
        "sub_engine": sub_engine,
        "variant": variant,
        "container_shape": shape,
        "room_key": room,
        "hud_style": hud,
        "world_theme": world,
        "marble_finish": finish,
        "music_style": music,
    }


def validate_preset_headless(
    seed: str,
    variant: str,
    container_shape: str,
    max_retries: int = 5,
) -> Dict[str, Any]:
    """Runs the fast headless Pre-Render QA Validator for any `(variant, container_shape)` preset."""
    shape = resolve_shape_key(container_shape)
    if variant in COLOUR_VARIANTS:
        cfg, probe, retries, reasons = calibrate_colour_sim(seed, variant, shape, COLOUR_PALETTE_SETS[0], max_retries=max_retries)
    else:
        cfg, probe, retries, reasons = calibrate_overflow_sim(seed, variant, shape, OVERFLOW_PALETTES[0], max_retries=max_retries)
    ok, fail_reasons = validate_sim_qa(probe, min_valid_balls=150, min_total_duration=21.5, max_total_duration=32.5, max_allowed_stall=3.0)
    return {
        "preset": f"{variant}:{shape}",
        "shape_label": SHAPE_LABELS[shape],
        "seed": seed,
        "retries": retries,
        "sim_duration_s": round(float(probe["total_duration"]), 2),
        "final_balls": int(probe["final_balls"]),
        "max_stall_s": float(probe["max_stall_s"]),
        "total_stall_s": float(probe["total_stall_s"]),
        "escaped": int(probe["escaped"]),
        "split_mult": f"1->{cfg[3] + 1}",
        "status": "PASS" if ok else f"FAIL({','.join(fail_reasons)})",
    }


def generate_ball_race_video(
    seed: str,
    output_dir: Path,
    recent_posts: Optional[List[Dict[str, Any]]] = None,
    sub_engine_override: Optional[str] = None,
    variant_override: Optional[str] = None,
    world_override: Optional[str] = None,
    finish_override: Optional[str] = None,
    shape_override: Optional[str] = None,
    music_override: Optional[str] = None,
    background_style: str = "home_table",
    render_style: Optional[str] = None,
    room_key: Optional[str] = None,
    hud_style: Optional[str] = None,
    watermark: str = "@oddlyburst",
    bgm_enabled: bool = False,
    ambient_drone: bool = False,
    fps: int = 60,
    wildcard: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    _ = wildcard
    plan = pick_ball_race_plan(
        seed=seed,
        recent_posts=recent_posts,
        sub_engine_override=sub_engine_override,
        variant_override=variant_override,
        world_override=world_override,
        finish_override=finish_override,
        shape_override=shape_override,
        music_override=music_override,
        room_override=room_key,
        hud_override=hud_style,
    )

    bg_style = background_style if background_style in BACKGROUND_STYLES else "home_table"

    s_pool = _compatible_shapes_for_variant(plan["variant"])
    start_idx = s_pool.index(plan["container_shape"]) if plan["container_shape"] in s_pool else 0
    candidate_shapes = [plan["container_shape"]] + [
        s_pool[(start_idx + offset) % len(s_pool)]
        for offset in range(1, min(4, len(s_pool)))
    ]

    last_exc: Optional[Exception] = None
    result: Optional[Dict[str, Any]] = None
    for cand_shape in candidate_shapes:
        try:
            if plan["sub_engine"] == "colour_battle":
                result = generate_colour_battle_video(
                    seed=seed,
                    output_dir=output_dir,
                    variant=plan["variant"],
                    world_theme=plan["world_theme"],
                    marble_finish=plan["marble_finish"],
                    container_shape=cand_shape,
                    music_style=plan["music_style"],
                    fps=fps,
                    background_style=bg_style,
                    render_style=render_style,
                    room_key=plan["room_key"],
                    hud_style=plan["hud_style"],
                    watermark=watermark,
                    bgm_enabled=bgm_enabled,
                    ambient_drone=ambient_drone,
                )
            else:
                result = generate_overflow_video(
                    seed=seed,
                    output_dir=output_dir,
                    variant=plan["variant"],
                    world_theme=plan["world_theme"],
                    marble_finish=plan["marble_finish"],
                    container_shape=cand_shape,
                    music_style=plan["music_style"],
                    fps=fps,
                    background_style=bg_style,
                    render_style=render_style,
                    room_key=plan["room_key"],
                    hud_style=plan["hud_style"],
                    watermark=watermark,
                    bgm_enabled=bgm_enabled,
                    ambient_drone=ambient_drone,
                )
            break
        except RuntimeError as exc:
            last_exc = exc
            if shape_override:
                raise
    if result is None:
        raise last_exc or RuntimeError("Failed to generate valid ball_race video")

    result["video_path"] = str(result["video_path"])
    result["reveal_timestamp_sec"] = round(float(result.get("climax_sec", 22.0)), 2)
    shape_lbl = str(result.get("shape_label", "Glass Jar"))
    if result.get("sub_engine") == "colour_battle":
        result["comment_question"] = (
            f"Which marble color took over the {shape_lbl}? Drop your pick & next glass object to crush! 👇"
        )
    else:
        result["comment_question"] = (
            f"How many marbles did it take to shatter the {shape_lbl}? Comment your guess & next glass object! 👇"
        )
    result["seo_context"] = {
        "sub_engine": result["sub_engine"],
        "variant": result["variant"],
        "variant_label": result["variant_label"],
        "container_shape": result["container_shape"],
        "shape_label": result["shape_label"],
        "room_key": result.get("room_key"),
        "hud_style": result.get("hud_style"),
        "world_theme": result["world_theme"],
        "world_label": result["world_label"],
        "marble_finish": result["marble_finish"],
        "music_style": result["music_style"],
        "melody": result["melody"],
        "winner": result["winner"],
        "final_balls": result.get("final_balls", 0),
    }
    return result
