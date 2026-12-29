"""PNG encoding/decoding/validation and deterministic procedural pixel-art textures."""

from __future__ import annotations

import random
import struct
import zlib
from pathlib import Path
from typing import Iterable, Sequence

RGBA = tuple[int, int, int, int]
RGB = tuple[int, int, int]

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"

STYLE_DEFAULT_PALETTES: dict[str, list[str]] = {
    "generic": ["#8a7bd8", "#d8ccff", "#3d3270"],
    "gem": ["#7b4dff", "#d6c2ff", "#2b185e"],
    "crystal": ["#49d6ff", "#d9f7ff", "#1a4f7a", "#9b6bff"],
    "ingot": ["#c9ced6", "#ffffff", "#6d7480"],
    "food": ["#d8893a", "#ffe0a3", "#7a4315", "#4f9c3a"],
    "sword": ["#aeb8ff", "#f2f5ff", "#5b3a1e", "#d8b24a"],
    "pickaxe": ["#aeb8ff", "#f2f5ff", "#5b3a1e", "#d8b24a"],
    "axe": ["#aeb8ff", "#f2f5ff", "#5b3a1e", "#d8b24a"],
    "shovel": ["#aeb8ff", "#f2f5ff", "#5b3a1e", "#d8b24a"],
    "hoe": ["#aeb8ff", "#f2f5ff", "#5b3a1e", "#d8b24a"],
    "block": ["#6f7d8c", "#9aa9b8", "#3f4a55"],
    "ore": ["#7a7f86", "#b07cff", "#e0ccff"],
    "spawn_egg": ["#b07cff", "#2d1a66", "#e8d9ff"],
    "entity_humanoid": ["#6a4fd8", "#c9b8ff", "#2a1b5e", "#f0e6ff"],
}


def parse_hex_color(value: str) -> RGB:
    if not isinstance(value, str):
        raise ValueError("colour must be a string like '#rrggbb'")
    text = value.strip()
    if text.startswith("#"):
        text = text[1:]
    if len(text) != 6 or any(ch not in "0123456789abcdefABCDEF" for ch in text):
        raise ValueError("colour must be '#rrggbb' (6 hex digits)")
    return int(text[0:2], 16), int(text[2:4], 16), int(text[4:6], 16)


def shade(rgb: RGB, factor: float) -> RGB:
    if factor >= 1.0:
        t = factor - 1.0
        return tuple(min(255, int(round(c + (255 - c) * t))) for c in rgb)  # type: ignore[return-value]
    return tuple(max(0, int(round(c * factor))) for c in rgb)  # type: ignore[return-value]


def mix(a: RGB, b: RGB, t: float) -> RGB:
    return tuple(int(round(a[i] * (1.0 - t) + b[i] * t)) for i in range(3))  # type: ignore[return-value]


def encode_png(width: int, height: int, pixels: Sequence[Sequence[RGBA]]) -> bytes:
    if width <= 0 or height <= 0:
        raise ValueError("PNG dimensions must be positive")
    raw = bytearray()
    for row in pixels:
        if len(row) != width:
            raise ValueError("pixel row length mismatch")
        raw.append(0)
        for r, g, b, a in row:
            raw.extend((r & 0xFF, g & 0xFF, b & 0xFF, a & 0xFF))
    compressed = zlib.compress(bytes(raw), 9)

    def chunk(tag: bytes, data: bytes) -> bytes:
        body = tag + data
        crc = zlib.crc32(body) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + body + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    return (PNG_SIGNATURE + chunk(b"IHDR", ihdr) + chunk(b"IDAT", compressed)
            + chunk(b"IEND", b""))


