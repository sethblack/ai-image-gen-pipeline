# Working on the image pipeline

## Scope

- Keep the model pass deterministic, local and usable from another working directory. The public entry points are `python render.py scene.json model.png` and `render(scene_dict)`.
- Keep scene interpretation, references and transforms in `render.py`. Camera math, clipping, triangulation, depth and sampling belong in `raster.py`.
- Keep style references, provider calls and credentials out of the renderer. A future painter should consume the saved model PNG and a separate style image.
- Keep project-specific scenes and style assets in their owning projects. Use small original fixtures here.

## Making changes

- Use Python 3.13 and install `requirements.txt` in a local virtual environment. Run `python -m unittest discover -s tests -v` with that interpreter.
- Preserve the default top-left pixel coordinate system, fixed camera framing, screen-space stroke sizes and depth tie behavior. Explain intentional format changes in README.md and add a focused test.
- For rendering changes, render both example scenes into `output/` and inspect them. Check orientation, clipping, overlaps and thin strokes. Update tracked example PNGs only for intentional changes and explain the visible difference.
- Keep malformed input errors actionable. Never evaluate scene strings as code. Avoid storing generated project output, API keys or private style images in Git.
