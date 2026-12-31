"""The colour and shape rules, on pictures drawn by code. None of this says anything about real photos."""
import io
import os
import subprocess
import sys
import zlib
from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFilter

from dagsmith import vision


def scene(*things, belt=(48, 48, 50), noise=4, light=1.0, blur=0.7):
    """`things` are (colour, shape, x, y, size, turn in degrees)."""
    image = Image.new("RGB", (640, 480), belt)
    for color, shape, x, y, r, turn in things:
        vision._paint_object(ImageDraw.Draw(image), color if isinstance(color, tuple) else (vision.PAINT | vision.OTHER)[color], shape, x, y, r, np.radians(turn))
    p = np.asarray(image.filter(ImageFilter.GaussianBlur(blur)), float) * light + np.random.default_rng(3).normal(0, noise, (480, 640, 3))
    return np.clip(np.rint(p), 0, 255).astype(np.uint8)


def one(color, shape="disc", turn=0, r=90, **more):
    return vision.look(scene((color, shape, 320, 240, r, turn), **more))


def packed(image, form="PNG", **more):
    out = io.BytesIO()
    image.save(out, form, **more)
    return out.getvalue()


@pytest.mark.parametrize("shape", vision.SHAPES)
def test_a_turned_object_keeps_its_shape(shape):
    for turn in range(0, 120, 9):
        got, small = one("green", shape, turn, 100), one("green", shape, turn, 45)
        assert (got["category"], got["shape"]) == ("green", shape), (turn, got)
        assert small["category"] == "green" and small["shape"] in (shape, "unknown"), (turn, small)  # few pixels: it may not know, but it never names another shape


def test_the_answer_says_where_it_is():
    got = vision.look(scene(("blue", "square", 250, 200, 80, 45)))  # turned by 45 degrees, its sides are upright
    side = 80 * 1.25 * 2**0.5
    assert abs(got["centre"][0] - 250) < 4 and abs(got["centre"][1] - 200) < 4 and abs(got["box"][2] - side) < 8 and abs(got["area"] - side**2) < 0.05 * side**2
    assert got["confidence"] >= vision.SURE and got["ms"] > 0 and "blue" in got["why"] and len(got["outline"]) >= 4


@pytest.mark.parametrize("color", vision.OTHER)
def test_other_colours_are_never_called_red_green_or_blue(color):
    for light in (0.6, 1, 1.5):
        for belt in ((48, 48, 50), (85, 85, 85)):
            assert one(color, light=light, belt=belt)["category"] not in vision.COLORS, (light, belt)


def test_every_hue_between_the_bins_is_unknown():
    from colorsys import hsv_to_rgb
    said = {h: one(tuple(round(255 * c) for c in hsv_to_rgb(h / 360, 0.7, 0.8)))["category"] for h in range(0, 360, 5)}
    assert {h for h, c in said.items() if c == "red"} <= {345, 350, 355, 0, 5, 10} and {h for h, c in said.items() if c == "green"} <= set(range(100, 161)) and {h for h, c in said.items() if c == "blue"} <= set(range(214, 246))
    assert [said[h] for h in (0, 130, 230)] == ["red", "green", "blue"]


def test_low_confidence_is_unknown_and_never_a_guess():
    half = np.array(scene(("red", "square", 320, 240, 90, 45)))
    half[:, 320:] = np.array(scene(("blue", "square", 320, 240, 90, 45)))[:, 320:]
    for got in (vision.look(half), one((120, 80, 80)), one((190, 95, 60))):
        assert got["category"] == "unknown" and got["confidence"] < vision.SURE, got
    for n in range(40):
        got = vision.look(vision.drawn(n)[0])
        assert (got["confidence"] >= vision.SURE) or got["category"] not in vision.COLORS


