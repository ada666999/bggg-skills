"""Install check: draw a small poster, then run prep -> build with this computer's real OCR / subject / font setup.

    python3 scripts/run.py selfcheck.py          (Windows: py -3 scripts\\run.py selfcheck.py)

Prints one JSON summary and exits non-zero when something a user would notice is broken.
"""
import json
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import fonts  # noqa: E402

TITLE, LATIN = "夏日焕新 全场五折", "SUMMER SALE"


def poster(path: Path) -> None:
    w, h = 900, 1200
    y = np.linspace(0, 1, h)[:, None, None]
    img = Image.fromarray((np.array([236, 244, 250]) * (1 - y) + np.array([196, 222, 240]) * y).repeat(w, 1)
                          .astype(np.uint8))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([90, 700, 810, 1080], radius=36, fill=(255, 255, 255))
    d.ellipse([360, 250, 540, 430], fill=(233, 196, 170))                  # a simple figure for the subject mask
    d.rounded_rectangle([300, 420, 600, 690], radius=80, fill=(200, 60, 60))
    for text, y0, size, role in [(TITLE, 90, 64, "sans"), (LATIN, 800, 72, "sans")]:
        face = fonts.pick(text, role, "bold")
        if face:
            font = ImageFont.truetype(face.path, size, index=face.index)
            x0 = (w - d.textlength(text, font=font)) / 2
            d.text((x0, y0), text, font=font, fill=(30, 40, 60))
    img.save(path)


def run(*args) -> dict:
    out = subprocess.run([sys.executable, str(HERE / "psdkit.py"), *args], capture_output=True, text=True,
                         encoding="utf-8")
    if out.returncode:
        raise SystemExit(f"psdkit {args[0]} failed:\n{(out.stderr or out.stdout)[-1500:]}")
    return json.loads(out.stdout)


def main() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    work = Path(tempfile.mkdtemp(prefix="image2psd-selfcheck-"))
    try:
        poster(work / "poster.png")
        t = time.time()
        prep = run("prep", str(work / "poster.png"), "--out", str(work / "p"))
        t_prep = time.time() - t
        ocr = json.loads((work / "p" / "ocr.json").read_text("utf-8"))
        t = time.time()
        build = run("build", str(work / "p" / "spec.json"))
        t_build = time.time() - t
        found = " ".join(line["text"] for line in ocr).replace(" ", "")
        node = bool(shutil.which("node"))
        summary = {
            "python": sys.version.split()[0], "platform": sys.platform, "node": node,
            "prep_seconds": round(t_prep, 1), "build_seconds": round(t_build, 1),
            "ocr_lines": [line["text"] for line in ocr], "subject_mask": (work / "p/masks/subject_all.png").is_file(),
            "layers": build["layers"], "text_layers": build["text_layers"], "fonts": sorted(set(build["fonts"].values())),
            "diff_mean": build["diff_mean"], "warnings": build["warnings"] + prep.get("notes", []),
        }
        problems = []
        if "SUMMER" not in found.upper():
            problems.append("OCR did not read the English line")
        if node and not build["text_layers"]:
            problems.append("Node is installed but no editable text layer was written")
        if build["diff_mean"] > 6:
            problems.append(f"rebuilt poster differs too much from the original (diff {build['diff_mean']})")
        summary["ok"], summary["problems"] = not problems, problems
        print(json.dumps(summary, ensure_ascii=False, indent=1))
        sys.exit(1 if problems else 0)
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main()
