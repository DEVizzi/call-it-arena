"""
Call It Arena — Neural Broadcast Voiceover & Burned-In Caption Engine (`common/tts.py`).

Voice Priority:
1. Microsoft Edge Neural TTS (`edge-tts`, default `en-US-AndrewMultilingualNeural`) — natural,
   conversational, studio-grade neural commentator voice with lively pacing & zero robotic buzz.
2. Piper TTS (`en_US-lessac-medium` cached in `~/.cache/piper`) — offline neural fallback.
3. OS TTS (`say` / `espeak-ng`) — local fallback.
4. Deterministic vocal formant cadence — zero-dependency emergency fallback.

Every synthesized cue is passed through an FFmpeg broadcast vocal mastering chain (clean 44.1 kHz
resampling, silence trimming, high-pass rumble removal, chest warmth + presence EQ, gentle
broadcast compression, and peak limiting) so the narrator sits cleanly over BGM and collision SFX.
"""

import asyncio
import concurrent.futures
import hashlib
import logging
import os
import shutil
import subprocess
import tempfile
import time
import wave
from pathlib import Path
from typing import List, Tuple

import numpy as np
import requests

from .audio import SAMPLE_RATE, VoiceCue, _write_wav_mono_or_stereo, resolve_ffmpeg_binary

logger = logging.getLogger("call_it_arena")

PIPER_CACHE_DIR = Path(os.path.expanduser("~/.cache/piper"))
PIPER_MODEL_NAME = "en_US-lessac-medium"
PIPER_ONNX_URL = (
    "https://huggingface.co/rhasspy/piper-voices/resolve/main/"
    "en/en_US/lessac/medium/en_US-lessac-medium.onnx"
)
PIPER_JSON_URL = (
    "https://huggingface.co/rhasspy/piper-voices/resolve/main/"
    "en/en_US/lessac/medium/en_US-lessac-medium.onnx.json"
)

DEFAULT_EDGE_VOICE = "en-US-AndrewMultilingualNeural"
EDGE_FALLBACK_VOICES = (
    "en-US-AndrewMultilingualNeural",
    "en-US-BrianMultilingualNeural",
    "en-US-GuyNeural",
)
EDGE_DEFAULT_PITCH = "+2Hz"

_BROADCAST_EQ_CHAIN = (
    "aresample=44100,"
    "highpass=f=80,"
    "equalizer=f=185:width_type=o:width=1.2:g=2.0,"
    "equalizer=f=3200:width_type=o:width=1.4:g=2.4,"
    "equalizer=f=9500:width_type=o:width=1.5:g=-1.5,"
    "acompressor=threshold=-18dB:ratio=2.8:attack=8:release=110:makeup=2,"
    "alimiter=limit=0.92:attack=3:release=50"
)
_BROADCAST_FULL_CHAIN = (
    "aresample=44100,"
    "silenceremove=start_periods=1:start_silence=0.03:start_threshold=-45dB:detection=peak,"
    "areverse,"
    "silenceremove=start_periods=1:start_silence=0.07:start_threshold=-45dB:detection=peak,"
    "areverse,"
    + _BROADCAST_EQ_CHAIN
)


def _selected_edge_voice() -> str:
    return (os.getenv("CALL_IT_ARENA_TTS_VOICE") or DEFAULT_EDGE_VOICE).strip() or DEFAULT_EDGE_VOICE


def _length_scale_to_edge_rate(length_scale: float) -> str:
    """Maps Piper-style `length_scale` (0.92 = ~9% faster) into Edge TTS rate string (e.g. '+9%')."""
    clamped = max(0.70, min(1.30, float(length_scale)))
    pct = int(round((1.0 / clamped - 1.0) * 100.0))
    pct = max(-20, min(28, pct))
    return f"{pct:+d}%"


