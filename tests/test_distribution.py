#!/usr/bin/env python3
# [INPUT]: 扫描 src/、chrome-extension/、skill/、scripts/ 与 build_dist.py 分发打包器
# [OUTPUT]: 执行零私人路径泄漏门禁、Chrome 扩展零注入门禁、全量 JS 语法检查与分发包完整性校验
# [POS]: tests/ 下守护可分发品质的 shackles 自动化硬门禁套件
# [PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from build_dist import build_distribution  # noqa: E402


def test_zero_personal_paths_or_leaked_secrets():
    patterns = [
        ("macOS home path", re.compile(r"/Users/[A-Za-z0-9._-]+/")),
        ("Linux home path", re.compile(r"/home/[A-Za-z0-9._-]+/")),
        ("Windows home path", re.compile(r"C:\\Users\\[A-Za-z0-9._-]+\\")),
        ("API secret token", re.compile(r"\b(?:sk-[A-Za-z0-9]{16,}|ghp_[A-Za-z0-9]{20,}|gho_[A-Za-z0-9]{20,})\b")),
    ]
    scan_targets = [
        REPO_ROOT / "src",
        REPO_ROOT / "chrome-extension",
        REPO_ROOT / "skill",
        REPO_ROOT / "scripts",
        REPO_ROOT / "README.md",
        REPO_ROOT / "CONTRIBUTING.md",
        REPO_ROOT / "SECURITY.md",
    ]
    leaks: list[str] = []
    files: list[Path] = []
    for target in scan_targets:
        if target.is_file():
            files.append(target)
        elif target.is_dir():
            files.extend(target.rglob("*"))

    for f in files:
        if not f.is_file() or f.suffix.lower() in {".png", ".jpg", ".jpeg", ".pyc"} or "__pycache__" in f.parts:
            continue
        text = f.read_text(encoding="utf-8", errors="ignore")
        for label, pat in patterns:
            m = pat.search(text)
            if m:
                leaks.append(f"{f.relative_to(REPO_ROOT)} contains {label}: {m.group(0)!r}")
    assert not leaks, "Found leaked machine paths or secrets:\n" + "\n".join(leaks)


def test_chrome_extension_mv3_zero_injection_invariant():
    ext_dir = REPO_ROOT / "chrome-extension"
    manifest = json.loads((ext_dir / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["manifest_version"] == 3
    assert "content_scripts" not in manifest
    perms = set(manifest.get("permissions", []))
    assert "sidePanel" in perms
    assert not (perms & {"scripting", "debugger", "activeTab", "tabs"})
    assert (ext_dir / manifest["side_panel"]["default_path"]).exists()
    assert (ext_dir / manifest["background"]["service_worker"]).exists()
    for icon_rel in manifest["icons"].values():
        assert (ext_dir / icon_rel).exists()


def test_all_javascript_files_pass_node_syntax_check():
    if not shutil.which("node"):
        return
    js_files = list((REPO_ROOT / "src" / "omni_cinema" / "web").glob("*.js")) + list((REPO_ROOT / "chrome-extension").glob("*.js"))
    assert len(js_files) >= 7
    for js in js_files:
        res = subprocess.run(["node", "--check", str(js)], capture_output=True, text=True)
        assert res.returncode == 0, f"JS syntax error in {js}:\n{res.stderr}"


def test_portable_skill_and_distribution_zips(tmp_path):
    arts = build_distribution(tmp_path, build_python_pkg=False)
    ext_zip = next(Path(p) for n, p in arts.items() if "chrome-extension" in n)
    skill_zip = next(Path(p) for n, p in arts.items() if "skill" in n)
    assert (tmp_path / "CHECKSUMS.sha256").exists()

    with zipfile.ZipFile(ext_zip) as zf:
        names = set(zf.namelist())
        assert "omni-cinema-chrome-extension/manifest.json" in names
        assert "omni-cinema-chrome-extension/sidepanel.js" in names
        assert not any(n.endswith("CLAUDE.md") or ".DS_Store" in n for n in names)

    with zipfile.ZipFile(skill_zip) as zf:
        names = set(zf.namelist())
        assert "omni-cinema-studio/SKILL.md" in names
        assert "omni-cinema-studio/references/cinema-script-schema.md" in names
        assert "omni-cinema-studio/references/interview-playbook.md" in names
        assert "omni-cinema-studio/references/prompt-craft.md" in names
        assert not any(n.endswith("CLAUDE.md") or ".DS_Store" in n for n in names)


def test_lan_ip_filter_skips_proxy_tun_addresses():
    from omni_cinema.cli import _is_real_lan_ip

    assert _is_real_lan_ip("192.168.1.42") is True
    assert _is_real_lan_ip("10.0.1.8") is True
    assert _is_real_lan_ip("198.18.0.1") is False
    assert _is_real_lan_ip("127.0.0.1") is False
    assert _is_real_lan_ip("100.64.0.42") is False


def test_every_style_inspiration_has_bundled_preview_image():
    from omni_cinema.wizard import STYLE_GALLERY_CATEGORIES, STYLE_INSPIRATION_CHIPS

    assert len(STYLE_GALLERY_CATEGORIES) == 8
    assert len(STYLE_INSPIRATION_CHIPS) == 48
    ids = [x["id"] for x in STYLE_INSPIRATION_CHIPS]
    assert len(ids) == len(set(ids)), "Duplicate style IDs found"
    tw_cnt = sum(1 for x in STYLE_INSPIRATION_CHIPS if "台湾风" in (x.get("tags") or []))
    jp_cnt = sum(1 for x in STYLE_INSPIRATION_CHIPS if "日式风" in (x.get("tags") or []))
    cn_cnt = sum(1 for x in STYLE_INSPIRATION_CHIPS if "中国美学" in (x.get("tags") or []))
    assert tw_cnt >= 8 and jp_cnt >= 11 and cn_cnt >= 7
    valid_cats = set(STYLE_GALLERY_CATEGORIES) - {"全部"}
    web_root = REPO_ROOT / "src" / "omni_cinema" / "web"
    for item in STYLE_INSPIRATION_CHIPS:
        tags = set(item.get("tags") or [])
        assert tags and tags.issubset(valid_cats), f"Invalid tags on {item['id']}: {tags}"
        url = item.get("preview_url", "")
        assert url.startswith("/web/style_previews/")
        img_path = web_root / url.removeprefix("/web/")
        assert img_path.exists() and img_path.stat().st_size > 5_000, f"Missing style preview: {img_path}"
    expected_files = {f"{item['id']}.jpg" for item in STYLE_INSPIRATION_CHIPS}
    actual_files = {p.name for p in (web_root / "style_previews").glob("*.jpg")}
    assert actual_files == expected_files, f"Preview file mismatch: extra={actual_files - expected_files}"


