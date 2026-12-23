"""The recovery screens' pictures (plan.md M28, step 4), as in docs/hub-coros-mockup.html:
R1 a ring of light from ember to green as far as the sleep score, R2 the night's stages as
layers of light with HRV as a faint line above, R3 the nights' HRV as stars on a glass band.
The nights are read from the store; the words and their places are in app/desk_recovery.py.
"""

from __future__ import annotations

import math
import random
from datetime import date, datetime
from typing import Any

from PIL import Image, ImageChops, ImageDraw

from . import paint
from .desk_recovery import MIN_POINTS, nights_of_hrv
from .paint import SIZE, SS, Colour, hex_colour, mix
from .sources import coros_sleep

RING = (360, 304, 178)  # centre and radius
CHART = (36, 684)       # R2's and R3's left and right edge
LANES = {"awake": 296, "rem": 366, "light": 438, "deep": 510}  # R2: each stage's height
LAYERS: dict[str, Colour] = {"awake": (255, 208, 138), "rem": (176, 124, 255),
                             "light": (90, 108, 216), "deep": (61, 123, 255)}
HRV_LINE = (232, 274)
RANGE = (300, 630)      # R3's top and bottom
GREEN, AMBER, BLUE = hex_colour("9ff0c4"), hex_colour("ffb547"), hex_colour("8fb8ff")
WHITE: Colour = (255, 255, 255)


def inputs(screen: dict[str, Any], local: datetime) -> dict[str, Any] | None:
    if not screen.get("present"):
        return None
    return {"day": screen["day"], "of": screen["of"]}


def _ground(colour: Colour, x: float, y: float, seed: int, stars: int) -> Image.Image:
    """The dark all three share: a wide glow in the screen's colour and small stars."""
    base = Image.new("RGB", (SIZE, SIZE), (0, 0, 0))
    paint.glow(base, x, y, 500, colour, 0.5, power=1.7)
    rng = random.Random(seed)
    layer, draw = paint.shapes()
    for _ in range(stars):
        paint.disc(draw, rng.uniform(0, SIZE), rng.uniform(0, SIZE), rng.uniform(0.5, 1.4),
                   (235, 238, 255, rng.randrange(30, 120)))
    return paint.lay(base, layer)


def _light(base: Image.Image, layer: Image.Image, *radii: float) -> Image.Image:
    """The shapes as light: their glow screened on, then the shapes in their own colour."""
    lit = Image.alpha_composite(Image.new("RGBA", layer.size, (0, 0, 0, 255)), layer)
    lit = lit.convert("RGB").resize(base.size, Image.Resampling.LANCZOS)
    for radius in radii:
        base = ImageChops.screen(base, paint.soften(lit, radius))
    return paint.lay(base, layer)


def ember(t: float) -> Colour:
    """From ember through amber to green and nearly white, 0 to 1."""
    stops = [(0.0, "8c1f3f"), (0.35, "ffb547"), (0.7, "3fb97f"), (1.0, "c9ffe1")]
    for (a, first), (b, second) in zip(stops, stops[1:], strict=False):
        if t <= b:
            return mix(hex_colour(first), hex_colour(second), (t - a) / (b - a))
    return hex_colour(stops[-1][1])


def _curve(points: list[tuple[float, float]], steps: int = 10) -> list[tuple[float, float]]:
    """A smooth line through the points (Catmull-Rom)."""
    if len(points) < 3:
        return points
    padded = [points[0], *points, points[-1]]
    out = []
    for p0, p1, p2, p3 in zip(padded, padded[1:], padded[2:], padded[3:], strict=False):
        for i in range(steps):
            t = i / steps
            out.append(tuple(
                0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t ** 2
                       + (3 * b - a - 3 * c + d) * t ** 3)
                for a, b, c, d in zip(p0, p1, p2, p3, strict=True)))
    return [*out, points[-1]]


def _line(draw: ImageDraw.ImageDraw, points: list[tuple[float, float]],
          fill: tuple[int, ...], width: float) -> None:
    draw.line([(x * SS, y * SS) for x, y in points], fill=fill, width=round(width * SS),
              joint="curve")


def _night(store: Any, day: str) -> dict[str, Any] | None:
    return next((n for n in coros_sleep.nights(store, date.fromisoformat(day))
                 if n["day"] == day), None)


def paint_recovery(data: dict[str, Any], store: Any) -> Image.Image | None:
    night = _night(store, data["day"])
    if night is None or not night["score"]:
        return None
    share = max(0.0, min(1.0, night["score"] / 100))
    cx, cy, r = RING
    base = _ground(mix(ember(share), (10, 40, 30), 0.55), cx, cy, 3, 70)
    layer, draw = paint.shapes()
    draw.ellipse(((cx - r - 9) * SS, (cy - r - 9) * SS, (cx + r + 9) * SS, (cy + r + 9) * SS),
                 outline=(255, 255, 255, 20), width=18 * SS)
    base = paint.lay(base, layer)
    layer, draw = paint.shapes()
    steps = max(1, round(720 * share))
    for i in range(steps + 1):  # discs along the ring: round ends and a smooth change of colour
        t = share * i / steps
        a = -math.pi / 2 + 2 * math.pi * t
        paint.disc(draw, cx + r * math.cos(a), cy + r * math.sin(a), 9, (*ember(t), 255))
    base = _light(base, layer, 26, 9)
    a = -math.pi / 2 + 2 * math.pi * share
    ex, ey = cx + r * math.cos(a), cy + r * math.sin(a)
    paint.glow(base, ex, ey, 54, (216, 255, 233), 0.8)
    layer, draw = paint.shapes()
    paint.disc(draw, ex, ey, 9, (240, 255, 246, 255))
    return paint.grain(paint.lay(base, layer), 61, 3)