def _run_coro_sync(coro) -> None:
    """Runs an async coroutine safely whether or not an event loop is already active."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        asyncio.run(coro)
        return
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        pool.submit(asyncio.run, coro).result()


def _master_voice_to_wav(src_path: Path, dst_wav: Path) -> bool:
    """
    Converts raw TTS audio (MP3/WAV/AIFF) into a broadcast-mastered 44.1 kHz mono PCM16 WAV.
    Falls back progressively if an FFmpeg build lacks an optional audio filter.
    """
    try:
        ffmpeg_bin = resolve_ffmpeg_binary()
    except Exception:
        return False

    tmp_out = dst_wav.with_suffix(".master.wav")
    chains = (_BROADCAST_FULL_CHAIN, _BROADCAST_EQ_CHAIN, "aresample=44100")
    try:
        for af in chains:
            cmd = [
                ffmpeg_bin,
                "-y",
                "-hide_banner",
                "-loglevel",
                "error",
                "-i",
                str(src_path),
                "-af",
                af,
                "-ar",
                str(SAMPLE_RATE),
                "-ac",
                "1",
                "-c:a",
                "pcm_s16le",
                str(tmp_out),
            ]
            proc = subprocess.run(cmd, capture_output=True, timeout=25, check=False)
            if proc.returncode == 0 and tmp_out.exists() and tmp_out.stat().st_size > 2000:
                os.replace(tmp_out, dst_wav)
                return True
    except Exception as e:
        logger.warning("Voice mastering failed: %s", e)
    finally:
        if tmp_out.exists():
            try:
                tmp_out.unlink()
            except OSError:
                pass
    return False


def _synthesize_edge_neural(text: str, out_wav: Path, voice: str, length_scale: float) -> bool:
    """Synthesizes `text` via Microsoft Edge Neural TTS (`edge-tts`) and masters to 44.1 kHz WAV."""
    try:
        import edge_tts  # type: ignore
    except Exception:
        return False

    rate_str = _length_scale_to_edge_rate(length_scale)
    pitch_str = os.getenv("CALL_IT_ARENA_TTS_PITCH", EDGE_DEFAULT_PITCH).strip() or EDGE_DEFAULT_PITCH
    candidates: List[str] = []
    for v in (voice, *EDGE_FALLBACK_VOICES):
        if v and v not in candidates:
            candidates.append(v)

    with tempfile.TemporaryDirectory() as tmp:
        mp3_path = Path(tmp) / "edge_raw.mp3"
        for v_name in candidates:
            for attempt in range(2):
                try:
                    async def _save() -> None:
                        comm = edge_tts.Communicate(
                            text=text,
                            voice=v_name,
                            rate=rate_str,
                            pitch=pitch_str,
                        )
                        await asyncio.wait_for(comm.save(str(mp3_path)), timeout=18.0)

                    _run_coro_sync(_save())
                    if mp3_path.exists() and mp3_path.stat().st_size > 500:
                        if _master_voice_to_wav(mp3_path, out_wav):
                            return True
                except Exception as e:
                    logger.warning("Edge TTS failed (voice=%s, attempt=%d): %s", v_name, attempt + 1, e)
                    if attempt == 0:
                        time.sleep(0.45)
    return False


def ensure_piper_model(allow_download: bool = True) -> Tuple[Path, Path]:
    """
    Ensures `en_US-lessac-medium.onnx` and `.onnx.json` are cached in `~/.cache/piper`.
    """
    PIPER_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    onnx_path = PIPER_CACHE_DIR / f"{PIPER_MODEL_NAME}.onnx"
    json_path = PIPER_CACHE_DIR / f"{PIPER_MODEL_NAME}.onnx.json"

    if allow_download and (not onnx_path.exists() or not json_path.exists()):
        try:
            for url, target in ((PIPER_JSON_URL, json_path), (PIPER_ONNX_URL, onnx_path)):
                if not target.exists():
                    resp = requests.get(url, timeout=45, stream=True)
                    if resp.ok:
                        with open(target, "wb") as f:
                            for chunk in resp.iter_content(chunk_size=65536):
                                if chunk:
                                    f.write(chunk)
        except Exception as e:
            logger.warning("Could not download Piper voice model (%s); will use fallback TTS.", e)

    return onnx_path, json_path


def _wav_duration(path: Path) -> float:
    try:
        with wave.open(str(path), "rb") as wf:
            return wf.getnframes() / float(wf.getframerate())
    except Exception:
        return 1.8


def synthesize_phrase(text: str, output_dir: Path, length_scale: float = 0.92) -> Tuple[Path, float]:
    """
    Synthesizes a short spoken line into a broadcast-mastered 44.1 kHz mono WAV file.
    Priority:
    1. Microsoft Edge Neural TTS (`edge-tts`, default `en-US-AndrewMultilingualNeural`)
    2. `piper` CLI with cached `en_US-lessac-medium.onnx`
    3. macOS `say` / Linux `espeak-ng` mastered via `ffmpeg`
    4. Deterministic vocal formant cadence (zero-dependency offline fallback)
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    engine_pref = (os.getenv("CALL_IT_ARENA_TTS_ENGINE") or "edge").strip().lower()
    voice = _selected_edge_voice()
    key = f"v3|{engine_pref}|{voice}|ls={length_scale:.2f}|{text}"
    digest = hashlib.sha256(key.encode("utf-8")).hexdigest()[:14]
    out_wav = output_dir / f"tts_{digest}.wav"
    if out_wav.exists() and out_wav.stat().st_size > 1500:
        return out_wav, _wav_duration(out_wav)

    # 1. Primary: Microsoft Edge Neural TTS (natural broadcast male narrator)
    if engine_pref != "piper":
        if _synthesize_edge_neural(text, out_wav, voice=voice, length_scale=length_scale):
            return out_wav, _wav_duration(out_wav)

    # 2. Offline neural fallback: Piper TTS CLI + broadcast mastering
    piper_bin = shutil.which("piper")
    if piper_bin:
        onnx_path, json_path = ensure_piper_model(allow_download=True)
        if onnx_path.exists() and json_path.exists():
            try:
                with tempfile.TemporaryDirectory() as tmp:
                    raw_wav = Path(tmp) / "piper_raw.wav"
                    cmd = [
                        piper_bin,
                        "--model",
                        str(onnx_path),
                        "--length_scale",
                        f"{length_scale:.2f}",
                        "--noise_scale",
                        "0.667",
                        "--noise_w",
                        "0.8",
                        "--output_file",
                        str(raw_wav),
                    ]
                    proc = subprocess.run(cmd, input=text, text=True, capture_output=True, timeout=30, check=False)
                    if proc.returncode != 0:
                        proc = subprocess.run(
                            [piper_bin, "--model", str(onnx_path), "--output_file", str(raw_wav)],
                            input=text,
                            text=True,
                            capture_output=True,
                            timeout=30,
                            check=False,
                        )
                    if proc.returncode == 0 and raw_wav.exists() and raw_wav.stat().st_size > 1000:
                        if _master_voice_to_wav(raw_wav, out_wav):
                            return out_wav, _wav_duration(out_wav)
                        shutil.copyfile(raw_wav, out_wav)
                        return out_wav, _wav_duration(out_wav)
            except Exception as e:
                logger.warning("Piper CLI synthesis failed: %s", e)

    # 3. Try macOS `say` or Linux `espeak-ng`
    say_bin = shutil.which("say")
    if say_bin:
        try:
            with tempfile.NamedTemporaryFile(suffix=".aiff", delete=False) as tmp_aiff:
                aiff_path = Path(tmp_aiff.name)
            try:
                subprocess.run(
                    [say_bin, "-r", "195", "-o", str(aiff_path), text],
                    capture_output=True,
                    timeout=15,
                    check=True,
                )
                if _master_voice_to_wav(aiff_path, out_wav):
                    return out_wav, _wav_duration(out_wav)
            finally:
                if aiff_path.exists():
                    aiff_path.unlink()
        except Exception:
            pass

    # 4. Deterministic syllable formant cadence fallback
    words = max(2, len(text.split()))
    dur = max(1.1, min(3.2, words * 0.28))
    t = np.linspace(0, dur, int(SAMPLE_RATE * dur), endpoint=False)
    syllable_rate = max(3.5, words / dur)
    env = (np.sin(np.pi * ((t * syllable_rate) % 1.0)) ** 2) * np.exp(-0.4 * t)
    sig = 0.22 * (
        np.sin(2 * np.pi * 190.0 * t)
        + 0.5 * np.sin(2 * np.pi * 580.0 * t)
        + 0.25 * np.sin(2 * np.pi * 1160.0 * t)
    ) * env
    _write_wav_mono_or_stereo(out_wav, sig, SAMPLE_RATE)
    return out_wav, dur


def build_standard_voice_cues(
    hook_text: str,
    countdown_time: float,
    reveal_time: float,
    reveal_text: str,
    outro_time: float,
    output_dir: Path,
    outro_text: str = "Comment your pick for the next one!",
) -> List[VoiceCue]:
    """
    Synthesizes the 4 signature Call It Arena spoken cues & burned-in caption timings:
    1. Hook (0.15s): e.g. "Which country escapes the ring first?"
    2. Countdown prompt (countdown_time): "Three, two, one... lock in your guess!"
    3. Reveal (reveal_time): e.g. "India takes the win!"
    4. Outro (outro_time): custom outro or "Comment your pick for the next one!"
    """
    cues: List[VoiceCue] = []
    schedule_items = [
        (0.15, hook_text),
        (max(2.5, countdown_time), "Three, two, one! Lock in your guess!"),
        (max(4.0, reveal_time), reveal_text),
        (max(5.5, outro_time), outro_text),
    ]
    for ts, phrase in schedule_items:
        wav_path, dur = synthesize_phrase(phrase, output_dir=output_dir)
        cues.append(VoiceCue(timestamp_sec=ts, wav_path=wav_path, text=phrase, duration_sec=dur))
    return cues
