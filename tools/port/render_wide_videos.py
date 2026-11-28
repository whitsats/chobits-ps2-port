"""Render 2400x1080 (20:9) edge-blurred OP and ED videos matching the IS pipeline."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
VIDEO_HD_DIR = ROOT / "local/assets/video-hd"
GAME_VIDEO_DIR = ROOT / "port/webgal/game/video"

WIDE_W = 2400
WIDE_H = 1080
TARGETS = (
    (
        "OP",
        VIDEO_HD_DIR / "A900_A900@1440x1080_60fps.mp4",
        VIDEO_HD_DIR / f"A900_A900@{WIDE_W}x{WIDE_H}_60fps.mp4",
        GAME_VIDEO_DIR / "opening.mp4",
    ),
    (
        "ED",
        VIDEO_HD_DIR / "A920_A935@1440x1080_60fps.mp4",
        VIDEO_HD_DIR / f"A920_A935@{WIDE_W}x{WIDE_H}_60fps.mp4",
        GAME_VIDEO_DIR / "movie_0935.mp4",
    ),
)


def ffprobe_info(path: Path) -> dict:
    proc = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            str(path),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=True,
    )
    return json.loads(proc.stdout)


def stream_summary(info: dict) -> dict:
    streams = info.get("streams", [])
    vs = next((s for s in streams if s.get("codec_type") == "video"), {})
    aus = next((s for s in streams if s.get("codec_type") == "audio"), None)
    return {
        "duration": float(info.get("format", {}).get("duration") or vs.get("duration") or 0),
        "width": int(vs.get("width") or 0),
        "height": int(vs.get("height") or 0),
        "codec_name": vs.get("codec_name"),
        "pix_fmt": vs.get("pix_fmt"),
        "r_frame_rate": vs.get("r_frame_rate"),
        "nb_frames": int(vs.get("nb_frames") or 0),
        "audio_codec": aus.get("codec_name") if aus else None,
    }


def render_wide(src: Path, dst: Path) -> dict:
    if not src.is_file():
        raise FileNotFoundError(f"Missing source master video: {src}")
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(f".{dst.stem}.tmp{dst.suffix}")
    if tmp.exists():
        tmp.unlink()

    vf = (
        f"[0:v]scale=-2:{WIDE_H}:flags=lanczos,split[fg][bg];"
        f"[bg]scale={WIDE_W}:{WIDE_H}:force_original_aspect_ratio=increase,"
        f"crop={WIDE_W}:{WIDE_H},gblur=sigma=28[blur];"
        f"[blur][fg]overlay=(W-w)/2:0[v]"
    )
    cmd = [
        "ffmpeg",
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-i",
        str(src),
        "-filter_complex",
        vf,
        "-map",
        "[v]",
        "-map",
        "0:a:0",
        "-c:v",
        "libx264",
        "-crf",
        "18",
        "-preset",
        "medium",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "copy",
        "-movflags",
        "+faststart",
        str(tmp),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0 or not tmp.is_file():
        if tmp.exists():
            tmp.unlink()
        raise RuntimeError(f"ffmpeg failed for {src.name}: {proc.stderr[-500:]}")

    os.replace(tmp, dst)

    src_meta = stream_summary(ffprobe_info(src))
    dst_meta = stream_summary(ffprobe_info(dst))
    if dst_meta["width"] != WIDE_W or dst_meta["height"] != WIDE_H:
        raise RuntimeError(f"Unexpected output dimensions: {dst_meta}")
    if dst_meta["codec_name"] != "h264" or dst_meta["pix_fmt"] != "yuv420p":
        raise RuntimeError(f"Unexpected video codec/pix_fmt: {dst_meta}")
    if dst_meta["r_frame_rate"] != "60000/1001" or dst_meta["nb_frames"] != src_meta["nb_frames"]:
        raise RuntimeError(f"Frame count/rate mismatch: src={src_meta} dst={dst_meta}")
    if abs(dst_meta["duration"] - src_meta["duration"]) >= 0.1:
        raise RuntimeError(f"Duration drift >= 0.1s: src={src_meta} dst={dst_meta}")
    if dst_meta["audio_codec"] != "aac":
        raise RuntimeError(f"Missing AAC audio stream: {dst_meta}")

    return {
        "src_size_mb": round(src.stat().st_size / 1048576, 2),
        "dst_size_mb": round(dst.stat().st_size / 1048576, 2),
        **dst_meta,
    }


def main() -> None:
    report = {}
    GAME_VIDEO_DIR.mkdir(parents=True, exist_ok=True)
    for label, src, master_wide, game_dst in TARGETS:
        print(f"Rendering {label}: {src.name} -> {master_wide.name} ...", flush=True)
        meta = render_wide(src, master_wide)
        shutil.copy2(master_wide, game_dst)
        report[label] = {
            "master": str(master_wide.relative_to(ROOT)),
            "game": str(game_dst.relative_to(ROOT)),
            **meta,
        }
    print(json.dumps(report, ensure_ascii=False, indent=2), flush=True)


if __name__ == "__main__":
    main()
