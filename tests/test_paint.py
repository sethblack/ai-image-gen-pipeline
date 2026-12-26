import base64
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from io import BytesIO, StringIO
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

from PIL import Image

from src.paint import canvas, main


class PainterTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.model = root / "model.png"
        self.style = root / "style.jpg"
        self.rules = root / "style.txt"
        self.output = root / "new" / "painting.png"
        Image.new("RGB", (32, 26), "red").save(self.model)
        Image.new("RGB", (10, 10), "blue").save(self.style)
        self.rules.write_text("Use soft ink.", encoding="utf-8")
        self.api = self.enterContext(patch("src.paint.urlopen"))
        self.enterContext(patch.dict(os.environ, {"OPENAI_API_KEY": "test-secret"}))

    def invoke(self, *options):
        argv = ["paint", str(self.model), str(self.style), str(self.output),
                "--rules", str(self.rules), *options]
        with patch("sys.argv", argv), redirect_stdout(StringIO()) as out:
            main()
            return out.getvalue()

    def fails(self, message, *options):
        with patch("sys.stderr", new_callable=StringIO) as err:
            with self.assertRaises(SystemExit):
                self.invoke(*options)
            self.assertIn(message, err.getvalue())
            self.assertNotIn("test-secret", err.getvalue())

    def test_dry_run(self):
        os.environ.pop("OPENAI_API_KEY")
        summary = json.loads(self.invoke("--dry-run"))
        self.assertIn("Use soft ink.", summary["prompt"])
        self.assertNotIn("images", summary)
        self.assertFalse(self.output.parent.exists())
        self.fails("OPENAI_API_KEY")
        self.api.assert_not_called()

    def test_paint(self):
        encoded = base64.b64encode(self.model.read_bytes()).decode()
        self.api.return_value = BytesIO(json.dumps({"data": [{"b64_json": encoded}]}).encode())
        self.invoke("--quality", "high")
        req = self.api.call_args.args[0]
        self.assertEqual(req.get_header("Authorization"), "Bearer test-secret")
        body = json.loads(req.data)
        self.assertFalse(body["store"])
        self.assertEqual(body["quality"], "high")
        self.assertEqual(body["size"], "1024x832")
        sizes = []
        for ref in body["images"]:
            data = base64.b64decode(ref["image_url"].split(",")[1])
            with Image.open(BytesIO(data)) as image:
                sizes.append(image.size)
        self.assertEqual(sizes, [(32, 26), (10, 10)])
        with Image.open(self.output) as result:
            self.assertEqual(result.getpixel((0, 0)), (255, 0, 0))

    def test_new_reference_and_palette(self):
        other = self.style.with_suffix(".webp")
        Image.new("RGB", (42, 16), "orange").save(other)
        argv = ["paint", str(self.model), str(self.output), "--reference", str(other),
                "--dry-run"]
        with patch("sys.argv", argv), redirect_stdout(StringIO()) as out:
            main()
        preview = json.loads(out.getvalue())
        self.assertEqual(preview["inputs"]["reference"]["size"], [42, 16])
        self.assertIn("Additional hues", preview["prompt"])
        self.assertNotIn("ink", preview["prompt"])
        self.assertNotIn("flower", preview["prompt"])
        strict = json.loads(self.invoke("--dry-run", "--palette", "match"))
        self.assertIn("Restrict", strict["prompt"])
        self.assertNotEqual(strict["inputs"]["reference"], preview["inputs"]["reference"])

    def test_refine_with_reference(self):
        argv = ["refine", str(self.model), "--reference", str(self.style),
                str(self.output), "--instructions", "Only adjust line weight", "--dry-run"]
        with patch("sys.argv", argv), redirect_stdout(StringIO()) as out:
            main("refine")
        preview = json.loads(out.getvalue())
        self.assertEqual(preview["inputs"]["reference"]["path"], str(self.style))
        self.assertIn("Only adjust line weight", preview["prompt"])
        self.assertNotIn("Additional hues", preview["prompt"])

    def test_refine_same_path(self):
        original = self.model.read_bytes()
        encoded = base64.b64encode(original).decode()
        self.api.return_value = BytesIO(json.dumps({"data": [{"b64_json": encoded}]}).encode())
        argv = ["refine", str(self.model), str(self.model), "--instructions", "Blue sky"]
        with patch("sys.argv", argv), redirect_stdout(StringIO()) as out:
            main("refine")
        new = self.model.with_name("model-v2.png")
        self.assertEqual(out.getvalue().strip(), str(new))
        self.assertTrue(new.exists())
        self.assertEqual(self.model.read_bytes(), original)
        recipe = new.with_suffix(".png.json").read_text()
        self.assertNotIn("test-secret", recipe)
        self.assertNotIn("base64", recipe)
        self.assertIn("Blue sky", recipe)
        body = json.loads(self.api.call_args.args[0].data)
        self.assertEqual(len(body["images"]), 1)
        self.assertNotIn("image 2", body["prompt"])

    def test_protect_files(self):
        self.output = self.model.with_name("old.png")
        self.output.write_bytes(b"previous")
        preview = json.loads(self.invoke("--dry-run"))
        self.assertTrue(preview["output"].endswith("old-v2.png"))
        self.api.return_value = BytesIO(b'{"data":[]}')
        self.fails("no usable PNG")
        self.assertEqual(self.output.read_bytes(), b"previous")
        self.assertFalse(self.output.with_name("old-v2.png").exists())

    def test_api_error(self):
        self.api.side_effect = HTTPError("url", 401, "test-secret", {}, BytesIO(b"{}"))
        self.fails("HTTP 401")
        self.assertFalse(self.output.exists())

    def test_canvas(self):
        for w, h in [(1, 3), (3, 1), (1, 1), (37, 61), (640, 400)]:
            x, y = map(int, canvas(w, h).split("x"))
            self.assertAlmostEqual(x / y, w / h, delta=0.01)
            self.assertEqual((x % 16, y % 16), (0, 0))
        with self.assertRaises(ValueError):
            canvas(4, 1)
