"""
Call It Arena — Tests for 5-Arena Downhill Derby Seasons & Survival Quiz (`tests/test_derby_and_survival.py`).

Fast, state-safe checks (never mutates `state/`).
"""

import datetime
from pathlib import Path

import pytest
import yaml

import main
from common.branding import BASE_DIR
from common.seo import (
    FORMAT_IG_HASHTAG_POOLS,
    FORMAT_MAIN_KEYWORDS,
    FORMAT_YT_NICHE_HASHTAGS,
    FORMAT_YT_TAGS,
    build_title_candidates,
    generate_seo_package,
)
from common.series import SERIES_LENGTH, is_series_active, last_series_game_date, next_game_info, record_series_game
from generators.derby_arenas import DERBY_ARENAS, DERBY_ARENA_VARIANTS, arena_for_game, build_arena_course, season_arena_order
from generators.downhill_derby import (
    CAR_DESIGNS,
    DERBY_FINALE_MULTIPLIER,
    DERBY_POINTS,
    DERBY_SERIES_LENGTH,
    build_terrain,
    generate_downhill_derby_video,
    pick_cars,
    run_tuned_derby,
    simulate_derby,
)
from generators.survival_quiz import (
    SURVIVAL_ASSETS_DIR,
    SURVIVAL_SCENARIOS,
    generate_survival_quiz_video,
    load_scenario_image,
    pick_survival_scenario,
)


def test_five_distinct_derby_arenas_each_favor_unique_car():
    assert len(DERBY_ARENA_VARIANTS) == 5
    assert set(DERBY_ARENA_VARIANTS) == set(DERBY_ARENAS.keys())
    favored = [DERBY_ARENAS[k].favored_car for k in DERBY_ARENA_VARIANTS]
    assert set(favored) == set(CAR_DESIGNS.keys())
    assert len({DERBY_ARENAS[k].name for k in DERBY_ARENA_VARIANTS}) == 5

    # Every 5-match season plays all 5 arenas once, deterministically
    s2 = [arena_for_game(2, g) for g in range(1, 6)]
    assert sorted(s2) == sorted(DERBY_ARENA_VARIANTS)
    assert s2 == season_arena_order(2)
    assert [arena_for_game(2, g) for g in range(1, 6)] == s2


@pytest.mark.parametrize("arena_key", DERBY_ARENA_VARIANTS)
def test_every_derby_arena_builds_and_finishes(arena_key):
    cars = pick_cars("20261216-A")
    course = build_arena_course("20261216-A", arena_key)
    assert course["terrain"] == build_terrain("20261216-A", arena_key)
    sim = run_tuned_derby("20261216-A", cars, course["terrain"], arena_key=arena_key, course=course)
    assert sim["order"], f"{arena_key} produced no finishers"
    assert sorted(sim["full_order"]) == [0, 1, 2, 3, 4]
    for rec in sim["records"][-1]:
        assert all(v == v for v in rec), f"NaN in {arena_key} final frame"
    if arena_key == "scrapyard_run":
        assert len(sim["crate_records"]) == len(sim["records"])
        assert len(sim["crate_records"][0]) == 5 and len(sim["crate_records"][0][0]) > 0


def test_derby_simulation_is_deterministic_per_arena():
    cars = pick_cars("det-derby")
    course = build_arena_course("det-derby", "scrapyard_run")
    a = simulate_derby("det-derby", cars, course["terrain"], 600.0, 0, arena_key="scrapyard_run", course=course)
    b = simulate_derby("det-derby", cars, course["terrain"], 600.0, 0, arena_key="scrapyard_run", course=course)
    assert a["full_order"] == b["full_order"]
    assert a["records"][-1] == b["records"][-1]


