# AI image generation pipeline

Build the composition in JSON, render a **model PNG**, then pair that PNG with a separate style reference for a painting pass. Rendering and painter previews run offline on the CPU. Live painting uses the OpenAI API.

| [Coast · pixel coordinates](examples/coast.json) | [Harbor · orthographic camera](examples/harbor.json) |
| --- | --- |
| ![Mountains and a sailboat](examples/coast.png) | ![Lighthouse and pier](examples/harbor.png) |

## Render with Docker

Docker with Linux containers is the only host dependency. The image includes Python and all rendering dependencies. Build from the repository root on Windows (PowerShell), macOS or Linux (Bash or Zsh).

```sh
docker build -t ai-image-gen-pipeline .
docker run --rm -v "${PWD}:/work" ai-image-gen-pipeline examples/harbor.json output/harbor.png
```

Open `output/harbor.png` on the host. The container runs as UID 1000. On Linux, add `--user "$(id -u):$(id -g)"` after `--rm` to write as your own account if needed. Run `docker run --rm ai-image-gen-pipeline` for help.

### Use from another project

After building once, change to any project directory containing your scene. For example, from the books directory with a scene at `scenes/cover.json`, run

```sh
docker run --rm -v "${PWD}:/work" ai-image-gen-pipeline scenes/cover.json output/cover.model.png
```

The mount makes the current directory available as `/work`. Both paths are relative to that directory. Each command creates missing output directories and prints the new PNG path. Mount only a directory you intend to give the renderer read and write access to.

Keep the JSON and style reference in the project that owns them. To compare styles, reuse the same model PNG. To compare compositions, change the JSON and hold the style reference fixed.

Rebuild after changing the renderer or dependency pins. Editing scene files requires no rebuild. On another machine, clone this repository and run the same build command to target its native architecture.

## Paint with your own reference

Place your own still PNG, JPEG or WebP anywhere in the mounted project. Supply its path at runtime with `--reference`. The model PNG controls composition and the reference guides medium, color, linework and shading. No reference or preset is bundled in the Docker image.

Try an offline preview with two included examples. It validates the files and prints the prompt, inputs and proposed destination without uploading or writing anything.

```sh
docker run --rm --network none -v "${PWD}:/work:ro" ai-image-gen-pipeline paint examples/harbor.png output/art.png --reference examples/coast.png --dry-run
```

For live use, set `OPENAI_API_KEY` in the host environment. From a project with `model.png` and `references/my-style.jpg`, run

```sh
docker run --rm -e OPENAI_API_KEY -v "${PWD}:/work" ai-image-gen-pipeline paint model.png output/art.png --reference references/my-style.jpg
```

- `--palette adapt` is the default for paint. New hues may suit the subject while keeping the reference's saturation, contrast, temperature and accent balance. Use `--palette match` to request only the reference palette. These are prompt instructions, so exact colors and geometry can vary.
- `--rules path/to/style.txt` adds optional reusable directions. [Broad ink outlines](styles/american-traditional.txt) are one example. No file is read automatically. Use `--instructions "Keep the sky pale"` for one pass.
- The earlier `paint MODEL STYLE OUTPUT` syntax still works. Changing inputs requires no rebuild.

## Refine any revision

Give `refine` any saved PNG and a specific edit. Omit the reference to preserve the current style, or provide one for the requested change. The default asks to preserve everything else. Use `--instructions`, a nonempty `--rules` file, or both.

```sh
docker run --rm -e OPENAI_API_KEY -v "${PWD}:/work" ai-image-gen-pipeline refine output/art.png output/art.png --instructions "Change only the water to deep turquoise. Keep the ink edges intact."
docker run --rm -e OPENAI_API_KEY -v "${PWD}:/work" ai-image-gen-pipeline refine output/art.png output/art.png --reference references/ink.png --instructions "Use the reference only for the outlines."
```

Both commands branch from the first painting. Starting with only `art.png`, the results are `art-v2.png` and `art-v3.png`. To build on the water change instead, select `output/art-v2.png` as the input. The original stays untouched.

### Revision history

All three commands use the first available filename and protect existing outputs. The overwrite flag has been removed. Each PNG gets a neighboring `.png.json` file.

- **Render** saves the scene as it was rendered. Copy and edit that snapshot to branch from an earlier layout, or pass it straight to `render` to reproduce the model.
- **Paint and refine** save the full prompt, request settings, source paths, dimensions and SHA-256 fingerprints. Keep original reference files available. The recipe contains no image bytes or credentials. Treat prompts and paths as private. Generative results can differ between calls.

### Provider and cost

