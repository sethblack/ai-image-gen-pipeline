"""Keep every successful pass and its local recipe together."""

import json
import os
from itertools import count


def revisions(path):
    if path.suffix.lower() != ".png":
        raise ValueError("output must end in .png")
    for i in count(1):
        png = path if i == 1 else path.with_name(f"{path.stem}-v{i}{path.suffix}")
        recipe = png.with_suffix(".png.json")
        if not os.path.lexists(png) and not os.path.lexists(recipe):
            yield png, recipe


def save_revision(path, image, metadata):
    path.parent.mkdir(parents=True, exist_ok=True)
    for png, recipe in revisions(path):
        # Exclusive creation protects other runs that selected the same name.
        try:
            stream = recipe.open("x", encoding="utf-8")
        except FileExistsError:
            continue
        try:
            with stream:
                json.dump(metadata, stream, indent=2, ensure_ascii=False)
                stream.write("\n")
            try:
                output = png.open("xb")
            except FileExistsError:
                recipe.unlink()
                continue
            try:
                with output:
                    image.save(output, format="PNG")
            except BaseException:
                png.unlink(missing_ok=True)
                raise
        except BaseException:
            recipe.unlink(missing_ok=True)
            raise
        return png
