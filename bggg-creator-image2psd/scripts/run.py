#!/usr/bin/env python3
"""Cross-platform launcher. Standard library only, so any Python 3.9+ can start it.

    python3 scripts/run.py prep poster.png        (macOS / Linux)
    py -3 scripts\\run.py prep poster.png          (Windows)

First use creates a private environment (macOS/Linux: ~/.local/share/bggg-skills/venv,
Windows: %LOCALAPPDATA%\\bggg-skills\\venv; override with BGGG_HOME), installs the Python
packages (PyPI first, then Tsinghua and Aliyun mirrors). Editable type layers need Node.js
(the ag-psd writer is bundled in vendor/, no npm install); without Node on PATH a portable Node
binary is downloaded once into the same folder. Then it forwards the command:

    prep / build / verify / photoshop / setup  -> psdkit.py
    assemble / split-colors                    -> image2psd.py
    some_script.py ...                         -> that script in this folder
"""
import hashlib
import http.client
import io
import os
import platform
import shutil
import subprocess
import sys
import tarfile
import urllib.request
import venv
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent


def data_root() -> Path:
    if os.environ.get("BGGG_HOME"):
        return Path(os.environ["BGGG_HOME"]).expanduser()
    if os.name == "nt":
        return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "bggg-skills"
    return Path.home() / ".local" / "share" / "bggg-skills"


ROOT = data_root()
VENV = ROOT / "venv"
PY = VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
NODE_VERSION = "22.12.0"
NODE_HOSTS = ["https://nodejs.org/dist", "https://npmmirror.com/mirrors/node"]
PYPI = [None, "https://pypi.tuna.tsinghua.edu.cn/simple", "https://mirrors.aliyun.com/pypi/simple"]


def log(message: str) -> None:
    print(f"[setup] {message}", file=sys.stderr, flush=True)


def pip_install(python, args) -> bool:
    for index in PYPI:
        cmd = [str(python), "-m", "pip", "install", "-q", "--disable-pip-version-check", *args]
        if index:
            cmd += ["-i", index]
        log(f"pip install {' '.join(args)} ({index or 'PyPI'})")
        if subprocess.run(cmd).returncode == 0:
            return True
    return False


def ensure_python() -> None:
    req = HERE / "requirements.txt"
    stamp = VENV / ".bggg-image2psd"
    want = hashlib.sha1(req.read_bytes()).hexdigest()
    if PY.exists() and stamp.exists() and stamp.read_text() == want:
        return
    if not PY.exists():
        log(f"creating Python environment in {VENV} (first run only)")
        venv.create(VENV, with_pip=True)
    if not pip_install(PY, ["-r", str(req)]):
        sys.exit("[setup] could not install Python packages; check the network and retry")
    stamp.write_text(want)


def fetch(url: str, dest: Path, timeout: int = 60) -> None:
    """Download to dest; falls back to curl when Python has no usable certificates (python.org builds)."""
    part = dest.with_name(dest.name + ".part")
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp, open(part, "wb") as fh:
            total, got = int(resp.headers.get("Content-Length") or 0), 0
            while True:
                chunk = resp.read(1 << 20)
                if not chunk:
                    break
                fh.write(chunk)
                got += len(chunk)
        if total and got != total:  # a dropped connection can end the stream without an error
            raise OSError(f"connection dropped at {got} of {total} bytes")
    except (OSError, http.client.HTTPException) as exc:
        if not shutil.which("curl"):
            raise
        log(f"Python download failed ({exc}); retrying with curl")
        subprocess.run(["curl", "-fsSL", "--retry", "3", "-o", str(part), url], check=True)
    part.replace(dest)


def portable_node() -> Path:
    return ROOT / "node" / ("node.exe" if os.name == "nt" else "bin/node")


def ensure_node() -> bool:
    """Node runs the bundled ag-psd (vendor/ag-psd.js) that writes editable type layers and folders.
    Without Node on PATH, fetch the official Node binary once (checksum-verified) into ROOT/node."""
    if shutil.which("node") or portable_node().exists():
        return True
    system = {"win32": "win", "darwin": "darwin"}.get(sys.platform, "linux")
    arch = {"arm64": "arm64", "aarch64": "arm64", "amd64": "x64", "x86_64": "x64"}.get(platform.machine().lower())
    name = f"node-v{NODE_VERSION}-{system}-{arch}"
    file = name + (".zip" if system == "win" else ".tar.xz")
    for host in NODE_HOSTS if arch else []:
        try:
            base = f"{host}/v{NODE_VERSION}/"
            log(f"Node.js not found: downloading {file} from {host.split('/')[2]} (once, ~30 MB)")
            ROOT.mkdir(parents=True, exist_ok=True)
            fetch(base + "SHASUMS256.txt", ROOT / "node-shasums.txt")
            sums = (ROOT / "node-shasums.txt").read_text()
            want = next(line.split()[0] for line in sums.splitlines() if line.endswith(" " + file))
            fetch(base + file, ROOT / file, timeout=300)
            data = (ROOT / file).read_bytes()
            (ROOT / file).unlink()
            if hashlib.sha256(data).hexdigest() != want:
                raise ValueError("checksum mismatch")
            target = portable_node()
            target.parent.mkdir(parents=True, exist_ok=True)
            if system == "win":
                target.write_bytes(zipfile.ZipFile(io.BytesIO(data)).read(f"{name}/node.exe"))
            else:
                with tarfile.open(fileobj=io.BytesIO(data), mode="r:xz") as tar:
                    target.write_bytes(tar.extractfile(f"{name}/bin/node").read())
                target.chmod(0o755)
            return True
        except Exception as exc:
            log(f"Node download failed: {exc}")
    log("No Node.js: text will be exported as pixels and folders are skipped. "
        "Install Node.js 18+ (https://nodejs.org) to get editable type layers.")
    return False


def main() -> None:
    if sys.version_info < (3, 9):
        sys.exit("Python 3.9+ is required")
    args = sys.argv[1:] or ["--help"]
    ensure_python()
    ensure_node()
    if args[0].endswith(".py"):
        script, rest = HERE / args[0], args[1:]
    elif args[0] in {"assemble", "split-colors"}:
        script, rest = HERE / "image2psd.py", args
    else:
        script, rest = HERE / "psdkit.py", args
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
    if portable_node().exists():
        env["PATH"] = str(portable_node().parent) + os.pathsep + env.get("PATH", "")
    sys.exit(subprocess.run([str(PY), str(script), *rest], env=env).returncode)


if __name__ == "__main__":
    main()
