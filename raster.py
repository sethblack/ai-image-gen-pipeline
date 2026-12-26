"""CPU rasterizer for opaque model references. View space has positive forward depth."""

import itertools
import math
import re

import mapbox_earcut
import numpy as np
from PIL import Image


def check(condition, message):
    if not condition:
        raise ValueError(message)


def number(value, positive=False):
    check(
        type(value) in (float, int) and math.isfinite(value),
        f"expected finite number, got {value!r}",
    )
    check(not positive or value > 0, "expected positive number")
    return float(value)


def integer(value, limit):
    check(type(value) is int and 1 <= value <= limit, f"expected integer in 1..{limit}")
    return value


def vector(value, sizes=(3,)):
    check(
        isinstance(value, list) and len(value) in sizes,
        f"expected vector of length {sizes}",
    )
    return np.array([number(v) for v in value] + [0.0] * (3 - len(value)))


def color(value):
    check(
        isinstance(value, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", value),
        "expected #RRGGBB",
    )
    return tuple(bytes.fromhex(value[1:]))


def unit(v):
    length = np.linalg.norm(v)
    check(length > 0, "zero direction or parallel camera up vector")
    return v / length


class Raster:
    def __init__(self, scene):
        w, h = [integer(v, 16384) for v in scene.get("size", [1024, 1024])]
        self.size = (w, h)
        self.ss = integer(scene.get("samples", 2), 4)
        self.w, self.h = w * self.ss, h * self.ss
        check(self.w * self.h <= 64000000, "reduce size or samples")
        self.rgb = np.empty((self.h, self.w, 3), dtype=np.uint8)
        self.rgb[:] = color(scene.get("background", "#ffffff"))
        self.depth = np.full((self.h, self.w), np.inf)
        self.pixel = "camera" not in scene
        self.perspective = False
        if self.pixel:
            return
        cam = scene["camera"]
        self.eye = vector(cam["position"])
        forward = unit(vector(cam["target"]) - self.eye)
        right = unit(np.cross(forward, vector(cam.get("up", [0, 1, 0]))))
        self.basis = np.array([right, np.cross(right, forward), forward])
        self.near = number(cam.get("near", 0.01), True)
        mode = cam.get("projection", "orthographic")
        check(mode in ("orthographic", "perspective"), "unknown projection")
        self.perspective = mode == "perspective"
        if self.perspective:
            fov = number(cam.get("fov", 45), True)
            check(fov < 180, "fov must be below 180 degrees")
            self.factor = self.h / (2 * math.tan(math.radians(fov) / 2))
        else:
            self.factor = self.h / number(cam.get("height", 10), True)

    def view(self, points):
        if self.pixel:
            return points * [1, 1, -1]
        return (points - self.eye) @ self.basis.T

    def project(self, p):
        x, y, z = p
        if self.pixel:
            return np.array([x * self.ss, y * self.ss, z])
        # Negative reciprocal depth interpolates linearly on screen, smaller wins.
        scale = self.factor / z if self.perspective else self.factor
        return np.array(
            [
                self.w / 2 + x * scale,
                self.h / 2 - y * scale,
                -1 / z if self.perspective else z,
            ]
        )

    def clip(self, vertices, closed):
        if self.pixel:
            return vertices
        result = []
        prev = vertices[-1] if closed else vertices[0]
        for p in vertices:
            if (prev[2] < self.near) != (p[2] < self.near):
                result.append(
                    prev + (p - prev) * ((self.near - prev[2]) / (p[2] - prev[2]))
                )
            if p[2] >= self.near:
                result.append(p)
            prev = p
        return result

    def tiles(self, vertices, pad=0):
        x, y = np.array(vertices)[:, :2].T
        left, top = max(0, math.floor(x.min() - pad)), max(0, math.floor(y.min() - pad))
        right, bottom = (
            min(self.w, math.ceil(x.max() + pad)),
            min(self.h, math.ceil(y.max() + pad)),
        )
        for j in range(top, bottom, 256):
            for i in range(left, right, 256):
                area = np.s_[j : min(j + 256, bottom), i : min(i + 256, right)]
                yy, xx = np.ogrid[area]
                yield area, xx + 0.5, yy + 0.5

    def paint(self, area, mask, z, rgb):
        depth = self.depth[area]
        visible = mask & (z <= depth + 1e-10)
        np.copyto(depth, z, where=visible)
        self.rgb[area][visible] = rgb

    def stroke(self, points, width, rgb):
        radius = width * self.ss / 2
        if len(points) == 1:
            points = [points[0], points[0]]
        for start, end in itertools.pairwise(points):
            line = self.clip([start, end], False)
            if not line:
                continue
            a, b = map(self.project, line)
            dx, dy, dz = b - a
            length2 = dx * dx + dy * dy
            for area, x, y in self.tiles([a, b], radius):
                x, y = x - a[0], y - a[1]
                t = (
                    np.clip((x * dx + y * dy) / length2, 0, 1)
                    if length2
                    else float(dz < 0)
                )
                mask = (x - dx * t) ** 2 + (y - dy * t) ** 2 <= radius**2
                self.paint(area, mask, a[2] + dz * t, rgb)

    def face(self, points, rgb):
        # Triangulate in the dominant plane before clipping concave polygons.
        local = points - points[0]
        normal = np.cross(local, np.roll(local, -1, axis=0)).sum(axis=0)
        check(np.linalg.norm(normal) > 0, "degenerate face")
        check(
            np.max(abs(local @ unit(normal))) <= 1e-7 * np.max(abs(local)),
            "nonplanar face",
        )
        flat = np.delete(local, np.argmax(abs(normal)), axis=1)
        indices = mapbox_earcut.triangulate_float64(
            flat, np.array([len(flat)], dtype=np.uint32)
        )
        check(len(indices) > 0, "cannot triangulate face")
        for tri in indices.reshape(-1, 3):
            polygon = list(map(self.project, self.clip(points[tri], True)))
            for i in range(2, len(polygon)):
                self.triangle(polygon[0], polygon[i - 1], polygon[i], rgb)

    def triangle(self, a, b, c, rgb):
        dx, dy, dz = b - a
        ex, ey, ez = c - a
        det = dx * ey - dy * ex
        if abs(det) < 1e-12:
            return
        for area, x, y in self.tiles([a, b, c]):
            x, y = x - a[0], y - a[1]
            u, v = (x * ey - y * ex) / det, (y * dx - x * dy) / det
            mask = (u >= -1e-10) & (v >= -1e-10) & (u + v <= 1 + 1e-10)
            self.paint(area, mask, a[2] + u * dz + v * ez, rgb)

    def image(self):
        return Image.fromarray(self.rgb).resize(self.size, Image.Resampling.LANCZOS)
