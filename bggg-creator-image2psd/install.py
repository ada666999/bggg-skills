#!/usr/bin/env python3
"""Make this skill available to every coding agent on this computer (macOS, Windows, Linux).

    python3 install.py            link into each agent's skills folder that exists here
    python3 install.py --setup    ...and install the Python / Node dependencies now
    python3 install.py --list     only show what would be linked
    python3 install.py --remove   take the links out again
    python3 install.py --all      also every other ~/.<agent>/skills folder that already holds skills
    python3 install.py --to DIR   also link into DIR (any other agent's skills folder)

Windows: py -3 install.py   (symlink if allowed, otherwise a directory junction, otherwise a copy)
The skill folder stays where it is; agents see it through the links, so updates apply everywhere.
"""
import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parent
NAME = SRC.name
HOME = Path.home()
COPY_MARK = ".bggg-copy"
# (agent, skills folder). A folder counts when its agent's home folder exists.
KNOWN = [
    ("Claude Code", HOME / ".claude/skills"),
    ("Codex", Path(os.environ.get("CODEX_HOME") or HOME / ".codex") / "skills"),
    ("Agents 通用目录 (豆包 / Trae Solo / Codex)", HOME / ".agents/skills"),
    ("Gemini CLI", HOME / ".gemini/skills"),
    ("Antigravity", HOME / ".gemini/antigravity/skills"),
    ("Antigravity CLI", HOME / ".gemini/antigravity-cli/skills"),
    ("Antigravity config", HOME / ".gemini/config/skills"),
    ("Cursor", HOME / ".cursor/skills"),
    ("Windsurf", HOME / ".codeium/windsurf/skills"),
    ("Windsurf", HOME / ".windsurf/skills"),
    ("Trae", HOME / ".trae/skills"),
    ("Trae CN", HOME / ".trae-cn/skills"),
    ("Qoder", HOME / ".qoder/skills"),
    ("Kiro", HOME / ".kiro/skills"),
    ("GitHub Copilot", HOME / ".copilot/skills"),
    ("OpenCode", HOME / ".config/opencode/skills"),
]
GROK = HOME / ".grok/skills"


def targets(extra, scan):
    found, seen = [], {SRC.parent.resolve()}
    for agent, folder in KNOWN:
        if folder.parent.is_dir() and folder.resolve() not in seen:
            found.append((agent, folder))
            seen.add(folder.resolve())
    # any other ~/.<agent>/skills folder that already holds skills
    for folder in (sorted(HOME.glob(".*/skills")) + sorted(HOME.glob(".config/*/skills"))) * scan:
        if folder.resolve() in seen or folder.parent.name == ".grok" or not folder.is_dir():
            continue
        if any((sub / "SKILL.md").is_file() for sub in folder.iterdir() if sub.is_dir()):
            found.append((folder.parent.name.lstrip("."), folder))
            seen.add(folder.resolve())
    for d in extra:
        found.append(("--to", Path(d).expanduser()))
    return found


def same(dst: Path) -> bool:
    try:
        return dst.resolve() == SRC
    except OSError:
        return False


def is_junction(path: Path) -> bool:
    if hasattr(os.path, "isjunction"):  # Python 3.12+
        return os.path.isjunction(path)
    try:  # older Windows Pythons: readlink also reads junctions, and fails on a plain folder
        return os.name == "nt" and not path.is_symlink() and bool(os.readlink(path))
    except (OSError, ValueError):
        return False


def link(dst: Path) -> str:
    dst.parent.mkdir(parents=True, exist_ok=True)
    try:
        dst.symlink_to(SRC, target_is_directory=True)
        return "linked"
    except OSError:
        if os.name != "nt":
            raise
    if subprocess.run(["cmd", "/c", "mklink", "/J", str(dst), str(SRC)], capture_output=True).returncode == 0:
        return "junction"
    shutil.copytree(SRC, dst, ignore=shutil.ignore_patterns("projects", "node_modules", "__pycache__", ".git"))
    (dst / COPY_MARK).write_text(str(SRC), "utf-8")
    return "copied (run install.py again after updating the skill)"


def unlink(dst: Path) -> str:
    if dst.is_symlink():
        dst.unlink()
    elif is_junction(dst):
        os.rmdir(dst)
    elif (dst / COPY_MARK).is_file():
        shutil.rmtree(dst)
    else:
        return "left alone (not made by this installer)"
    return "removed"


def grok_bridge(remove: bool) -> str:
    folder = GROK / NAME
    if remove:
        if (folder / "SKILL.md").is_file() and "Grok Bridge" in (folder / "SKILL.md").read_text("utf-8"):
            shutil.rmtree(folder)
            return "removed"
        return "nothing to remove"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "SKILL.md").write_text(
        f"---\nname: {NAME}\nuser_invocable: true\ndescription: |\n"
        f"  {NAME} bridge。在 Grok TUI 中可通过 /{NAME} 触发；触发后必须先读取项目真源 SKILL.md。\n---\n"
        f"# {NAME}\n\n## Grok Bridge\n\n- Source of truth: {SRC / 'SKILL.md'}\n"
        "- Read the source-of-truth file before executing this skill.\n", "utf-8")
    return "bridge written"


def main() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--list", action="store_true")
    p.add_argument("--remove", action="store_true")
    p.add_argument("--setup", action="store_true", help="install Python/Node dependencies right away")
    p.add_argument("--all", action="store_true", help="also every other agent skills folder found in your home")
    p.add_argument("--to", action="append", default=[], metavar="DIR")
    a = p.parse_args()
    print(f"skill: {SRC}")
    for agent, folder in targets(a.to, a.all):
        dst = folder / NAME
        if a.list:
            state = "already linked" if same(dst) else ("exists (other)" if dst.exists() else "would link")
        elif a.remove:
            state = unlink(dst) if (dst.exists() or dst.is_symlink()) else "not installed"
        elif same(dst):
            state = "already linked"
        elif dst.exists() or dst.is_symlink():
            state = "skipped: a different folder with this name is already there"
        else:
            state = link(dst)
        print(f"  {agent:<44} {dst}  ->  {state}")
    if GROK.parent.is_dir():
        state = "would write bridge" if a.list else grok_bridge(a.remove)
        print(f"  {'Grok':<44} {GROK / NAME}  ->  {state}")
    if a.setup and not (a.list or a.remove):
        subprocess.run([sys.executable, str(SRC / "scripts" / "run.py"), "setup"], check=False)


if __name__ == "__main__":
    main()
