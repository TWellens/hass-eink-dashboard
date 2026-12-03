#!/usr/bin/env python3
"""Build a side-by-side "dev" copy of the integration.

The repository keeps the original ``eink_dashboard`` domain so it stays
mergeable with upstream.  This script produces a renamed copy that Home
Assistant treats as a separate integration, so the fork can be tested
next to an installed upstream release:

* domain ``eink_dashboard`` -> ``eink_dashboard_dev`` (folder, manifest,
  WebSocket commands, HTTP and static paths, storage keys)
* Lovelace elements ``eink-dashboard-card`` -> ``eink-dashboard-dev-card``
  (likewise the editor, widget picker and font loader elements, and the
  built JavaScript file names)
* display name ``E-Ink Dashboard`` -> ``E-Ink Dashboard Dev``

Usage::

    python scripts/build_dev_variant.py
    python scripts/build_dev_variant.py --skip-frontend
    python scripts/build_dev_variant.py --install /path/to/ha/config

The result is written to ``dist/dev/eink_dashboard_dev``.  With
``--install`` it is also copied to
``<config>/custom_components/eink_dashboard_dev`` (replacing an older
copy there).  Restart Home Assistant afterwards.
"""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = REPO_ROOT / "custom_components" / "eink_dashboard"
FRONTEND_DIR = SRC_DIR / "frontend"
DEV_DOMAIN = "eink_dashboard_dev"

# Ordered (pattern, replacement) pairs applied to every text file.  The
# negative lookaheads keep the substitution idempotent.
REPLACEMENTS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"eink_dashboard(?!_dev)"), DEV_DOMAIN),
    (
        re.compile(r"eink-dashboard-(card|editor|fonts)"),
        r"eink-dashboard-dev-\1",
    ),
    (re.compile(r"eink-widget-picker"), "eink-dev-widget-picker"),
    (re.compile(r"E-Ink Dashboard(?! Dev)"), "E-Ink Dashboard Dev"),
]

TEXT_SUFFIXES = {".py", ".js", ".json", ".j2", ".map"}

# Development-only files that are not shipped (mirrors build_dist.sh).
EXCLUDE_DIRS = {"__pycache__", "src", "test", "node_modules"}
EXCLUDE_FILES = {
    "package.json",
    "pnpm-lock.yaml",
    "pnpm-workspace.yaml",
    "tsconfig.json",
    "vitest.config.ts",
    "test-results.xml",
}


def _run(cmd: list[str], cwd: Path) -> None:
    """Run *cmd* in *cwd*, echoing it, and abort on failure."""
    print("$", " ".join(cmd))
    subprocess.run(cmd, cwd=cwd, check=True, shell=sys.platform == "win32")


def build_frontend() -> None:
    """Compile the TypeScript sources into ``frontend/*.js``.

    Uses ``pnpm`` when it is on the PATH, otherwise falls back to
    ``corepack pnpm`` (ships with Node.js up to version 24).
    """
    pnpm = ["pnpm"] if shutil.which("pnpm") else ["corepack", "pnpm"]
    _run([*pnpm, "install", "--frozen-lockfile"], FRONTEND_DIR)
    _run([*pnpm, "build"], FRONTEND_DIR)


def _ignore(directory: str, names: list[str]) -> set[str]:
    """Return the entries of *directory* that must not be copied."""
    skipped = {n for n in names if n in EXCLUDE_DIRS | EXCLUDE_FILES}
    # Keep frontend/test etc. out, but not e.g. a "test" folder elsewhere.
    if Path(directory).name != "frontend":
        skipped -= {"src", "test"}
    return skipped


def rename_text(text: str) -> str:
    """Apply all identifier replacements to *text*."""
    for pattern, repl in REPLACEMENTS:
        text = pattern.sub(repl, text)
    return text


def build_variant(out_dir: Path) -> Path:
    """Copy the integration to *out_dir* and rename its identifiers.

    Args:
        out_dir: Parent directory; the variant is written to
            ``out_dir / eink_dashboard_dev``.

    Returns:
        Path of the generated component directory.
    """
    target = out_dir / DEV_DOMAIN
    if target.exists():
        shutil.rmtree(target)
    shutil.copytree(SRC_DIR, target, ignore=_ignore)

    if not any((target / "frontend").glob("*.js")):
        msg = "frontend/*.js missing: build the frontend first"
        raise SystemExit(msg)

    for path in sorted(target.rglob("*"), reverse=True):
        if path.is_file() and path.suffix in TEXT_SUFFIXES:
            text = path.read_text(encoding="utf-8")
            new = rename_text(text)
            if new != text:
                path.write_text(new, encoding="utf-8", newline="\n")
        new_name = rename_text(path.name)
        if new_name != path.name:
            path.rename(path.with_name(new_name))
    return target


def main() -> None:
    """Parse arguments, build the frontend and write the dev variant."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--out",
        type=Path,
        default=REPO_ROOT / "dist" / "dev",
        help="output directory (default: dist/dev)",
    )
    parser.add_argument(
        "--install",
        type=Path,
        metavar="HA_CONFIG",
        help="also copy into <HA_CONFIG>/custom_components",
    )
    parser.add_argument(
        "--skip-frontend",
        action="store_true",
        help="reuse already built frontend/*.js",
    )
    args = parser.parse_args()

    if not args.skip_frontend:
        build_frontend()
    target = build_variant(args.out)
    print(f"Built {target}")

    if args.install:
        dest = args.install / "custom_components" / DEV_DOMAIN
        if dest.exists():
            shutil.rmtree(dest)
        shutil.copytree(target, dest)
        print(f"Installed to {dest} - restart Home Assistant.")


if __name__ == "__main__":
    main()
