"""Run with Python and psd-tools installed. The exporter only needs Pillow and NumPy."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from PIL import Image
from psd_tools import PSDImage


class LayerOrderTest(unittest.TestCase):
    def test_exported_layers_preserve_occlusion(self):
        exporter = Path(__file__).resolve().parents[1] / "scripts" / "image2psd.py"
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            specs = []
            for name, size, color, offset in [
                ("底图", 6, "blue", 0),
                ("商品", 4, "red", 1),
                ("前景", 2, "yellow", 2),
            ]:
                filename = name + ".png"
                Image.new("RGB", (size, size), color).save(work / filename)
                specs.append(dict(name=name, file=filename, x=offset, y=offset))
            manifest = work / "manifest.json"
            manifest.write_text(json.dumps({"layers": specs}), encoding="utf-8")
            output = work / "result.psd"
            subprocess.run(
                [sys.executable, str(exporter), "assemble", "--manifest", str(manifest),
                 "--output", str(output)], check=True, capture_output=True,
            )

            document = PSDImage.open(output)
            self.assertEqual([layer.name for layer in document], ["底图", "商品", "前景"])
            canvas = Image.new("RGBA", document.size)
            for layer in document:
                canvas.alpha_composite(layer.topil().convert("RGBA"), (layer.left, layer.top))
            for xy, expected in [((0, 0), (0, 0, 255)), ((1, 1), (255, 0, 0)),
                                 ((2, 2), (255, 255, 0))]:
                self.assertEqual(canvas.getpixel(xy), (*expected, 255))


if __name__ == "__main__":
    unittest.main()
