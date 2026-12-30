"""Looks at one picture and says which object lies in it: colour, shape, and how sure it is.

This is image processing: fixed rules in numpy, the same answer every time. It is not AI. No trained model exists here, because there is
no set of real photos to train or test one with. It also opens no camera: a picture comes in, an answer goes out.
Needs only numpy and Pillow. A copy of this file travels with the Microfactory's PC program, so it imports nothing from Dagsmith.
"""
import io
import statistics
import time
import warnings
from colorsys import rgb_to_hsv
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageOps

WIDTH, HEIGHT = 640, 480
MAX_BYTES, MAX_PIXELS, MIN_SIDE = 10_000_000, 40_000_000, 100
FORMATS = ("PNG", "JPEG", "BMP", "WEBP")
SURE = 0.7  # the same limit as the controller: below this nothing gets a name
COLORS, SHAPES = ("red", "green", "blue"), ("disc", "square", "triangle")
CATEGORIES = (*COLORS, "unknown", "several", "none", "failed")

# Design values, chosen by hand on the tuning set below. Lengths are pixels of the half size picture that the rules work on.
HUES = {"red": (345, 372), "green": (100, 160), "blue": (214, 245)}  # degrees. 372 is 12 on the next turn
NAMES = ((12, "red"), (45, "orange"), (70, "yellow"), (100, "yellow green"), (160, "green"), (195, "blue green"), (214, "sky blue"), (245, "blue"), (290, "purple"), (345, "pink"), (361, "red"))
MIN_AREA = 400  # half a percent of the picture
DARK, BRIGHT, NO_LIGHT = 18, 235, 12  # brightness of the belt, and of the brightest spot when a lens is covered
SHARP = 0.12  # the steepest step at an edge, as a share of the whole step. A blur of 7 pixels falls under it


class BadPicture(ValueError):
    """A file that is no picture this program accepts. The text says why."""


def load(data: bytes) -> np.ndarray:
    """A picture file as 480 rows of 640 pixels. Size and format are checked before anything is unpacked."""
    if len(data) > MAX_BYTES:
        raise BadPicture(f"The picture is larger than {MAX_BYTES // 1_000_000} MB")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", Image.DecompressionBombWarning)  # the limit below is stricter
            image = Image.open(io.BytesIO(data), formats=FORMATS)
        if image.width * image.height > MAX_PIXELS:
            raise BadPicture(f"The picture has more than {MAX_PIXELS // 1_000_000} million pixels")
        if min(image.size) < MIN_SIDE:
            raise BadPicture(f"The picture is too small. Each side needs {MIN_SIDE} pixels or more")
        image = ImageOps.exif_transpose(image).convert("RGB")  # phones store a turned picture and a note about it
        return np.asarray(ImageOps.fit(image, (WIDTH, HEIGHT)))  # keeps the middle, so nothing is stretched
    except BadPicture:
        raise
    except Image.DecompressionBombError as e:
        raise BadPicture(f"The picture has more than {MAX_PIXELS // 1_000_000} million pixels") from e
    except Exception as e:  # Pillow raises many kinds for a damaged file
        raise BadPicture("This is not a complete PNG, JPEG, BMP or WebP picture") from e


# --- finding the object ---

def _belt(p: np.ndarray) -> tuple[np.ndarray, float, np.ndarray]:
    """The empty belt behind the object, its noise and its plain colour. Light that falls off to one side is a tilted plane, fitted to the border."""
    h, w, _ = p.shape
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    x, y = x / w - 0.5, y / h - 0.5
    edge = np.zeros((h, w), bool)
    edge[:12], edge[-12:], edge[:, :12], edge[:, -12:] = True, True, True, True
    points = np.column_stack([np.ones(edge.sum(), np.float32), x[edge], y[edge]])
    colors = p[edge]
    middle = np.median(colors, axis=0)
    keep = np.abs(colors - middle).sum(1) < 60  # leaves out what sticks into the picture
    if keep.mean() > 0.3:
        fit = np.linalg.lstsq(points[keep], colors[keep], rcond=None)[0]
        belt = fit[0] + x[..., None] * fit[1] + y[..., None] * fit[2]
        noise = float(np.median(np.abs(colors[keep] - points[keep] @ fit)) * 1.48)
    else:
        belt, noise = np.broadcast_to(middle, p.shape), 10.0
    return np.maximum(belt, 1).astype(np.float32), noise, middle


