"""Resolve a usable local font face, including its collection index and PSD name."""
import os
import shutil
import subprocess
import sys
from functools import lru_cache
from pathlib import Path

from fontTools.ttLib import TTFont
from PIL import ImageFont


@lru_cache(maxsize=64)
def face_info(path, index):
    with TTFont(path, fontNumber=index, lazy=True) as face:
        return face["name"].getDebugName(6), set(face.getBestCmap() or {})


@lru_cache(maxsize=64)
def candidates(family, cjk):
    if shutil.which("fc-match"):
        default = "sans-serif"
        if sys.platform == "darwin":
            default = "PingFang SC" if cjk else "Helvetica Neue"
        elif os.name == "nt":
            default = "Microsoft YaHei" if cjk else "Segoe UI"
        pattern = (f"{family},{default}" if family else default) + (":lang=zh-cn" if cjk else "")
        rows = subprocess.check_output(
            ["fc-match", "-s", "-f", "%{file}\t%{index}\n", "--", pattern], text=True,
        )
        return [(Path(name), int(index or 0)) for name, index in
                (row.rsplit("\t", 1) for row in rows.splitlines())]
    if sys.platform == "darwin":
        paths = list(Path("/System/Library/AssetsV2").glob("*Font*/*/AssetData/PingFang.ttc"))
        defaults = [(p, 3) for p in paths] if cjk else []
        defaults += [(Path("/System/Library/Fonts/Helvetica.ttc"), 0),
                     (Path("/System/Library/Fonts/Supplemental/Arial Unicode.ttf"), 0)]
    elif os.name == "nt":
        root = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
        defaults = [(root / f, 0) for f in ("msyh.ttc", "segoeui.ttf", "arial.ttf")]
    else:
        defaults = [(Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"), 0)]
    if family:
        try:
            requested = ImageFont.truetype(family, 12)
            defaults.insert(0, (Path(requested.path), requested.index))
        except OSError:
            pass
    return defaults


def resolve_font(text, spec, base_dir, size):
    required = {ord(c) for c in text if not c.isspace()}
    cjk = any(0x2e80 <= c <= 0x9fff or 0xac00 <= c <= 0xd7af or c >= 0x20000 for c in required)
    hint = spec.get("font", "")
    path = base_dir / (spec.get("font_path") or hint)
    explicit = [(path, int(spec.get("font_index", 0)))] if path.is_file() else []
    for file, index in explicit + candidates(hint if not explicit else "", cjk):
        if file.is_file():
            name, cmap = face_info(file, index)
            if name and required <= cmap:
                return ImageFont.truetype(str(file), size, index=index), name
    raise ValueError(f"No installed font covers all characters in {text!r}. Split the line into font runs or install a covering font.")