def paint_slept(data: dict[str, Any], store: Any) -> Image.Image | None:
    night = _night(store, data["day"])
    if night is None or not night["stages"]:
        return None
    base = _ground((42, 31, 107), 340, 400, 9, 110)
    left, right = CHART
    total = sum(s["minutes"] for s in night["stages"])
    scale = (right - left) / total
    for lane in ("rem", "light", "deep"):
        layer, draw = paint.shapes()
        _line(draw, [(left, LANES[lane]), (right, LANES[lane])], (*LAYERS[lane], 26), 1)
        base = paint.lay(base, layer)
    # A faint step from each stage to the next, so the pieces read as one night.
    layer, draw = paint.shapes()
    at, before = 0, None
    for s in night["stages"]:
        lane, x = LANES.get(s["stage"]), left + at * scale
        if lane and before:
            _line(draw, [(x, before), (x, lane)], (190, 180, 255, 60), 1.5)
        at, before = at + s["minutes"], lane
    base = paint.lay(base, layer)
    layer, draw = paint.shapes()
    sparks, at = [], 0
    for s in night["stages"]:
        x1, x2 = left + at * scale, left + (at + s["minutes"]) * scale
        at += s["minutes"]
        lane = LANES.get(s["stage"])
        if lane is None:
            continue  # the watch off, or unclear: a gap
        if s["stage"] == "awake":
            sparks.append(((x1 + x2) / 2, lane))
            _line(draw, [(x1, lane), (max(x2, x1 + 2), lane)], (*LAYERS["awake"], 220), 4)
            continue
        half = 22 if s["stage"] == "deep" else 17
        x2 = max(x2 - 1, x1 + 3)
        draw.rounded_rectangle((x1 * SS, (lane - half) * SS, x2 * SS, (lane + half) * SS),
                               radius=min(8, (x2 - x1) / 2) * SS,
                               fill=(*LAYERS[s["stage"]], 255 if s["stage"] == "deep" else 225))
    base = _light(base, layer, 18, 6)
    for x, y in sparks:
        paint.glow(base, x, y, 18, (255, 244, 220), 0.7)
    points = night["hrv_points"]
    if len(points) >= MIN_POINTS:
        # Each point with its neighbours: single readings jump by tens of ms.
        values = [sum(v for _, v in points[max(0, i - 2):i + 3])
                  / len(points[max(0, i - 2):i + 3]) for i in range(len(points))]
        low, high = min(values), max(values)
        top, bottom = HRV_LINE
        line = [(left + m * scale, bottom - (v - low) / max(high - low, 1) * (bottom - top))
                for (m, _), v in zip(points, values, strict=True) if m <= total]
        layer, draw = paint.shapes()
        _line(draw, _curve(line), (*GREEN, 150), 2)
        base = _light(base, layer, 5)
    return paint.grain(base, 67, 3)


def paint_hrv(data: dict[str, Any], store: Any) -> Image.Image | None:
    today = date.fromisoformat(data["day"])
    span, nights = nights_of_hrv(store, today)
    if not nights:
        return None
    base = _ground((22, 80, 58), 260, 420, 21, 90)
    left, right = CHART
    top, bottom = RANGE
    low, high = nights[-1]["hrv_low"], nights[-1]["hrv_high"]
    seen = [n["hrv_ms"] for n in nights] + [v for v in (low, high) if v is not None]
    least, most = min(seen) - 4, max(seen) + 4

    def y(ms: float) -> float:
        return bottom - (ms - least) / (most - least) * (bottom - top)

    def x(day: str) -> float:
        back = (today - date.fromisoformat(day)).days
        return right - 24 - back / (span - 1) * (right - left - 48)

    if low is not None and high is not None:
        box = (left, y(high), right, y(low))
        glass = Image.new("L", (SIZE, SIZE), 0)
        ImageDraw.Draw(glass).rounded_rectangle(box, radius=18, fill=255)
        shine = paint.vertical(SIZE, [(0, (14,) * 3), (box[1] / SIZE, (14,) * 3),
                                      ((box[1] + box[3]) / 2 / SIZE, (44,) * 3),
                                      (box[3] / SIZE, (14,) * 3), (1, (14,) * 3)]).convert("L")
        base = paint.tint(base, ImageChops.multiply(glass, shine), GREEN)
        layer, draw = paint.shapes()
        draw.rounded_rectangle(tuple(v * SS for v in box), radius=18 * SS,
                               outline=(*GREEN, 70), width=SS)
        base = paint.lay(base, layer)
    stars = [(x(n["day"]), y(n["hrv_ms"]), n["hrv_ms"]) for n in nights]
    layer, draw = paint.shapes()
    _line(draw, _curve([(sx, sy) for sx, sy, _ in stars]), (255, 255, 255, 60), 2)
    base = paint.lay(base, layer)
    layer, draw = paint.shapes()
    for i, (sx, sy, ms) in enumerate(stars):
        last = i == len(stars) - 1
        colour = (AMBER if low is not None and ms < low
                  else BLUE if high is not None and ms > high else GREEN)
        paint.glow(base, sx, sy, 60 if last else 22, colour, 0.75 if last else 0.4)
        paint.disc(draw, sx, sy, 10 if last else 5, (*(WHITE if last else colour), 255))
    return paint.grain(paint.lay(base, layer), 71, 3)