def test_derby_five_match_equal_points_series_keeps_default_series_unchanged():
    assert DERBY_SERIES_LENGTH == 5
    assert DERBY_FINALE_MULTIPLIER == 1
    assert SERIES_LENGTH == 10

    state = {}
    cars = list(CAR_DESIGNS.keys())
    for g in range(1, 6):
        winner = cars[0] if g != 5 else cars[1]
        awards = {winner: DERBY_POINTS[0], cars[2]: DERBY_POINTS[1]}
        summary = record_series_game(
            state,
            "downhill_derby",
            awards,
            winner,
            f"202612{15 + g:02d}-A",
            all_keys=cars,
            series_length=DERBY_SERIES_LENGTH,
            finale_multiplier=DERBY_FINALE_MULTIPLIER,
        )
        assert summary["game"] == g
        assert summary["multiplier"] == 1
        assert summary["series_length"] == 5
        assert summary["is_finale"] == (g == 5)
        if g < 5:
            assert is_series_active(state, "downhill_derby", DERBY_SERIES_LENGTH)
        else:
            assert not is_series_active(state, "downhill_derby", DERBY_SERIES_LENGTH)

    assert summary["champion"] == cars[0]
    assert summary["standings"][0] == (cars[0], 40, 4)
    assert state["downhill_derby"]["season"] == 2
    assert state["downhill_derby"]["game"] == 0
    assert state["downhill_derby"]["table"] == {}
    assert last_series_game_date(state, "downhill_derby") == datetime.date(2026, 12, 20)

    # Previewing game 4 -> 5 transition closes the season immediately without altering defaults
    mid_state = {"downhill_derby": {"season": 1, "game": 4, "table": {}, "history": [], "champions": []}}
    s, g, is_fin, mult = next_game_info(mid_state, "downhill_derby", series_length=5, finale_multiplier=1)
    assert (s, g, is_fin, mult) == (1, 5, True, 1)


def test_slot_a_locks_daily_during_active_derby_season_and_respects_cooldown():
    cfg = {
        "derby_season": {"mode": "auto", "matches_per_season": 5, "cooldown_days": 7},
        "format_weights": {"flag_quiz": 100.0, "downhill_derby": 0.01},
    }
    day = datetime.datetime(2026, 12, 16, 3, 0, tzinfo=datetime.timezone.utc)

    # Games 1..4 MUST force downhill_derby every single day on Slot A
    for game in (1, 2, 3, 4):
        st = {"downhill_derby": {"season": 2, "game": game, "history": [{"seed": "20261215-A"}]}}
        slot, fmt, recap = main.resolve_slot_and_format("A", "auto", cfg, f"202612{15 + game}-A", now_utc=day, series_state=st)
        assert (slot, fmt, recap) == ("A", "downhill_derby", False)
        # Explicit override and Slot B still respected
        _, forced_fmt, _ = main.resolve_slot_and_format("A", "survival_quiz", cfg, "seed-x", now_utc=day, series_state=st)
        assert forced_fmt == "survival_quiz"
        _, b_fmt, _ = main.resolve_slot_and_format("B", "auto", cfg, "seed-b", now_utc=day, series_state=st)
        assert b_fmt == "marble_league"

    # Once season completes (game == 0), cooldown blocks Derby for 7 days even with huge weight
    heavy_derby_cfg = {
        "derby_season": {"mode": "auto", "matches_per_season": 5, "cooldown_days": 7},
        "format_weights": {"flag_quiz": 0.01, "downhill_derby": 9999.0},
    }
    finished_st = {"downhill_derby": {"season": 3, "game": 0, "history": [{"seed": "20261215-A"}]}}
    for offset in range(7):
        ts = datetime.datetime(2026, 12, 15, 3, 0, tzinfo=datetime.timezone.utc) + datetime.timedelta(days=offset)
        _, fmt, _ = main.resolve_slot_and_format("A", "auto", heavy_derby_cfg, f"cd-{offset}", now_utc=ts, series_state=finished_st)
        assert fmt != "downhill_derby"

    # Day 7 re-enables Derby
    ts_open = datetime.datetime(2026, 12, 22, 3, 0, tzinfo=datetime.timezone.utc)
    _, fmt_open, _ = main.resolve_slot_and_format("A", "auto", heavy_derby_cfg, "cd-open", now_utc=ts_open, series_state=finished_st)
    assert fmt_open == "downhill_derby"

    # force_on always selects Derby; off never selects Derby even mid-season
    force_cfg = {"derby_season": {"mode": "force_on"}, "format_weights": {"flag_quiz": 999.0}}
    _, fmt_f, _ = main.resolve_slot_and_format("A", "auto", force_cfg, "f1", now_utc=day, series_state=finished_st)
    assert fmt_f == "downhill_derby"

    off_cfg = {"derby_season": {"mode": "off"}, "format_weights": {"downhill_derby": 9999.0, "flag_quiz": 0.01}}
    active_st = {"downhill_derby": {"season": 2, "game": 2, "history": []}}
    _, fmt_o, _ = main.resolve_slot_and_format("A", "auto", off_cfg, "o1", now_utc=day, series_state=active_st)
    assert fmt_o != "downhill_derby"


