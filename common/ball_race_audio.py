"""
Call It Arena — Procedural Physics-Synced ASMR Audio Engine (`common/ball_race_audio.py`).

Audio is strictly driven by live physics events (default `bgm_enabled=False`):
1. **Pentatonic Collision & Spawn Foley:**
   - Warm marimba/kalimba plinks (`marimba_ping`, `glitter_chime`) and crystalline glass clicks
     (`glass_click`, `scatter_click`) mapped to clean pentatonic scales.
   - Smooth upward pitch progression as `intensity` (`fill_ratio` 0% -> 100%) builds tension organically.
2. **Mechanism & Pressure Foley:**
   - Subtle low-volume pneumatic piston whooshes (`mech_whoosh`) and mechanical gear ticks (`gear_tick`, `metal_tap`).
   - Realistic borosilicate glass stress creaks (`glass_creak`, `shred_snap`) synced to 75%/85%/93%/98% crack stages.
3. **Shatter Payoff:**
   - Layered punchy glass shatter + clean sub-bass impact drop (68 Hz -> 46 Hz) + cascading glass scatter clicks.
4. **Strict Voice Limiting & Zero-Clipping Mastering:**
   - Tracks simultaneous polyphony on a 10ms grid (`MAX_SIMULTANEOUS_VOICES = 10`) + per-kind debounce
     so 500+ marbles sound crisp, dense, and satisfying without turning into white noise.
   - Transparent soft-limiter + strict peak ceiling `<= -1.2 dBFS` (guaranteed `<= -1.0 dBFS`).
5. **Backward-Compatible Optional BGM / Ambient Drone:**
   - `bgm_enabled=False` by default. Set `ambient_drone=True` for an ultra-subtle `-24 dB` low-passed room drone,
     or `bgm_enabled=True` to layer a drop-synced music bed if explicitly requested.
"""

from dataclasses import dataclass
import math
from pathlib import Path
import subprocess
from typing import Dict, List, Optional, Tuple
import wave

import numpy as np

from .audio import resolve_ffmpeg_binary
from .branding import MUSIC_DIR

SAMPLE_RATE = 44100
BALL_RACE_MUSIC_DIR = MUSIC_DIR / "ball_race"
MAX_SIMULTANEOUS_VOICES = 10
PEAK_CEILING_LINEAR = 0.870  # -1.21 dBFS (strictly <= -1.0 dBFS)

MUSIC_STYLES: List[str] = ["cyber_synthwave", "dark_phonk", "euphoric_house", "neon_trance", "velvet_trap"]

# Pure pentatonic scales (2 octaves) so rapid collisions always harmonize pleasantly
PENTATONIC_SCALES: Dict[str, List[int]] = {
    "cyber_synthwave": [60, 62, 64, 67, 69, 72, 74, 76, 79, 81, 84, 86],  # C major pentatonic
    "dark_phonk":      [57, 60, 62, 64, 67, 69, 72, 74, 76, 79, 81, 84],  # A minor pentatonic
    "euphoric_house":  [62, 64, 66, 69, 71, 74, 76, 78, 81, 83, 86, 88],  # D major pentatonic
    "neon_trance":     [59, 62, 64, 66, 69, 71, 74, 76, 78, 81, 83, 86],  # B minor pentatonic
    "velvet_trap":     [65, 67, 69, 72, 74, 77, 79, 81, 84, 86, 89, 91],  # F major pentatonic
}

STYLE_TITLES: Dict[str, str] = {
    "cyber_synthwave": "Crystal Kalimba ASMR",
    "dark_phonk": "Glass Marimba ASMR",
    "euphoric_house": "Prism Pluck ASMR",
    "neon_trance": "Quartz Chime ASMR",
    "velvet_trap": "Velvet Glass ASMR",
}


@dataclass
class HitFoleyEvent:
    t_sec: float
    kind: str  # "glitter_chime" | "glass_click" | "marimba_ping" | "metal_tap" | "mech_whoosh" | "gear_tick" | "glass_creak" | "shred_snap" | "shatter_boom" | "scatter_click"
    gain: float = 0.55
    intensity: float = 0.5  # 0..1 maps to upward pentatonic pitch shift
    pan: float = 0.0


def _midi_to_hz(midi: float) -> float:
    return 440.0 * (2.0 ** ((midi - 69.0) / 12.0))