def _neighbours(mask: np.ndarray) -> np.ndarray:
    """How many of the 9 pixels around each one are set."""
    m = np.pad(mask.astype(np.uint8), 1)
    rows = m[:-2] + m[1:-1] + m[2:]
    return rows[:, :-2] + rows[:, 1:-1] + rows[:, 2:]


def _parts(mask: np.ndarray) -> list[np.ndarray]:
    """Connected areas as masks, the largest first. Works on runs of set pixels in each row, so it needs few steps."""
    d = np.diff(np.pad(mask, ((0, 0), (1, 1))).astype(np.int8), axis=1)
    rows, starts = np.nonzero(d == 1)
    ends = np.nonzero(d == -1)[1]
    parent = list(range(len(rows)))

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    first = np.searchsorted(rows, np.arange(mask.shape[0] + 1)).tolist()
    s, e = starts.tolist(), ends.tolist()
    for y in range(1, mask.shape[0]):
        i, j = first[y - 1], first[y]
        while i < first[y] and j < first[y + 1]:
            if s[i] < e[j] and s[j] < e[i]:
                parent[root(j)] = root(i)
            if e[i] < e[j]:
                i += 1
            else:
                j += 1
    groups = {}
    for i in range(len(rows)):
        groups.setdefault(root(i), []).append(i)
    sized = sorted(((sum(e[i] - s[i] for i in g), g) for g in groups.values()), key=lambda t: -t[0])
    out = []
    for area, group in sized:
        if area < MIN_AREA:
            break
        part = np.zeros(mask.shape, bool)
        for i in group:
            part[rows[i], s[i]:e[i]] = True
        out.append(part)
    return out


def _filled(m: np.ndarray) -> np.ndarray:
    """Closes holes such as a bright spot: a pixel counts when it lies between the ends of its row and of its column."""
    def between(a, axis):
        ahead = np.maximum.accumulate(a, axis)
        return ahead & np.flip(np.maximum.accumulate(np.flip(a, axis), axis), axis)
    return m | between(m, 0) & between(m, 1)


def _hull(m: np.ndarray) -> np.ndarray:
    """The rubber band around a mask, as corner points."""
    rows = np.nonzero(m.any(1))[0]
    left, right = m[rows].argmax(1), m.shape[1] - m[rows, ::-1].argmax(1)
    points = sorted({(int(x), int(y) + d) for x0, x1, y in zip(left, right, rows) for x in (x0, x1) for d in (0, 1)})

    def half(points):
        out = []
        for p in points:
            while len(out) > 1 and (out[-1][0] - out[-2][0]) * (p[1] - out[-2][1]) <= (out[-1][1] - out[-2][1]) * (p[0] - out[-2][0]):
                out.pop()
            out.append(p)
        return out[:-1]
    return np.array(half(points) + half(points[::-1]), float)


def _corners(hull: np.ndarray, slack: float) -> int:
    """How many points are left when every bend smaller than `slack` is made straight."""
    def split(points):
        a, b = points[0], points[-1]
        along = b - a
        off = np.abs(along[0] * (points[:, 1] - a[1]) - along[1] * (points[:, 0] - a[0])) / max(np.hypot(*along), 1e-9)
        k = int(off.argmax())
        return split(points[:k + 1]) + split(points[k:]) if off[k] > slack else 1
    far = int(np.hypot(*(hull - hull[0]).T).argmax())
    far2 = int(np.hypot(*(hull - hull[far]).T).argmax())  # two points far apart are true corners, so the start adds none
    ring = np.roll(hull, -far, axis=0)
    k = (far2 - far) % len(hull)
    return split(ring[:k + 1]) + split(np.vstack([ring[k:], ring[:1]]))


# share of the tightest box around it, roundness (4 pi area / outline squared), corners
IDEAL = {"disc": (0.785, 1.0), "square": (1.0, 0.785), "triangle": (0.5, 0.605)}