def test_survival_scenarios_valid_and_assets_present():
    assert len(SURVIVAL_SCENARIOS) >= 24
    ids = [s["id"] for s in SURVIVAL_SCENARIOS]
    assert len(set(ids)) == len(ids)
    assert "falling_elevator" in ids
    for s in SURVIVAL_SCENARIOS:
        assert len(s["options"]) == 4
        assert all(isinstance(o, str) and o.strip() for o in s["options"])
        assert 0 <= int(s["correct_index"]) < 4
        assert s["question"].strip() and s["why"].strip() and s["spoken_hook"].strip()
        img_path = SURVIVAL_ASSETS_DIR / f"{s['id']}.jpg"
        assert img_path.exists() and img_path.stat().st_size > 10_000, f"Missing illustration: {img_path}"


def test_survival_picker_avoids_recent_and_fallback_renders(tmp_path):
    first = pick_survival_scenario("20261216-A", used_items=[])
    assert first == pick_survival_scenario("20261216-A", used_items=[])
    used = [f"survival_{s['id']}" for s in SURVIVAL_SCENARIOS[:-1]]
    last = pick_survival_scenario("20261216-A", used_items=used)
    assert last["id"] == SURVIVAL_SCENARIOS[-1]["id"]

    # Missing asset directory triggers clean procedural fallback
    img, is_illus = load_scenario_image(first, assets_dir=tmp_path)
    assert not is_illus and img.size == (960, 540)


def test_survival_quiz_replaces_history_in_slot_a_and_seo():
    assert "survival_quiz" in main.ROTATING_GUESS_FORMATS
    assert "guess_the_year" not in main.ROTATING_GUESS_FORMATS
    assert "guess_the_year" in main.ALL_FORMATS  # legacy manual CLI still allowed

    sched = yaml.safe_load((BASE_DIR / "schedule.yaml").read_text(encoding="utf-8"))
    assert "survival_quiz" in sched["format_weights"]
    assert "guess_the_year" not in sched["format_weights"]
    assert "survival_quiz" in sched["playlists"]
    assert sched["derby_season"]["matches_per_season"] == 5

    wf = yaml.safe_load((BASE_DIR / ".github" / "workflows" / "post.yml").read_text(encoding="utf-8"))
    on_cfg = wf.get("on") or wf.get(True)
    opts = on_cfg["workflow_dispatch"]["inputs"]["format"]["options"]
    assert "survival_quiz" in opts and "guess_the_year" not in opts

    assert "survival_quiz" in FORMAT_MAIN_KEYWORDS
    assert "survival_quiz" in FORMAT_YT_NICHE_HASHTAGS
    assert "survival_quiz" in FORMAT_YT_TAGS
    assert "survival_quiz" in FORMAT_IG_HASHTAG_POOLS

    for fmt, ctx in (
        ("survival_quiz", {"topic_short": "Falling Elevator", "reveal_timestamp_sec": 17.5}),
        ("downhill_derby", {"arena_short": "Volcano Pass", "favored_car": "Monster Truck", "series_short": "S2·M1/5"}),
    ):
        titles = build_title_candidates(fmt, ctx)
        assert len(titles) == 5 and all(len(t) <= 70 for _, t in titles)
        pkg = generate_seo_package(fmt, "20261216-A", ctx, allow_network=False)
        assert len(pkg["youtube"]["title"]) <= 70
        assert set(pkg["youtube"]["localizations"].keys()) == {"hi", "pt", "es", "id"}
        assert all(len(v["title"]) <= 70 for v in pkg["youtube"]["localizations"].values())
        assert len(pkg["instagram"]["hashtags"]) <= 5
        if fmt == "survival_quiz":
            assert "physics-driven" not in pkg["youtube"]["description"].lower()


def test_invalid_overrides_raise(tmp_path):
    with pytest.raises(ValueError):
        generate_downhill_derby_video("bad", output_dir=tmp_path, update_state=False, arena_override="nope")
    with pytest.raises(ValueError):
        generate_survival_quiz_video("bad", output_dir=tmp_path, scenario_id="nope")
