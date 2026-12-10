"""Round-trip nested folder paths through the public exporter and check overlapping layers."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from PIL import Image
from psd_tools import PSDImage


class LayerGroupsTest(unittest.TestCase):
    def test_nested_and_interleaved_groups_keep_stack(self):
        exporter = Path(__file__).resolve().parents[1] / "scripts" / "image2psd.py"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name, color in [("base", "white"), ("tube", "red"), ("leaf", "green"), ("tip", "blue")]:
                Image.new("RGB", (64, 48), color).save(root / f"{name}.png")
            layers = [
                {"file": "base.png", "group": ["背景"]},
                {"file": "tube.png", "group": ["产品"]},
                {"type": "text", "name": "label", "text": "A", "font_size": 16, "group": ["产品", "文字"]},
                {"file": "leaf.png"},
                {"file": "tip.png", "group": ["产品"]},
            ]
            for with_type in (True, False):
                manifest = root / "poster.json"
                manifest.write_text(json.dumps({"layers": [l for l in layers if with_type or "text" not in l]}))
                subprocess.run([sys.executable, str(exporter), "assemble", "--manifest", str(manifest)],
                               capture_output=True, check=True)
                doc = PSDImage.open(root / "poster.psd")
                self.assertEqual([l.name for l in doc], ["背景", "产品", "leaf.png", "产品"])
                self.assertTrue(doc[1].is_group())
                if with_type:
                    self.assertEqual(doc[1][1][0].text, "A")
                self.assertEqual(doc.composite(force=True).getpixel((5, 5))[:3], (0, 0, 255))
                doc[-1].visible = False
                self.assertEqual(doc.composite(force=True).getpixel((5, 5))[:3], (0, 128, 0))
