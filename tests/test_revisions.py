import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from src.render import main
from src.revisions import save_revision


class RevisionTests(unittest.TestCase):
    def test_branch_from_scene_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            scene = root / "source.json"
            output = root / "model.png"
            snapshot = root / "model.png.json"
            for source, shade in [(scene, "#ff0000"), (scene, "#0000ff"), (snapshot, None)]:
                if shade:
                    source.write_text(json.dumps(dict(size=[10, 10], background=shade, objects=[])))
                with patch("sys.argv", ["render", str(source), str(output)]), redirect_stdout(StringIO()):
                    main()
            self.assertEqual(json.loads(snapshot.read_text())["background"], "#ff0000")
            for name, red in [("model", 255), ("model-v2", 0), ("model-v3", 255)]:
                with Image.open(root / f"{name}.png") as image:
                    self.assertEqual(image.getpixel((0, 0))[0], red)

    def test_parallel_writers_and_existing_recipe(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "out.png.json").write_text("keep")

            def write(i):
                return save_revision(root / "out.png", Image.new("L", (1, 1), i), {"i": i})

            with ThreadPoolExecutor(4) as pool:
                paths = list(pool.map(write, range(8)))
            self.assertEqual(len(set(paths)), 8)
            self.assertEqual((root / "out.png.json").read_text(), "keep")
            for path in paths:
                with Image.open(path) as image:
                    self.assertEqual(image.getpixel((0, 0)), json.loads(path.with_suffix(".png.json").read_text())["i"])
