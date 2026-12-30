"""Build & stage the standalone `aim-md-daemon` PyInstaller sidecar binary for Tauri v2.

Usage (from repository root or `desktop/`):
    python desktop/scripts/build_sidecar.py

Produces:
    desktop/src-tauri/binaries/aim-md-daemon-<rustc-host-triple>[.exe]
    desktop/src-tauri/binaries/aim-md-daemon[.exe]
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def detect_rust_host_triple() -> str:
    out = subprocess.check_output(["rustc", "-vV"], text=True)
    for line in out.splitlines():
        if line.startswith("host:"):
            return line.split(":", 1)[1].strip()
    raise RuntimeError("Unable to determine Rust host target triple from `rustc -vV`.")


def main() -> int:
    repo_root = Path(__file__).resolve().parents[2]
    backend_dir = repo_root / "backend"
    entry_script = backend_dir / "aim_md" / "cli.py"
    binaries_dir = repo_root / "desktop" / "src-tauri" / "binaries"
    binaries_dir.mkdir(parents=True, exist_ok=True)

    triple = detect_rust_host_triple()
    ext = ".exe" if os.name == "nt" else ""

    with tempfile.TemporaryDirectory(prefix="aim-md-pyinstaller-") as work_tmp:
        tmp_path = Path(work_tmp)
        cmd = [
            sys.executable,
            "-m",
            "PyInstaller",
            "--noconfirm",
            "--clean",
            "--onefile",
            "--name",
            "aim-md-daemon",
            "--paths",
            str(backend_dir),
            "--distpath",
            str(binaries_dir),
            "--workpath",
            str(tmp_path / "build"),
            "--specpath",
            str(tmp_path / "spec"),
            str(entry_script),
        ]
        print(f"[stage-sidecar] Freezing {entry_script.name} for target {triple}...")
        subprocess.check_call(cmd, cwd=str(backend_dir))

    plain_bin = binaries_dir / f"aim-md-daemon{ext}"
    triple_bin = binaries_dir / f"aim-md-daemon-{triple}{ext}"
    if not plain_bin.is_file():
        raise FileNotFoundError(f"Expected PyInstaller output missing: {plain_bin}")
    shutil.copy2(plain_bin, triple_bin)
    print(f"[stage-sidecar] Staged {plain_bin.name} and {triple_bin.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
