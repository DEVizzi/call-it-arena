#!/usr/bin/env python3
"""
Refresh `/assets/flags/*.png` with authentic, crisp 640x480 PNG flags rasterized from
`lipis/flag-icons` (MIT License, as documented in LICENSES.md).

Run exclusively on GitHub Actions (see `.github/workflows/refresh_flags.yml`).
Never deletes any existing flag asset; overwrites each country atomically after validation.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
import requests
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from common.branding import COUNTRIES_META, FLAGS_DIR  # noqa: E402

FLAG_ICONS_BASE = "https://raw.githubusercontent.com/lipis/flag-icons/main/flags/4x3"
TARGET_W, TARGET_H = 640, 480


def render_svg_to_png(svg_bytes: bytes, out_path: Path) -> None:
    rsvg = shutil.which("rsvg-convert")
    if not rsvg:
        raise RuntimeError("rsvg-convert not found (install librsvg2-bin).")

    with tempfile.TemporaryDirectory() as tmp:
        svg_path = Path(tmp) / "flag.svg"
        raw_png = Path(tmp) / "raw.png"
        svg_path.write_bytes(svg_bytes)
        subprocess.run(
            [rsvg, "-w", str(TARGET_W), "-h", str(TARGET_H), "-o", str(raw_png), str(svg_path)],
            check=True,
        )
        im = Image.open(raw_png).convert("RGBA")
        # Flatten onto crisp white canvas -> exact 640x480 RGB PNG
        bg = Image.new("RGBA", im.size, (255, 255, 255, 255))
        flat = Image.alpha_composite(bg, im).convert("RGB")
        if flat.size != (TARGET_W, TARGET_H):
            flat = flat.resize((TARGET_W, TARGET_H), Image.Resampling.LANCZOS)

        arr = np.asarray(flat, dtype=np.float32)
        if float(arr.std()) < 5.0:
            raise RuntimeError(f"Rendered flag appears blank (std={arr.std():.2f})")

        tmp_target = out_path.with_suffix(".tmp.png")
        flat.save(tmp_target, format="PNG", optimize=True)
        os.replace(tmp_target, out_path)


def main() -> int:
    FLAGS_DIR.mkdir(parents=True, exist_ok=True)
    before = {p.name for p in FLAGS_DIR.glob("*.png")}
    codes = list(COUNTRIES_META.keys())
    session = requests.Session()
    session.headers["User-Agent"] = "call-it-arena-flag-refresh/1.0"

    updated = 0
    for code in codes:
        url = f"{FLAG_ICONS_BASE}/{code.lower()}.svg"
        resp = session.get(url, timeout=20)
        resp.raise_for_status()
        if b"<svg" not in resp.content[:512].lower():
            raise RuntimeError(f"Unexpected payload from {url}")
        target = FLAGS_DIR / f"{code.lower()}.png"
        render_svg_to_png(resp.content, target)
        updated += 1
        print(f"OK  {code} -> {target.name} ({target.stat().st_size:,} bytes, {TARGET_W}x{TARGET_H})")

    after = {p.name for p in FLAGS_DIR.glob("*.png")}
    missing = before - after
    if missing:
        raise RuntimeError(f"Flag assets unexpectedly missing: {sorted(missing)}")

    print(f"Refreshed {updated}/{len(codes)} authentic lipis/flag-icons PNGs; total flags on disk: {len(after)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
