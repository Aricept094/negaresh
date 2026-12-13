"""Make the release files in dist/:

- dist/negaresh/                 clean plugin folder (Claude Code plugin + marketplace, MCP server source, rules)
- dist/negaresh-<v>-py3-none-any.whl   the Python package with the MCP server
- dist/negaresh-skill.zip         the skill alone, for upload to Claude.ai or copy to ~/.claude/skills
- dist/negaresh-<v>.zip           the clean folder as one archive

Internal files (status notes, page-check logs, tools that read private sources) are left out.
Run from a Git checkout. The release includes the committed files in HEAD.
"""

from __future__ import annotations

import io
import json
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"

INCLUDE = [
    ".claude-plugin",
    ".gitignore",
    ".gitattributes",
    ".github",
    "clients",
    "gemini-extension.json",
    "GEMINI.md",
    "server.json",
    "skills",
    "src",
    "corpus",
    "tests",
    "docs/RULEBOOK.md",
    "docs/PERSIAN_WRITING_EVAL.md",
    "tools/build.py",
    "tools/package.py",
    "pyproject.toml",
    "README.md",
    "NOTICE.md",
    "CHANGELOG.md",
    "LICENSE",
]
PRIVATE_MARKERS = ("C:\\", "/mnt/", "/home/", "/Users/", "_notes\\", "_notes/", "not-for-submission")


def _stage_commit(destination: Path) -> None:
    archive = subprocess.check_output(
        ["git", "-C", str(ROOT), "archive", "--format=zip", "HEAD", "--", *INCLUDE]
    )
    with zipfile.ZipFile(io.BytesIO(archive)) as files:
        files.extractall(destination)


def _scan_private(folder: Path) -> list[str]:
    hits = []
    for p in folder.rglob("*"):
        if p.is_file() and p.suffix in {".py", ".md", ".json", ".toml", ".txt"}:
            text = p.read_text(encoding="utf-8", errors="ignore")
            for m in PRIVATE_MARKERS:
                if m in text and p.name not in ("package.py", "build.py"):
                    hits.append(f"{p.relative_to(folder)}: {m}")
    return hits


def _build(stage: Path) -> int:
    folder = stage / "negaresh"
    _stage_commit(folder)
    check = subprocess.run([sys.executable, str(folder / "tools" / "build.py"), "--check"])
    if check.returncode:
        return check.returncode
    hits = _scan_private(folder)
    if hits:
        print("private markers found:\n  " + "\n  ".join(hits))
        return 1

    version = json.loads((folder / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))["version"]

    skill_zip = stage / "negaresh-skill.zip"
    with zipfile.ZipFile(skill_zip, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted((folder / "skills" / "negaresh").rglob("*")):
            if p.is_file():
                z.write(p, Path("negaresh") / p.relative_to(folder / "skills" / "negaresh"))

    built = subprocess.run(["uv", "build", "--wheel", "--out-dir", str(stage), str(folder)], capture_output=True, text=True)
    if built.returncode:
        print(built.stdout, built.stderr)
        return 1
    for junk in list(folder.glob("build")) + list(folder.rglob("*.egg-info")):
        shutil.rmtree(junk, ignore_errors=True)

    folder_zip = stage / f"negaresh-{version}.zip"
    with zipfile.ZipFile(folder_zip, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(folder.rglob("*")):
            if p.is_file():
                z.write(p, Path("negaresh") / p.relative_to(folder))

    return 0


def main() -> int:
    DIST.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=DIST) as temp:
        stage = Path(temp)
        result = _build(stage)
        if result:
            return result
        # The wheel and both archives are complete before replacing any release output.
        wheels = list(stage.glob("negaresh-*-py3-none-any.whl"))
        bundles = list(stage.glob("negaresh-[0-9]*.zip"))
        if len(wheels) != 1 or len(bundles) != 1:
            raise RuntimeError("expected one wheel and one versioned archive")
        items = [stage / "negaresh", wheels[0], bundles[0], stage / "negaresh-skill.zip"]
        backup = stage / "previous"
        backup.mkdir()
        replaced = []
        try:
            for item in items:
                destination = DIST / item.name
                if destination.exists():
                    destination.rename(backup / item.name)
                item.replace(destination)
                replaced.append(destination)
        except OSError:
            for destination in reversed(replaced):
                destination.rename(stage / destination.name)
            for original in backup.iterdir():
                original.rename(DIST / original.name)
            raise
        for item in items:
            print(item.name)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