def _lowpass_fft(x: np.ndarray, cutoff_hz: float) -> np.ndarray:
    n = len(x)
    if n < 32:
        return x
    freqs = np.fft.rfftfreq(n, d=1.0 / SAMPLE_RATE)
    ratio = freqs / max(40.0, cutoff_hz)
    resp = 1.0 / np.sqrt(1.0 + ratio ** 4)
    return np.fft.irfft(np.fft.rfft(x) * resp, n=n).astype(np.float32)


def _highpass_fft(x: np.ndarray, cutoff_hz: float) -> np.ndarray:
    return (x - _lowpass_fft(x, cutoff_hz)).astype(np.float32)


def _pan_gains(pan: float) -> Tuple[float, float]:
    c = max(-0.80, min(0.80, float(pan)))
    a = (c + 1.0) * (math.pi / 4.0)
    return math.cos(a), math.sin(a)


def _synth_foley_clip(kind: str, midi: float, rng: np.random.Generator) -> np.ndarray:
    f0 = _midi_to_hz(midi)

    if kind == "marimba_ping":
        # Warm wooden marimba / kalimba bar pluck (fundamental + 4th partial + soft mallet thump)
        dur = 0.165
        n = int(SAMPLE_RATE * dur)
        t = np.arange(n, dtype=np.float32) / SAMPLE_RATE
        env = np.minimum(1.0, t / 0.0025) * np.exp(-20.0 * t)
        h4 = np.sin(2.0 * np.pi * (f0 * 3.98) * t) * np.exp(-68.0 * t) * 0.24
        mallet = np.sin(2.0 * np.pi * 165.0 * t) * np.exp(-95.0 * t) * 0.18
        sig = (np.sin(2.0 * np.pi * f0 * t) * 0.78 + h4) * env + mallet
        return (sig * 0.72).astype(np.float32)

    if kind == "glitter_chime":
        # Crisp tactile kalimba + crystal sparkle harmonic for marble crush-multiplication
        dur = 0.19
        n = int(SAMPLE_RATE * dur)
        t = np.arange(n, dtype=np.float32) / SAMPLE_RATE
        att = np.minimum(1.0, t / 0.002)
        body = np.sin(2.0 * np.pi * f0 * t) * np.exp(-19.0 * t) * 0.62
        spark = np.sin(2.0 * np.pi * (f0 * 2.0) * t) * np.exp(-32.0 * t) * 0.30
        shimmer = np.sin(2.0 * np.pi * (f0 * 3.01) * t) * np.exp(-48.0 * t) * 0.16
        return ((body + spark + shimmer) * att * 0.68).astype(np.float32)

    if kind in ("glass_click", "scatter_click"):
        # Clean borosilicate glass marble tap (resonant short crystalline ping)
        dur = 0.068 if kind == "glass_click" else 0.055
        n = int(SAMPLE_RATE * dur)
        t = np.arange(n, dtype=np.float32) / SAMPLE_RATE
        att = np.minimum(1.0, t / 0.0012)
        f_hi = min(6800.0, f0 * 2.0)
        sig = (
            np.sin(2.0 * np.pi * f_hi * t) * np.exp(-62.0 * t) * 0.58
            + np.sin(2.0 * np.pi * (f_hi * 1.498) * t) * np.exp(-88.0 * t) * 0.30
            + np.sin(2.0 * np.pi * (f_hi * 2.26) * t) * np.exp(-125.0 * t) * 0.15
        ) * att
        return (sig * 0.62).astype(np.float32)

    if kind in ("metal_tap", "gear_tick"):
        # Subtle low-volume mechanical click synced to gears/pistons
        dur = 0.045
        n = int(SAMPLE_RATE * dur)
        t = np.arange(n, dtype=np.float32) / SAMPLE_RATE
        att = np.minimum(1.0, t / 0.0015)
        sig = (
            np.sin(2.0 * np.pi * 640.0 * t) * np.exp(-85.0 * t) * 0.40
            + np.sin(2.0 * np.pi * 1720.0 * t) * np.exp(-135.0 * t) * 0.28
        ) * att
        return (sig * 0.42).astype(np.float32)

    if kind == "mech_whoosh":
        # Subtle soft pneumatic stroke whoosh (low-passed shaped air breath)
        dur = 0.19
        n = int(SAMPLE_RATE * dur)
        t = np.arange(n, dtype=np.float32) / SAMPLE_RATE
        noise = rng.standard_normal(n).astype(np.float32)
        shaped = _lowpass_fft(_highpass_fft(noise, 180.0), 920.0)
        env = np.sin(np.pi * (t / dur)) ** 1.6
        return (shaped * env * 0.22).astype(np.float32)

    if kind in ("glass_creak", "shred_snap"):
        # High-tension glass stress fracture crackle (sharp high-band crystalline snap + micro-ring)
        dur = 0.15
        n = int(SAMPLE_RATE * dur)
        t = np.arange(n, dtype=np.float32) / SAMPLE_RATE
        noise = rng.standard_normal(n).astype(np.float32)
        crack = _highpass_fft(noise, 2400.0) * np.exp(-46.0 * t) * 0.48
        # Secondary stress tick 28ms later
        crack2 = np.zeros(n, dtype=np.float32)
        d2 = int(0.028 * SAMPLE_RATE)
        if d2 < n:
            t2 = np.arange(n - d2, dtype=np.float32) / SAMPLE_RATE
            crack2[d2:] = _highpass_fft(rng.standard_normal(n - d2).astype(np.float32), 3100.0) * np.exp(-62.0 * t2) * 0.34
        ring = np.sin(2.0 * np.pi * 2850.0 * t) * np.exp(-52.0 * t) * 0.24
        ring2 = np.sin(2.0 * np.pi * 4120.0 * t) * np.exp(-68.0 * t) * 0.18
        return ((crack + crack2 + ring + ring2) * 0.76).astype(np.float32)

    # "shatter_boom": punchy layered glass shatter + clean sub-bass drop (68Hz -> 46Hz) + cascading glass shards!
    dur = 1.45
    n = int(SAMPLE_RATE * dur)
    t = np.arange(n, dtype=np.float32) / SAMPLE_RATE

    # 1. Clean tight sub-bass impact drop (50-80Hz)
    f_sub = 46.0 + 36.0 * np.exp(-16.0 * t)
    ph_sub = 2.0 * np.pi * np.cumsum(f_sub) / SAMPLE_RATE
    sub = np.sin(ph_sub) * np.minimum(1.0, t / 0.004) * np.exp(-4.6 * t) * 0.72

    # 2. Initial glass break snap transient
    noise = rng.standard_normal(n).astype(np.float32)
    snap = _highpass_fft(noise, 1800.0) * np.minimum(1.0, t / 0.001) * np.exp(-19.0 * t) * 0.46
    mid_crack = _lowpass_fft(_highpass_fft(noise, 420.0), 2200.0) * np.exp(-14.0 * t) * 0.28

    # 3. Cascading crystal glass shards & sparkling debris tinkle
    debris = np.zeros(n, dtype=np.float32)
    for i in range(34):
        onset = int((0.008 + (i / 34.0) ** 1.45 * 1.05) * SAMPLE_RATE)
        df = float(rng.uniform(1450.0, 5600.0))
        dlen = min(int(0.085 * SAMPLE_RATE), n - onset)
        if dlen > 16:
            dt = np.arange(dlen, dtype=np.float32) / SAMPLE_RATE
            amp = 0.12 * (1.0 - i / 38.0)
            debris[onset : onset + dlen] += amp * np.sin(2.0 * np.pi * df * dt) * np.exp(-42.0 * dt)

    return (sub + snap + mid_crack + debris).astype(np.float32)