def decode_png(data: bytes, *, max_size: int = 1024) -> dict:
    """Validate and decode an 8-bit RGB/RGBA non-interlaced PNG.

    Returns a dict with width, height, color_type, has_alpha, has_transparency
    and pixels (list of rows of RGBA tuples).
    """
    if not isinstance(data, (bytes, bytearray)):
        raise ValueError("PNG data must be bytes")
    if not data.startswith(PNG_SIGNATURE):
        raise ValueError("not a PNG file (bad signature)")
    pos = len(PNG_SIGNATURE)
    width = height = bit_depth = color_type = interlace = None
    idat = bytearray()
    saw_ihdr = False
    saw_iend = False
    while pos < len(data):
        if pos + 8 > len(data):
            raise ValueError("truncated PNG chunk header")
        length, tag = struct.unpack(">I4s", data[pos:pos + 8])
        pos += 8
        if length > len(data) - pos - 4:
            raise ValueError("truncated PNG chunk data")
        body = data[pos:pos + length]
        pos += length
        (crc_stored,) = struct.unpack(">I", data[pos:pos + 4])
        pos += 4
        if (zlib.crc32(tag + body) & 0xFFFFFFFF) != crc_stored:
            raise ValueError("PNG chunk CRC mismatch in " + tag.decode("latin-1", "replace"))
        if tag == b"IHDR":
            if saw_ihdr or length != 13:
                raise ValueError("invalid IHDR chunk")
            saw_ihdr = True
            width, height, bit_depth, color_type, comp, filt, interlace = struct.unpack(">IIBBBBB", body)
            if width <= 0 or height <= 0 or width > max_size or height > max_size:
                raise ValueError("PNG dimensions out of range (1..%d)" % max_size)
            if comp != 0 or filt != 0:
                raise ValueError("unsupported PNG compression/filter method")
            if interlace != 0:
                raise ValueError("interlaced PNGs are not supported")
            if bit_depth != 8 or color_type not in (2, 6):
                raise ValueError("only 8-bit RGB (colour type 2) or RGBA (colour type 6) PNGs are supported")
        elif tag == b"IDAT":
            if not saw_ihdr:
                raise ValueError("IDAT before IHDR")
            idat.extend(body)
        elif tag == b"IEND":
            saw_iend = True
            if length != 0:
                raise ValueError("invalid IEND chunk")
            break
        elif not saw_ihdr:
            raise ValueError("first PNG chunk must be IHDR")
    if not saw_ihdr or not saw_iend:
        raise ValueError("incomplete PNG file (missing IHDR or IEND)")
    if width is None or height is None:
        raise ValueError("missing PNG dimensions")
    channels = 4 if color_type == 6 else 3
    expected = height * (1 + width * channels)
    try:
        raw = zlib.decompress(bytes(idat))
    except zlib.error as exc:
        raise ValueError("invalid PNG image data: " + str(exc)) from exc
    if len(raw) != expected:
        raise ValueError("PNG image data size mismatch")
    stride = width * channels
    rows: list[list[RGBA]] = []
    previous = bytearray(stride)
    offset = 0
    for _ in range(height):
        filter_type = raw[offset]
        offset += 1
        line = bytearray(raw[offset:offset + stride])
        offset += stride
        if filter_type == 1:  # Sub
            for i in range(channels, stride):
                line[i] = (line[i] + line[i - channels]) & 0xFF
        elif filter_type == 2:  # Up
            for i in range(stride):
                line[i] = (line[i] + previous[i]) & 0xFF
        elif filter_type == 3:  # Average
            for i in range(stride):
                left = line[i - channels] if i >= channels else 0
                line[i] = (line[i] + ((left + previous[i]) >> 1)) & 0xFF
        elif filter_type == 4:  # Paeth
            for i in range(stride):
                a = line[i - channels] if i >= channels else 0
                b = previous[i]
                c = previous[i - channels] if i >= channels else 0
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                pred = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                line[i] = (line[i] + pred) & 0xFF
        elif filter_type != 0:
            raise ValueError("unsupported PNG scanline filter %d" % filter_type)
        previous = line
        row: list[RGBA] = []
        for x in range(width):
            if channels == 4:
                row.append((line[x * 4], line[x * 4 + 1], line[x * 4 + 2], line[x * 4 + 3]))
            else:
                row.append((line[x * 3], line[x * 3 + 1], line[x * 3 + 2], 255))
        rows.append(row)
    has_transparency = any(px[3] < 255 for row in rows for px in row)
    return {
        "width": width,
        "height": height,
        "color_type": color_type,
        "bit_depth": bit_depth,
        "has_alpha": color_type == 6,
        "has_transparency": has_transparency,
        "pixels": rows,
    }


