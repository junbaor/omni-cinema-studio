#!/usr/bin/env python3
# [INPUT]: 依赖 state.py、project_ops.py、wizard.py、schema.py、tts.py 与 src/omni_cinema/web/ 静态前端资源
# [OUTPUT]: 提供常驻 HTTP 服务（0.0.0.0:8765，CORS 全开），同时托管交互式 Web UI 与完整多项目工作流 REST API
# [POS]: src/omni_cinema HTTP 传输层，被内置独立 Web UI 与零注入 Chrome 侧边栏共同消费
# [PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md

from __future__ import annotations

import http.server
import json
import mimetypes
import re
import shutil
import socketserver
import sys
import urllib.parse
from pathlib import Path
from typing import Any

from omni_cinema import __version__
from omni_cinema.project_ops import (
    build_runbook,
    clear_project_audio,
    create_project,
    export_runbook,
    extract_shot_frame,
    generate_bgm_preview,
    ingest_downloads,
    load_project_doc,
    save_project_doc,
    synth_single_shot,
    update_anchor,
    update_shot,
)
from omni_cinema.schema import DEFAULT_SUBTITLE, MUSIC_MOODS, build_blank_project, normalize_project
from omni_cinema.state import StudioState, archive_existing_clip_as_take, prefix_runbook_urls
from omni_cinema.tts import EDGE_VOICE_PRESETS, list_tts_capabilities
from omni_cinema.validator import validate_project
from omni_cinema.wizard import (
    STYLE_GALLERY_CATEGORIES,
    STYLE_INSPIRATION_CHIPS,
    build_director_prompt,
    generate_script_via_llm,
    inspect_imported_script,
    probe_llm_connection,
    stream_script_via_llm,
)

WEB_ROOT = Path(__file__).resolve().parent / "web"
SAFE_FILENAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")


def _is_safe_name(name: str) -> bool:
    return bool(name) and ".." not in name and bool(SAFE_FILENAME_RE.match(name))