def _shape(hull: np.ndarray, area: float) -> tuple[str, float, str]:
    """Measures that stay the same when the object is turned."""
    step = np.roll(hull, -1, 0) - hull
    length = np.hypot(*step.T)
    full = abs(np.sum(hull[:, 0] * np.roll(hull[:, 1], -1) - np.roll(hull[:, 0], -1) * hull[:, 1])) / 2
    solid = area / full
    unit = step / length[:, None]
    along = hull @ unit.T
    across = hull @ np.column_stack([-unit[:, 1], unit[:, 0]]).T
    boxes = np.column_stack([np.ptp(along, 0), np.ptp(across, 0)])
    box = boxes[boxes.prod(1).argmin()]
    fill, ratio, circle = full / box.prod(), box.min() / box.max(), 4 * np.pi * full / length.sum() ** 2
    corners = _corners(hull, 0.07 * np.sqrt(full))
    facts = f"it fills {fill:.0%} of the tightest box around it, is {circle:.0%} round and has {corners if corners < 6 else 'no clear'} corners"
    if solid < 0.93:
        return "unknown", round(float(max(0, solid - 0.4)), 2), f"The outline has a dent, only {solid:.0%} of it is filled"
    gap = {name: float(np.hypot(fill - f, circle - c)) for name, (f, c) in IDEAL.items()}
    best = min(gap, key=gap.get)
    # 0.09 away from the ideal is the last place where a name is still allowed
    sure = 1 - (1 - SURE) * gap[best] / 0.09
    right = {"disc": corners >= 6 and ratio > 0.9, "square": corners == 4 and ratio > 0.87, "triangle": corners == 3}[best]
    sure = round(float(max(0.0, min(1.0, sure if right else min(sure, SURE - 0.1)))), 2)
    return best if sure >= SURE else "unknown", sure, ("The outline: " if sure >= SURE else "The outline fits no known shape: ") + facts


# --- colour ---

def _color(inside: np.ndarray, belt: np.ndarray) -> tuple[str, float, str]:
    """`inside` are the object's pixels without its edge. The belt counts as grey, so coloured light is taken out first."""
    gain = belt.mean() / np.maximum(belt, 1)
    if gain.min() < 0.6 or gain.max() > 1.7:
        return "unknown", 0.0, "The light or the belt has a strong colour, so no colour can be trusted"
    burnt = float((np.sort(inside, 1)[:, 1] >= 250).mean())  # one full channel bends a hue a little, two make it a lie
    pixels = inside * gain
    typical = np.median(pixels, axis=0)
    hue, strong, value = rgb_to_hsv(*(np.minimum(typical / max(255, typical.max()), 1)))
    hue *= 360
    if strong < 0.25:
        return "unknown", round(float(strong), 2), f"It is {'white' if value > 0.6 else 'black' if value < 0.12 else 'grey'} or too pale to name"
    name = next(n for limit, n in NAMES if hue < limit)
    best = min(HUES, key=lambda c: abs((hue - sum(HUES[c]) / 2 + 180) % 360 - 180))
    low, high = HUES[best]
    margin = (high - low) / 2 - abs((hue - (low + high) / 2 + 180) % 360 - 180)  # degrees to the nearest border of this colour, negative outside
    # Each pixel votes. A pixel is of this colour when its own hue is, with 10 degrees for noise.
    top, bottom = pixels.max(1), pixels.min(1)
    c = np.maximum(top - bottom, 1e-6)
    r, g, b = pixels.T
    hues = np.where(top == r, (g - b) / c % 6, np.where(top == g, (b - r) / c + 2, (r - g) / c + 4)) * 60
    off = np.abs((hues - (low + high) / 2 + 180) % 360 - 180)
    share = float(((off < (high - low) / 2 + 10) & (c / np.maximum(top, 1) > 0.2)).mean())
    # Three measured margins. Each gives exactly SURE at its limit, and the weakest one decides.
    sure = min(share, SURE + (1 - SURE) * margin / 10, SURE + (1 - SURE) * (strong - 0.4) / 0.2, 1 - 0.3 * burnt / 0.5)
    sure = round(float(max(0.0, min(1.0, sure))), 2)
    if sure >= SURE:
        return best, sure, f"{share:.0%} of it is {best}, at {hue:.0f} degrees on the colour circle"
    why = (f"It looks {name}, and there is no bin for that" if name not in COLORS else f"Only {share:.0%} of it is {best}" if share < SURE
           else f"It could be {best}, but the colour is too {'pale' if strong < 0.4 else 'close to another one'}" if burnt < 0.5 else "The light burns out its colour")
    return "unknown", sure, why


