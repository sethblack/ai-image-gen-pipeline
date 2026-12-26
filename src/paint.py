"""Paint a fixed composition using a second image as a style reference."""

import argparse
import base64
import json
import os
import tempfile
from io import BytesIO
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from PIL import Image, ImageOps

ENDPOINT = "https://api.openai.com/v1/images/edits"
PROMPT = """Repaint image 1 as a finished illustration.
Image 1 controls the subject, object count, silhouettes, placement, proportions,
overlaps, camera angle, framing and negative space. Preserve those exactly.
Image 2 controls the artistic medium, line work, palette, texture and shading.
Ignore the scene, objects, lettering and composition in image 2.
Keep every edge of the original framing. Avoid new objects, borders, labels,
signatures or watermarks. Return a single painting filling the canvas."""


def canvas(width, height):
    """Approximate the model aspect at around one megapixel, on a 16px grid."""
    ratio = width / height
    if not 1 / 3 <= ratio <= 3:
        raise ValueError("model aspect ratio must be between 1:3 and 3:1")
    # Prefer an exact ratio at practical sizes, then the closest approximation.
    sizes = []
    for w in range(16, 2049, 16):
        h = round(w / ratio / 16) * 16
        if 655360 <= w * h <= 1572864 and max(w, h) <= 3 * min(w, h):
            sizes.append((abs(w / h - ratio), abs(w * h - 1024**2), w, h))
    _, _, w, h = min(sizes)
    return f"{w}x{h}"


def reference(path, formats):
    with Image.open(path, formats=formats) as image:
        if getattr(image, "is_animated", False):
            raise ValueError(f"expected a still image at {path}")
        # Upload only oriented pixels, without original metadata.
        pixels = ImageOps.exif_transpose(image).convert("RGBA")
        pixels.info.clear()
        buffer = BytesIO()
        pixels.save(buffer, "PNG")
        encoded = base64.b64encode(buffer.getvalue()).decode("ascii")
        return pixels.size, {"image_url": "data:image/png;base64," + encoded}


def edit(payload, key):
    request = Request(
        ENDPOINT,
        data=json.dumps(payload).encode(),
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
    )
    try:
        with urlopen(request, timeout=600) as response:
            data = json.load(response)
    except HTTPError as exc:
        detail = exc.reason
        try:
            detail = json.load(exc)["error"]["message"]
        except (ValueError, KeyError, TypeError):
            pass
        raise ValueError(f"OpenAI HTTP {exc.code} - {detail}".replace(key, "[redacted]")) from exc
    try:
        raw = base64.b64decode(data["data"][0]["b64_json"], validate=True)
        with Image.open(BytesIO(raw), formats=["PNG"]) as result:
            result.load()
            return result.copy()
    except (KeyError, IndexError, TypeError, ValueError, OSError) as exc:
        raise ValueError("provider returned no usable PNG") from exc


def paint(args):
    if args.output.suffix.lower() != ".png":
        raise ValueError("output must end in .png")
    for source in (args.model, args.style, args.rules):
        if source and source.resolve() == args.output.resolve():
            raise ValueError("choose an output separate from all inputs")
    if args.output.exists() and not args.force:
        raise ValueError("output already exists, choose another name or use --force")
    model_size, model = reference(args.model, ["PNG"])
    style_size, style = reference(args.style, ["PNG", "JPEG", "WEBP"])
    prompt = PROMPT
    if args.rules:
        rules = args.rules.read_text(encoding="utf-8-sig").strip()
        if rules:
            prompt += "\nAdditional painting directions, subject to the composition above:\n" + rules
    settings = dict(model=args.engine, quality=args.quality, size=canvas(*model_size),
                    output_format="png", store=False, prompt=prompt)
    if args.dry_run:
        print(json.dumps(dict(settings, composition=str(args.model), model_size=model_size,
                              style=str(args.style), style_size=style_size,
                              output=str(args.output)), indent=2, ensure_ascii=False))
        return
    key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not key:
        raise ValueError("pass -e OPENAI_API_KEY to Docker or use --dry-run")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    # Verify write access before billing and keep the prior painting on failure.
    with tempfile.TemporaryDirectory(dir=args.output.parent) as directory:
        temp = Path(directory) / "painting.png"
        result = edit(dict(settings, images=[model, style]), key)
        result.save(temp)
        if args.output.exists() and not args.force:
            raise ValueError("output appeared during generation, refusing to overwrite")
        temp.replace(args.output)
    print(args.output)


def main():
    parser = argparse.ArgumentParser(prog="ai-image-gen-pipeline paint", description=__doc__)
    parser.add_argument("model", type=Path, help="composition PNG")
    parser.add_argument("style", type=Path, help="style PNG, JPEG or WebP")
    parser.add_argument("output", type=Path, help="destination PNG")
    parser.add_argument("--rules", type=Path, help="UTF-8 painting directions")
    parser.add_argument("--engine", default="gpt-image-2.6-flare")
    parser.add_argument("--quality", choices=["low", "medium", "high"], default="medium")
    parser.add_argument("--dry-run", action="store_true", help="inspect locally without uploading")
    parser.add_argument("--force", action="store_true", help="replace an existing painting")
    try:
        paint(parser.parse_args())
    except (OSError, ValueError, Image.DecompressionBombError) as exc:
        parser.error(str(exc))