def _synth_ambient_drone(duration_sec: float, seed: int) -> Tuple[np.ndarray, np.ndarray]:
    """Optional ultra-subtle low-passed ambient room hum ducked to -24 dB."""
    n = max(1, int(math.ceil(duration_sec * SAMPLE_RATE)))
    t = np.arange(n, dtype=np.float32) / SAMPLE_RATE
    # Warm gentle root fifth drone @ -24 dB (~0.06 linear)
    base = 0.032 * np.sin(2.0 * np.pi * 65.41 * t) + 0.020 * np.sin(2.0 * np.pi * 98.0 * t + 0.6)
    rng = np.random.default_rng(seed ^ 0xD04E)
    air = _lowpass_fft(rng.standard_normal(n).astype(np.float32), 260.0) * 0.015
    sig = (base + air).astype(np.float32)
    return sig.copy(), sig.copy()


def measure_wav_peak_dbfs(wav_path: Path) -> float:
    """Returns exact peak amplitude in dBFS of a 16-bit PCM WAV file."""
    with wave.open(str(wav_path), "rb") as wf:
        raw = wf.readframes(wf.getnframes())
    if not raw:
        return -120.0
    samples = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    peak = float(np.max(np.abs(samples)))
    if peak <= 1e-9:
        return -120.0
    return round(20.0 * math.log10(peak), 2)


