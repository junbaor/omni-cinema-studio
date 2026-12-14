#!/usr/bin/env python3
# [INPUT]: 依赖 project_ops.py、assemble.py 与用户本地配置目录（默认 ~/.omni-cinema/settings.json）
# [OUTPUT]: 提供工作区项目发现 discover_projects、URL 前缀重写、抽卡 takes 留存、SettingsStore 与线程安全异步任务编排 StudioState
# [POS]: src/omni_cinema 运行时多项目状态与后台作业管理层，支撑 Web UI 与 Chrome 侧边栏共享状态
# [PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md

from __future__ import annotations

import json
import re
import shutil
import threading
import time
import urllib.parse
from pathlib import Path
from typing import Any

from omni_cinema.assemble import assemble_film
from omni_cinema.project_ops import build_runbook, export_runbook, synth_narration

SKIP_DIRS = {
    ".git", ".venv", "__pycache__", ".pytest_cache", "node_modules",
    "chrome-extension", "skill", "skills", "tests", "src", "engines", "scripts", "dist", "build",
}


def discover_projects(workspace_root: Path) -> list[dict[str, Any]]:
    """Scan workspace_root for all cinema projects containing project.json (both v1 and v2)."""
    found: list[dict[str, Any]] = []
    if not workspace_root.exists():
        return found
    for pjson in sorted(workspace_root.rglob("project.json")):
        rel_parts = pjson.relative_to(workspace_root).parts
        if any(part in SKIP_DIRS or part.startswith(".") for part in rel_parts):
            continue
        proj_dir = pjson.parent
        try:
            rb = build_runbook(proj_dir)
        except Exception:
            continue
        rel_dir = str(proj_dir.relative_to(workspace_root)).replace("\\", "/")
        proj_id = rb["slug"]
        anchors = rb.get("anchors", [])
        shots = rb.get("shots", [])
        found.append(
            {
                "id": proj_id,
                "slug": rb["slug"],
                "title": rb["title"],
                "style_label": rb.get("style_label") or "自定义风格",
                "rel_dir": rel_dir,
                "abs_dir": str(proj_dir),
                "aspect": rb["aspect"],
                "resolution": rb["resolution"],
                "video_model": rb["video_model"],
                "mute_clip_audio": rb.get("mute_clip_audio", False),
                "total_duration_sec": rb["total_duration_sec"],
                "flow_project_url": rb["flow_project_url"],
                "anchors_total": len(anchors),
                "anchors_ready": sum(1 for a in anchors if a.get("exists")),
                "shots_total": len(shots),
                "clips_ready": sum(1 for s in shots if s.get("clip_exists")),
                "audio_ready": sum(1 for s in shots if s.get("narration_url")),
                "has_final": bool(rb["outputs"].get("captioned_mp4") or rb["outputs"].get("clean_mp4")),
                "cover_url": f"/projects/{urllib.parse.quote(proj_id)}/{rb['outputs']['cover_jpg']}" if rb["outputs"].get("cover_jpg") else (
                    f"/projects/{urllib.parse.quote(proj_id)}/{anchors[0]['url']}" if (anchors and anchors[0].get("exists")) else None
                ),
                "updated_at": int(pjson.stat().st_mtime),
            }
        )
    found.sort(key=lambda x: x["updated_at"], reverse=True)
    return found


def prefix_runbook_urls(rb: dict[str, Any], proj_id: str) -> dict[str, Any]:
    """Rewrite relative asset URLs to /projects/<proj_id>/... for multi-project HTTP serving."""
    prefix = f"/projects/{urllib.parse.quote(proj_id)}/"

    def _pref(u: str | None) -> str | None:
        if not u or u.startswith(("http://", "https://", "/")):
            return u
        return prefix + u.lstrip("/")

    out = json.loads(json.dumps(rb))
    out["project_id"] = proj_id
    out["bgm_url"] = _pref(out.get("bgm_url"))
    for a in out.get("anchors", []):
        a["url"] = _pref(a.get("url"))
    for s in out.get("shots", []):
        s["narration_url"] = _pref(s.get("narration_url"))
        s["clip_url"] = _pref(s.get("clip_url"))
        for r in s.get("refs", []):
            r["url"] = _pref(r.get("url"))
        for tk in s.get("takes", []):
            tk["url"] = _pref(tk.get("url"))
    for k in ("clean_mp4", "captioned_mp4", "preview_mp4", "cover_jpg"):
        if out.get("outputs", {}).get(k):
            out["outputs"][k] = _pref(out["outputs"][k])
    return out


def archive_existing_clip_as_take(clips_dir: Path, shot_id: str) -> str | None:
    cur = clips_dir / f"{shot_id}.mp4"
    if not cur.exists() or cur.stat().st_size < 1024:
        return None
    takes_dir = clips_dir / "takes"
    takes_dir.mkdir(parents=True, exist_ok=True)
    nums = []
    for p in takes_dir.glob(f"{shot_id}_v*.mp4"):
        m = re.search(r"_v(\d+)\.mp4$", p.name)
        if m:
            nums.append(int(m.group(1)))
    nxt_v = (max(nums) + 1) if nums else 1
    take_name = f"{shot_id}_v{nxt_v}.mp4"
    shutil.copy2(cur, takes_dir / take_name)
    return take_name


