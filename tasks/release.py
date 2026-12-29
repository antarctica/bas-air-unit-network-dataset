# Prepare a project release

from __future__ import annotations

import argparse
import re
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

__VERSION__ = "0.5.0"  # of this release workflow, not the project
PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _get_workspace_packages() -> list[Path]:
    return [p for p in PROJECT_ROOT.joinpath("packages").iterdir() if (p / "pyproject.toml").exists()]


def _bump_change_log_version(version: str, breaking: bool = False) -> None:
    path = PROJECT_ROOT / "CHANGELOG.md"
    version_line = f"[{version}] - {datetime.now(tz=UTC).date().isoformat()}"
    if breaking:
        version_line += " [BREAKING!]"

    with path.open(mode="r") as f:
        lines = f.readlines()
    for i, line in enumerate(lines):
        if line.startswith("## [Unreleased]"):
            lines[i] = f"## [Unreleased]\n\n## {version_line}\n"
    with path.open(mode="w") as f:
        f.writelines(lines)


def _get_uv_version() -> str:
    try:
        out = subprocess.run(["uv", "version", "--short"], check=True, capture_output=True, text=True)
        return out.stdout.strip()
    except subprocess.CalledProcessError as e:
        print(f"Error getting 'uv version': {e.stderr}")
        raise


def _bump_uv(bump: Literal["major", "minor", "patch"], *, prerelease: bool = False) -> str:
    current_version = _get_uv_version().partition("+")[0]
    if re.search(r"\.dev\d+$", current_version):
        set_args = ["uv", "version", "--bump", "dev" if prerelease else "stable"]
    elif prerelease:
        set_args = ["uv", "version", "--bump", bump, "--bump", "dev"]
    else:
        set_args = ["uv", "version", "--bump", bump]

    try:
        subprocess.run(set_args, check=True, capture_output=True, text=True)  # noqa: S603
    except subprocess.CalledProcessError as e:
        print(f"Error setting 'uv version': {e.stderr}")
        raise

    for pkg in _get_workspace_packages():
        pkg_set_args = [*set_args, "--directory", str(pkg)]
        try:
            subprocess.run(pkg_set_args, check=True, capture_output=True, text=True)  # noqa: S603
        except subprocess.CalledProcessError as e:
            print(f"Error setting 'uv version' for {pkg.name}: {e.stderr}")
            raise

    return _get_uv_version()


def main() -> None:
    """Entrypoint."""
    parser = argparse.ArgumentParser()
    parser.add_argument("version_element", choices=["major", "minor", "patch"])
    parser.add_argument(
        "--breaking",
        help="Whether this release includes breaking changes. Affects the CHANGELOG.md entry.",
        action="store_true",
    )
    parser.add_argument(
        "--prerelease",
        "--pre",
        help="Create a development prerelease without adding a CHANGELOG.md entry.",
        action="store_true",
    )
    args = parser.parse_args()
    bumped_version = _bump_uv(bump=args.version_element, prerelease=args.prerelease)
    if not args.prerelease:
        _bump_change_log_version(version=bumped_version, breaking=args.breaking)


if __name__ == "__main__":
    main()
