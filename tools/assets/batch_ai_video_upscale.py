"""Batch AI Video Upscaling Pipeline for Chobits.

Pipeline:
1. Extract raw frames (640x240) from MKV (already 512B de-interleaved stereo audio)
2. Real-ESRGAN AnimeVideoV3 3x super-resolution (Vulkan GPU accelerated)
3. Scene cut detection (FFmpeg select gt(scene, 0.25))
4. RIFE-Anime 2x temporal interpolation per scene segment (exactly 2N frames)
5. Scale to 1440x1080 (SAR 1:1, DAR 4:3) and encode with x264 CRF 18, AAC 192k
6. Atomic progress caching and manifest synchronization

Heuristic:
Processes videos sorted by duration (ascending), so 37+ short videos complete fast.
Full checkpointing & resumption support for crash/interruption resilience.
"""

from __future__ import annotations

import functools
import hashlib
import json
import os
import shutil
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

print = functools.partial(print, flush=True)

ROOT = Path(__file__).resolve().parents[2]
ASSETS = ROOT / "local/assets"
VIDEO_DIR = ASSETS / "video"
HD_DIR = ASSETS / "video-hd"
WORK = ASSETS / "work"
MANIFEST = ASSETS / "manifest.json"
PROGRESS_FILE = ASSETS / "video_ai_progress.json"

SR_TOOLS = Path(os.environ.get(
    "CHOBITS_SR_TOOLS", r"E:\Entertainment\IS\is-pure-zh\工具\超分"))
REALESRGAN = SR_TOOLS / "realesrgan-ncnn-vulkan.exe"
RIFE_DIR = SR_TOOLS / "rife-ncnn-vulkan-20221029-windows"
RIFE = RIFE_DIR / "rife-ncnn-vulkan.exe"

# Anime-optimized scene cut threshold (0.10 catches character dialogue cuts/face switching)
SCENE_THRESHOLD = 0.10
TARGET_WIDTH = 1440
TARGET_HEIGHT = 1080
TARGET_FPS = "60000/1001"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def run_cmd(cmd: list[str], cwd: Path | None = None, timeout: int = 14400) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, errors="replace",
                          timeout=timeout, cwd=str(cwd) if cwd else None)


def probe(path: Path) -> dict:
    r = run_cmd(["ffprobe", "-v", "error", "-print_format", "json",
                 "-show_format", "-show_streams", str(path)])
    try:
        return json.loads(r.stdout or "{}")
    except json.JSONDecodeError:
        return {}


def eval_rate(text: str) -> float:
    text = (text or "0/1").strip()
    if "/" in text:
        num, den = text.split("/", 1)
        try:
            return float(num) / float(den or 1)
        except (ValueError, ZeroDivisionError):
            return 0.0
    try:
        return float(text)
    except ValueError:
        return 0.0


def extract_frames(src: Path, dst: Path) -> int:
    if dst.exists():
        shutil.rmtree(dst)
    dst.mkdir(parents=True)
    r = run_cmd(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(src),
                 "-vsync", "0", str(dst / "%05d.png")])
    if r.returncode != 0:
        raise RuntimeError(f"Frame extraction failed: {r.stderr[-300:]}")
    return len(list(dst.glob("*.png")))


def sr_batch(frames: Path, sr: Path) -> int:
    if not REALESRGAN.exists():
        raise RuntimeError(f"Real-ESRGAN binary not found at: {REALESRGAN}")
    if sr.exists():
        shutil.rmtree(sr)
    sr.mkdir(parents=True)
    t0 = time.time()
    r = run_cmd([str(REALESRGAN), "-i", str(frames), "-o", str(sr),
                 "-n", "realesr-animevideov3", "-s", "3", "-g", "0"])
    got = len(list(sr.glob("*.png")))
    if got == 0:
        raise RuntimeError(f"Real-ESRGAN failed: {(r.stderr or r.stdout)[-300:]}")
    print(f"      Real-ESRGAN {got} frames in {time.time() - t0:.1f}s")
    return got