class SettingsStore:
    """Persist optional user LLM API settings locally without ever exposing raw keys over GET."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = (path or Path("~/.omni-cinema/settings.json")).expanduser().resolve()
        self._lock = threading.Lock()

    def load_raw(self) -> dict[str, Any]:
        with self._lock:
            if not self.path.exists():
                return {"llm": {"base_url": "", "api_key": "", "model": ""}}
            try:
                data = json.loads(self.path.read_text(encoding="utf-8"))
                return data if isinstance(data, dict) else {"llm": {"base_url": "", "api_key": "", "model": ""}}
            except Exception:
                return {"llm": {"base_url": "", "api_key": "", "model": ""}}

    def load_public(self) -> dict[str, Any]:
        raw = self.load_raw()
        llm = raw.get("llm") if isinstance(raw.get("llm"), dict) else {}
        key = str(llm.get("api_key") or "")
        masked = f"{key[:4]}••••{key[-4:]}" if len(key) >= 10 else ("••••" if key else "")
        return {
            "llm": {
                "base_url": str(llm.get("base_url") or ""),
                "model": str(llm.get("model") or ""),
                "has_api_key": bool(key),
                "api_key_masked": masked,
                "configured": bool(str(llm.get("base_url") or "").strip() and str(llm.get("model") or "").strip()),
            }
        }

    def save_llm(self, *, base_url: str, model: str, api_key: str | None = None) -> dict[str, Any]:
        raw = self.load_raw()
        existing_key = str((raw.get("llm") or {}).get("api_key") or "")
        final_key = existing_key if api_key is None else api_key.strip()
        raw["llm"] = {
            "base_url": base_url.strip(),
            "model": model.strip(),
            "api_key": final_key,
        }
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(raw, ensure_ascii=False, indent=2), encoding="utf-8")
        return self.load_public()


class StudioState:
    def __init__(
        self,
        workspace_root: Path,
        *,
        downloads_dir: Path | None = None,
        settings_path: Path | None = None,
    ) -> None:
        self.workspace_root = workspace_root.expanduser().resolve()
        self.workspace_root.mkdir(parents=True, exist_ok=True)
        self.downloads_dir = downloads_dir
        self.settings = SettingsStore(settings_path)
        self._lock = threading.Lock()
        self._jobs: dict[str, dict[str, Any]] = {}

    def list_projects(self) -> list[dict[str, Any]]:
        return discover_projects(self.workspace_root)

    def resolve_project_dir(self, proj_id: str) -> Path | None:
        for item in self.list_projects():
            if item["id"] == proj_id or item["slug"] == proj_id:
                return Path(item["abs_dir"])
        return None

    def get_job(self, proj_id: str) -> dict[str, Any]:
        with self._lock:
            return dict(self._jobs.get(proj_id, {"state": "idle", "message": ""}))

    def start_synth(self, proj_id: str, proj_dir: Path, *, provider: str = "auto", voice: str | None = None) -> dict[str, Any]:
        with self._lock:
            cur = self._jobs.get(proj_id)
            if cur and cur.get("state") == "running":
                return dict(cur)
            self._jobs[proj_id] = {
                "state": "running",
                "kind": "synth",
                "started_at": time.time(),
                "message": "正在合成全片旁白音频并自动反算镜头秒数...",
                "result": None,
                "error": None,
            }

        def _worker() -> None:
            try:
                doc = synth_narration(proj_dir, provider=provider, voice_arg=voice)
                with self._lock:
                    self._jobs[proj_id] = {
                        "state": "done",
                        "kind": "synth",
                        "finished_at": time.time(),
                        "message": f"全片旁白已完成（总长 {doc.get('target_duration_sec', 0)}s）",
                        "result": {"total_duration_sec": doc.get("target_duration_sec")},
                        "error": None,
                    }
            except Exception as exc:
                with self._lock:
                    self._jobs[proj_id] = {
                        "state": "error",
                        "kind": "synth",
                        "finished_at": time.time(),
                        "message": f"配音合成失败：{exc}",
                        "result": None,
                        "error": str(exc),
                    }

        threading.Thread(target=_worker, daemon=True).start()
        return self.get_job(proj_id)

    def start_assemble(self, proj_id: str, proj_dir: Path, *, xfade_s: float = 0.45, only_ready: bool = False) -> dict[str, Any]:
        with self._lock:
            cur = self._jobs.get(proj_id)
            if cur and cur.get("state") == "running":
                return dict(cur)
            self._jobs[proj_id] = {
                "state": "running",
                "kind": "assemble",
                "started_at": time.time(),
                "message": "正在合成局部抢先预览版（1080p）..." if only_ready else "正在合成 1080p 电影双母版与封面...",
                "result": None,
                "error": None,
            }

        def _worker() -> None:
            try:
                res = assemble_film(proj_dir, xfade_s=xfade_s, only_ready=only_ready)
                export_runbook(proj_dir)
                label = "抢先预览版" if res.get("partial") else "1080p 双母版与封面"
                with self._lock:
                    self._jobs[proj_id] = {
                        "state": "done",
                        "kind": "assemble",
                        "finished_at": time.time(),
                        "message": f"合成完成（{res['total_duration']}s · {label}已就绪）",
                        "result": res,
                        "error": None,
                    }
            except Exception as exc:
                with self._lock:
                    self._jobs[proj_id] = {
                        "state": "error",
                        "kind": "assemble",
                        "finished_at": time.time(),
                        "message": f"合成失败：{exc}",
                        "result": None,
                        "error": str(exc),
                    }

        threading.Thread(target=_worker, daemon=True).start()
        return self.get_job(proj_id)
