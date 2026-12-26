"""Route Docker commands while preserving the original two-path renderer CLI."""

import sys


def main():
    if sys.argv[1:] in ([], ["--help"], ["-h"]):
        print("Usage: ai-image-gen-pipeline [render] SCENE.json MODEL.png")
        print("       ai-image-gen-pipeline paint MODEL.png OUT.png --reference STYLE")
        print("       ai-image-gen-pipeline refine INPUT.png OUT.png --instructions TEXT")
        print("Run render --help, paint --help or refine --help for options.")
        return
    if sys.argv[1] in ("paint", "refine"):
        from .paint import main as run

        run(sys.argv.pop(1))
    else:
        from .render import main as run

        if sys.argv[1] == "render":
            sys.argv.pop(1)
        run()


if __name__ == "__main__":
    main()