def detect_cuts(src: Path, fps: float, total: int) -> list[int]:
    r = run_cmd(["ffmpeg", "-hide_banner", "-nostats", "-i", str(src),
                 "-vf", f"select='gt(scene,{SCENE_THRESHOLD})',metadata=print",
                 "-f", "null", "-"])
    text = (r.stdout or "") + "\n" + (r.stderr or "")
    times = []
    for line in text.splitlines():
        if "pts_time:" in line:
            try:
                times.append(float(line.split("pts_time:")[1].split()[0]))
            except (IndexError, ValueError):
                continue
    idx = sorted({min(total - 1, max(0, round(t * fps))) for t in times})
    merged: list[int] = []
    for i in idx:
        if merged and i - merged[-1] <= 2:
            continue
        if i < 3 or i > total - 3:
            continue
        merged.append(i)
    return merged


def rife_segments(frames: Path, seq: Path, cuts: list[int], total: int, work_dir: Path) -> int:
    if not RIFE.exists():
        raise RuntimeError(f"RIFE binary not found at: {RIFE}")
    if seq.exists():
        shutil.rmtree(seq)
    seq.mkdir(parents=True)
    names = sorted(p.name for p in frames.glob("*.png"))
    bounds = [0] + cuts + [total]
    seg_root = work_dir / "_seg"
    produced = 0
    t0 = time.time()

    for si in range(len(bounds) - 1):
        a, b = bounds[si], bounds[si + 1]
        segment = names[a:b]
        n = len(segment)
        if n == 1:
            for _ in range(2):
                produced += 1
                shutil.copyfile(frames / segment[0], seq / f"{produced:06d}.png")
            continue
        if seg_root.exists():
            shutil.rmtree(seg_root)
        seg_in, seg_out = seg_root / "in", seg_root / "out"
        seg_in.mkdir(parents=True)
        seg_out.mkdir(parents=True)
        for k, name in enumerate(segment, 1):
            try:
                os.link(frames / name, seg_in / f"{k:05d}.png")
            except OSError:
                shutil.copyfile(frames / name, seg_in / f"{k:05d}.png")
        r = run_cmd([str(RIFE), "-i", str(seg_in), "-o", str(seg_out),
                     "-m", "rife-anime", "-g", "0", "-j", "1:2:2"], cwd=RIFE_DIR)
        outs = sorted(seg_out.glob("*.png"))
        if len(outs) != 2 * n:
            raise RuntimeError(f"RIFE produced {len(outs)} of {2 * n} frames for segment {si + 1}: {(r.stderr or r.stdout)[-300:]}")
        for out in outs:
            produced += 1
            try:
                os.link(out, seq / f"{produced:06d}.png")
            except OSError:
                shutil.copyfile(out, seq / f"{produced:06d}.png")

    shutil.rmtree(seg_root, ignore_errors=True)
    print(f"      RIFE {total} -> {produced} frames ({len(cuts)} cuts) in {time.time() - t0:.1f}s")
    return produced


def encode_hd(seq: Path, src_mkv: Path, dst_mp4: Path) -> None:
    tmp_out = dst_mp4.with_suffix(".tmp.mp4")
    if tmp_out.exists():
        tmp_out.unlink()
    vf = (f"scale={TARGET_WIDTH}:{TARGET_HEIGHT}:flags=lanczos+accurate_rnd+full_chroma_int,"
          "unsharp=5:5:0.7:5:5:0.35,setsar=1")
    r = run_cmd(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                 "-framerate", TARGET_FPS, "-i", str(seq / "%06d.png"),
                 "-i", str(src_mkv), "-map", "0:v:0", "-map", "1:a:0",
                 "-vf", vf, "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
                 "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
                 "-movflags", "+faststart", str(tmp_out)])
    if not tmp_out.exists() or tmp_out.stat().st_size == 0:
        raise RuntimeError(f"FFmpeg encode failed: {(r.stderr or r.stdout)[-400:]}")
    # Atomic replace
    if dst_mp4.exists():
        dst_mp4.unlink()
    tmp_out.rename(dst_mp4)