Live paint and refine send the input images and prompt to the [OpenAI image edits API](https://developers.openai.com/api/reference/resources/images/methods/edit) and incur charges. The painter strips image metadata, sets `store: false` and does not automatically retry failed requests. Both commands support `--dry-run` without a key.

The default engine is `gpt-image-2.6-flare` at medium quality. Use `--quality low` for drafts or try `--engine gpt-image-2.6-sunburst --quality high` for detail. The painter requests a canvas near one megapixel with the closest practical aspect ratio between 1:3 and 3:1.

## Start in 2D

```json
{
  "size": [400, 240],
  "background": "#fff4df",
  "points": {"left": [60, 180], "right": [340, 180]},
  "objects": [
    {"type": "plane", "points": ["left", [200, 40], "right"], "color": "#387d79"},
    {"type": "path", "points": ["left", "right"], "width": 5},
    {"type": "curve", "points": ["left", [200, 5], "right"], "width": 3},
    {"type": "point", "at": [200, 40], "radius": 8, "color": "#cf5634"}
  ]
}
```

Without a camera the upper left is [0, 0], X increases right, Y increases down and one unit equals one pixel. Every coordinate accepts [x, y] or [x, y, z]. Omitted Z is zero. Larger Z is closer in this mode. A coordinate can also be the name of a literal coordinate in the top-level `points` dictionary.

Only `objects` is required. Defaults are `size` [1024, 1024], `background` "#ffffff" and `samples` 2. Samples sets the resolution multiplier on each axis before Lanczos downsampling. Use 1 for quick drafts or up to 4 for smoother edges. Each output dimension is limited to 16384 and the internal image to 64 million pixels. Large images need at least 11 bytes per internal pixel for color and depth.

## Fix the camera in 3D

Add a top-level `camera` object. To try perspective on the harbor, replace its camera with this value.

```json
{
  "position": [8, 7, 12],
  "target": [0, 1.85, 0],
  "up": [0, 1, 0],
  "projection": "perspective",
  "fov": 42,
  "near": 0.01
}
```

Position and target are required world-space triples. The camera looks from position toward target. Default up is positive Y. Choose a nonparallel up vector such as [0, 0, -1] for a straight overhead view. Framing stays fixed as objects move. Horizontal coverage follows the image aspect ratio.

* `orthographic` is the default. Set `height` to the visible vertical span in world units (default 10).
* `perspective` uses a vertical `fov` in degrees, strictly between 0 and 180 (default 45).
* `near` is the positive clipping distance along the viewing direction (default 0.01). Geometry crossing this plane is clipped.

## Geometry

Every drawable accepts an opaque `color` in #RRGGBB format (default #20242a). Widths and radii are positive output pixels, independent of distance and transform scale. Later objects win depth ties, so a plane can carry coplanar details.

| Type | Fields |
| --- | --- |
| `point` | `at` gives the center of a disc. `radius` defaults to 3. |
| `path` | `points` connects at least two vertices with round-ended segments. `closed` defaults to false and `width` to 2. |
| `curve` | `points` gives the start, one or two control points, and end of a quadratic or cubic Bézier. `steps` sets the segment count (1–4096, default 64). `width` defaults to 2. |
| `plane` | `points` traces the perimeter of a filled, two-sided planar polygon with at least three vertices. Concave outlines work. Use a separate path for an outline. |
| `mesh` | `points` is a vertex list. Each entry in `faces` has zero-based `indices` in perimeter order and an optional face `color` overriding the mesh color. |
| `group` | `objects` is an array of children in local coordinates. |
| `instance` | `name` selects an object array from the top-level `definitions` dictionary. See the block and post in [harbor.json](examples/harbor.json). |

Every object can take `scale` (nonzero number or XYZ triple), `rotate` (XYZ degrees) and `translate` (XY or XYZ). Local coordinates are scaled about the origin, rotated around X, then Y, then Z using the right-hand rule, then translated. Parent transforms apply last. In pixel mode positive Z rotation appears clockwise.

Use simple polygon boundaries without holes or self-intersections. Split warped surfaces into triangles. Faces use explicit flat colors. Lighting, transparency, textures, solid modeling operations and the painter are outside this first pass.

## Verify

Build the image first, then run the tests from the repository root. The read-only mount supplies the tests and reference images. The renderer comes from the image.

```sh
docker run --rm -v "${PWD}:/work:ro" --entrypoint python ai-image-gen-pipeline -P -m unittest discover -s tests -v
```

Painter tests simulate the API and never require a key. Renderer tests include pixel comparisons against the example PNGs. Render drafts to the ignored `output/` directory.
