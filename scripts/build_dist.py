#!/usr/bin/env python3
# [INPUT]: 读取项目根目录 pyproject.toml、src/omni_cinema/、chrome-extension/ 与 skill/omni-cinema-studio/
# [OUTPUT]: 在 dist/ 目录一键构建可分发四件套（Python wheel/sdist、Chrome 扩展 ZIP、可移植 Skill ZIP 与 CHECKSUMS.sha256）
# [POS]: scripts/ 分发打包器，确保产出包零本机私有路径、零测试/内部文档残留
# [PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md

from __future__ import annotations

import argparse
import hashlib
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SKIP_NAMES = {".DS_Store", "CLAUDE.md", "__pycache__"}


def _read_version() -> str:
    sys.path.insert(0, str(REPO_ROOT / "src"))
    from omni_cinema import __version__

    return __version__


def _zip_dir(src_dir: Path, out_zip: Path, *, root_prefix: str = "") -> Path:
    out_zip.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(src_dir.rglob("*")):
            if not path.is_file():
                continue
            if any(part in SKIP_NAMES or part.startswith(".") for part in path.relative_to(src_dir).parts):
                continue
            rel = path.relative_to(src_dir).as_posix()
            arcname = f"{root_prefix.rstrip('/')}/{rel}" if root_prefix else rel
            zf.write(path, arcname=arcname)
    return out_zip


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def build_distribution(out_dir: Path, *, build_python_pkg: bool = True) -> dict[str, str]:
    version = _read_version()
    out_dir = out_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    artifacts: dict[str, str] = {}

    if build_python_pkg:
        if shutil.which("uv"):
            subprocess.run(["uv", "build", "--out-dir", str(out_dir)], cwd=str(REPO_ROOT), check=True)
        else:
            subprocess.run([sys.executable, "-m", "build", "--outdir", str(out_dir)], cwd=str(REPO_ROOT), check=True)
        for p in sorted(out_dir.glob("*.whl")) + sorted(out_dir.glob("*.tar.gz")):
            artifacts[p.name] = str(p)

    ext_zip = _zip_dir(
        REPO_ROOT / "chrome-extension",
        out_dir / f"omni-cinema-chrome-extension-v{version}.zip",
        root_prefix="omni-cinema-chrome-extension",
    )
    artifacts[ext_zip.name] = str(ext_zip)

    skill_zip = _zip_dir(
        REPO_ROOT / "skill" / "omni-cinema-studio",
        out_dir / f"omni-cinema-studio-skill-v{version}.zip",
        root_prefix="omni-cinema-studio",
    )
    artifacts[skill_zip.name] = str(skill_zip)

    checksum_lines = [f"{_sha256(Path(p))}  {name}" for name, p in sorted(artifacts.items())]
    checksum_file = out_dir / "CHECKSUMS.sha256"
    checksum_file.write_text("\n".join(checksum_lines) + "\n", encoding="utf-8")
    artifacts[checksum_file.name] = str(checksum_file)
    return artifacts


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build distributable Omni Cinema Studio release artifacts.")
    parser.add_argument("--out-dir", default=str(REPO_ROOT / "dist"))
    parser.add_argument("--skip-python-pkg", action="store_true")
    args = parser.parse_args(argv)
    arts = build_distribution(Path(args.out_dir), build_python_pkg=not args.skip_python_pkg)
    for name, path in arts.items():
        print(f"  [OK] {name} -> {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