def make_handler(studio: StudioState):
    class StudioHandler(http.server.BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args: Any) -> None:
            sys.stdout.write(f"[omni-cinema] {self.address_string()} - {fmt % args}\n")
            sys.stdout.flush()

        def _send_cors(self) -> None:
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "*")

        def _send_json(self, code: int, payload: Any) -> None:
            raw = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
            self.send_response(code)
            self._send_cors()
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _read_json_body(self) -> dict[str, Any]:
            clen = int(self.headers.get("Content-Length") or "0")
            body = self.rfile.read(clen) if clen > 0 else b""
            if not body:
                return {}
            data = json.loads(body.decode("utf-8"))
            if not isinstance(data, dict):
                raise ValueError("JSON body must be an object")
            return data

        def _serve_file(self, fpath: Path, head_only: bool = False) -> None:
            if not fpath.exists() or not fpath.is_file():
                self._send_json(404, {"error": f"file not found: {fpath.name}"})
                return
            size = fpath.stat().st_size
            ctype, _ = mimetypes.guess_type(str(fpath))
            ctype = ctype or "application/octet-stream"
            if fpath.suffix in {".html", ".js", ".css", ".json", ".svg"} and "charset" not in ctype:
                ctype += "; charset=utf-8"

            range_hdr = self.headers.get("Range")
            if range_hdr and range_hdr.startswith("bytes="):
                spec = range_hdr.replace("bytes=", "").split(",")[0].strip()
                start_s, _, end_s = spec.partition("-")
                start = int(start_s) if start_s else 0
                end = int(end_s) if end_s else size - 1
                end = min(end, size - 1)
                if start > end or start >= size:
                    self.send_response(416)
                    self._send_cors()
                    self.send_header("Content-Range", f"bytes */{size}")
                    self.end_headers()
                    return
                length = end - start + 1
                self.send_response(206)
                self._send_cors()
                self.send_header("Content-Type", ctype)
                self.send_header("Accept-Ranges", "bytes")
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
                self.send_header("Content-Length", str(length))
                self.end_headers()
                if not head_only:
                    try:
                        with open(fpath, "rb") as f:
                            f.seek(start)
                            rem = length
                            while rem > 0:
                                chunk = f.read(min(65536, rem))
                                if not chunk:
                                    break
                                self.wfile.write(chunk)
                                rem -= len(chunk)
                    except (BrokenPipeError, ConnectionResetError):
                        pass
                return

            self.send_response(200)
            self._send_cors()
            self.send_header("Content-Type", ctype)
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(size))
            self.send_header("Cache-Control", "no-store" if fpath.suffix in {".json", ".html", ".js", ".css"} else "no-cache")
            self.end_headers()
            if not head_only:
                try:
                    with open(fpath, "rb") as f:
                        shutil.copyfileobj(f, self.wfile, length=65536)
                except (BrokenPipeError, ConnectionResetError):
                    pass

        def do_OPTIONS(self) -> None:
            self.send_response(204)
            self._send_cors()
            self.end_headers()

        def do_HEAD(self) -> None:
            self._handle_get(head_only=True)

        def do_GET(self) -> None:
            self._handle_get(head_only=False)

        def _handle_get(self, head_only: bool = False) -> None:
            parsed = urllib.parse.urlsplit(self.path)
            path = urllib.parse.unquote(parsed.path)

            # Web UI SPA root & assets
            if path in ("/", "/index.html") or path.startswith("/studio/"):
                self._serve_file(WEB_ROOT / "index.html", head_only=head_only)
                return

            if path.startswith("/web/"):
                rel = path[len("/web/") :].lstrip("/")
                if ".." in rel.split("/"):
                    self._send_json(400, {"error": "invalid web path"})
                    return
                self._serve_file((WEB_ROOT / rel).resolve(), head_only=head_only)
                return

            if path == "/api/capabilities":
                self._send_json(
                    200,
                    {
                        "studio_version": __version__,
                        "workspace": str(studio.workspace_root),
                        "tts": list_tts_capabilities(),
                        "music_moods": MUSIC_MOODS,
                        "llm": studio.settings.load_public()["llm"],
                    },
                )
                return

            if path == "/api/wizard/meta":
                self._send_json(
                    200,
                    {
                        "style_categories": STYLE_GALLERY_CATEGORIES,
                        "style_inspirations": STYLE_INSPIRATION_CHIPS,
                        "music_moods": MUSIC_MOODS,
                        "default_subtitle": DEFAULT_SUBTITLE,
                        "edge_voices": EDGE_VOICE_PRESETS,
                        "tts": list_tts_capabilities(),
                        "llm": studio.settings.load_public()["llm"],
                    },
                )
                return

            if path == "/api/settings":
                self._send_json(200, studio.settings.load_public())
                return

            if path == "/api/projects":
                projects = studio.list_projects()
                for p in projects:
                    p.pop("abs_dir", None)
                self._send_json(200, {"studio_version": __version__, "projects": projects})
                return

            if path == "/runbook.json":
                projects = studio.list_projects()
                if not projects:
                    self._send_json(404, {"error": "工作区暂无项目"})
                    return
                pid = projects[0]["id"]
                pdir = Path(projects[0]["abs_dir"])
                rb = prefix_runbook_urls(build_runbook(pdir), pid)
                self._send_json(200, rb)
                return

            # Project API: /api/projects/<id>/<action>
            m_api = re.match(r"^/api/projects/([^/]+)/(runbook\.json|project\.json|status|validate)$", path)
            if m_api:
                pid, action = m_api.group(1), m_api.group(2)
                pdir = studio.resolve_project_dir(pid)
                if not pdir:
                    self._send_json(404, {"error": f"project not found: {pid}"})
                    return
                if action == "runbook.json":
                    rb = prefix_runbook_urls(build_runbook(pdir), pid)
                    rb["job"] = studio.get_job(pid)
                    self._send_json(200, rb)
                elif action == "project.json":
                    self._send_json(200, load_project_doc(pdir))
                elif action == "validate":
                    self._send_json(200, validate_project(pdir))
                else:
                    self._send_json(200, studio.get_job(pid))
                return

            # Static project assets: /projects/<id>/<rel_path>
            m_proj = re.match(r"^/projects/([^/]+)/(.*)$", path)
            if m_proj:
                pid, rel = m_proj.group(1), m_proj.group(2)
                pdir = studio.resolve_project_dir(pid)
                if not pdir:
                    self._send_json(404, {"error": f"project not found: {pid}"})
                    return
                if not rel or rel == "index.html":
                    self._serve_file(WEB_ROOT / "index.html", head_only=head_only)
                    return
                rel_parts = Path(rel).parts
                if ".." in rel_parts:
                    self._send_json(400, {"error": "invalid path"})
                    return
                target = (pdir / rel).resolve()
                if not str(target).startswith(str(pdir.resolve())):
                    self._send_json(403, {"error": "path outside project"})
                    return
                self._serve_file(target, head_only=head_only)
                return

            self._send_json(404, {"error": f"unknown route: {path}"})

        def do_POST(self) -> None:
            parsed = urllib.parse.urlsplit(self.path)
            path = urllib.parse.unquote(parsed.path)
            qs = urllib.parse.parse_qs(parsed.query)

            # 1. Settings update & connection test
            if path == "/api/settings/test-llm":
                try:
                    data = self._read_json_body()
                    llm = data.get("llm") if isinstance(data.get("llm"), dict) else data
                    saved = studio.settings.load_raw().get("llm") or {}
                    base_url = str(llm.get("base_url") or saved.get("base_url") or "")
                    model = str(llm.get("model") or saved.get("model") or "")
                    api_key = str(llm.get("api_key") or "").strip() or str(saved.get("api_key") or "")
                    res = probe_llm_connection(base_url=base_url, api_key=api_key, model=model)
                    self._send_json(200, res)
                except Exception as exc:
                    self._send_json(400, {"ok": False, "error": str(exc)})
                return

            if path == "/api/settings":
                try:
                    data = self._read_json_body()
                    llm = data.get("llm") if isinstance(data.get("llm"), dict) else data
                    api_key = llm.get("api_key") if "api_key" in llm else None
                    # Preserve existing key if user leaves masked/empty field unless clear_api_key=True
                    if not llm.get("clear_api_key") and (api_key is None or str(api_key).strip() == ""):
                        api_key = None
                    res = studio.settings.save_llm(
                        base_url=str(llm.get("base_url") or ""),
                        model=str(llm.get("model") or ""),
                        api_key="" if llm.get("clear_api_key") else api_key,
                    )
                    self._send_json(200, {"ok": True, **res})
                except Exception as exc:
                    self._send_json(400, {"ok": False, "error": str(exc)})
                return

            # 2. Wizard routes
            if path == "/api/wizard/prompt":
                try:
                    brief = self._read_json_body()
                    prompt_text = build_director_prompt(brief)
                    self._send_json(200, {"ok": True, "prompt": prompt_text})
                except Exception as exc:
                    self._send_json(400, {"ok": False, "error": str(exc)})
                return

            if path == "/api/wizard/validate-json":
                try:
                    data = self._read_json_body()
                    raw_text = str(data.get("raw_text") or "")
                    res = inspect_imported_script(raw_text)
                    self._send_json(200, res)
                except Exception as exc:
                    self._send_json(400, {"ok": False, "error": str(exc)})
                return

            if path == "/api/wizard/generate-stream":
                try:
                    brief = self._read_json_body()
                except Exception as exc:
                    self._send_json(400, {"ok": False, "error": str(exc)})
                    return
                raw_cfg = studio.settings.load_raw().get("llm") or {}
                llm_override = brief.get("llm") if isinstance(brief.get("llm"), dict) else {}
                base_url = str(llm_override.get("base_url") or raw_cfg.get("base_url") or "")
                model = str(llm_override.get("model") or raw_cfg.get("model") or "")
                api_key = str(llm_override.get("api_key") or "").strip() or str(raw_cfg.get("api_key") or "")

                self.send_response(200)
                self._send_cors()
                self.send_header("Content-Type", "text/event-stream; charset=utf-8")
                self.send_header("Cache-Control", "no-cache, no-store")
                self.send_header("X-Accel-Buffering", "no")
                self.send_header("Connection", "close")
                self.end_headers()
                try:
                    for ev in stream_script_via_llm(brief, base_url=base_url, api_key=api_key, model=model):
                        frame = f"data: {json.dumps(ev, ensure_ascii=False)}\n\n".encode("utf-8")
                        self.wfile.write(frame)
                        self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError):
                    pass
                return

            if path == "/api/wizard/generate":
                try:
                    brief = self._read_json_body()
                    raw_cfg = studio.settings.load_raw().get("llm") or {}
                    llm_override = brief.get("llm") if isinstance(brief.get("llm"), dict) else {}
                    base_url = str(llm_override.get("base_url") or raw_cfg.get("base_url") or "")
                    model = str(llm_override.get("model") or raw_cfg.get("model") or "")
                    api_key = str(llm_override.get("api_key") or raw_cfg.get("api_key") or "")
                    res = generate_script_via_llm(brief, base_url=base_url, api_key=api_key, model=model)
                    self._send_json(200, res)
                except Exception as exc:
                    self._send_json(400, {"ok": False, "error": str(exc)})
                return

            # 3. Create project (from CinemaScript JSON or wizard blank brief)
            if path == "/api/projects":
                try:
                    data = self._read_json_body()
                    if "project" in data and isinstance(data["project"], dict):
                        doc = data["project"]
                    elif "raw_text" in data:
                        doc = inspect_imported_script(str(data["raw_text"]))["project"]
                    elif "brief" in data and isinstance(data["brief"], dict):
                        doc = build_blank_project(data["brief"])
                    else:
                        doc = data
                    pdir, saved = create_project(studio.workspace_root, doc, overwrite=bool(data.get("overwrite", False)))
                    self._send_json(201, {"ok": True, "id": saved["slug"], "project_dir": str(pdir), "project": saved})
                except Exception as exc:
                    self._send_json(400, {"ok": False, "error": str(exc)})
                return

            # 4. Project-scoped actions
            m = re.match(
                r"^/api/projects/([^/]+)/(upload-clip|restore-take|upload-anchor|upload-bgm|preview-bgm|ingest|synth|clear-audio|extract-frame|assemble|bind-flow|update|update-shot|update-anchor)$",
                path,
            )
            if not m:
                self._send_json(404, {"error": f"unknown POST route: {path}"})
                return

            pid, action = m.group(1), m.group(2)
            pdir = studio.resolve_project_dir(pid)
            if not pdir:
                self._send_json(404, {"error": f"project not found: {pid}"})
                return

            if action == "bind-flow":
                try:
                    payload = self._read_json_body()
                    raw_val = str(payload.get("flow_project_id") or payload.get("flow_url") or "").strip()
                    m_url = re.search(r"/project/([A-Za-z0-9_-]+)", raw_val)
                    fid = m_url.group(1) if m_url else raw_val
                    doc = load_project_doc(pdir)
                    doc["flow_project_id"] = fid
                    if isinstance(doc.get("production"), dict):
                        doc["production"]["flow_project_id"] = fid
                    save_project_doc(pdir, doc)
                    export_runbook(pdir)
                    flow_url = f"https://flow.google.com/project/{fid}" if fid else "https://flow.google.com/"
                    self._send_json(200, {"ok": True, "flow_project_id": fid, "flow_project_url": flow_url})
                except Exception as exc:
                    self._send_json(400, {"ok": False, "error": str(exc)})
                return

            if action == "update":
                try:
                    patch = self._read_json_body()
                    doc = load_project_doc(pdir)
                    if "project" in patch and isinstance(patch["project"], dict):
                        merged = normalize_project(patch["project"], default_slug=pid)
                        merged["slug"] = doc.get("slug", pid)
                        save_project_doc(pdir, merged)
                    else:
                        if "title" in patch:
                            doc["title"] = str(patch["title"]).strip() or doc["title"]
                        if "story" in patch and isinstance(patch["story"], dict):
                            doc["story"] = {**(doc.get("story") or {}), **patch["story"]}
                        if "style" in patch and isinstance(patch["style"], dict):
                            cur_style = dict(doc.get("style") or {})
                            sub_patch = patch["style"].get("subtitle")
                            cur_style.update({k: v for k, v in patch["style"].items() if k != "subtitle"})
                            if isinstance(sub_patch, dict):
                                cur_style["subtitle"] = {**(cur_style.get("subtitle") or {}), **sub_patch}
                            doc["style"] = cur_style
                        if "audio_policy" in patch and isinstance(patch["audio_policy"], dict):
                            cur_ap = dict(doc.get("audio_policy") or {})
                            cur_ap.update(patch["audio_policy"])
                            doc["audio_policy"] = cur_ap
                            if "mute_clip_audio" in cur_ap:
                                doc["mute_clip_audio"] = bool(cur_ap["mute_clip_audio"])
                            if "voice" in cur_ap and isinstance(cur_ap["voice"], dict):
                                doc["voice"] = dict(cur_ap["voice"])
                        if "mute_clip_audio" in patch:
                            doc["mute_clip_audio"] = bool(patch["mute_clip_audio"])
                            if isinstance(doc.get("audio_policy"), dict):
                                doc["audio_policy"]["mute_clip_audio"] = bool(patch["mute_clip_audio"])
                        save_project_doc(pdir, doc)
                    export_runbook(pdir)
                    self._send_json(200, {"ok": True})
                except Exception as exc:
                    self._send_json(400, {"ok": False, "error": str(exc)})
                return

            if action == "update-shot":
                try:
                    payload = self._read_json_body()
                    sid = str(payload.get("shot") or qs.get("shot", [""])[0] or "").strip()
                    if not _is_safe_name(sid):
                        raise ValueError("invalid shot id")
                    updated = update_shot(pdir, sid, payload)
                    self._send_json(200, {"ok": True, "shot": updated})
                except Exception as exc:
                    self._send_json(400, {"ok": False, "error": str(exc)})
                return

            if action == "update-anchor":
                try:
                    payload = self._read_json_body()
                    aid = str(payload.get("anchor") or qs.get("anchor", [""])[0] or "").strip()
                    if not aid:
                        raise ValueError("missing anchor id")
                    updated = update_anchor(pdir, aid, payload)
                    self._send_json(200, {"ok": True, "anchor": updated})
                except Exception as exc:
                    self._send_json(400, {"ok": False, "error": str(exc)})
                return

            if action == "clear-audio":
                res = clear_project_audio(pdir)
                self._send_json(200, {"ok": True, **res})
                return

            if action == "preview-bgm":
                try:
                    res = generate_bgm_preview(pdir)
                    self._send_json(200, {"ok": True, "url": f"/projects/{pid}/audio/{res['filename']}", **res})
                except Exception as exc:
                    self._send_json(500, {"ok": False, "error": str(exc)})
                return

            if action == "ingest":
                since = int(qs.get("since_minutes", ["180"])[0])
                mapped = ingest_downloads(pdir, downloads_dir=studio.downloads_dir, since_minutes=since)
                self._send_json(200, {"ok": True, "mapped": mapped, "count": len(mapped)})
                return

            if action == "extract-frame":
                sid = (qs.get("shot", [""])[0] or "").strip()
                where = (qs.get("where", ["last"])[0] or "last").strip()
                link_next = (qs.get("link_next", ["0"])[0] or "0").strip() in ("1", "true", "yes")
                if not _is_safe_name(sid) or "." in sid:
                    self._send_json(400, {"ok": False, "error": "invalid shot id"})
                    return
                try:
                    res = extract_shot_frame(pdir, sid, where=where if where in ("first", "last") else "last", link_next=link_next)
                    self._send_json(200, {"ok": True, **res})
                except Exception as exc:
                    self._send_json(400, {"ok": False, "error": str(exc)})
                return

            if action == "synth":
                sid = (qs.get("shot", [""])[0] or "").strip()
                try:
                    payload = self._read_json_body()
                except Exception:
                    payload = {}
                provider = str(payload.get("provider", "auto"))
                voice_arg = payload.get("voice_id")
                if sid:
                    if not _is_safe_name(sid) or "." in sid:
                        self._send_json(400, {"ok": False, "error": "invalid shot id"})
                        return
                    try:
                        res = synth_single_shot(
                            pdir, sid,
                            narration=payload.get("narration"),
                            emotion=payload.get("emotion"),
                            speed=payload.get("speed"),
                            pitch=payload.get("pitch"),
                            provider=provider,
                            voice_arg=voice_arg,
                        )
                        self._send_json(200, {"ok": True, **res})
                    except Exception as exc:
                        self._send_json(400, {"ok": False, "error": str(exc)})
                    return
                job = studio.start_synth(pid, pdir, provider=provider, voice=voice_arg)
                self._send_json(202, {"ok": True, "job": job})
                return

            if action == "assemble":
                only_ready = (qs.get("partial", ["0"])[0] or "0").strip() in ("1", "true", "yes")
                doc = load_project_doc(pdir)
                ready = [s["id"] for s in doc.get("shots", []) if (pdir / "clips" / f"{s['id']}.mp4").exists()]
                missing = [s["id"] for s in doc.get("shots", []) if s["id"] not in ready]
                if only_ready and not ready:
                    self._send_json(400, {"ok": False, "error": "尚无已上传镜头，无法生成预览版"})
                    return
                if not only_ready and missing:
                    self._send_json(400, {"ok": False, "error": f"还有镜头未上传视频：{', '.join(missing)}", "missing": missing})
                    return
                job = studio.start_assemble(pid, pdir, only_ready=only_ready)
                self._send_json(202, {"ok": True, "job": job})
                return

            if action == "restore-take":
                sid = (qs.get("shot", [""])[0] or "").strip()
                take_name = (qs.get("take", [""])[0] or "").strip()
                if not _is_safe_name(sid) or "." in sid or not _is_safe_name(take_name):
                    self._send_json(400, {"ok": False, "error": "invalid shot or take name"})
                    return
                clips_dir = pdir / "clips"
                take_path = clips_dir / "takes" / take_name
                if not take_path.exists():
                    self._send_json(404, {"ok": False, "error": f"历史版本不存在：{take_name}"})
                    return
                archived = archive_existing_clip_as_take(clips_dir, sid)
                shutil.copy2(take_path, clips_dir / f"{sid}.mp4")
                export_runbook(pdir)
                self._send_json(200, {"ok": True, "shot": sid, "restored": take_name, "archived_previous": archived})
                return

            # Binary upload actions
            clen = int(self.headers.get("Content-Length") or "0")
            body = self.rfile.read(clen) if clen > 0 else b""

            if action == "upload-clip":
                sid = (qs.get("shot", [""])[0] or "").strip()
                if not _is_safe_name(sid) or "." in sid:
                    self._send_json(400, {"ok": False, "error": "invalid shot id"})
                    return
                if len(body) < 1024:
                    self._send_json(400, {"ok": False, "error": "video payload too small"})
                    return
                clips_dir = pdir / "clips"
                clips_dir.mkdir(parents=True, exist_ok=True)
                archived = archive_existing_clip_as_take(clips_dir, sid)
                dest = clips_dir / f"{sid}.mp4"
                dest.write_bytes(body)
                doc = load_project_doc(pdir)
                for s in doc.get("shots", []):
                    if s["id"] == sid:
                        s["clip_path"] = str(dest)
                save_project_doc(pdir, doc)
                export_runbook(pdir)
                self._send_json(200, {"ok": True, "shot": sid, "bytes": len(body), "archived_take": archived})
                return

            if action == "upload-anchor":
                filename = (qs.get("filename", [""])[0] or "").strip()
                if not _is_safe_name(filename):
                    self._send_json(400, {"ok": False, "error": "invalid filename"})
                    return
                if len(body) < 256:
                    self._send_json(400, {"ok": False, "error": "image payload too small"})
                    return
                anchors_dir = pdir / "anchors"
                anchors_dir.mkdir(parents=True, exist_ok=True)
                dest = anchors_dir / filename
                dest.write_bytes(body)
                export_runbook(pdir)
                self._send_json(200, {"ok": True, "filename": filename, "bytes": len(body)})
                return

            if action == "upload-bgm":
                if len(body) < 1024:
                    self._send_json(400, {"ok": False, "error": "bgm payload too small"})
                    return
                ext = (qs.get("ext", ["mp3"])[0] or "mp3").strip().lower().lstrip(".")
                if ext not in ("mp3", "wav"):
                    ext = "mp3"
                audio_dir = pdir / "audio"
                audio_dir.mkdir(parents=True, exist_ok=True)
                for old in (audio_dir / "bgm.mp3", audio_dir / "bgm.wav"):
                    old.unlink(missing_ok=True)
                dest = audio_dir / f"bgm.{ext}"
                dest.write_bytes(body)
                export_runbook(pdir)
                self._send_json(200, {"ok": True, "filename": dest.name, "bytes": len(body), "url": f"/projects/{pid}/audio/{dest.name}"})
                return

    return StudioHandler


class _ReusableTCPServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True


def run_server(workspace_root: Path, *, host: str = "0.0.0.0", port: int = 8765) -> None:
    studio = StudioState(workspace_root)
    handler_cls = make_handler(studio)
    with _ReusableTCPServer((host, port), handler_cls) as httpd:
        print(
            f"Omni Cinema Studio v{__version__} running on http://{host}:{port}/ "
            f"(workspace={studio.workspace_root}, projects={len(studio.list_projects())})",
            flush=True,
        )
        httpd.serve_forever()