def test_warm_and_cold_light_are_taken_out_of_the_colour():
    for cast in ((1.3, 1, 0.75), (0.75, 1, 1.3)):
        for color in vision.COLORS:
            assert vision.look(np.clip(scene((color, "disc", 320, 240, 90, 0)) * cast, 0, 255).astype(np.uint8))["category"] == color
    assert vision.look(np.clip(scene(("red", "disc", 320, 240, 90, 0)) * (0.3, 1, 0.3), 0, 255).astype(np.uint8))["category"] == "unknown"  # nearly green light


def test_a_light_belt_a_shadow_and_a_black_object():
    assert one("red", belt=(185, 185, 180))["category"] == "red"
    assert one((8, 8, 8), belt=(185, 185, 180))["category"] == "unknown"
    assert vision.look(scene(((95, 95, 93), "disc", 320, 240, 90, 0), belt=(150, 150, 146)))["category"] == "none"  # only a shadow


def test_several_touching_empty_small_and_cut_off():
    assert vision.look(scene(("red", "disc", 180, 240, 60, 0), ("red", "disc", 460, 240, 60, 0)))["category"] == "several"
    touching = vision.look(scene(("red", "disc", 262, 240, 60, 0), ("red", "disc", 378, 240, 60, 0)))
    assert touching["category"] == "unknown" and "touch" in touching["why"]
    assert vision.look(scene())["category"] == "none" and vision.look(scene(("red", "disc", 320, 240, 12, 0)))["category"] == "none"
    assert vision.look(scene(("red", "disc", 5, 240, 90, 0)))["problem"] == "edge"
    assert vision.look(scene(("red", "disc", 5, 240, 90, 0), ("blue", "disc", 350, 240, 70, 0)))["category"] == "blue"


def test_every_bad_picture_is_failed_with_its_reason():
    good = scene(("red", "disc", 320, 240, 90, 0))
    cases = {"dark": good * 0.2, "bright": np.clip(good * 9.0, 0, 255), "blank": good * 0, "blur": scene(("red", "disc", 320, 240, 90, 0), blur=15)}
    for problem, picture in cases.items():
        got = vision.look(picture.astype(np.uint8))
        assert (got["category"], got["problem"], got["confidence"]) == ("failed", problem, 0), got
    assert vision.look(np.full((480, 640, 3), 90, np.uint8))["problem"] == "blank"  # no noise at all
    assert vision.look(good, good.copy())["problem"] == "frozen" and vision.look(good, scene(noise=5))["category"] == "red"
    with pytest.raises(vision.BadPicture):
        vision.look(good[:100])


def test_loads_a_photo_file_turned_and_cut_without_stretching():
    wide = Image.new("RGB", (1600, 900), (48, 48, 50))
    ImageDraw.Draw(wide).ellipse([650, 300, 950, 600], fill=vision.PAINT["green"])
    ImageDraw.Draw(wide).rectangle([1, 1, 900, 20], fill=(52, 52, 52))
    exif = Image.Exif()
    exif[0x0112] = 6  # the camera was held upright
    for data in (packed(wide, "JPEG", quality=85), packed(wide.convert("RGBA")), packed(wide.rotate(90, expand=True), "JPEG", exif=exif)):
        got = vision.look(vision.load(data))
        assert (got["category"], got["shape"]) == ("green", "disc")


def bomb():
    """A tiny PNG that says it has 60 000 x 60 000 pixels."""
    chunk = lambda kind, data: len(data).to_bytes(4, "big") + kind + data + zlib.crc32(kind + data).to_bytes(4, "big")
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", (60_000).to_bytes(4, "big") * 2 + b"\x08\x02\0\0\0") + chunk(b"IDAT", zlib.compress(b"\0" * 1000)) + chunk(b"IEND", b"")


@pytest.mark.parametrize("data,why", [
    (b"", "not a complete"), (b"GIF89a" + b"\0" * 50, "not a complete"), (packed(Image.new("P", (200, 200)), "GIF"), "not a complete"), (packed(Image.effect_noise((300, 300), 50))[:9000], "not a complete"),
    pytest.param(bomb(), "million pixels", id="bomb"), (packed(Image.new("RGB", (50, 300))), "too small"), pytest.param(b"\0" * (vision.MAX_BYTES + 1), "larger than", id="too large")])
