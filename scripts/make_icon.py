#!/usr/bin/env python3
"""Generate assets/havoc.ico and assets/havoc.png for the Windows executable."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"


def render(size: int) -> Image.Image:
    s = size * 4  # supersample for smooth edges
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    pad = int(s * 0.05)
    radius = int(s * 0.22)

    # Gradient background.
    grad = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    gp = grad.load()
    for y in range(s):
        for x in range(s):
            t = (x + y) / (2.0 * s)
            if t < 0.55:
                k = t / 0.55
                c = (int(12 + 7 * k), int(26 + 0 * k), int(43 + 10 * k), 255)
            else:
                k = (t - 0.55) / 0.45
                c = (int(19 + 23 * k), int(26 - 11 * k), int(53 + 8 * k), 255)
            gp[x, y] = c
    mask = Image.new("L", (s, s), 0)
    ImageDraw.Draw(mask).rounded_rectangle([pad, pad, s - pad, s - pad], radius=radius, fill=255)
    img.paste(grad, (0, 0), mask)
    d = ImageDraw.Draw(img)

    # Lightning bolt behind the monogram (subtle).
    bolt = [(0.66 * s, 0.14 * s), (0.47 * s, 0.53 * s), (0.60 * s, 0.53 * s), (0.50 * s, 0.88 * s),
            (0.76 * s, 0.43 * s), (0.63 * s, 0.43 * s)]
    d.polygon(bolt, fill=(34, 211, 238, 70))

    # Neon gradient border.
    width = max(4, int(s * 0.055))
    d.rounded_rectangle([pad, pad, s - pad, s - pad], radius=radius, outline=(34, 211, 238, 255), width=width)
    d.arc([pad + width // 2, pad + width // 2, s - pad - width // 2, s - pad - width // 2], start=5, end=95,
          fill=(255, 61, 129, 255), width=width)

    # Bold "H" monogram drawn as geometry (no font dependency).
    left, right = 0.24 * s, 0.62 * s
    top, bottom = 0.27 * s, 0.73 * s
    bar = 0.105 * s
    mid_top = 0.445 * s
    d.rounded_rectangle([left, top, left + bar, bottom], radius=int(bar * 0.25), fill=(242, 247, 255, 255))
    d.rounded_rectangle([right - bar, top, right, bottom], radius=int(bar * 0.25), fill=(242, 247, 255, 255))
    d.rounded_rectangle([left, mid_top, right, mid_top + bar * 0.92], radius=int(bar * 0.2), fill=(242, 247, 255, 255))

    # Accent dot.
    r = s * 0.05
    cx, cy = s * 0.78, s * 0.22
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(34, 211, 238, 255))
    return img.resize((size, size), Image.LANCZOS)


def main() -> int:
    ASSETS.mkdir(parents=True, exist_ok=True)
    sizes = [16, 24, 32, 48, 64, 128, 256]
    images = [render(sz) for sz in sizes]
    images[-1].save(ASSETS / "havoc.png")
    images[-1].save(ASSETS / "havoc.ico", format="ICO", sizes=[(sz, sz) for sz in sizes])
    print(f"Wrote {ASSETS / 'havoc.ico'} and {ASSETS / 'havoc.png'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
