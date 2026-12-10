"""Fast path end to end: a synthetic poster -> spec -> build -> native type, snapped shapes, clean background."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from PIL import Image, ImageDraw, ImageFont

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import fonts  # noqa: E402


class FastPathTest(unittest.TestCase):
    def test_poster_to_layers(self):
        face = fonts.pick("SUMMER SALE", "sans", "bold")
        if face is None:
            self.skipTest("no Latin sans font installed")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            img = Image.new("RGB", (600, 400), (246, 242, 236))
            d = ImageDraw.Draw(img)
            d.rectangle([380, 20, 560, 380], fill=(196, 40, 40))  # big flat colour block (behind the card)
            d.rounded_rectangle([60, 120, 420, 300], radius=24, fill=(255, 255, 255))  # card
            font = ImageFont.truetype(face.path, 44, index=face.index)
            d.text((90, 180), "SUMMER SALE", font=font, fill=(30, 30, 30))
            img.save(root / "poster.png")
            run = [sys.executable, str(SCRIPTS / "psdkit.py")]
            out = subprocess.run(run + ["prep", str(root / "poster.png"), "--out", str(root / "p"), "--ocr", "none",
                                        "--subject", "none"], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(out.returncode, 0, out.stderr)
            spec = {"image": "original_reference.png", "layers": [
                {"name": "paper", "kind": "background", "group": "bg"},
                {"name": "block", "kind": "color", "area": [370, 10, 570, 390], "group": "bg"},
                {"name": "card", "kind": "shape", "box": [52, 113, 428, 309], "group": "card"},
                {"name": "title", "text": "SUMMER SALE", "box": [85, 175, 400, 235], "group": "card"},
            ]}
            (root / "p" / "spec.json").write_text(json.dumps(spec), "utf-8")
            out = subprocess.run(run + ["build", str(root / "p" / "spec.json"), "--layers-zip"], capture_output=True, text=True,
                                 encoding="utf-8")
            self.assertEqual(out.returncode, 0, out.stderr)
            report = json.loads(out.stdout)
            self.assertEqual(report["layers"], 4)
            card = report["shapes"]["card/card"]
            for got, want in zip(card["box"], [60, 120, 420, 300]):
                self.assertLessEqual(abs(got - want), 2, card)
            self.assertGreater(card["radius"], 12)
            self.assertLess(report["diff_mean"], 3.0)
            if report["text_layers"]:  # Node available: a real type layer comes back from the file
                self.assertTrue(any("SUMMER SALE" in line for line in report["tree"]), report["tree"])
            self.assertFalse((root / "p" / "layer_sources").exists())  # intermediates are cleaned up
            background = Image.open(sorted((root / "p" / "psd_full_canvas_layers").glob("*.png"))[0]).convert("RGB")
            for xy in [(200, 200), (470, 200), (300, 150)]:  # under the text, the colour block and the card
                self.assertLess(sum(abs(a - b) for a, b in zip(background.getpixel(xy), (246, 242, 236))), 18, xy)


if __name__ == "__main__":
    unittest.main()
