#!/usr/bin/env python3
# [INPUT]: 接收用户命令行参数，调用 server.py、project_ops.py、assemble.py、validator.py 与 schema.py
# [OUTPUT]: 提供可安装的 `omni-cinema` CLI（serve / init / validate / synth / clear-audio / export / assemble）
# [POS]: src/omni_cinema 统一命令行入口，供个人独立运行或外部 Agent Skill 调用
# [PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md

from __future__ import annotations

import argparse
import json
import socket
import subprocess
import webbrowser
from pathlib import Path

from omni_cinema import __version__
from omni_cinema.assemble import assemble_film
from omni_cinema.project_ops import clear_project_audio, create_project, export_runbook, synth_narration, synth_single_shot
from omni_cinema.schema import build_blank_project
from omni_cinema.server import run_server
from omni_cinema.validator import validate_project


def _is_real_lan_ip(ip: str) -> bool:
    if not ip or ip.startswith(("127.", "169.254.", "198.18.", "198.19.", "100.")):
        return False
    return ip.startswith(("192.168.", "10.", "172."))


def _detect_access_urls(port: int) -> list[tuple[str, str]]:
    urls: list[tuple[str, str]] = [("本机", f"http://127.0.0.1:{port}/")]
    lan_ip = ""
    for iface in ("en0", "en1"):
        try:
            cand = subprocess.run(["ipconfig", "getifaddr", iface], capture_output=True, text=True, timeout=1).stdout.strip()
            if _is_real_lan_ip(cand):
                lan_ip = cand
                break
        except Exception:
            pass
    if not lan_ip:
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect(("10.255.255.255", 1))
            cand = s.getsockname()[0]
            s.close()
            if _is_real_lan_ip(cand):
                lan_ip = cand
        except Exception:
            pass
    if lan_ip:
        urls.append(("局域网", f"http://{lan_ip}:{port}/"))
    try:
        ts_ip = subprocess.run(["tailscale", "ip", "-4"], capture_output=True, text=True, timeout=2).stdout.strip()
        if ts_ip:
            urls.append(("Tailscale", f"http://{ts_ip}:{port}/"))
    except Exception:
        pass
    return urls


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="omni-cinema",
        description=f"Omni Cinema Studio v{__version__} — 开放风格微电影导演与 1080p 合成工作台",
    )
    parser.add_argument("--version", action="version", version=f"omni-cinema-studio {__version__}")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_srv = sub.add_parser("serve", help="启动多项目 Web UI 与 Chrome 侧边栏 API 服务")
    p_srv.add_argument("--workspace", default="~/OmniCinemaProjects", help="项目工作区根目录（默认 ~/OmniCinemaProjects）")
    p_srv.add_argument("--host", default="0.0.0.0")
    p_srv.add_argument("--port", type=int, default=8765)
    p_srv.add_argument("--open", action="store_true", help="启动时自动打开浏览器")

    p_init = sub.add_parser("init", help="创建新微电影项目骨架")
    p_init.add_argument("slug", help="项目文件夹标识（英文/数字/连字符）")
    p_init.add_argument("--title", default=None, help="作品标题")
    p_init.add_argument("--style", default="电影级自然光实拍质感", help="自由描述期望的视觉风格")
    p_init.add_argument("--aspect", default="16:9", choices=["16:9", "9:16", "1:1"])
    p_init.add_argument("--shots", type=int, default=6, help="初始分镜数量")
    p_init.add_argument("--workspace", default="~/OmniCinemaProjects")

    p_val = sub.add_parser("validate", help="校验 project.json 标准剧本格式与引用闭环")
    p_val.add_argument("project_dir")

    p_syn = sub.add_parser("synth", help="合成全片或单镜旁白音频并自动反算镜头时长")
    p_syn.add_argument("project_dir")
    p_syn.add_argument("--shot", default=None)
    p_syn.add_argument("--provider", default="auto", choices=["auto", "edge", "mmx"])
    p_syn.add_argument("--voice", default=None)
    p_syn.add_argument("--rate", default="-4%")

    p_clr = sub.add_parser("clear-audio", help="清理项目内所有已合成音频文件与旧音频元数据")
    p_clr.add_argument("project_dir")

    p_exp = sub.add_parser("export", help="刷新项目 runbook.json")
    p_exp.add_argument("project_dir")

    p_asm = sub.add_parser("assemble", help="合成 1080p 纯净版、字幕版成片与封面图")
    p_asm.add_argument("project_dir")
    p_asm.add_argument("--xfade", type=float, default=0.45)
    p_asm.add_argument("--partial", action="store_true")

    args = parser.parse_args(argv)

    if args.cmd == "serve":
        ws = Path(args.workspace).expanduser().resolve()
        ws.mkdir(parents=True, exist_ok=True)
        for label, url in _detect_access_urls(args.port):
            print(f"  [{label}] {url}", flush=True)
        if args.open:
            webbrowser.open(f"http://127.0.0.1:{args.port}/")
        run_server(ws, host=args.host, port=args.port)
        return 0

    if args.cmd == "init":
        ws = Path(args.workspace).expanduser().resolve()
        brief = {
            "slug": args.slug,
            "title": args.title or args.slug,
            "style_description": args.style,
            "aspect": args.aspect,
            "shot_count": args.shots,
            "audio_mode": "narrator_only",
            "mute_clip_audio": True,
        }
        pdir, doc = create_project(ws, build_blank_project(brief))
        print(json.dumps({"ok": True, "project_dir": str(pdir), "slug": doc["slug"]}, ensure_ascii=False, indent=2))
        return 0

    proj = Path(args.project_dir).expanduser().resolve()

    if args.cmd == "validate":
        rep = validate_project(proj)
        print(json.dumps(rep, ensure_ascii=False, indent=2))
        return 0 if rep["ok"] else 1

    if args.cmd == "synth":
        if args.shot:
            res = synth_single_shot(proj, args.shot, provider=args.provider, voice_arg=args.voice)
        else:
            doc = synth_narration(proj, provider=args.provider, voice_arg=args.voice, rate=args.rate)
            res = {"ok": True, "target_duration_sec": doc.get("target_duration_sec")}
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0

    if args.cmd == "clear-audio":
        print(json.dumps(clear_project_audio(proj), ensure_ascii=False, indent=2))
        return 0

    if args.cmd == "export":
        rb = export_runbook(proj)
        print(f"Exported {proj / 'runbook.json'} ({len(rb['anchors'])} anchors, {len(rb['shots'])} shots)")
        return 0

    if args.cmd == "assemble":
        res = assemble_film(proj, xfade_s=args.xfade, only_ready=args.partial)
        export_runbook(proj)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
