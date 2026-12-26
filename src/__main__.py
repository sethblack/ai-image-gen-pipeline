"""Route Docker commands while preserving the original two-path renderer CLI."""

import sys


def main():
    if sys.argv[1:] in ([], ["--help"], ["-h"]):
        print("Usage: ai-image-gen-pipeline [render] SCENE.json MODEL.png")
        print("       ai-image-gen-pipeline paint MODEL.png STYLE FINAL.png [options]")
        print("Run render --help or paint --help for more information.")
        return
    if sys.argv[1] == "paint":
        from .paint import main as run
        sys.argv.pop(1)
    else:
        from .render import main as run
        if sys.argv[1] == "render":
            sys.argv.pop(1)
    run()


if __name__ == "__main__":
    main()