def load_progress() -> dict:
    if PROGRESS_FILE.exists():
        try:
            return json.loads(PROGRESS_FILE.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


def save_progress(progress: dict) -> None:
    PROGRESS_FILE.write_text(json.dumps(progress, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def update_manifest_entry(item: dict, dst_mp4: Path, proc_time: float, hd_frames: int, cuts_count: int) -> None:
    if not MANIFEST.exists():
        return
    m = json.loads(MANIFEST.read_text(encoding="utf-8"))
    hd_sha = sha256_file(dst_mp4)
    rel_mp4 = str(dst_mp4.relative_to(ROOT)).replace("\\", "/")

    # Check for subtitles
    sub_srt = dst_mp4.with_suffix(".srt")
    sub_vtt = dst_mp4.with_suffix(".vtt")
    sub_info = None
    if sub_srt.exists() and sub_vtt.exists():
        sub_info = {
            "srt": str(sub_srt.relative_to(ROOT)).replace("\\", "/"),
            "vtt": str(sub_vtt.relative_to(ROOT)).replace("\\", "/"),
            "languages": ["ja", "zh-CN"]
        }

    entry = {
        "source": item["source"],
        "src_mkv": item["mkv"],
        "hd_mp4_60fps": rel_mp4,
        "hd_sha256": hd_sha,
        "width": TARGET_WIDTH,
        "height": TARGET_HEIGHT,
        "display_aspect_ratio": "4:3",
        "fps": TARGET_FPS,
        "super_resolution": "realesr-animevideov3 x3",
        "interpolation": "rife-anime 2x, scene-cut split",
        "src_frames": hd_frames // 2,
        "hd_frames": hd_frames,
        "cuts": cuts_count,
        "duration": item["duration"],
        "src_width": item["width"],
        "src_height": item["height"],
        "audio_codec": "aac",
        "audio_sample_rate": 48000,
        "audio_channels": 2,
        "audio_interleave": "Sony SShd 512-byte block de-interleaved stereo LPCM",
        "mp4": rel_mp4,
        "sha256": hd_sha,
        "sar": "1:1",
        "proc_seconds": round(proc_time, 1)
    }
    if sub_info:
        entry["subtitles"] = sub_info

    # Update or append in m["videos_hd"]
    v_hd = m.get("videos_hd", [])
    updated = False
    for i, v in enumerate(v_hd):
        if v.get("source") == item["source"]:
            v_hd[i] = entry
            updated = True
            break
    if not updated:
        v_hd.append(entry)
    m["videos_hd"] = v_hd
    m["last_updated"] = datetime.now(timezone.utc).isoformat()
    MANIFEST.write_text(json.dumps(m, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def main():
    print("=" * 65)
    print("CHOBITS FULL 67-VIDEO AI SUPERSAMPLING & INTERPOLATION PIPELINE")
    print("=" * 65)

    if not MANIFEST.exists():
        print(f"Error: manifest file not found at {MANIFEST}")
        return

    m = json.loads(MANIFEST.read_text(encoding="utf-8"))
    raw_videos = m.get("videos", [])
    print(f"Total video targets in manifest: {len(raw_videos)}")

    # Priority: Put OP animation (A900/A900) first if not yet done, then sort rest by duration ascending
    op_video = [x for x in raw_videos if x.get("source") == "A900/A900"]
    other_videos = sorted([x for x in raw_videos if x.get("source") != "A900/A900"], key=lambda x: x.get("duration", 0.0))
    sorted_videos = op_video + other_videos
    progress = load_progress()

    print(f"Already completed in progress cache: {sum(1 for v in progress.values() if v.get('status') == 'SUCCESS')}/{len(sorted_videos)}")

    total_t0 = time.time()
    for idx, item in enumerate(sorted_videos, 1):
        source = item["source"]
        stem = Path(item["mkv"]).stem
        src_mkv = ROOT / item["mkv"]
        dst_mp4 = HD_DIR / f"{stem}@{TARGET_WIDTH}x{TARGET_HEIGHT}_60fps.mp4"
        duration = item.get("duration", 0.0)

        # Check if already processed with AI
        p_info = progress.get(source, {})
        if p_info.get("status") == "SUCCESS" and dst_mp4.exists() and dst_mp4.stat().st_size > 100000:
            print(f"[{idx:02d}/67] [SKIP] {source} ({duration:.1f}s) already completed.")
            continue

        print(f"\n[{idx:02d}/67] Processing {source} ({stem}) - {duration:.1f}s...")
        t0 = time.time()
        work_dir = WORK / stem
        if work_dir.exists():
            shutil.rmtree(work_dir)
        work_dir.mkdir(parents=True)

        try:
            # 1. Extract frames
            frames_dir = work_dir / "frames"
            n_frames = extract_frames(src_mkv, frames_dir)
            print(f"      Extracted {n_frames} frames")

            # 2. Real-ESRGAN AnimeVideoV3 3x
            sr_dir = work_dir / "sr"
            sr_batch(frames_dir, sr_dir)

            # 3. Detect cuts
            info = probe(src_mkv)
            v_stream = next((s for s in (info.get("streams") or []) if s.get("codec_type") == "video"), {})
            fps_in = eval_rate(v_stream.get("avg_frame_rate") or "30000/1001")
            cuts = detect_cuts(src_mkv, fps_in, n_frames)

            # 4. RIFE 2x interpolation
            seq_dir = work_dir / "seq"
            got_frames = rife_segments(sr_dir, seq_dir, cuts, n_frames, work_dir)

            # 5. Encode HD
            encode_hd(seq_dir, src_mkv, dst_mp4)
            elapsed = time.time() - t0
            print(f"      Encode complete! {dst_mp4.name} ({dst_mp4.stat().st_size / 1048576:.2f} MB in {elapsed:.1f}s)")

            # 6. Audit output
            hd_probe = probe(dst_mp4)
            hd_v = next((s for s in (hd_probe.get("streams") or []) if s.get("codec_type") == "video"), {})
            hd_a = next((s for s in (hd_probe.get("streams") or []) if s.get("codec_type") == "audio"), {})
            assert hd_v.get("width") == TARGET_WIDTH, f"Invalid width {hd_v.get('width')}"
            assert hd_v.get("height") == TARGET_HEIGHT, f"Invalid height {hd_v.get('height')}"
            assert hd_a.get("channels") == 2, f"Invalid audio channels {hd_a.get('channels')}"

            # 7. Update progress & manifest
            progress[source] = {
                "status": "SUCCESS",
                "mp4": str(dst_mp4.relative_to(ROOT)).replace("\\", "/"),
                "sha256": sha256_file(dst_mp4),
                "duration": duration,
                "src_frames": n_frames,
                "hd_frames": got_frames,
                "proc_seconds": round(elapsed, 1),
                "completed_at": datetime.now(timezone.utc).isoformat()
            }
            save_progress(progress)
            update_manifest_entry(item, dst_mp4, elapsed, got_frames, len(cuts))

        except Exception as e:
            print(f"      [ERROR] Failed to process {source}: {e}")
            progress[source] = {
                "status": "FAILED",
                "error": str(e),
                "attempted_at": datetime.now(timezone.utc).isoformat()
            }
            save_progress(progress)

        finally:
            # Clean up intermediate huge PNG sequences to save disk space
            shutil.rmtree(work_dir, ignore_errors=True)

    total_time = time.time() - total_t0
    success_count = sum(1 for v in progress.values() if v.get("status") == "SUCCESS")
    print("\n" + "=" * 65)
    print(f"AI VIDEO PIPELINE FINISHED! {success_count}/67 videos succeeded in {total_time/3600:.2f} hours.")
    print("=" * 65)


if __name__ == "__main__":
    main()
