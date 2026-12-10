"""200x200 drawing canvas and the Painter's drawing tools.

Coordinates: origin (0, 0) is the top-left corner, x grows to the right,
y grows downward, valid range 0..199. Colors are hex strings like "#1e90ff", or "#rrggbbaa" where the last two
digits set opacity (00 transparent .. ff opaque) and blend with what is below.
"""
import io
import os
import re

from PIL import Image, ImageDraw

SIZE = 200
_HEX = re.compile(r"^#[0-9a-fA-F]{6}([0-9a-fA-F]{2})?$")
_img = Image.new("RGB", (SIZE, SIZE), "white")


def reset() -> None:
    """Clear the canvas to white (used at run start and by tests)."""
    global _img
    _img = Image.new("RGB", (SIZE, SIZE), "white")


def image() -> Image.Image:
    return _img


def _clip(v) -> int:
    return max(0, min(SIZE - 1, int(v)))


def _error(msg: str) -> dict:
    return {"status": "error", "message": msg}


def _parse_color(color):
    """Return (color, None) or (None, error). Strips quotes models sometimes wrap around the value."""
    if isinstance(color, str):
        color = color.strip().strip("\"'").strip()
        if _HEX.match(color):
            return color, None
    return None, _error(
        f"Invalid color {color!r}: use '#rrggbb' like '#ff8800', "
        "or '#rrggbbaa' like '#ff880080' for a translucent color."
    )


def draw_rectangle(x1: int, y1: int, x2: int, y2: int, color: str) -> dict:
    """Fill an axis-aligned rectangle with corners (x1, y1) and (x2, y2), inclusive.

    Use for sky bands, sea, tower segments, stripes, windows.
    Args:
        x1, y1: one corner (0..199, origin top-left, y downward).
        x2, y2: the opposite corner.
        color: hex color like "#cc0000", or "#rrggbbaa" for opacity (e.g. "#ffff0080" = half-transparent yellow).
    """
    color, err = _parse_color(color)
    if err:
        return err
    try:
        xs, ys = sorted((float(x1), float(x2))), sorted((float(y1), float(y2)))
    except (TypeError, ValueError):
        return _error("Coordinates must be numbers.")
    if xs[1] < 0 or ys[1] < 0 or xs[0] > SIZE - 1 or ys[0] > SIZE - 1:
        return {"status": "ok", "note": "rectangle is fully off-canvas; nothing drawn"}
    ImageDraw.Draw(_img, "RGBA").rectangle(
        [_clip(xs[0]), _clip(ys[0]), _clip(xs[1]), _clip(ys[1])], fill=color
    )
    return {"status": "ok"}


def draw_ellipse(cx: int, cy: int, rx: int, ry: int, color: str) -> dict:
    """Fill an ellipse centred at (cx, cy) with horizontal radius rx and vertical radius ry.

    Use rx == ry for circles (lamp glow, moon, rocks, foam).
    Args:
        cx, cy: centre (0..199, origin top-left, y downward).
        rx, ry: radii in pixels, must be >= 1.
        color: hex color like "#ffee88", or "#rrggbbaa" for opacity (e.g. "#ffff0080" = half-transparent yellow).
    """
    color, err = _parse_color(color)
    if err:
        return err
    try:
        cx, cy, rx, ry = float(cx), float(cy), float(rx), float(ry)
    except (TypeError, ValueError):
        return _error("Coordinates must be numbers.")
    if rx < 1 or ry < 1:
        return _error("Radii rx and ry must be >= 1.")
    # Pillow clips drawing to the image, so off-canvas parts are simply dropped.
    ImageDraw.Draw(_img, "RGBA").ellipse([cx - rx, cy - ry, cx + rx, cy + ry], fill=color)
    return {"status": "ok"}


def draw_line(x1: int, y1: int, x2: int, y2: int, width: int, color: str) -> dict:
    """Draw a straight line from (x1, y1) to (x2, y2) with the given thickness.

    Use for wave crests, horizon, railings, light rays, outlines.
    Args:
        x1, y1, x2, y2: end points (0..199, origin top-left, y downward).
        width: thickness in pixels, must be >= 1 (try 2-6).
        color: hex color like "#ffffff", or "#rrggbbaa" for opacity (e.g. "#ffff0080" = half-transparent yellow).
    """
    color, err = _parse_color(color)
    if err:
        return err
    try:
        pts = [float(x1), float(y1), float(x2), float(y2)]
        width = int(width)
    except (TypeError, ValueError):
        return _error("Coordinates and width must be numbers.")
    if width < 1:
        return _error("width must be >= 1.")
    ImageDraw.Draw(_img, "RGBA").line(pts, fill=color, width=width)
    return {"status": "ok"}


def draw_polygon(points: list[list[int]], color: str) -> dict:
    """Fill a polygon given as a list of [x, y] vertices, e.g. [[90,40],[110,40],[115,150],[85,150]].

    Use for the tapered tower, roof/lantern cap, the light beam triangle, rocks, mountains.
    Args:
        points: at least 3 [x, y] pairs (0..199, origin top-left, y downward).
        color: hex color like "#fff2a8", or "#rrggbbaa" for opacity (e.g. "#ffff0080" = half-transparent yellow).
    """
    color, err = _parse_color(color)
    if err:
        return err
    try:
        pts = [(float(p[0]), float(p[1])) for p in points]
    except (TypeError, ValueError, IndexError, KeyError):
        return _error("points must be a list of [x, y] number pairs.")
    if len(pts) < 3:
        return _error("A polygon needs at least 3 points.")
    ImageDraw.Draw(_img, "RGBA").polygon(pts, fill=color)
    return {"status": "ok"}


TOOLS = [draw_rectangle, draw_ellipse, draw_line, draw_polygon]


def png_bytes() -> bytes:
    buf = io.BytesIO()
    _img.save(buf, format="PNG")
    return buf.getvalue()


def save_round(n: int, out_dir: str) -> str:
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, f"round_{n:03d}.png")
    _img.save(path, format="PNG")
    return path