def validate_user_texture(path: Path, expected_size: int) -> bytes:
    """Read and validate a user supplied PNG texture for import."""
    if not path.is_file():
        raise ValueError("texture file does not exist: " + str(path))
    data = path.read_bytes()
    info = decode_png(data)
    if not info["has_alpha"]:
        raise ValueError("texture PNG must be RGBA with an alpha channel (8-bit colour type 6)")
    if info["width"] != expected_size or info["height"] != expected_size:
        raise ValueError(
            "texture PNG must be %dx%d (found %dx%d)" % (expected_size, expected_size, info["width"], info["height"])
        )
    return data


class Canvas:
    def __init__(self, width: int, height: int, fill: RGBA = (0, 0, 0, 0)):
        self.width = width
        self.height = height
        self.pixels: list[list[RGBA]] = [[fill for _ in range(width)] for _ in range(height)]

    def set(self, x: int, y: int, color: RGBA) -> None:
        if 0 <= x < self.width and 0 <= y < self.height:
            self.pixels[y][x] = color

    def get(self, x: int, y: int) -> RGBA:
        if 0 <= x < self.width and 0 <= y < self.height:
            return self.pixels[y][x]
        return (0, 0, 0, 0)

    def rect(self, x: int, y: int, w: int, h: int, color: RGBA) -> None:
        for yy in range(y, y + h):
            for xx in range(x, x + w):
                self.set(xx, yy, color)

    def line(self, x0: int, y0: int, x1: int, y1: int, color: RGBA) -> None:
        dx, dy = abs(x1 - x0), abs(y1 - y0)
        sx = 1 if x0 < x1 else -1
        sy = 1 if y0 < y1 else -1
        err = dx - dy
        while True:
            self.set(x0, y0, color)
            if x0 == x1 and y0 == y1:
                break
            e2 = 2 * err
            if e2 > -dy:
                err -= dy
                x0 += sx
            if e2 < dx:
                err += dx
                y0 += sy

    def ellipse(self, cx: float, cy: float, rx: float, ry: float, color: RGBA) -> None:
        for y in range(self.height):
            for x in range(self.width):
                nx = (x + 0.5 - cx) / rx
                ny = (y + 0.5 - cy) / ry
                if nx * nx + ny * ny <= 1.0:
                    self.set(x, y, color)

    def to_bytes(self) -> bytes:
        return encode_png(self.width, self.height, self.pixels)


def _rgba(rgb: RGB, alpha: int = 255) -> RGBA:
    return (rgb[0], rgb[1], rgb[2], alpha)


def _palette(style: str, palette: Sequence[str] | None) -> list[RGB]:
    raw = list(palette) if palette else list(STYLE_DEFAULT_PALETTES.get(style, STYLE_DEFAULT_PALETTES["generic"]))
    colors = [parse_hex_color(c) for c in raw]
    base = colors[0]
    light = colors[1] if len(colors) > 1 else shade(base, 1.5)
    dark = colors[2] if len(colors) > 2 else shade(base, 0.55)
    accent = colors[3] if len(colors) > 3 else shade(base, 1.25)
    return [base, light, dark, accent]


def _draw_sword(canvas: Canvas, pal: list[RGB]) -> None:
    base, light, dark, accent = pal
    outline = _rgba(shade(base, 0.35))
    for i in range(2, 13):
        x = 14 - i
        y = i - 2
        canvas.set(x, y, _rgba(light))
        canvas.set(x + 1, y, _rgba(base))
        canvas.set(x, y + 1, _rgba(base))
        canvas.set(x + 1, y + 1, _rgba(dark))
    canvas.line(2, 13, 5, 10, _rgba(accent))       # guard
    canvas.line(3, 13, 5, 11, _rgba(shade(accent, 0.7)))
    canvas.line(1, 14, 3, 12, _rgba(dark))         # pommel
    canvas.line(2, 14, 4, 12, _rgba(shade(accent, 0.8)))
    canvas.set(13, 1, _rgba(light))
    canvas.set(12, 1, _rgba(base))
    canvas.set(13, 2, _rgba(base))


