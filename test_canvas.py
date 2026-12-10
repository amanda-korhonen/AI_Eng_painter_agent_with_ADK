"""Offline checks for canvas.py. Run: python test_canvas.py (pytest also works)."""
import io
import os
import tempfile

from PIL import Image

import canvas

WHITE, RED, YELLOW = (255, 255, 255), (255, 0, 0), (255, 255, 0)


def px(x, y):
    return canvas.image().getpixel((x, y))


def test_blank_start():
    canvas.reset()
    assert canvas.image().size == (200, 200)
    assert canvas.image().getcolors() == [(200 * 200, WHITE)]


def test_rectangle_fills_area():
    canvas.reset()
    assert canvas.draw_rectangle(10, 10, 49, 29, "#ff0000")["status"] == "ok"
    assert px(10, 10) == px(49, 29) == px(30, 20) == RED
    assert px(50, 20) == px(30, 30) == WHITE


def test_polygon_fills():
    canvas.reset()
    assert canvas.draw_polygon([[100, 20], [120, 60], [80, 60]], "#ffff00")["status"] == "ok"
    assert px(100, 45) == YELLOW


def test_thick_line():
    canvas.reset()
    assert canvas.draw_line(0, 100, 199, 100, 5, "#ff0000")["status"] == "ok"
    assert all(px(50, y) == RED for y in range(98, 103))


def test_ellipse():
    canvas.reset()
    assert canvas.draw_ellipse(100, 100, 10, 5, "#ff0000")["status"] == "ok"
    assert px(100, 100) == RED and px(100, 110) == WHITE


def test_invalid_inputs_leave_canvas_unchanged():
    canvas.reset()
    before = canvas.png_bytes()
    for result in (
        canvas.draw_rectangle(0, 0, 50, 50, "blue-ish"),
        canvas.draw_rectangle(0, 0, 50, 50, "#ff00"),
        canvas.draw_rectangle(0, 0, 50, 50, None),
        canvas.draw_polygon([[0, 0], [10, 10]], "#000000"),
        canvas.draw_line(0, 0, 10, 10, 0, "#000000"),
        canvas.draw_ellipse(10, 10, 0, 5, "#000000"),
        canvas.draw_rectangle("a", 0, 10, 10, "#000000"),
        canvas.draw_polygon([[0, "x"], [1, 1], [2, 2]], "#000000"),
    ):
        assert result["status"] == "error" and result["message"], result
    assert canvas.png_bytes() == before


def test_quoted_color_accepted():
    canvas.reset()
    assert canvas.draw_line(0, 100, 199, 100, 3, '"#FF0000"')["status"] == "ok"
    assert canvas.draw_rectangle(0, 0, 9, 9, " '#ff0000' ")["status"] == "ok"
    assert px(50, 100) == px(5, 5) == RED


def test_alpha_blends():
    canvas.reset()
    assert canvas.draw_rectangle(0, 0, 49, 49, "#ff000080")["status"] == "ok"
    r, g, b = px(25, 25)
    assert r == 255 and 120 <= g <= 135 and g == b, (r, g, b)
    for draw in (
        lambda c: canvas.draw_ellipse(100, 100, 5, 5, c),
        lambda c: canvas.draw_line(0, 150, 199, 150, 3, c),
        lambda c: canvas.draw_polygon([[150, 10], [190, 10], [170, 40]], c),
    ):
        assert draw("#0000ff80")["status"] == "ok"
    assert px(100, 100) != (0, 0, 255) and px(100, 100) != WHITE
    assert px(50, 150) != (0, 0, 255) and px(170, 20) != (0, 0, 255)


def test_opaque_alpha_equals_six_digit():
    canvas.reset()
    canvas.draw_ellipse(100, 100, 30, 20, "#123456")
    six = canvas.png_bytes()
    canvas.reset()
    canvas.draw_ellipse(100, 100, 30, 20, "#123456ff")
    assert canvas.png_bytes() == six


def test_out_of_bounds_clipped():
    canvas.reset()
    assert canvas.draw_rectangle(-50, 180, 250, 260, "#ff0000")["status"] == "ok"
    assert px(0, 180) == px(199, 199) == RED
    assert px(100, 179) == WHITE
    assert canvas.draw_rectangle(300, 300, 400, 400, "#000000")["status"] == "ok"


def test_png_round_trip():
    canvas.reset()
    canvas.draw_ellipse(100, 100, 40, 20, "#123456")
    decoded = Image.open(io.BytesIO(canvas.png_bytes())).convert("RGB")
    assert decoded.size == (200, 200)
    assert decoded.tobytes() == canvas.image().tobytes()


def test_save_rounds():
    canvas.reset()
    with tempfile.TemporaryDirectory() as d:
        for n in (1, 2, 3):
            canvas.save_round(n, d)
        assert sorted(os.listdir(d)) == ["round_001.png", "round_002.png", "round_003.png"]
        for name in os.listdir(d):
            with Image.open(os.path.join(d, name)) as im:
                assert im.size == (200, 200)


if __name__ == "__main__":
    tests = [f for name, f in sorted(globals().items()) if name.startswith("test_")]
    for t in tests:
        t()
    print(f"{len(tests)} canvas tests passed")
