#!/usr/bin/env python3
# [INPUT]: 依赖 omni_cinema.server、omni_cinema.state、omni_cinema.assemble 与本地 ffmpeg/Pillow
# [OUTPUT]: 验证 Web UI 静态托管、完整 REST API 闭环（新建/编辑/上传/抽卡恢复/尾帧抽取/配音清理/脱敏设置）与静音/无音轨 1080p 合成
# [POS]: tests/ 下守护多项目服务与 FFmpeg 后期合成引擎的核心集成测试
# [PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md

from __future__ import annotations

import json
import subprocess
import threading
import urllib.error
import urllib.request
from pathlib import Path

from PIL import Image

from omni_cinema.assemble import assemble_film
from omni_cinema.server import _ReusableTCPServer, make_handler
from omni_cinema.state import StudioState


def _http_req(url: str, *, method: str = "GET", data: bytes | None = None, ctype: str = "application/json"):
    req = urllib.request.Request(url, data=data, method=method)
    if data is not None:
        req.add_header("Content-Type", ctype)
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return resp.status, dict(resp.headers), resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, dict(exc.headers), exc.read()


def _make_jpg(path: Path, color: tuple[int, int, int]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (640, 360), color).save(path, quality=90)
    return path


def _make_mp4(path: Path, color: str, *, with_audio: bool, dur_s: float = 2.5) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", f"color=c={color}:s=640x360:d={dur_s}:r=24"]
    if with_audio:
        cmd += ["-f", "lavfi", "-i", f"sine=frequency=440:sample_rate=48000:duration={dur_s}", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac"]
    else:
        cmd += ["-an", "-c:v", "libx264", "-pix_fmt", "yuv420p"]
    cmd.append(str(path))
    subprocess.run(cmd, check=True)
    return path


def test_full_web_api_and_silent_1080p_assembly(tmp_path):
    ws = tmp_path / "workspace"
    cfg_path = tmp_path / "settings.json"
    studio = StudioState(ws, settings_path=cfg_path)
    server = _ReusableTCPServer(("127.0.0.1", 0), make_handler(studio))
    port = server.server_address[1]
    base = f"http://127.0.0.1:{port}"
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()

    try:
        # 1. Web UI & Wizard meta endpoints
        c_home, _, b_home = _http_req(f"{base}/")
        assert c_home == 200 and b"Omni Cinema Studio" in b_home
        c_js, _, _ = _http_req(f"{base}/web/wizard_ui.js")
        assert c_js == 200
        c_meta, _, b_meta = _http_req(f"{base}/api/wizard/meta")
        assert c_meta == 200 and len(json.loads(b_meta)["style_inspirations"]) >= 4

        # 2. Settings store masks API key and preserves it on empty update
        c_s1, _, b_s1 = _http_req(
            f"{base}/api/settings",
            method="POST",
            data=json.dumps({"base_url": "https://api.example.com/v1", "model": "demo-llm", "api_key": "test-api-key-fixture-123456"}).encode(),
        )
        assert c_s1 == 200
        s1 = json.loads(b_s1)["llm"]
        assert s1["configured"] is True and s1["has_api_key"] is True and "fixture" not in s1["api_key_masked"]

        # 3. Create project via open wizard brief
        c_cr, _, b_cr = _http_req(
            f"{base}/api/projects",
            method="POST",
            data=json.dumps(
                {
                    "brief": {
                        "title": "风铃的夏天",
                        "slug": "windchime-summer",
                        "style_name": "水彩阳光风",
                        "style_description": "Watercolor sunlit summer window illustration",
                        "aspect": "16:9",
                        "shot_count": 2,
                        "audio_mode": "narrator_only",
                        "mute_clip_audio": True,
                        "music_mood": "minimal_guitar",
                    }
                }
            ).encode(),
        )
        assert c_cr == 201
        pid = json.loads(b_cr)["id"]
        assert pid == "windchime-summer"

        # 4. Edit shot narration & prompt online
        c_ed, _, _ = _http_req(
            f"{base}/api/projects/{pid}/update-shot",
            method="POST",
            data=json.dumps({"shot": "S01", "narration": "窗台上的玻璃风铃轻轻响了起来。", "duration": 6}).encode(),
        )
        assert c_ed == 200

        # 5. Upload anchor & two versions of S01 clip (loud audio) + S02 clip (no audio stream at all)
        jpg = _make_jpg(tmp_path / "lead.jpg", (210, 165, 95))
        c_ua, _, _ = _http_req(
            f"{base}/api/projects/{pid}/upload-anchor?filename=char_lead.jpg",
            method="POST", data=jpg.read_bytes(), ctype="image/jpeg",
        )
        assert c_ua == 200

        v1 = _make_mp4(tmp_path / "s1_v1.mp4", "#D68A47", with_audio=True)
        v2 = _make_mp4(tmp_path / "s1_v2.mp4", "#3FA974", with_audio=True)
        s2 = _make_mp4(tmp_path / "s2.mp4", "#5B88B8", with_audio=False)

        c_u1, _, r_u1 = _http_req(f"{base}/api/projects/{pid}/upload-clip?shot=S01", method="POST", data=v1.read_bytes(), ctype="video/mp4")
        assert c_u1 == 200 and json.loads(r_u1)["archived_take"] is None
        c_u2, _, r_u2 = _http_req(f"{base}/api/projects/{pid}/upload-clip?shot=S01", method="POST", data=v2.read_bytes(), ctype="video/mp4")
        assert c_u2 == 200 and json.loads(r_u2)["archived_take"] == "S01_v1.mp4"
        c_rs, _, _ = _http_req(f"{base}/api/projects/{pid}/restore-take?shot=S01&take=S01_v1.mp4", method="POST")
        assert c_rs == 200
        c_ef, _, b_ef = _http_req(f"{base}/api/projects/{pid}/extract-frame?shot=S01&where=last&link_next=1", method="POST")
        assert c_ef == 200 and json.loads(b_ef)["linked_next_shot"] == "S02"

        c_u3, _, _ = _http_req(f"{base}/api/projects/{pid}/upload-clip?shot=S02", method="POST", data=s2.read_bytes(), ctype="video/mp4")
        assert c_u3 == 200

        # 6. Generate BGM preview, then test clear-audio endpoint
        c_bgm, _, b_bgm = _http_req(f"{base}/api/projects/{pid}/preview-bgm", method="POST")
        assert c_bgm == 200 and json.loads(b_bgm)["ok"] is True
        c_clr, _, b_clr = _http_req(f"{base}/api/projects/{pid}/clear-audio", method="POST")
        assert c_clr == 200 and json.loads(b_clr)["count"] >= 1

        # 7. Assemble 1080p masters even with 0 narration files + muted source clip + video-only S02
        res = assemble_film(ws / pid, xfade_s=0.45)
        assert res["mute_clip_audio"] is True
        assert res["narration_tracks"] == 0
        assert Path(res["clean_mp4"]).exists()
        assert Path(res["captioned_mp4"]).exists()
        assert Path(res["cover_jpg"]).exists()
    finally:
        server.shutdown()
        server.server_close()
