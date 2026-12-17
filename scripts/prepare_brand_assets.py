#!/usr/bin/env python3
"""Derive all TransactIQ brand files from the original logo.

Usage: python scripts/prepare_brand_assets.py brand-source/TransactIQ_Shield_Logo.png web/public/brand
Requires: pip install pillow numpy
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

CANVAS = (247, 250, 255)  # --canvas #F7FAFF


def to_transparent(img: Image.Image) -> Image.Image:
    """Turn a white-background logo into a transparent PNG (un-premultiply against white)."""
    arr = np.asarray(img.convert("RGB")).astype(float)
    alpha = np.clip((255.0 - arr.min(axis=2)) / 255.0, 0, 1)
    out = np.zeros(arr.shape[:2] + (4,))
    for c in range(3):
        out[..., c] = np.where(alpha > 0, (arr[..., c] - 255 * (1 - alpha)) / np.maximum(alpha, 1e-6), 0)
    # Remove the faint near-white (#FEFEFE) background haze: values below ~4% become fully transparent
    out[..., 3] = np.clip((alpha - 0.04) / 0.96, 0, 1) * 255
    return Image.fromarray(np.clip(out, 0, 255).astype("uint8"), "RGBA")


def content_bbox(img: Image.Image, threshold: int = 40):
    arr = np.asarray(img.convert("RGB")).astype(int)
    mask = np.abs(arr - 255).sum(axis=2) > threshold
    ys, xs = np.where(mask)
    return xs.min(), ys.min(), xs.max(), ys.max(), mask


def first_gap_end(mask: np.ndarray, x0: int, x1: int) -> int:
    """Right edge of the first connected block of columns (the icon mark)."""
    cols = mask.any(axis=0)
    x = x0
    while x <= x1 and not cols[x]:
        x += 1
    while x <= x1 and cols[x]:
        x += 1
    return x - 1


def square_on(bg, icon: Image.Image, size: int, pad: float = 0.2) -> Image.Image:
    canvas = Image.new("RGBA", (size, size), bg + (255,))
    inner = int(size * (1 - 2 * pad))
    scale = min(inner / icon.width, inner / icon.height)
    resized = icon.resize((max(1, int(icon.width * scale)), max(1, int(icon.height * scale))), Image.LANCZOS)
    canvas.alpha_composite(resized, ((size - resized.width) // 2, (size - resized.height) // 2))
    return canvas


def main(src: str, out_dir: str) -> None:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    original = Image.open(src)
    x0, y0, x1, y1, mask = content_bbox(original)
    full = to_transparent(original).crop((x0, y0, x1 + 1, y1 + 1))
    full.save(out / "transactiq-logo.png")

    icon_end = first_gap_end(mask, x0, x1)
    icon = to_transparent(original).crop((x0, y0, icon_end + 1, y1 + 1))
    icon.save(out / "transactiq-icon.png")

    # Favicons (transparent)
    side = max(icon.size)
    sq = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    sq.alpha_composite(icon, ((side - icon.width) // 2, (side - icon.height) // 2))
    for s in (32, 48):
        sq.resize((s, s), Image.LANCZOS).save(out / f"favicon-{s}.png")
    sq.resize((48, 48), Image.LANCZOS).save(out / "favicon.ico", sizes=[(16, 16), (32, 32), (48, 48)])

    # App icons on white with padding
    square_on((255, 255, 255), icon, 180).convert("RGB").save(out / "apple-touch-icon-180.png")
    square_on((255, 255, 255), icon, 192).convert("RGB").save(out / "icon-192.png")
    square_on((255, 255, 255), icon, 512).convert("RGB").save(out / "icon-512.png")

    # Open Graph image 1200x630: full logo centred on the canvas colour with a tagline
    og = Image.new("RGBA", (1200, 630), CANVAS + (255,))
    target_w = 720
    scale = target_w / full.width
    logo = full.resize((target_w, int(full.height * scale)), Image.LANCZOS)
    og.alpha_composite(logo, ((1200 - logo.width) // 2, 210))
    draw = ImageDraw.Draw(og)
    tagline = "Stop risky spend before it's paid."
    try:
        font = ImageFont.truetype("DejaVuSans.ttf", 34)
    except OSError:
        font = ImageFont.load_default()
    w = draw.textlength(tagline, font=font)
    draw.text(((1200 - w) / 2, 210 + logo.height + 40), tagline, fill=(71, 85, 105), font=font)
    og.convert("RGB").save(out / "og-image.png")
    print("Wrote:", ", ".join(sorted(p.name for p in out.iterdir())))


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
