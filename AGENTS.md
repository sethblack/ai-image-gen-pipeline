# Working on the image pipeline

## Scope

- Keep the model pass deterministic, local and usable from another working directory. Use the Docker CLI documented in README.md for every render.
- Keep scene interpretation, references and transforms in `src/render.py`. Camera math, clipping, triangulation, depth and sampling belong in `src/raster.py`.
- Keep style references, provider calls and credentials out of the renderer. The painter in `src/paint.py` takes the selected PNG first and the user reference second. Refine can operate without a reference. Never hardcode a style, subject or palette. Route every output through `src/revisions.py` to preserve prior PNGs and recipes. Keep `--dry-run` offline. Use mocked responses in tests and never bake keys into images.
- Keep project-specific scenes and style assets in their owning projects. Use small original fixtures here.

## Making changes

- Build and test exclusively through Docker using the commands in README.md. Rebuild before testing code changes. Keep pins in `requirements.txt`. The image runs `requirements.py` during the build.
- Preserve the default top-left pixel coordinate system, fixed camera framing, screen-space stroke sizes and depth tie behavior. Explain intentional format changes in README.md and add a focused test.
- For rendering changes, render both example scenes into `output/` and inspect them. Check orientation, clipping, overlaps and thin strokes. Update tracked example PNGs only for intentional changes and explain the visible difference.
- Keep malformed input errors actionable. Never evaluate scene strings as code. Avoid storing generated project output, API keys or private style images in Git.
