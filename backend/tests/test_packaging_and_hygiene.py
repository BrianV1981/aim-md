"""Regression tests for Issue #5: aim_md package namespace, requirements parity, SPA dist override & public hygiene."""

from __future__ import annotations

import importlib
import re
import subprocess
import tomllib
from pathlib import Path

from fastapi.testclient import TestClient

from aim_md import __version__
from aim_md.main import create_app


REPO_ROOT = Path(__file__).resolve().parents[2]


def test_aim_md_package_namespace_and_dead_config_removed() -> None:
    pkg = importlib.import_module("aim_md")
    assert pkg.__version__ == __version__
    assert not (REPO_ROOT / "backend" / "aim_md" / "config.py").exists()
    legacy_app_dir = REPO_ROOT / "backend" / "app"
    if legacy_app_dir.exists():
        assert list(legacy_app_dir.rglob("*.py")) == []


def test_requirements_txt_covers_all_pyproject_dependencies() -> None:
    pyproject = tomllib.loads((REPO_ROOT / "backend" / "pyproject.toml").read_text(encoding="utf-8"))
    req_lines = [
        ln.strip()
        for ln in (REPO_ROOT / "backend" / "requirements.txt").read_text(encoding="utf-8").splitlines()
        if ln.strip() and not ln.strip().startswith("#")
    ]

    def _pkg_name(spec: str) -> str:
        return re.split(r"[><=!~\[\s]", spec, maxsplit=1)[0].strip().lower()

    req_names = {_pkg_name(ln) for ln in req_lines}
    declared_runtime = {_pkg_name(dep) for dep in pyproject["project"]["dependencies"]}
    declared_dev = {_pkg_name(dep) for dep in pyproject["project"]["optional-dependencies"]["dev"]}

    assert declared_runtime.issubset(req_names)
    assert declared_dev.issubset(req_names)
    assert pyproject["project"]["scripts"]["aim-md"] == "aim_md.cli:main"
    assert pyproject["project"]["scripts"]["aim-md-mcp"] == "aim_md.mcp_server:main"


def test_aim_md_frontend_dist_env_override_serves_spa(tmp_path: Path, monkeypatch) -> None:
    custom_dist = tmp_path / "custom_dist"
    custom_dist.mkdir()
    (custom_dist / "index.html").write_text("<!doctype html><title>Custom SPA Bundle</title>", encoding="utf-8")

    cfg_path = tmp_path / "aim-md.yaml"
    monkeypatch.setenv("AIM_MD_CONFIG", str(cfg_path))
    monkeypatch.setenv("AIM_MD_FRONTEND_DIST", str(custom_dist))

    app = create_app(config_path=cfg_path)
    client = TestClient(app)
    resp = client.get("/")
    assert resp.status_code == 200
    assert "Custom SPA Bundle" in resp.text


def test_posix_and_windows_launchers_check_local_venv_and_aim_md_namespace() -> None:
    for script_name, expected_mod in (
        ("aim-md", "aim_md.cli"),
        ("aim-md-mcp", "aim_md.mcp_server"),
        ("aim-md.ps1", "aim_md.cli"),
        ("aim-md-mcp.ps1", "aim_md.mcp_server"),
    ):
        body = (REPO_ROOT / script_name).read_text(encoding="utf-8")
        assert ".venv" in body, f"{script_name} must resolve .venv before falling back"
        assert expected_mod in body, f"{script_name} must invoke {expected_mod}"
        assert f"-m app." not in body


def test_public_repo_git_hygiene_and_host_path_redaction() -> None:
    git_check = subprocess.run(
        ["git", "-C", str(REPO_ROOT), "rev-parse", "--is-inside-work-tree"],
        capture_output=True,
        text=True,
        check=False,
    )
    if git_check.returncode != 0:
        return

    tracked_exo = subprocess.run(
        ["git", "-C", str(REPO_ROOT), "ls-files", "joshua_os", "aim", "aim.cmd", "aim.ps1"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    assert tracked_exo == "", f"Exoskeleton files must not be git-tracked: {tracked_exo}"

    all_tracked = subprocess.run(
        ["git", "-C", str(REPO_ROOT), "ls-files"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.splitlines()

    host_leak_re = re.compile(r"(C:\\Users\\king" + r"b|/mnt/c/Users/king" + r"b)", re.IGNORECASE)
    exempt = {".github/workflows/ci.yml", "backend/tests/test_packaging_and_hygiene.py"}
    for rel in all_tracked:
        assert not rel.endswith(".lance"), f"Binary LanceDB shard tracked: {rel}"
        if rel in exempt:
            continue
        fpath = REPO_ROOT / rel
        if fpath.is_file() and fpath.stat().st_size < 2_000_000:
            raw = fpath.read_bytes().decode("utf-8", errors="ignore")
            assert not host_leak_re.search(raw), f"Developer host path leaked in tracked file: {rel}"
