import json
import unittest
from pathlib import Path

from PIL import Image

from src.render import render

RED = (255, 0, 0)
WHITE = (255, 255, 255)
CAM = {"position": [0, 0, 5], "target": [0, 0, 0], "height": 10}


def image(*objects, **options):
    return render(
        {"size": [100, 100], "samples": 1, "objects": list(objects), **options}
    )


def dot(at):
    return {"type": "point", "at": at, "color": "#ff0000"}


class RenderTests(unittest.TestCase):
    def test_camera_up(self):
        self.assertEqual(image(dot([1, 2, 0]), camera=CAM).getpixel((60, 30)), RED)

    def test_pixel_origin_and_depth(self):
        out = image(dot([15, 20, 1]), dict(dot([15, 20]), color="#000000"))
        self.assertEqual(out.getpixel((15, 20)), RED)
        self.assertEqual(out.getpixel((20, 15)), WHITE)

    def test_perspective(self):
        cam = {
            "position": [0, 0, 0],
            "target": [0, 0, -1],
            "projection": "perspective",
            "fov": 90,
        }
        out = image(dot([1, 0, -2]), dot([1, 0, -4]), dot([0, 0, 1]), camera=cam)
        for x in (75, 62):
            self.assertEqual(out.getpixel((x, 50)), RED)
        self.assertEqual(out.getpixel((50, 50)), WHITE)

    def test_near_clip(self):
        tri = {
            "type": "plane",
            "points": [[-2, -2, 0], [2, -2, 0], [0, 2, 6]],
            "color": "#ff0000",
        }
        out = image(tri, camera=dict(CAM, near=2))
        self.assertEqual(out.getpixel((50, 60)), RED)
        self.assertEqual(out.getpixel((50, 40)), WHITE)

    def test_intersection(self):
        slope = {
            "type": "plane",
            "points": [[-4, -4, -1], [4, -4, 1], [4, 4, 1], [-4, 4, -1]],
            "color": "#ff0000",
        }
        level = {
            "type": "plane",
            "points": [[-4, -4], [4, -4], [4, 4], [-4, 4]],
            "color": "#000000",
        }
        for order in [(slope, level), (level, slope)]:
            out = image(*order, camera=CAM)
            self.assertEqual(out.getpixel((25, 50)), (0, 0, 0))
            self.assertEqual(out.getpixel((75, 50)), RED)

    def test_concave(self):
        out = image(
            {
                "type": "plane",
                "points": [[0, 0], [90, 0], [90, 30], [30, 30], [30, 90], [0, 90]],
                "color": "#ff0000",
            }
        )
        self.assertEqual(out.getpixel((10, 60)), RED)
        self.assertEqual(out.getpixel((60, 60)), WHITE)

    def test_transform_order(self):
        out = image(
            {
                "type": "instance",
                "name": "pin",
                "rotate": [0, 0, 90],
                "translate": [20, 20],
                "scale": 2,
            },
            definitions={"pin": [dot("tip")]},
            points={"tip": [10, 0]},
        )
        self.assertEqual(out.getpixel((20, 40)), RED)

    def test_errors(self):
        ref = {"type": "instance", "name": "loop"}
        with self.assertRaisesRegex(ValueError, "recursive"):
            image(ref, definitions={"loop": [ref]})
        with self.assertRaisesRegex(ValueError, "unknown point"):
            image(dot("missing"))
        with self.assertRaisesRegex(ValueError, "nonplanar"):
            image({"type": "plane", "points": [[0, 0], [1, 0], [1, 1, 1], [0, 1]]})

    def test_examples(self):
        for path in (Path(__file__).resolve().parents[1] / "examples").glob("*.json"):
            with (
                self.subTest(path=path),
                Image.open(path.with_suffix(".png")) as expected,
            ):
                actual = render(json.loads(path.read_text()))
                self.assertEqual(actual.size, expected.size)
                self.assertTrue(actual.tobytes() == expected.tobytes())
