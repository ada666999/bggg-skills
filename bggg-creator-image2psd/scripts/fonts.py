"""Portable font lookup for macOS, Windows and Linux (no fontconfig needed).

Roles map to fonts that ship with each OS, after any Source Han / Noto CJK the user
installed:  sans (黑体), serif (宋体), condensed (窄体, Latin).  Weights: light, regular,
medium, semibold, bold, black.  Family names are matched against an on-disk index.
"""
from __future__ import annotations

import json
import os
import re
import sys
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from fontTools.ttLib import TTFont

EXTS = {".ttf", ".otf", ".ttc", ".otc"}
WEIGHTS = {"thin": 100, "light": 300, "regular": 400, "medium": 500, "semibold": 600,
           "bold": 700, "heavy": 800, "black": 900}
# Filename keys (lowercase, spaces/-/_ removed), best first.
ROLE_FILES = {
    ("sans", True): ["sourcehansans", "notosanscjk", "notosanssc", "notosanshans", "思源黑体", "pingfang",
                     "msyh", "hiraginosansgb", "deng", "simhei", "wqy", "droidsansfallback"],
    ("serif", True): ["sourcehanserif", "notoserifcjk", "notoserifsc", "思源宋体", "songti", "stzhongs",
                      "stsong", "simsun", "uming"],
    ("condensed", True): ["sourcehansans", "notosanscjk", "notosanshans", "pingfang", "msyh", "deng"],
    ("sans", False): ["helveticaneue", "helvetica", "arial", "segoeui", "liberationsans", "dejavusans"],
    ("serif", False): ["timesnewroman", "times", "georgia", "liberationserif", "dejavuserif"],
    ("condensed", False): ["impact", "arialn", "arialnarrow", "helveticaneue", "bahnschrift",
                           "liberationsansnarrow", "dejavusanscondensed"],
}
ROLE_FILES[("geometric", False)] = ["montserrat", "poppins", "avenirnext", "futura", "centurygothic", "gothicttf", "gothicbttf",
                                    "bahnschrift", "segoeui"]
ROLE_FILES[("geometric", True)] = ROLE_FILES[("sans", True)]
ROLE_FILES[("black", True)] = ROLE_FILES[("sans", True)]
ROLE_FILES[("black", False)] = ["arialblack", "ariblk", "helveticaneue", "seguibl", "arial"]


@dataclass(frozen=True)
class Face:
    path: str
    index: int
    family: str
    style: str
    ps: str
    weight: int
    width: int