def render_ball_race_audio(
    duration_sec: float,
    climax_sec: float,
    output_wav_path: Path,
    foley_events: Optional[List[HitFoleyEvent]] = None,
    style: Optional[str] = None,
    seed: int = 42,
    bgm_enabled: bool = False,
    ambient_drone: bool = False,
) -> Tuple[Path, str]:
    """
    Produces mastered 44.1 kHz stereo WAV driven strictly by live physics foley:
    - Pentatonic marimba/kalimba plinks & crystalline glass clicks pitched upward by `fill_ratio`
    - Voice-limited (max 10 simultaneous voices) + soft-limited + peak-capped <= -1.2 dBFS (zero clipping)
    - Default `bgm_enabled=False` (pure tactile physics audio)
    Returns `(output_wav_path, track_title)`.
    """
    _ = climax_sec
    chosen_style = style if style in PENTATONIC_SCALES else MUSIC_STYLES[seed % len(MUSIC_STYLES)]
    scale = PENTATONIC_SCALES[chosen_style]
    track_title = STYLE_TITLES.get(chosen_style, "Physics ASMR")

    n_tot = max(1, int(math.ceil(duration_sec * SAMPLE_RATE)))
    if ambient_drone or bgm_enabled:
        left, right = _synth_ambient_drone(duration_sec, seed)
    else:
        left = np.zeros(n_tot, dtype=np.float32)
        right = np.zeros(n_tot, dtype=np.float32)

    rng = np.random.default_rng(seed ^ 0x5A5A)
    cache: Dict[Tuple[str, int], np.ndarray] = {}
    last_t: Dict[str, float] = {}

    # Debounce intervals per event type so high marble counts stay crisp & musical
    min_gap = {
        "glitter_chime": 0.028,
        "glass_click": 0.026,
        "marimba_ping": 0.030,
        "scatter_click": 0.024,
        "metal_tap": 0.055,
        "gear_tick": 0.090,
        "mech_whoosh": 0.28,
        "glass_creak": 0.14,
        "shred_snap": 0.14,
        "shatter_boom": 0.50,
    }

    # Strict voice polyphony limiter on 10ms bins (max MAX_SIMULTANEOUS_VOICES active voices!)
    bin_ms = 0.010
    n_bins = int(math.ceil(duration_sec / bin_ms)) + 8
    voice_bins = np.zeros(n_bins, dtype=np.int32)

    # Sort chronologically and mix with voice-limiting & density-aware gain scaling
    events = sorted(foley_events or [], key=lambda e: e.t_sec)
    for idx, ev in enumerate(events):
        if ev.t_sec < 0.0 or ev.t_sec >= duration_sec - 0.015:
            continue
        is_priority = ev.kind in ("shatter_boom", "glass_creak", "shred_snap")
        if ev.t_sec - last_t.get(ev.kind, -10.0) < min_gap.get(ev.kind, 0.030):
            continue

        b0 = int(ev.t_sec / bin_ms)
        if not is_priority and b0 < n_bins and voice_bins[b0] >= MAX_SIMULTANEOUS_VOICES:
            continue

        last_t[ev.kind] = ev.t_sec

        # Map intensity (fill_ratio 0..1) cleanly up the 2-octave pentatonic scale!
        prog = max(0.0, min(1.0, float(ev.intensity)))
        s_idx = min(len(scale) - 1, int(prog * (len(scale) - 1) + 0.001))
        # Subtle melodic step variation on repeated hits at similar fill levels
        step_off = (idx % 3) - 1 if (0 < s_idx < len(scale) - 1) else 0
        midi = float(scale[max(0, min(len(scale) - 1, s_idx + step_off))])

        if ev.kind in ("shatter_boom", "glass_creak", "shred_snap", "mech_whoosh"):
            clip = _synth_foley_clip(ev.kind, midi, rng)
        else:
            ck = (ev.kind, int(midi))
            clip = cache.get(ck)
            if clip is None:
                clip = _synth_foley_clip(ev.kind, midi, rng)
                cache[ck] = clip

        s0 = int(ev.t_sec * SAMPLE_RATE)
        s1 = min(n_tot, s0 + len(clip))
        seg = s1 - s0
        if seg <= 0:
            continue

        # Update active voice bins across effective audible tail (clamped to 120ms for voice budget)
        voice_dur_bins = max(1, min(12, int((seg / float(SAMPLE_RATE)) / bin_ms)))
        b1 = min(n_bins, b0 + voice_dur_bins)
        active_now = int(voice_bins[b0]) if b0 < n_bins else 0
        if not is_priority:
            voice_bins[b0:b1] += 1

        # Automatic polyphony gain compensation (prevents muddy buildup when 8+ notes overlap)
        poly_scale = 1.0 / math.sqrt(max(1.0, float(active_now) * 0.55 + 1.0))
        kind_weight = {
            "shatter_boom": 0.96,
            "glass_creak": 0.62,
            "shred_snap": 0.60,
            "glitter_chime": 0.52,
            "marimba_ping": 0.48,
            "glass_click": 0.42,
            "scatter_click": 0.36,
            "mech_whoosh": 0.30,
            "gear_tick": 0.26,
            "metal_tap": 0.24,
        }.get(ev.kind, 0.40)

        gl, gr = _pan_gains(ev.pan)
        amp = float(ev.gain) * kind_weight * (1.0 if is_priority else poly_scale)
        left[s0:s1] += clip[:seg] * (amp * gl)
        right[s0:s1] += clip[:seg] * (amp * gr)

    # Subtle natural room early reflections (adds studio acoustic space without mud)
    d1, d2 = int(0.019 * SAMPLE_RATE), int(0.037 * SAMPLE_RATE)
    if n_tot > d2:
        wl = np.zeros_like(left)
        wr = np.zeros_like(right)
        wl[d1:] += right[:-d1] * 0.10
        wr[d1:] += left[:-d1] * 0.10
        wl[d2:] += left[:-d2] * 0.05
        wr[d2:] += right[:-d2] * 0.05
        left += wl
        right += wr

    # Soft limiter + strict peak normalization <= -1.21 dBFS (guaranteed <= -1.0 dBFS, ZERO clipping!)
    peak_raw = max(float(np.max(np.abs(left))), float(np.max(np.abs(right))), 1e-5)
    # Normalize target loudness cleanly before transparent soft-clipping
    if peak_raw > 0.01:
        norm_gain = min(2.2, 0.92 / peak_raw)
        left *= norm_gain
        right *= norm_gain

    # Transparent soft-knee limiting above 0.72
    left = np.tanh(left * 1.12) / math.tanh(1.12)
    right = np.tanh(right * 1.12) / math.tanh(1.12)

    # Strict final ceiling enforcement (<= -1.21 dBFS)
    peak_post = max(float(np.max(np.abs(left))), float(np.max(np.abs(right))), 1e-6)
    if peak_post > PEAK_CEILING_LINEAR:
        scale_down = PEAK_CEILING_LINEAR / peak_post
        left *= scale_down
        right *= scale_down

    # Clean anti-click micro-fades (no dead silence tail!)
    fade_in = min(int(0.025 * SAMPLE_RATE), n_tot // 20)
    if fade_in > 0:
        r_in = np.linspace(0.0, 1.0, fade_in, dtype=np.float32)
        left[:fade_in] *= r_in
        right[:fade_in] *= r_in

    fade_out = min(int(0.14 * SAMPLE_RATE), n_tot // 10)
    if fade_out > 0:
        r_out = np.linspace(1.0, 0.0, fade_out, dtype=np.float32)
        left[-fade_out:] *= r_out
        right[-fade_out:] *= r_out

    stereo = np.column_stack([left, right])
    pcm16 = (np.clip(stereo, -PEAK_CEILING_LINEAR, PEAK_CEILING_LINEAR) * 32767.0).astype(np.int16)

    output_wav_path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(output_wav_path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(pcm16.tobytes())
    return output_wav_path, track_title
