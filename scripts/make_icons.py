"""Draws the app icons. Pure standard library (no Pillow needed). Run: python scripts/make_icons.py

Design: violet gradient, a calorie-style progress ring, and the sparkle from the login screen.
Everything sits inside the central 60% so the same artwork survives Android's circular "maskable" crop.
"""

import struct
import zlib
from math import atan2, cos, hypot, pi, sin
from pathlib import Path

OUT_DIR = Path(__file__).resolve().parent.parent / "app" / "static" / "icons"

GRADIENT_START = (139, 92, 246)  # violet-500 (brand-500), top left
GRADIENT_END = (109, 40, 217)  # violet-700 (brand-700), bottom right
WHITE = (255, 255, 255)
RING_PROGRESS = 0.72  # how much of the ring is "filled"
TRACK_OPACITY = 0.30  # the unfilled part of the ring
SUPERSAMPLE = 3  # 3x3 samples per edge pixel for smooth edges

# name -> pixel size
ICONS = {
    "icon-512.png": 512,
    "icon-maskable-512.png": 512,
    "icon-192.png": 192,
    "apple-touch-icon.png": 180,  # iOS wants exactly this
    "icon-32.png": 32,  # favicon
}


def _mix(a, b, amount):
    return tuple(a[i] + (b[i] - a[i]) * amount for i in range(3))


def render(size: int) -> bytes:
    """Returns raw RGB rows (each prefixed with PNG filter byte 0)."""
    cx = cy = size / 2
    ring_outer = 0.30 * size
    thickness = 0.085 * size
    half = thickness / 2
    ring_mid = ring_outer - half
    sweep = 2 * pi * RING_PROGRESS
    star = 0.13 * size
    caps = [(cx + ring_mid * sin(a), cy - ring_mid * cos(a)) for a in (0, sweep)]

    def whiteness(x: float, y: float) -> float:
        dx, dy = x - cx, y - cy
        white = 0.0
        if abs(hypot(dx, dy) - ring_mid) <= half:
            theta = atan2(dx, -dy) % (2 * pi)  # clockwise from 12 o'clock
            white = 1.0 if theta <= sweep else TRACK_OPACITY
        if any(hypot(x - px, y - py) <= half for px, py in caps):
            white = 1.0  # round ends on the filled arc
        if (abs(dx) / star) ** (2 / 3) + (abs(dy) / star) ** (2 / 3) <= 1:
            white = 1.0  # four-point sparkle (an astroid curve)
        return white

    def background(x: float, y: float):
        return _mix(GRADIENT_START, GRADIENT_END, (x + y) / (2 * size))

    rows = bytearray()
    for py in range(size):
        rows.append(0)  # PNG filter type: none
        for px in range(size):
            dx, dy = px + 0.5 - cx, py + 0.5 - cy
            near_ring = abs(hypot(dx, dy) - ring_mid) <= half + 2
            near_star = max(abs(dx), abs(dy)) <= star + 2
            if not (near_ring or near_star):
                color = background(px + 0.5, py + 0.5)
            else:  # edge pixels: average several sub-samples for anti-aliasing
                total = [0.0, 0.0, 0.0]
                for sy in range(SUPERSAMPLE):
                    for sx in range(SUPERSAMPLE):
                        x, y = px + (sx + 0.5) / SUPERSAMPLE, py + (sy + 0.5) / SUPERSAMPLE
                        sample = _mix(background(x, y), WHITE, whiteness(x, y))
                        total = [t + s for t, s in zip(total, sample)]
                color = [t / SUPERSAMPLE**2 for t in total]
            rows.extend(round(c) for c in color)
    return bytes(rows)


def encode_png(size: int, raw_rows: bytes) -> bytes:
    def chunk(kind: bytes, data: bytes) -> bytes:
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)

    header = struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)  # 8-bit RGB, no interlace
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(raw_rows, 9)) + chunk(b"IEND", b"")


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    cache: dict[int, bytes] = {}
    for name, size in ICONS.items():
        cache.setdefault(size, encode_png(size, render(size)))  # same artwork, rendered once per size
        (OUT_DIR / name).write_bytes(cache[size])
        print(f"wrote {name} ({size}x{size}, {len(cache[size]) / 1024:.1f} KB)")


if __name__ == "__main__":
    main()