def _draw_handle(canvas: Canvas, dark: RGB, accent: RGB) -> None:
    handle = _rgba(shade(accent, 0.65))
    for i in range(0, 11):
        canvas.set(3 + i, 12 - i, handle)
        canvas.set(4 + i, 12 - i, _rgba(dark))


def _draw_pickaxe(canvas: Canvas, pal: list[RGB]) -> None:
    base, light, dark, accent = pal
    _draw_handle(canvas, dark, accent)
    pts = [(7, 4), (8, 3), (9, 2), (10, 2), (11, 2), (12, 3), (13, 4), (13, 5), (13, 6), (12, 7)]
    for i, (x, y) in enumerate(pts):
        canvas.set(x, y, _rgba(light if i % 3 else base))
        canvas.set(x + 1, y + 1, _rgba(base))
        canvas.set(x, y + 1, _rgba(dark))
    canvas.set(7, 5, _rgba(base))
    canvas.set(9, 3, _rgba(base))
    canvas.set(11, 3, _rgba(base))
    canvas.set(12, 4, _rgba(light))


def _draw_axe(canvas: Canvas, pal: list[RGB]) -> None:
    base, light, dark, accent = pal
    _draw_handle(canvas, dark, accent)
    for y in range(2, 8):
        for x in range(8, 14):
            if (x - 8) + (7 - y) >= 2 and (x - 8) <= (8 - y) + 2 and x + y <= 19:
                canvas.set(x, y, _rgba(light if x + y < 15 else base))
    canvas.line(8, 3, 12, 7, _rgba(base))
    canvas.set(8, 2, _rgba(dark))
    canvas.set(13, 7, _rgba(dark))


def _draw_shovel(canvas: Canvas, pal: list[RGB]) -> None:
    base, light, dark, accent = pal
    _draw_handle(canvas, dark, accent)
    canvas.ellipse(11.5, 4.5, 3.2, 3.2, _rgba(base))
    canvas.ellipse(11.0, 4.0, 2.2, 2.2, _rgba(light))
    canvas.ellipse(12.4, 5.4, 1.5, 1.5, _rgba(dark))


def _draw_hoe(canvas: Canvas, pal: list[RGB]) -> None:
    base, light, dark, accent = pal
    _draw_handle(canvas, dark, accent)
    canvas.line(7, 3, 13, 3, _rgba(light))
    canvas.line(7, 4, 13, 4, _rgba(base))
    canvas.line(13, 3, 13, 6, _rgba(base))
    canvas.line(12, 3, 12, 5, _rgba(dark))


