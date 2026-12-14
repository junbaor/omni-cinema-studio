#!/usr/bin/env python3
# [INPUT]: 依赖 omni_cinema.schema、omni_cinema.wizard 与 omni_cinema.validator
# [OUTPUT]: 验证 CinemaScript v2 自由风格模型、v1 旧项目兼容、Markdown JSON 清洗与向导双模生成
# [POS]: tests/ 下验证剧本契约与无 Agent 向导正确性的单元测试套件
# [PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md

from __future__ import annotations

import http.server
import json
import socketserver
import threading

from omni_cinema.schema import build_blank_project, normalize_project, parse_color_rgba, resolve_audio_policy, resolve_effective_style
from omni_cinema.validator import validate_project_doc
from omni_cinema.wizard import (
    build_director_prompt,
    generate_script_via_llm,
    inspect_imported_script,
    probe_llm_connection,
    stream_script_via_llm,
)


def test_open_style_customization_and_color_parsing():
    doc = build_blank_project(
        {
            "title": "雨夜车站",
            "slug": "rainy-station",
            "style_name": "黏土定格夜色",
            "style_description": "Handcrafted claymation rainy night miniature with warm sodium lamps",
            "music_mood": "atmospheric_pulse",
            "aspect": "16:9",
            "shot_count": 4,
            "audio_mode": "narrator_only",
            "mute_clip_audio": True,
            "subtitle": {
                "font_style": "sans",
                "text_color": "#FFF6E0",
                "pill_bg": "rgba(20,18,16,0.65)",
            },
        }
    )
    assert doc["schema_version"] == "2.0"
    assert doc["style"]["name"] == "黏土定格夜色"
    assert doc["audio_policy"]["mute_clip_audio"] is True
    assert len(doc["shots"]) == 4
    assert all(s["speaker"] == "narrator" and s["speech_mode"] == "vo" for s in doc["shots"])
    assert parse_color_rgba("#FFF6E0") == (255, 246, 224, 255)
    assert parse_color_rgba("rgba(20,18,16,0.65)")[:3] == (20, 18, 16)
    val = validate_project_doc(doc)
    assert val["ok"] is True


def test_legacy_v1_project_backward_compatibility():
    legacy_v1 = {
        "title": "盛夏旧时光（胶片版）",
        "slug": "t1-legacy",
        "style_preset": "taiwan_nostalgia",
        "aspect": "16:9",
        "mute_clip_audio": True,
        "visual_bible": {
            "cinematic_style": "35mm Kodak Portra 400 analog film",
            "color_arc": [{"phase": "Act 1", "palette": ["暖白", "复古绿"]}],
        },
        "anchors": [
            {
                "id": "a1",
                "filename": "char_lead.jpg",
                "label": "主角",
                "prompt": "Live-action 35mm Kodak Portra 400 film character portrait against warm beige wall, relaxed closed mouth, no text, no watermark.",
            }
        ],
        "shots": [
            {
                "id": "S01",
                "name": "开场",
                "mode": "r2v",
                "speech_mode": "vo",
                "duration": 8,
                "ref_files": ["char_lead.jpg"],
                "narration": "盛夏午后，故事开始了。",
                "prompt": "Live-action 35mm Kodak Portra 400 film wide shot, [0-4s] warm afternoon sunlight, [4-8s] slow push-in, silent video, no audio, no speech, no text, no subtitles, no watermark.",
            }
        ],
    }
    style = resolve_effective_style(legacy_v1)
    assert style["music_mood"] == "minimal_guitar"
    assert style["subtitle"]["font_style"] == "serif"
    ap = resolve_audio_policy(legacy_v1)
    assert ap["mute_clip_audio"] is True
    assert ap["sfx_volume"] == 0.0
    norm = normalize_project(legacy_v1)
    assert validate_project_doc(norm)["ok"] is True


