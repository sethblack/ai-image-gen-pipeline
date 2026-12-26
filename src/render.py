"""Render one JSON scene to a PNG model reference."""

import argparse
import json
from pathlib import Path

import numpy as np

from .raster import Raster, check, color, integer, number, vector


def fields(obj, allowed):
    check(isinstance(obj, dict), "expected JSON object")
    extra = set(obj) - set(allowed.split())
    check(not extra, f"unknown fields {sorted(extra)}")


def transform(obj):
    matrix = np.eye(4)
    matrix[:3, 3] = vector(obj.get("translate", [0, 0, 0]), (2, 3))
    scale = obj.get("scale", 1)
    scale = vector(scale) if isinstance(scale, list) else np.full(3, number(scale))
    check(np.all(scale != 0), "zero scale")
    matrix[:3, :3] = np.diag(scale)
    for i, angle in enumerate(np.radians(vector(obj.get("rotate", [0, 0, 0])))):
        c, s = np.cos(angle), np.sin(angle)
        a, b = (i + 1) % 3, (i + 2) % 3
        matrix[[a, b], :3] = np.array([[c, -s], [s, c]]) @ matrix[[a, b], :3]
    return matrix


def bezier(points, steps):
    t = np.linspace(0, 1, steps + 1)[:, None, None]
    while points.shape[-2] > 1:
        points = (1 - t) * points[..., :-1, :] + t * points[..., 1:, :]
    return points[:, 0, :]


SHAPES = {
    "point": "at radius color",
    "path": "points width closed color",
    "curve": "points width steps color",
    "plane": "points color",
    "mesh": "points faces color",
    "group": "objects",
    "instance": "name",
}


def render(scene):
    fields(scene, "size samples camera background points definitions objects")
    if "camera" in scene:
        cam = scene["camera"]
        lens = (
            "fov"
            if isinstance(cam, dict) and cam.get("projection") == "perspective"
            else "height"
        )
        fields(cam, "position target up projection near " + lens)
    raster = Raster(scene)
    named = scene.get("points", {})
    definitions = scene.get("definitions", {})
    check(
        isinstance(named, dict) and isinstance(definitions, dict),
        "expected named points and definitions as objects",
    )

    def point(p):
        if isinstance(p, str):
            check(p in named, f"unknown point {p!r}")
            p = named[p]
        return vector(p, (2, 3))

    def draw(objects, parent, stack):
        check(isinstance(objects, list), "expected objects array")
        for i, obj in enumerate(objects):
            try:
                draw_one(obj, parent, stack)
            except (ValueError, KeyError, TypeError, OverflowError) as exc:
                raise ValueError(f"objects[{i}] {exc}") from exc

    def draw_one(obj, parent, stack):
        kind = obj["type"]
        check(kind in SHAPES, f"unknown type {kind!r}")
        fields(obj, "type translate rotate scale " + SHAPES[kind])
        matrix = parent @ transform(obj)
        if kind == "group":
            return draw(obj["objects"], matrix, stack)
        if kind == "instance":
            name = obj["name"]
            check(name in definitions, f"unknown definition {name!r}")
            check(name not in stack, f"recursive definition {name!r}")
            return draw(definitions[name], matrix, stack + (name,))

        rgb = color(obj.get("color", "#20242a"))
        coords = [obj["at"]] if kind == "point" else obj["points"]
        check(
            isinstance(coords, list) and len(coords) > 0,
            "expected nonempty points array",
        )
        local = np.array([point(p) for p in coords])
        points = raster.view(local @ matrix[:3, :3].T + matrix[:3, 3])
        if kind == "point":
            return raster.stroke(points, 2 * number(obj.get("radius", 3), True), rgb)
        if kind in ("path", "curve"):
            check(len(points) >= 2, "path needs at least two points")
            if kind == "curve":
                check(len(points) in (3, 4), "Bezier needs 3 or 4 points")
                points = bezier(points, integer(obj.get("steps", 64), 4096))
            else:
                check(type(obj.get("closed", False)) is bool, "closed must be boolean")
                if obj.get("closed"):
                    points = np.vstack([points, points[0]])
            return raster.stroke(points, number(obj.get("width", 2), True), rgb)
        check(len(points) >= 3, "face needs at least three points")
        if kind == "plane":
            return raster.face(points, rgb)
        faces = obj["faces"]
        check(isinstance(faces, list) and faces, "expected nonempty faces array")
        for face in faces:
            fields(face, "indices color")
            ids = face["indices"]
            check(
                isinstance(ids, list)
                and len(ids) >= 3
                and all(type(j) is int and 0 <= j < len(points) for j in ids),
                "invalid face indices",
            )
            raster.face(points[ids], color(face["color"]) if "color" in face else rgb)

    draw(scene["objects"], np.eye(4), ())
    return raster.image()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scene", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        check(args.output.suffix.lower() == ".png", "output must end in .png")
        check(
            args.scene.resolve() != args.output.resolve(),
            "choose a separate output file",
        )
        with np.errstate(over="raise", invalid="raise", divide="raise"):
            image = render(json.loads(args.scene.read_text(encoding="utf-8-sig")))
        args.output.parent.mkdir(parents=True, exist_ok=True)
        image.save(args.output)
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        ArithmeticError,
        RecursionError,
    ) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