def _draw_gem(canvas: Canvas, pal: list[RGB], rng: random.Random) -> None:
    base, light, dark, accent = pal
    rows = {4: (5, 11), 5: (3, 13), 6: (2, 14), 7: (1, 15), 8: (1, 15),
            9: (2, 14), 10: (3, 13), 11: (5, 11), 12: (6, 10)}
    for y, (x0, x1) in rows.items():
        for x in range(x0, x1 + 1):
            canvas.set(x, y, _rgba(base))
    # top highlight facet
    for y in range(4, 8):
        x0, x1 = rows[y]
        for x in range(x0, x0 + max(1, (x1 - x0) // 3)):
            canvas.set(x, y, _rgba(light))
    # bottom shade facet
    for y in range(9, 13):
        x0, x1 = rows[y]
        for x in range(x1 - max(1, (x1 - x0) // 3), x1 + 1):
            canvas.set(x, y, _rgba(dark))
    canvas.set(6, 5, (255, 255, 255, 230))
    canvas.set(7, 6, _rgba(accent))
    for _ in range(3):
        x, y = rng.randint(6, 10), rng.randint(7, 10)
        canvas.set(x, y, _rgba(accent))


def _draw_crystal(canvas: Canvas, pal: list[RGB], rng: random.Random) -> None:
    base, light, dark, accent = pal
    shards = [(4, 11, 7, 2, 2), (9, 12, 12, 4, 2), (12, 13, 14, 7, 1)]
    for x0, y0, x1, y1, width in shards:
        for i in range(y0 - y1 + 1):
            t = i / max(1, (y0 - y1))
            y = y0 - i
            x = int(round(x0 + (x1 - x0) * t))
            col = mix(base, light, 0.25 + 0.5 * t)
            canvas.set(x, y, _rgba(col))
            if width > 1:
                canvas.set(x - 1, y, _rgba(mix(base, dark, 0.35)))
            canvas.set(x + 1, y, _rgba(mix(base, dark, 0.55)))
        canvas.set(x1, y1, _rgba(light))
    for _ in range(4):
        canvas.set(rng.randint(3, 12), rng.randint(8, 13), _rgba(accent))


def _draw_ingot(canvas: Canvas, pal: list[RGB]) -> None:
    base, light, dark, accent = pal
    for y in range(6, 12):
        inset = 4 - (y - 6)
        for x in range(max(1, inset), min(15, 16 - inset)):
            col = mix(base, light, 0.55 if y <= 8 else 0.15)
            canvas.set(x, y, _rgba(col))
    canvas.line(3, 6, 11, 6, _rgba(light))
    canvas.line(2, 7, 4, 11, _rgba(light))
    canvas.line(4, 11, 13, 11, _rgba(dark))
    canvas.line(12, 7, 14, 10, _rgba(dark))
    canvas.set(5, 8, (255, 255, 255, 220))


def _draw_food(canvas: Canvas, pal: list[RGB], rng: random.Random) -> None:
    base, light, dark, accent = pal
    canvas.ellipse(8.0, 9.5, 5.0, 4.6, _rgba(base))
    canvas.ellipse(6.5, 8.0, 2.0, 1.6, _rgba(light))
    canvas.ellipse(10.2, 11.6, 2.2, 1.8, _rgba(dark))
    canvas.line(8, 5, 9, 3, _rgba(shade(accent, 0.6)))
    canvas.line(9, 3, 11, 2, _rgba(accent))
    canvas.set(10, 3, _rgba(shade(accent, 1.2)))
    for _ in range(5):
        x, y = rng.randint(5, 11), rng.randint(7, 12)
        if canvas.get(x, y)[3] > 0:
            canvas.set(x, y, _rgba(mix(base, light, 0.5)))


def _draw_block_texture(canvas: Canvas, pal: list[RGB], rng: random.Random) -> None:
    base, light, dark, accent = pal
    canvas.rect(0, 0, 16, 16, _rgba(base))
    # subtle 4x4 tile pattern
    for ty in range(0, 16, 4):
        for tx in range(0, 16, 4):
            variant = mix(base, light if (tx // 4 + ty // 4) % 2 == 0 else dark, 0.12)
            canvas.rect(tx, ty, 4, 4, _rgba(variant))
    for _ in range(26):
        x, y = rng.randint(0, 15), rng.randint(0, 15)
        canvas.set(x, y, _rgba(mix(base, dark if rng.random() < 0.5 else light, 0.35)))
    # border highlight / shadow
    for i in range(16):
        canvas.set(i, 0, _rgba(light))
        canvas.set(0, i, _rgba(light))
        canvas.set(i, 15, _rgba(dark))
        canvas.set(15, i, _rgba(dark))
    # a few crystal flecks using accent
    for _ in range(4):
        x, y = rng.randint(3, 11), rng.randint(3, 11)
        canvas.set(x, y, _rgba(accent))
        canvas.set(x + 1, y, _rgba(mix(accent, light, 0.5)))


def _draw_ore_texture(canvas: Canvas, pal: list[RGB], rng: random.Random) -> None:
    base, accent, light, dark = pal
    stone_light = shade(base, 1.18)
    stone_dark = shade(base, 0.72)
    canvas.rect(0, 0, 16, 16, _rgba(base))
    for _ in range(48):
        x, y = rng.randint(0, 15), rng.randint(0, 15)
        canvas.set(x, y, _rgba(mix(base, stone_light if rng.random() < 0.5 else stone_dark, 0.6)))
    # ore crystal clusters
    for _ in range(5):
        cx, cy = rng.randint(2, 13), rng.randint(2, 13)
        shape = [(0, 0), (1, 0), (0, 1), (1, 1), (-1, 0), (0, -1)]
        for dx, dy in shape:
            x, y = cx + dx, cy + dy
            if 0 <= x < 16 and 0 <= y < 16:
                canvas.set(x, y, _rgba(accent))
        canvas.set(cx, cy, _rgba(mix(accent, light, 0.65)))
        if cx + 1 < 16:
            canvas.set(cx + 1, cy + 1, _rgba(dark))
    # frame
    for i in range(16):
        canvas.set(i, 0, _rgba(mix(base, stone_light, 0.5)))
        canvas.set(i, 15, _rgba(mix(base, stone_dark, 0.5)))


def _draw_spawn_egg(canvas: Canvas, pal: list[RGB], rng: random.Random) -> None:
    base, accent, light, dark = pal
    # egg silhouette
    for y in range(2, 14):
        t = (y - 2) / 11.0
        rx = 3.4 + 1.6 * t - 0.5 * max(0.0, t - 0.6)
        cx = 8.0
        for x in range(16):
            nx = (x + 0.5 - cx) / rx
            ny = (y + 0.5 - 8.0) / 6.0
            if nx * nx + ny * ny <= 1.0:
                canvas.set(x, y, _rgba(base))
    for _ in range(10):
        x, y = rng.randint(4, 11), rng.randint(3, 12)
        if canvas.get(x, y)[3] > 0:
            canvas.set(x, y, _rgba(accent))
            if rng.random() < 0.5 and canvas.get(x + 1, y)[3] > 0:
                canvas.set(x + 1, y, _rgba(accent))
    for y in range(3, 8):
        for x in range(5, 8):
            if canvas.get(x, y)[3] > 0 and (x - 5) + (7 - y) < 4:
                canvas.set(x, y, _rgba(mix(base, light, 0.55)))
    for x, y in [(6, 12), (10, 12), (7, 13)]:
        canvas.set(x, y, _rgba(mix(base, dark, 0.55)))


def _draw_humanoid_skin(canvas: Canvas, pal: list[RGB], rng: random.Random) -> None:
    base, light, dark, accent = pal
    fill = _rgba(base)
    canvas.rect(0, 0, 64, 64, (0, 0, 0, 0))

    def region(x: int, y: int, w: int, h: int, col: RGBA) -> None:
        canvas.rect(x, y, w, h, col)

    # Head (UV 0,0): top, bottom, right, front, left, back
    region(8, 0, 8, 8, _rgba(mix(base, light, 0.5)))
    region(16, 0, 8, 8, _rgba(dark))
    region(0, 8, 8, 8, _rgba(mix(base, dark, 0.3)))
    region(8, 8, 8, 8, _rgba(mix(base, light, 0.25)))   # face
    region(16, 8, 8, 8, _rgba(mix(base, dark, 0.2)))
    region(24, 8, 8, 8, _rgba(base))
    # Face details on front of head (8..16, 8..16)
    for x, y in [(10, 11), (13, 11)]:
        canvas.set(x, y, _rgba(accent))
        canvas.set(x, y + 1, _rgba(shade(accent, 0.35)))
    for x in range(10, 14):
        canvas.set(x, 14, _rgba(dark))
    canvas.set(11, 13, _rgba(light))
    canvas.set(12, 13, _rgba(light))
    # crystal crest on top of head
    for i, x in enumerate(range(10, 14)):
        canvas.set(x, 3 + (i % 2), _rgba(accent))

    # Body (UV 16,16): top, bottom, right, front, left, back
    region(20, 16, 8, 4, _rgba(mix(base, light, 0.4)))
    region(28, 16, 8, 4, _rgba(dark))
    region(16, 20, 4, 12, _rgba(mix(base, dark, 0.25)))
    region(20, 20, 8, 12, _rgba(base))
    region(28, 20, 4, 12, _rgba(mix(base, dark, 0.15)))
    region(32, 20, 8, 12, _rgba(mix(base, dark, 0.3)))
    # crystal gem on chest front
    for x, y in [(23, 23), (24, 23), (22, 24), (23, 24), (24, 24), (25, 24), (23, 25), (24, 25), (23, 26), (24, 26)]:
        canvas.set(x, y, _rgba(accent))
    canvas.set(23, 23, _rgba(light))

    # Right arm (UV 40,16)
    region(44, 16, 4, 4, _rgba(mix(base, light, 0.3)))
    region(48, 16, 4, 4, _rgba(dark))
    region(40, 20, 4, 12, _rgba(mix(base, dark, 0.2)))
    region(44, 20, 4, 12, _rgba(base))
    region(48, 20, 4, 12, _rgba(mix(base, dark, 0.15)))
    region(52, 20, 4, 12, _rgba(mix(base, dark, 0.3)))
    region(44, 29, 4, 3, _rgba(accent))  # hand accent

    # Right leg (UV 0,16)
    region(4, 16, 4, 4, _rgba(mix(base, light, 0.25)))
    region(8, 16, 4, 4, _rgba(dark))
    region(0, 20, 4, 12, _rgba(mix(base, dark, 0.25)))
    region(4, 20, 4, 12, _rgba(mix(base, dark, 0.1)))
    region(8, 20, 4, 12, _rgba(dark))
    region(12, 20, 4, 12, _rgba(mix(base, dark, 0.35)))
    region(4, 29, 4, 3, _rgba(shade(dark, 0.7)))  # boot

    # Left leg (UV 16,48)
    region(20, 48, 4, 4, _rgba(mix(base, light, 0.25)))
    region(24, 48, 4, 4, _rgba(dark))
    region(16, 52, 4, 12, _rgba(mix(base, dark, 0.25)))
    region(20, 52, 4, 12, _rgba(mix(base, dark, 0.1)))
    region(24, 52, 4, 12, _rgba(dark))
    region(28, 52, 4, 12, _rgba(mix(base, dark, 0.35)))
    region(20, 61, 4, 3, _rgba(shade(dark, 0.7)))

    # Left arm (UV 32,48)
    region(36, 48, 4, 4, _rgba(mix(base, light, 0.3)))
    region(40, 48, 4, 4, _rgba(dark))
    region(32, 52, 4, 12, _rgba(mix(base, dark, 0.2)))
    region(36, 52, 4, 12, _rgba(base))
    region(40, 52, 4, 12, _rgba(mix(base, dark, 0.15)))
    region(44, 52, 4, 12, _rgba(mix(base, dark, 0.3)))
    region(36, 61, 4, 3, _rgba(accent))

    # light pixel noise inside painted regions
    for _ in range(40):
        x, y = rng.randint(0, 63), rng.randint(0, 63)
        px = canvas.get(x, y)
        if px[3] > 0:
            delta = 0.12 if rng.random() < 0.5 else 0.88
            canvas.set(x, y, _rgba(shade(px[:3], delta)))


def procedural_texture(style: str, palette: Sequence[str] | None = None, seed: int = 0) -> bytes:
    """Return PNG bytes for the requested style, deterministic for a given (style, palette, seed)."""
    rng = random.Random(seed)
    if style == "entity_humanoid":
        canvas = Canvas(64, 64)
        _draw_humanoid_skin(canvas, _palette(style, palette), rng)
        return canvas.to_bytes()
    canvas = Canvas(16, 16)
    pal = _palette(style, palette)
    if style == "sword":
        _draw_sword(canvas, pal)
    elif style == "pickaxe":
        _draw_pickaxe(canvas, pal)
    elif style == "axe":
        _draw_axe(canvas, pal)
    elif style == "shovel":
        _draw_shovel(canvas, pal)
    elif style == "hoe":
        _draw_hoe(canvas, pal)
    elif style in ("gem", "generic"):
        _draw_gem(canvas, pal, rng)
    elif style == "crystal":
        _draw_crystal(canvas, pal, rng)
    elif style == "ingot":
        _draw_ingot(canvas, pal)
    elif style == "food":
        _draw_food(canvas, pal, rng)
    elif style == "block":
        _draw_block_texture(canvas, pal, rng)
    elif style == "ore":
        _draw_ore_texture(canvas, pal, rng)
    elif style == "spawn_egg":
        _draw_spawn_egg(canvas, pal, rng)
    else:
        raise ValueError("unknown texture style: " + str(style))
    return canvas.to_bytes()
