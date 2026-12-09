"""Exercise the public exporter with an unavailable font and native text between pixel layers."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from PIL import Image
from psd_tools import PSDImage


class EditableTypeTest(unittest.TestCase):
    def test_fallback_content_and_stack(self):
        exporter = Path(__file__).resolve().parents[1] / "scripts" / "image2psd.py"
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            Image.new("RGB", (120, 50), "white").save(work / "base.png")
            Image.new("RGBA", (5, 5), "red").save(work / "front.png")
            caption = {"type": "text", "name": "caption", "text": "ABC",
                       "font": "MissingFont-0000", "color_spans": [
                           {"text": "A", "color": "#ff0000"}, {"text": "BC", "color": "#000000"}],
                       "ink_box": [8, 8, 72, 22], "font_size": 24}
            for value in ("ABC", "AXC"):
                caption["text"] = value
                caption["color_spans"][1]["text"] = value[1:]
                manifest = work / "manifest.json"
                manifest.write_text(json.dumps({"layers": [
                    {"file": "base.png"}, caption, {"file": "front.png"}]}))
                path = work / "caption.psd"
                subprocess.run([sys.executable, str(exporter), "assemble", "--manifest",
                                str(manifest), "--output", str(path)], check=True, capture_output=True)
                document = PSDImage.open(path)
                self.assertEqual([l.kind for l in document], ["pixel", "type", "pixel"])
                layer = document[1]
                self.assertEqual(layer.text, value)
                self.assertEqual(layer.engine_dict["StyleRun"]["RunLengthArray"][0], 1)
                fonts = [str(f["Name"]) for f in layer.resource_dict["FontSet"]]
                self.assertTrue(any("MissingFont" not in f and "AdobeInvis" not in f for f in fonts))
                self.assertFalse(any("MissingFont" in f for f in fonts))


if __name__ == "__main__":
    unittest.main()
