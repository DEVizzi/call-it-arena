"""
Call It Arena — Narrator TTS, Broadcast Audio Mastering & 3D Hurdle Renderer Tests.
"""

import math
import random
import wave

import numpy as np
import pymunk
from PIL import Image, ImageDraw

from common.audio import SAMPLE_RATE, SfxEvent, VoiceCue, _apply_smooth_duck, _read_wav_as_float, _write_wav_mono_or_stereo, mix_master_audio
from common.obstacle_fx import _chain_segments, draw_rails_3d, get_beacon_sprite, get_bumper_sprite, get_hub_sprite
from common.tts import DEFAULT_EDGE_VOICE, _length_scale_to_edge_rate
from generators.marble_arenas import build_arena


def test_edge_rate_mapping_and_voice_defaults():
    assert DEFAULT_EDGE_VOICE == "en-US-AndrewMultilingualNeural"
    assert _length_scale_to_edge_rate(1.0) == "+0%"
    assert _length_scale_to_edge_rate(0.92) == "+9%"
    assert _length_scale_to_edge_rate(0.86) == "+16%"
    assert _length_scale_to_edge_rate(0.50) == "+28%"  # clamped
    assert _length_scale_to_edge_rate(1.80) == "-20%"  # clamped


def test_smooth_ducking_envelope_click_free():
    env = np.ones(SAMPLE_RATE * 4, dtype=np.float32)
    _apply_smooth_duck(env, SAMPLE_RATE, SAMPLE_RATE * 2, duck_gain=0.45)
    assert float(env.min()) >= 0.449
    assert float(env.max()) <= 1.001
    # Mid-speech must be smoothly ducked to 0.45
    assert abs(float(env[int(SAMPLE_RATE * 1.5)]) - 0.45) < 1e-4
    # Smooth raised-cosine ramps must have tiny sample-to-sample steps (zero clicks)
    max_step = float(np.max(np.abs(np.diff(env))))
    assert max_step < 0.002, f"Ducking envelope had sharp step: {max_step}"


def test_mix_master_audio_resamples_and_prevents_clipping(tmp_path):
    # Create a 22.05 kHz voice cue to exercise anti-aliased resampling & smooth bus mix
    vo_sr = 22050
    t = np.linspace(0, 0.8, int(vo_sr * 0.8), endpoint=False)
    sig = (0.75 * np.sin(2.0 * math.pi * 440.0 * t)).astype(np.float32)
    cue_wav = tmp_path / "vo_22k.wav"
    _write_wav_mono_or_stereo(cue_wav, sig, sample_rate=vo_sr)

    out_wav = tmp_path / "master.wav"
    mix_master_audio(
        duration_sec=3.0,
        output_wav_path=out_wav,
        sfx_events=[SfxEvent(timestamp_sec=0.5, kind="boing", gain=0.9), SfxEvent(timestamp_sec=0.52, kind="boing", gain=0.9)],
        voice_cues=[VoiceCue(timestamp_sec=0.45, wav_path=cue_wav, text="Test line", duration_sec=0.8)],
    )
    assert out_wav.exists()
    with wave.open(str(out_wav), "rb") as wf:
        assert wf.getframerate() == SAMPLE_RATE
        assert wf.getnchannels() == 2
        assert wf.getnframes() == SAMPLE_RATE * 3
    arr, sr = _read_wav_as_float(out_wav)
    assert sr == SAMPLE_RATE
    assert float(np.max(np.abs(arr))) <= 0.99


def test_obstacle_sprites_antialiased_and_valid():
    sprites = [
        get_bumper_sprite(12.0, (247, 144, 9), outline=(255, 255, 255), neon_glow=True),
        get_bumper_sprite(65.0, (255, 64, 160), outline=(255, 255, 255), neon_glow=True),
        get_hub_sprite(14.0, (46, 144, 250), neon_glow=True),
        get_beacon_sprite(10.0, (56, 218, 255), neon_glow=True),
    ]
    for sp in sprites:
        assert sp.mode == "RGBA"
        alpha = np.asarray(sp)[:, :, 3]
        assert alpha[0, 0] == 0
        c = sp.size[0] // 2
        assert alpha[c, c] == 255
        partial = np.count_nonzero((alpha > 0) & (alpha < 255))
        assert partial >= 40


def test_draw_rails_3d_chains_connected_segments():
    col = (46, 144, 250)
    ring_segs = [((float(i * 10), 0.0), (float((i + 1) * 10), 0.0), 14, col) for i in range(10)]
    chains = _chain_segments(ring_segs)
    assert len(chains) == 1
    assert len(chains[0][0]) == 11

    img = Image.new("RGB", (200, 100), (15, 15, 25))
    draw_rails_3d(img, [((20.0, 50.0), (180.0, 50.0), 14, col)], neon_glow=True)
    assert float(np.asarray(img, dtype=np.float32).max()) > 200.0


def test_arenakit_auto_beacons_and_pivot_hubs_across_arenas():
    # 1. Double ring: 2 rotating rings -> 4 escape-gap beacons, 0 false hubs
    sp1 = pymunk.Space()
    a1 = build_arena("double_ring", sp1, random.Random(1), 10, 30.0, 1.0)
    assert len(a1.kit.beacons) == 4
    assert len(a1.kit._get_pivot_hubs()) == 0

    # 2. Windmill drop: 5 rotating windmills -> 5 mechanical pivot hubs
    sp2 = pymunk.Space()
    a2 = build_arena("windmill_drop", sp2, random.Random(2), 10, 30.0, 1.0)
    assert len(a2.kit._get_pivot_hubs()) == 5

    # 3. Gear grinder: 1 open gear ring (2 beacons) + 70px central bumper renders cleanly
    sp3 = pymunk.Space()
    a3 = build_arena("gear_grinder", sp3, random.Random(3), 10, 30.0, 1.0)
    assert len(a3.kit.beacons) == 2
    canvas = Image.new("RGB", (1080, 1920), (15, 15, 25))
    a3.kit.render_static(canvas, neon_glow=True)
    a3.kit.render_dynamic(ImageDraw.Draw(canvas), a3.kit.snapshot(), neon_glow=True, target=canvas)
    assert float(np.asarray(canvas, dtype=np.float32).max()) > 220.0

    # 4. Pendulum gauntlet: 3 swinging pendulums -> 3 mechanical pivot hubs
    sp4 = pymunk.Space()
    a4 = build_arena("pendulum_gauntlet", sp4, random.Random(4), 10, 30.0, 1.0)
    assert len(a4.kit._get_pivot_hubs()) == 3