def test_refuses_what_is_no_safe_picture(data, why):
    with pytest.raises(vision.BadPicture, match=why):
        vision.load(data)


def test_the_drawn_sets_are_repeatable_and_apart():
    assert np.array_equal(vision.drawn(7)[0], vision.drawn(7)[0]) and not np.array_equal(vision.drawn(7)[0], vision.drawn(7, vision.HELD_OUT)[0])
    assert vision.TUNING != vision.HELD_OUT and {vision.drawn(n)[1]["category"] for n in range(40)} == set(vision.CATEGORIES)


@pytest.mark.parametrize("seed", [vision.TUNING, vision.HELD_OUT])
def test_measured_on_drawn_pictures(seed):
    r = vision.evaluate(seed, 80, 60)
    assert r["pictures"] == 80 and r["wrong_bin"] == [] and r["shapes"]["wrong"] == 0, r["wrong_bin"]
    assert r["accuracy"] >= 0.95 and all(c["recall"] >= 0.85 for c in r["classes"]) and r["ms"]["p95"] >= r["ms"]["median"] > 0
    assert sum(sum(row.values()) for row in r["confusion"].values()) == 80 and "not photographs" in r["source"]


def test_the_score_counts_mistakes():
    row = lambda truth, said: ({"n": 0, "kind": "x", "category": truth, "shape": "disc", "color": truth}, {"category": said, "shape": "square", "confidence": 0.9, "ms": 1.0, "why": ""})
    r = vision.score([row("red", "red"), row("red", "blue"), row("unknown", "red"), row("green", "unknown")])
    red = next(c for c in r["classes"] if c["name"] == "red")
    assert (red["precision"], red["recall"], red["false_positives"], red["false_negatives"]) == (0.5, 0.5, 1, 1)
    assert r["accuracy"] == 0.25 and len(r["wrong_bin"]) == 2 and len(r["missed"]) == 1 and r["said_unknown"] == 1 and r["shapes"]["wrong"] == 4
    assert vision.score([])["accuracy"] is None and next(c for c in r["classes"] if c["name"] == "several")["recall"] is None


def test_it_stops_when_the_time_is_up_and_says_so():
    r = vision.evaluate(vision.TUNING, 100, 0)
    assert r["pictures"] <= 1 and r["asked_for"] == 100


def test_your_own_files_are_named_read_and_left_alone(tmp_path):
    save = lambda name, picture: Image.fromarray(picture).save(tmp_path / name)
    save("red_disc_01.png", scene(("red", "disc", 320, 240, 90, 0)))
    save("Yellow-Square.png", scene(("yellow", "square", 320, 240, 90, 20)))
    save("holiday.png", scene())
    (tmp_path / "blue_disc.png").write_bytes(b"broken")
    before = {f.name: f.read_bytes() for f in tmp_path.iterdir()}
    r = vision.evaluate_files(sorted(tmp_path.iterdir()))
    assert r["pictures"] == r["right"] == 2 and len(r["skipped"]) == 2 and r["shapes"]["right"] == 2 and before == {f.name: f.read_bytes() for f in tmp_path.iterdir()}


def test_it_needs_nothing_from_dagsmith():
    """A copy of it is delivered with the Microfactory's PC program."""
    code = "import sys; sys.path.insert(0, sys.argv[1]); import vision; print('dagsmith' in sys.modules)"
    ran = subprocess.run([sys.executable, "-I", "-B", "-c", code, str(Path(vision.__file__).parent)], capture_output=True, text=True, timeout=60, env={k: v for k, v in os.environ.items() if not k.startswith("DAGSMITH")})
    assert ran.stdout.strip() == "False", ran.stderr