def test_wizard_prompt_and_markdown_json_extraction():
    brief = {
        "title": "纸船漂流记",
        "logline": "一只折纸小船穿过暴雨回到女孩窗台。",
        "style_name": "手工水彩绘本",
        "style_description": "Hand-painted watercolor picture-book style with cotton paper texture",
        "audio_mode": "narrator_only",
        "mute_clip_audio": True,
        "shot_count": 6,
    }
    prompt = build_director_prompt(brief)
    assert "手工水彩绘本" in prompt
    assert "silent video, no audio, no speech" in prompt
    assert "CinemaScript v2" in prompt

    skeleton = build_blank_project(brief)
    ai_reply = f"好的，这是为你生成的标准剧本：\n```json\n{json.dumps(skeleton, ensure_ascii=False)}\n```\n祝创作顺利！"
    res = inspect_imported_script(ai_reply)
    assert res["ok"] is True
    assert res["project"]["title"] == "纸船漂流记"
    assert len(res["project"]["shots"]) == 6


def test_wizard_optional_openai_compatible_llm_generation():
    sample_doc = build_blank_project({"title": "星光灯塔", "slug": "star-lighthouse", "shot_count": 3})

    class _MockLLMHandler(http.server.BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            return

        def do_POST(self):
            raw = json.dumps(
                {
                    "choices": [
                        {
                            "message": {
                                "content": f"```json\n{json.dumps(sample_doc, ensure_ascii=False)}\n```"
                            }
                        }
                    ]
                }
            ).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

    server = socketserver.TCPServer(("127.0.0.1", 0), _MockLLMHandler)
    port = server.server_address[1]
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    try:
        res = generate_script_via_llm(
            {"title": "星光灯塔", "style_description": "Oil painting lighthouse at dusk"},
            base_url=f"http://127.0.0.1:{port}/v1",
            api_key="test-key",
            model="mock-director",
        )
        assert res["ok"] is True
        assert res["project"]["title"] == "星光灯塔"
        assert len(res["project"]["shots"]) == 3

        ping = probe_llm_connection(
            base_url=f"http://127.0.0.1:{port}/v1",
            api_key="test-key",
            model="DeepSeek-flash",
        )
        assert ping["ok"] is True
        assert ping["model"] == "DeepSeek-flash"
        assert ping["latency_ms"] >= 0
    finally:
        server.shutdown()
        server.server_close()


def test_wizard_streaming_thinking_and_content_events():
    sample_doc = build_blank_project({"title": "流式微电影", "slug": "stream-film", "shot_count": 3})
    json_str = json.dumps(sample_doc, ensure_ascii=False)
    part1, part2 = json_str[: len(json_str) // 2], json_str[len(json_str) // 2 :]

    class _MockStreamLLMHandler(http.server.BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            return

        def do_POST(self):
            chunks = [
                {"choices": [{"delta": {"reasoning_content": "先构思三镜情绪弧线，"}}]},
                {"choices": [{"delta": {"reasoning_content": "再锁定统一视觉质感。"}}]},
                {"choices": [{"delta": {"content": "<think>补充镜头节奏检查</think>```json\n" + part1}}]},
                {"choices": [{"delta": {"content": part2 + "\n```"}}]},
            ]
            body = "".join(f"data: {json.dumps(c, ensure_ascii=False)}\n\n" for c in chunks) + "data: [DONE]\n\n"
            raw = body.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

    server = socketserver.TCPServer(("127.0.0.1", 0), _MockStreamLLMHandler)
    port = server.server_address[1]
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    try:
        events = list(
            stream_script_via_llm(
                {"title": "流式微电影", "style_description": "Warm 35mm film"},
                base_url=f"http://127.0.0.1:{port}/v1",
                api_key="test-key",
                model="DeepSeek-flash",
            )
        )
        think_text = "".join(e["delta"] for e in events if e["type"] == "thinking")
        content_text = "".join(e["delta"] for e in events if e["type"] == "content")
        done_ev = next(e for e in events if e["type"] == "done")
        assert "先构思三镜情绪弧线" in think_text
        assert "补充镜头节奏检查" in think_text
        assert "流式微电影" in content_text
        assert done_ev["result"]["ok"] is True
        assert done_ev["result"]["project"]["title"] == "流式微电影"
    finally:
        server.shutdown()
        server.server_close()


def test_cjk_font_loader_prefers_simplified_chinese_not_heiti_tc():
    from omni_cinema.text_layout import load_cjk_font

    f_sans = load_cjk_font("sans", 24)
    family = f_sans.getname()[0] if hasattr(f_sans, "getname") else ""
    assert family != "Heiti TC", f"Unexpected Traditional Chinese fallback font: {family}"