# --- the answer ---

def _answer(category: str, why: str, problem: str = "", **more) -> dict:
    return {"category": category, "shape": "unknown", "confidence": 0.0, "shape_confidence": 0.0, "box": None, "centre": None, "area": 0, "outline": [], "why": why, "problem": problem} | more


def failed(problem: str, why: str) -> dict:
    """No usable picture. `problem` is one word for programs, `why` is for people."""
    return _answer("failed", why, problem, ms=0.0)


def look(picture: np.ndarray, before: np.ndarray | None = None) -> dict:
    """What lies in this picture. Give the picture before it as well when both come from a live camera, so a frozen one is noticed."""
    began = time.perf_counter()
    answer = _look(picture, before)
    return answer | {"ms": round((time.perf_counter() - began) * 1000, 1)}


def _look(picture: np.ndarray, before: np.ndarray | None) -> dict:
    if picture.shape != (HEIGHT, WIDTH, 3) or picture.dtype != np.uint8:
        raise BadPicture(f"The rules need {WIDTH} x {HEIGHT} pixels in colour")
    grey = picture[::4, ::4].mean(2)
    if np.percentile(grey, 99.5) < NO_LIGHT:
        return _answer("failed", "The picture is black. The lens is covered or there is no light at all", "blank")
    if before is not None and np.array_equal(picture, before):  # two real frames never have the same noise
        return _answer("failed", "Two pictures in a row are the same in every pixel, so the camera is frozen", "frozen")
    if (picture[::2, ::2].min(2) >= 253).mean() > 0.5:
        return _answer("failed", "Too bright. Most of the picture is burnt out", "bright")
    if np.ptp(picture[::2, ::2], axis=(0, 1)).max() <= 2:
        return _answer("failed", "Every pixel has the same colour, so this is no real picture", "blank")
    small = sum(picture[y::2, x::2].astype(np.float32) for y in (0, 1) for x in (0, 1)) / 4
    belt, noise, plain = _belt(small)
    if plain.mean() < DARK:
        return _answer("failed", f"Too dark. The belt has a brightness of {plain.mean():.0f} and needs {DARK}", "dark")
    if plain.mean() > BRIGHT:
        return _answer("failed", f"Too bright. The belt has a brightness of {plain.mean():.0f}, and {BRIGHT} is the limit", "bright")
    # A shadow is the belt with less light: the same colour, darker. So it is not an object.
    size = (belt * belt).sum(2)
    k = (small * belt).sum(2) / size
    odd = np.sqrt(((small - k[..., None] * belt) ** 2).sum(2))
    lift = (k - 1) * np.sqrt(size)
    limit = max(24.0, 5 * noise)
    away = np.sqrt(((small - belt) ** 2).sum(2))
    mask = _neighbours((odd > limit) | (lift > 1.5 * limit) | ((k < 0.35) & (lift < -1.5 * limit))) >= 5
    parts = _parts(mask)
    whole = [p for p in parts if not (p[:2].any() or p[-2:].any() or p[:, :2].any() or p[:, -2:].any())]
    if not whole:
        if parts:
            return _answer("unknown", "Something reaches over the edge of the picture, so it was not judged", "edge")
        return _answer("none", "No object in the picture")
    if len(whole) > 1:
        ys, xs = np.nonzero(np.logical_or.reduce(whole))
        return _answer("several", f"{len(whole)} objects are in the picture. Only one at a time can be sorted", "several", box=[int(xs.min()) * 2, int(ys.min()) * 2, int(np.ptp(xs) + 1) * 2, int(np.ptp(ys) + 1) * 2])
    m = _filled(whole[0])
    ys, xs = np.nonzero(m)
    area = len(ys)
    hull = _hull(m)
    found = {"box": [int(xs.min()) * 2, int(ys.min()) * 2, int(np.ptp(xs) + 1) * 2, int(np.ptp(ys) + 1) * 2], "centre": [round(float(xs.mean()) * 2 + 1), round(float(ys.mean()) * 2 + 1)],
             "area": area * 4, "outline": (hull[:: max(1, len(hull) // 40)] * 2).astype(int).tolist()}
    core = m
    for _ in range(4):
        core = _neighbours(core) == 9
    if core.sum() < 60:
        return _answer("unknown", "The object is too thin to judge its colour", **found)
    # How steep the edge is, measured where the object ends.
    near = np.s_[max(0, ys.min() - 6):ys.max() + 7, max(0, xs.min() - 6):xs.max() + 7]
    rim = (m & (_neighbours(m) < 9))[near]
    soft = np.pad(away[near], 1, "edge")  # a small average first, or noise looks like a sharp edge
    soft = sum(soft[1 + j:soft.shape[0] - 1 + j, 1 + i:soft.shape[1] - 1 + i] for j in (-1, 0, 1) for i in (-1, 0, 1)) / 9
    steep = np.hypot(*np.gradient(soft))
    steep = np.maximum.reduce([np.roll(steep, s, a) for a in (0, 1) for s in (-3, -2, -1, 0, 1, 2, 3)])
    sharp = float(np.median(steep[rim])) / max(float(np.median(away[core])), 1)
    if sharp < SHARP:
        return _answer("failed", "The picture is blurred. Check the focus, and that the belt stands still", "blur", **found)
    color, sure, why = _color(small[core], np.median(belt[m], axis=0))
    shape, shape_sure, shape_why = _shape(hull, area)
    if color in COLORS and shape_why.startswith("The outline has a dent"):  # two that touch, or a broken one
        color, sure, why = "unknown", min(sure, SURE - 0.1), "The outline is not one simple object. Two may touch each other"
    return _answer(color, f"{why}. {shape_why}", shape=shape, confidence=sure, shape_confidence=shape_sure, **found)


# --- the test pictures: drawn pictures, not photographs ---

PAINT = {"red": (200, 45, 45), "green": (50, 170, 70), "blue": (50, 80, 200)}
OTHER = {"yellow": (210, 190, 50), "white": (210, 210, 210), "purple": (130, 60, 170), "orange": (225, 120, 35), "teal": (40, 150, 145), "grey": (130, 130, 130), "pink": (225, 120, 170),
         "vermilion": (225, 95, 40), "lime": (140, 200, 60), "sky": (80, 165, 215), "violet": (100, 70, 195), "brown": (120, 75, 45)}  # the second line lies close to red, green and blue
TUNING, HELD_OUT = 1, 20261230  # the rules above were tuned on the first set only
KINDS = ("plain", "shiny", "dirty belt", "shadow", "uneven light", "coloured light", "slightly blurred", "noisy", "another shape", "another colour", "another colour", "several", "touching", "empty",
         "dirty and empty", "dark", "too bright", "blurred", "at the edge", "covered")


def _paint_object(draw: ImageDraw.ImageDraw, color: tuple, shape: str, x: float, y: float, r: float, turn: float) -> None:
    if shape == "disc":
        draw.ellipse([x - r, y - r, x + r, y + r], fill=color)
        return
    if shape == "bar":
        a, b = np.array([np.cos(turn), np.sin(turn)]) * r * 1.3, np.array([-np.sin(turn), np.cos(turn)]) * r * 0.65
        draw.polygon([(x + s * a[0] + t * b[0], y + s * a[1] + t * b[1]) for s, t in ((1, 1), (1, -1), (-1, -1), (-1, 1))], fill=color)
        return
    n = {"square": 4, "triangle": 3, "hexagon": 6}[shape]
    size = r * (1.25 if n == 4 else 1.3)
    draw.polygon([(x + size * np.cos(turn + 2 * np.pi * i / n), y + size * np.sin(turn + 2 * np.pi * i / n)) for i in range(n)], fill=color)


def drawn(n: int, seed: int = TUNING) -> tuple[np.ndarray, dict]:
    """Drawn picture number n of a set, and what is really in it. The same numbers always give the same picture."""
    rng = np.random.default_rng([seed, n])
    kind = KINDS[n % len(KINDS)]
    pick = lambda names: names[int(rng.integers(len(names)))]
    truth = {"n": n, "kind": kind, "category": "none", "shape": "unknown", "color": ""}
    grey = rng.uniform(38, 85)
    belt = tuple(int(grey + d) for d in rng.uniform(-3, 3, 3))
    image = Image.new("RGB", (WIDTH, HEIGHT), belt)
    draw = ImageDraw.Draw(image)
    r, x, y, turn = rng.uniform(55, 120), WIDTH / 2 + rng.uniform(-70, 70), HEIGHT / 2 + rng.uniform(-45, 45), rng.uniform(0, 2 * np.pi)
    if kind == "at the edge":
        x = rng.uniform(-0.3, 0.3) * r + (0 if rng.random() < 0.5 else WIDTH)
    shape = pick(("hexagon", "bar")) if kind == "another shape" else pick(SHAPES)
    name = pick(tuple(OTHER)) if kind == "another colour" else pick(COLORS)
    vary = lambda name: tuple(int(np.clip(c * rng.uniform(0.94, 1.06), 0, 255)) for c in (PAINT | OTHER)[name])
    if kind.startswith("dirty"):
        for _ in range(12):
            a, b, c, d = rng.uniform((0, 0, -60, -60), (WIDTH, HEIGHT, 60, 60))
            draw.line([a, b, a + c, b + d], fill=tuple(int(c * rng.uniform(0.5, 1.8)) for c in belt), width=int(rng.integers(1, 4)))
            a, b, c = rng.uniform((0, 0, 1), (WIDTH, HEIGHT, 6))
            draw.ellipse([a - c, b - c, a + c, b + c], fill=vary(pick(tuple(OTHER))))
    if kind == "shadow":
        dark = tuple(int(c * rng.uniform(0.45, 0.7)) for c in belt)
        _paint_object(draw, dark, shape, x + r * 0.35, y + r * 0.3, r, turn)
        image = image.filter(ImageFilter.GaussianBlur(6))
        draw = ImageDraw.Draw(image)
    if kind not in ("empty", "dirty and empty", "several", "touching", "covered"):
        _paint_object(draw, vary(name), shape, x, y, r, turn)
        truth |= {"category": "failed" if kind in ("dark", "too bright", "blurred") else "unknown" if kind in ("another colour", "at the edge") else name, "shape": shape if shape in SHAPES and kind not in ("dark", "too bright", "blurred", "at the edge") else "unknown", "color": name}
    if kind == "shiny":
        a, b, c = x + rng.uniform(-0.3, 0.3) * r, y + rng.uniform(-0.3, 0.3) * r, r * rng.uniform(0.15, 0.4)
        draw.ellipse([a - c, b - c, a + c, b + c], fill=(250, 250, 250))
    if kind in ("several", "touching"):
        r = rng.uniform(50, 80)
        gap = r * (3.1 if kind == "several" else 1.9)
        same = pick(COLORS)
        for side in (-0.5, 0.5):
            _paint_object(draw, vary(same if kind == "touching" else pick(COLORS)), "disc" if kind == "touching" else pick(SHAPES), WIDTH / 2 + side * gap, y, r, rng.uniform(0, 6))
        truth["category"] = "several" if kind == "several" else "unknown"
    blur = {"slightly blurred": rng.uniform(1.5, 4.5), "blurred": rng.uniform(12, 18)}.get(kind, 0.7)
    p = np.asarray(image.filter(ImageFilter.GaussianBlur(blur)), np.float32)
    light = {"dark": rng.uniform(0.08, 0.18), "too bright": rng.uniform(7, 9), "covered": 0.02}.get(kind, rng.uniform(0.5, 1.6))
    p = p * light
    if kind == "uneven light":
        a = rng.uniform(0, 2 * np.pi)
        yy, xx = np.mgrid[0:HEIGHT, 0:WIDTH]
        p = p * (1 + 0.5 * (np.cos(a) * (xx / WIDTH - 0.5) + np.sin(a) * (yy / HEIGHT - 0.5)))[..., None].astype(np.float32)
    if kind == "coloured light":
        p = p * (rng.uniform(1.1, 1.4), 1, rng.uniform(0.65, 0.9)) if rng.random() < 0.5 else p * (rng.uniform(0.7, 0.9), 1, rng.uniform(1.1, 1.4))
    p = p + (20 if kind == "noisy" else rng.uniform(2, 7)) * rng.standard_normal(p.shape, np.float32)
    if kind == "covered":
        truth["category"] = "failed"
    return np.clip(np.rint(p), 0, 255).astype(np.uint8), truth


def score(rows: list[tuple[dict, dict]]) -> dict:
    """Measured numbers from pairs of truth and answer. Nothing is left out: a class without a picture has no number."""
    table = {t: dict.fromkeys(CATEGORIES, 0) for t in CATEGORIES}
    for truth, got in rows:
        table[truth["category"]][got["category"]] += 1
    classes = []
    for c in CATEGORIES:
        right, said, real = table[c][c], sum(table[t][c] for t in CATEGORIES), sum(table[c].values())
        classes.append({"name": c, "pictures": real, "right": right, "false_positives": said - right, "false_negatives": real - right,
                        "precision": round(right / said, 3) if said else None, "recall": round(right / real, 3) if real else None})
    wrong_bin = [{"n": t["n"], "kind": t["kind"], "truth": t["category"], "color": t["color"], "said": g["category"], "confidence": g["confidence"]} for t, g in rows if g["category"] in COLORS and g["category"] != t["category"]]
    missed = [{"n": t["n"], "kind": t["kind"], "truth": t["category"], "color": t["color"], "said": g["category"], "why": g["why"]} for t, g in rows if g["category"] != t["category"] and g["category"] not in COLORS]
    shapes = [(t["shape"], g["shape"]) for t, g in rows if t["shape"] in SHAPES and t["category"] in (*COLORS, "unknown")]
    ms = sorted(g["ms"] for _, g in rows)
    n = len(rows)
    return {"pictures": n, "right": sum(t["category"] == g["category"] for t, g in rows), "accuracy": round(sum(t["category"] == g["category"] for t, g in rows) / n, 3) if n else None,
            "classes": classes, "confusion": table, "wrong_bin": wrong_bin, "missed": missed, "said_unknown": sum(g["category"] == "unknown" for _, g in rows),
            "shapes": {"pictures": len(shapes), "right": sum(a == b for a, b in shapes), "wrong": sum(b != "unknown" and a != b for a, b in shapes), "unknown": sum(b == "unknown" for _, b in shapes)},
            "ms": {"median": round(statistics.median(ms), 1), "p95": ms[min(n - 1, int(0.95 * n))]} if n else None}


def evaluate(seed: int, count: int = 180, seconds: float = 30) -> dict:
    """Looks at the drawn pictures of one set. Stops when the time is up, and then says how many it did."""
    rows, end = [], time.monotonic() + seconds
    for n in range(count):
        if time.monotonic() > end:
            break
        picture, truth = drawn(n, seed)
        rows.append((truth, look(picture)))
    return {"source": "Drawn pictures, not photographs", "seed": seed, "asked_for": count} | score(rows)


def evaluate_files(files: list[Path], seconds: float = 30) -> dict:
    """The same for your own pictures. The file name says what is in it: red_disc_01.jpg, yellow_square.png, none_2.jpg. The files are only read."""
    rows, skipped, end = [], [], time.monotonic() + seconds
    for n, file in enumerate(files):
        words = file.stem.lower().replace("-", "_").split("_")
        category = words[0] if words[0] in CATEGORIES else "unknown" if words[0] in OTHER or words[0] == "black" else ""
        if not category:
            skipped.append(f"{file.name}: the name does not begin with a colour, none, several, unknown or failed")
        elif time.monotonic() > end:
            skipped.append(f"{file.name}: no time left")
        else:
            try:
                if file.stat().st_size > MAX_BYTES:
                    raise BadPicture("The picture is too large")
                picture = load(file.read_bytes())
            except (BadPicture, OSError) as e:
                skipped.append(f"{file.name}: {e}")
                continue
            rows.append(({"n": n, "kind": file.name, "category": category, "shape": next((w for w in words if w in SHAPES), "unknown"), "color": words[0]}, look(picture)))
    return {"source": "Your own pictures", "skipped": skipped, "asked_for": len(files)} | score(rows)
