"""Backfill Instagram Reels with Marble League Shorts that only reached YouTube.

Downloads the exact published YouTube Short via yt-dlp, builds the Instagram Reels
caption/metadata via `common.seo.generate_seo_package`, uploads to Instagram Reels,
and records `instagram_media_id` / `instagram_url` in `state/posted.json`.

    python scripts/instagram_backfill.py 20261201-B
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from common.seo import generate_seo_package  # noqa: E402
from common.upload_instagram import upload_to_instagram_reels  # noqa: E402

POSTED = ROOT / "state" / "posted.json"


def _download_youtube_short(yt_url: str, out_path: Path) -> None:
    """Download best MP4 (video+audio) from YouTube using yt-dlp."""
    attempts = [
        ["yt-dlp", "-f", "bv*[ext=mp4]+ba[ext=m4a]/b[ext=mp4]/b", "--merge-output-format", "mp4", "-o", str(out_path), yt_url],
        ["yt-dlp", "--extractor-args", "youtube:player_client=android,ios", "-f", "b[ext=mp4]/b", "-o", str(out_path), yt_url],
    ]
    last_err = ""
    for cmd in attempts:
        if out_path.exists():
            out_path.unlink()
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
        if res.returncode == 0 and out_path.exists() and out_path.stat().st_size > 10_000:
            return
        last_err = (res.stderr or res.stdout or "").strip()[-400:]
    raise RuntimeError(f"yt-dlp failed for {yt_url}: {last_err}")


def main(seeds: list[str]) -> int:
    if not seeds:
        print("Usage: python scripts/instagram_backfill.py <seed> [...]")
        return 1

    state = json.loads(POSTED.read_text(encoding="utf-8"))
    failed = 0

    for seed in seeds:
        post = next((p for p in state.get("posts", []) if p.get("seed") == seed and not p.get("superseded")), None)
        if post is None:
            print(f"{seed}: no live post found - skipped")
            failed += 1
            continue
        if str(post.get("instagram_media_id") or "").strip():
            print(f"{seed}: already on Instagram ({post.get('instagram_url') or post['instagram_media_id']}) - skipped")
            continue

        yt_url = str(post.get("youtube_url") or "").strip()
        if not yt_url and post.get("youtube_video_id"):
            yt_url = f"https://www.youtube.com/shorts/{post['youtube_video_id']}"
        if not yt_url:
            print(f"{seed}: missing youtube_url - skipped")
            failed += 1
            continue

        fmt = str(post.get("format") or "marble_league")
        dur = float(post.get("duration_sec") or 24.0)
        context = {
            "comment_question": (
                "Which country are you backing in the next race? Comment it below! 👇"
                if fmt == "marble_league"
                else "Did you call it before the reveal? Comment your pick! 👇"
            ),
            "reveal_timestamp_sec": max(5.0, dur - 5.0),
        }
        seo_pkg = generate_seo_package(
            format_name=fmt,
            seed=seed,
            context=context,
            recent_patterns=state.get("recent_title_patterns", []),
            allow_network=False,
        )

        with tempfile.TemporaryDirectory() as td:
            mp4 = Path(td) / f"{seed}.mp4"
            print(f"{seed}: downloading {yt_url} ...")
            _download_youtube_short(yt_url, mp4)
            print(f"{seed}: uploading {mp4.stat().st_size / (1024*1024):.2f} MB to Instagram Reels ...")
            ig_media_id, ig_url = upload_to_instagram_reels(
                video_path=mp4,
                ig_meta=seo_pkg["instagram"],
                first_comment=seo_pkg.get("first_comment", ""),
            )

        post["instagram_media_id"] = ig_media_id
        post["instagram_url"] = ig_url
        post["instagram_backfilled"] = True
        state["retry_queue"] = [i for i in state.get("retry_queue", []) if i.get("seed") != seed]
        POSTED.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"{seed}: uploaded to Instagram {ig_url or ig_media_id}")

    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