def font_dirs() -> list[Path]:
    home = Path.home()
    if sys.platform == "darwin":
        dirs = [Path("/System/Library/Fonts"), Path("/Library/Fonts"), home / "Library/Fonts"]
        dirs += sorted(Path("/System/Library/AssetsV2").glob("com_apple_MobileAsset_Font*"))
    elif os.name == "nt":
        local = Path(os.environ.get("LOCALAPPDATA") or home / "AppData/Local")
        dirs = [Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts", local / "Microsoft/Windows/Fonts"]
    else:
        dirs = [Path("/usr/share/fonts"), Path("/usr/local/share/fonts"), home / ".local/share/fonts", home / ".fonts"]
    return [d for d in dirs if d.is_dir()]


@lru_cache(maxsize=1)
def font_files() -> tuple[str, ...]:
    seen = []
    for root in font_dirs():
        for folder, _, names in os.walk(root):
            seen += [os.path.join(folder, n) for n in names if os.path.splitext(n)[1].lower() in EXTS]
    return tuple(dict.fromkeys(seen))


def _key(text: str) -> str:
    return re.sub(r"[\s_\-.]+", "", text.lower())


def _name(font: TTFont, *ids: int) -> str:
    table = font["name"]
    for name_id in ids:
        rec = table.getName(name_id, 3, 1, 0x409) or table.getName(name_id, 1, 0, 0)
        if rec:
            return rec.toUnicode()
        for rec in table.names:
            if rec.nameID == name_id:
                try:
                    return rec.toUnicode()
                except UnicodeDecodeError:
                    continue
    return ""


def _face_count(path: str) -> int:
    if not path.lower().endswith((".ttc", ".otc")):
        return 1
    with open(path, "rb") as fh:
        head = fh.read(12)
    return int.from_bytes(head[8:12], "big") if head[:4] == b"ttcf" else 1


@lru_cache(maxsize=None)
def faces(path: str) -> tuple[Face, ...]:
    out = []
    for index in range(_face_count(path)):
        try:
            with TTFont(path, fontNumber=index, lazy=True) as font:
                os2 = font["OS/2"] if "OS/2" in font else None
                out.append(Face(path, index, _name(font, 16, 1), _name(font, 17, 2), _name(font, 6),
                                os2.usWeightClass if os2 else 400, os2.usWidthClass if os2 else 5))
        except Exception:
            continue
    return tuple(out)


@lru_cache(maxsize=256)
def cmap(face: Face) -> frozenset:
    with TTFont(face.path, fontNumber=face.index, lazy=True) as font:
        return frozenset(font.getBestCmap() or {})


def covers(face: Face, text: str) -> bool:
    return {ord(c) for c in text if not c.isspace()} <= cmap(face)


def is_cjk(text: str) -> bool:
    return any(0x2E80 <= ord(c) <= 0x9FFF or 0xAC00 <= ord(c) <= 0xD7AF or 0xF900 <= ord(c) <= 0xFAFF
               or ord(c) >= 0x20000 for c in text)


def _weight(value) -> int:
    if isinstance(value, (int, float)):
        return int(value)
    return WEIGHTS.get(str(value or "regular").lower(), 400)


def _score(face: Face, weight: int, condensed: bool, cjk: bool) -> float:
    score = abs(face.weight - weight)
    score += 300 * (face.width > 4) if condensed else 300 * (face.width < 5)
    name = f"{face.family} {face.ps}"
    if cjk and re.search(r"\b(SC|GB|CN|Hans)\b|SC-|简", name):
        score -= 50  # simplified-Chinese face of a multi-region collection
    if re.search(r"italic|oblique", f"{face.style} {face.ps}", re.I):
        score += 500
    return score


def role_faces(role: str, cjk: bool) -> list[list[Face]]:
    """Candidate families for a role, best first; each entry lists that family's faces."""
    files = font_files()
    groups = []
    for key in ROLE_FILES.get((role, cjk), ROLE_FILES[("sans", cjk)]):
        group = [face for f in files if key in _key(os.path.basename(f)) for face in faces(f)]
        if group:
            groups.append(group)
    return groups


def pick(text: str, role: str = "sans", weight="regular") -> Face | None:
    """Installed face of `role` closest to `weight` that has every glyph of `text`."""
    cjk = is_cjk(text)
    want = _weight("black" if role == "black" else weight)
    fallback = None
    for group in role_faces(role, cjk) + ([] if cjk else role_faces(role, True)):
        for face in sorted(group, key=lambda f: _score(f, want, role == "condensed", cjk)):
            if covers(face, text):
                if abs(face.weight - want) <= 50:
                    return face  # first family (by preference) that has this weight
                if fallback is None or abs(face.weight - want) < abs(fallback.weight - want):
                    fallback = face
                break
    return fallback


def index_path() -> Path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from run import ROOT
    return ROOT / "font-index.json"


@lru_cache(maxsize=1)
def family_index() -> list[dict]:
    """Names of every installed face; cached on disk, refreshed when font files change."""
    path = index_path()
    cached = {}
    if path.exists():
        try:
            cached = {row["path"] + f"#{row['index']}": row for row in json.loads(path.read_text("utf-8"))}
        except (ValueError, KeyError):
            cached = {}
    rows = []
    for f in font_files():
        mtime = int(os.path.getmtime(f))
        hit = [r for k, r in cached.items() if k.startswith(f + "#") and r.get("mtime") == mtime]
        if hit:
            rows += hit
            continue
        for index in range(_face_count(f)):
            try:
                with TTFont(f, fontNumber=index, lazy=True) as font:
                    names = {rec.toUnicode() for rec in font["name"].names if rec.nameID in (1, 4, 6, 16)
                             and rec.isUnicode()}
            except Exception:
                continue
            rows.append({"path": f, "index": index, "mtime": mtime, "names": sorted(names)})
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(rows, ensure_ascii=False), "utf-8")
    except OSError:
        pass
    return rows


def lookup(query: str, text: str = "", weight="regular") -> Face | None:
    """A family name, PostScript name or font file path -> best covering face."""
    if os.path.isfile(query):
        options = list(faces(query))
    else:
        want = _key(query)
        options = [face for row in family_index() if any(want == _key(n) or want in _key(n) for n in row["names"])
                   for face in faces(row["path"]) if face.index == row["index"]]
    options = [f for f in options if not text or covers(f, text)]
    return min(options, key=lambda f: _score(f, _weight(weight), False, is_cjk(text)), default=None)
