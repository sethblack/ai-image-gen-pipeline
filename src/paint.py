"""Paint or refine a saved image with user-supplied directions."""

import argparse
import base64
import hashlib
import json
import os

from io import BytesIO
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from PIL import Image, ImageOps

from .revisions import revisions, save_revision

ENDPOINT = "https://api.openai.com/v1/images/edits"
PAINT = """Repaint image 1 as a finished illustration. Preserve the subject, count,
silhouettes, proportions, placement, camera, framing and negative space.
Avoid adding unrelated elements, lettering or watermarks."""
REFINE = """Make a targeted edit to image 1. Change only what the directions request.
Preserve all other details, framing, shapes, colors, linework and background."""
REFERENCE = """Use image 2 only as artistic guidance for medium, lines, texture and
color. Do not import its subjects, text or layout."""
PALETTES = {
    "adapt": "Additional hues are welcome when they suit the subject and match the "
             "palette's saturation, contrast, temperature and balance of accents.",
    "match": "Restrict the painting to the existing palette. Avoid introducing new hues.",
}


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
    raw = path.read_bytes()
    with Image.open(BytesIO(raw), formats=formats) as image:
        if getattr(image, "is_animated", False):
            raise ValueError(f"expected a still image at {path}")
        # Upload only oriented pixels, without original metadata.
        pixels = ImageOps.exif_transpose(image).convert("RGBA")
        pixels.info.clear()
        buffer = BytesIO()
        pixels.save(buffer, "PNG")
        encoded = base64.b64encode(buffer.getvalue()).decode("ascii")
        info = dict(path=str(path), size=pixels.size, sha256=hashlib.sha256(raw).hexdigest())
        return info, {"image_url": "data:image/png;base64," + encoded}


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
    candidate, _ = next(revisions(args.output))
    rules = args.rules.read_text(encoding="utf-8-sig").strip() if args.rules else ""
    instructions = args.instructions.strip()
    refining = args.stage == "refine"
    if refining and not (instructions or rules):
        raise ValueError("refine needs --instructions or a nonempty --rules file")

    source, model = reference(args.model, ["PNG"])
    images = [model]
    inputs = {"source": source}
    parts = [REFINE if refining else PAINT]
    if args.reference:
        inputs["reference"], style = reference(args.reference, ["PNG", "JPEG", "WEBP"])
        images.append(style)
        parts.append(REFERENCE)
    if not refining or args.palette:
        parts.append(PALETTES[args.palette or "adapt"])
    if rules:
        parts.append("Style directions:\n" + rules)
    if instructions:
        parts.append("Specific directions for this pass:\n" + instructions)
    settings = dict(
        model=args.engine, quality=args.quality, size=canvas(*source["size"]),
        output_format="png", store=False, prompt="\n\n".join(parts),
    )
    recipe = dict(settings, stage=args.stage, inputs=inputs)
    if args.dry_run:
        print(json.dumps(dict(recipe, output=str(candidate)), indent=2, ensure_ascii=False))
        return
    key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not key:
        raise ValueError("pass -e OPENAI_API_KEY to Docker or use --dry-run")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    if not os.access(args.output.parent, os.W_OK):
        raise ValueError("output directory is not writable")
    result = edit(dict(settings, images=images), key)
    print(save_revision(args.output, result, recipe))


def main(stage="paint"):
    parser = argparse.ArgumentParser(prog=f"ai-image-gen-pipeline {stage}")
    parser.set_defaults(stage=stage)
    parser.add_argument("model", type=Path, help="model or prior painting PNG")
    if stage == "paint":
        parser.add_argument("style", nargs="?", type=Path, help="alternative to --reference")
    parser.add_argument("output", type=Path, help="PNG path, automatically versioned")
    parser.add_argument("--reference", type=Path, help="your own PNG, JPEG or WebP")
    parser.add_argument("--palette", choices=PALETTES, help="paint defaults to adapt")
    parser.add_argument("--instructions", default="", help="directions for this pass")
    parser.add_argument("--rules", type=Path, help="optional UTF-8 style directions")
    parser.add_argument("--engine", default="gpt-image-2.6-flare")
    parser.add_argument("--quality", choices=["low", "medium", "high"], default="medium")
    parser.add_argument("--dry-run", action="store_true", help="preview without uploading")
    args = parser.parse_intermixed_args()
    if stage == "paint":
        if bool(args.style) == bool(args.reference):
            parser.error("supply one style image using --reference or the positional style")
        args.reference = args.reference or args.style
    try:
        paint(args)
    except (OSError, ValueError, Image.DecompressionBombError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
