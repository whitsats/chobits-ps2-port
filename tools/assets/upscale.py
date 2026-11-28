"""High-resolution derivatives of the extracted Chobits assets.

    python -B -m tools.assets.upscale images --factor 4
    python -B -m tools.assets.upscale video

Display proportion
------------------
The game renders into a 640x240 framebuffer whose scanlines the GS outputs
twice, so every texture has pixel aspect 1:2: a 640x240 event CG covers the
whole 640x480 (4:3) screen (verified against ``local/ps2/shots/*.png``, which
repeat each row and match a 640x240 texture on their odd rows).  Storing the
textures or the FMVs as square-pixel 8:3 images squashes the cast, so both
derivatives below scale vertically by 2 to the 4:3 display shape.

Images are resampled with Pillow's Lanczos filter on premultiplied alpha (so
transparent edges do not darken) and lightly sharpened.

Videos follow the same recipe as the IS port (``E:\\Entertainment\\IS``):
extract the frames, optional Real-ESRGAN ``realesr-animevideov3`` super
resolution, split at detected scene cuts, RIFE 2x interpolation per segment
(``rife-anime``; cuts are never interpolated, and every segment yields exactly
2N frames so the duration does not drift), then a 60 fps H.264 encode with the
audio taken from the MKV.  The AI stages need the ncnn Vulkan binaries; point
``CHOBITS_SR_TOOLS`` at them (default: the IS tool directory).

Both commands read ``local/assets/manifest.json`` and append their results to
``local/assets/manifest.json`` under ``images_hd`` / ``videos_hd`` so every
derivative stays traceable to its source LBA and SHA-256.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "local/assets"
MANIFEST = OUT / "manifest.json"
WORK = OUT / "work"

DISPLAY_ROW_SCALE = 2
LETTERBOX_SAFE_WIDTH = 4.0 / 3.0

SR_TOOLS = Path(os.environ.get(
    "CHOBITS_SR_TOOLS", r"E:\Entertainment\IS\is-pure-zh\工具\超分"))
REALESRGAN = SR_TOOLS / "realesrgan-ncnn-vulkan.exe"
RIFE_DIR = SR_TOOLS / "rife-ncnn-vulkan-20221029-windows"
RIFE = RIFE_DIR / "rife-ncnn-vulkan.exe"
SCENE_THRESHOLD = 0.25


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def resize_rgba(img: Image.Image, size: tuple[int, int]) -> Image.Image:
    """Lanczos resize that treats alpha correctly (premultiplied)."""
    if img.mode != "RGBA":
        img = img.convert("RGBA")
    arr = np.asarray(img).astype(np.float32) / 255.0
    alpha = arr[..., 3:4]
    pm = arr[..., :3] * alpha
    pm_img = Image.fromarray(np.clip(pm * 255.0 + 0.5, 0, 255).astype(np.uint8), "RGB")
    a_img = Image.fromarray(np.clip(alpha[..., 0] * 255.0 + 0.5, 0, 255).astype(np.uint8), "L")
    pm_img = pm_img.resize(size, Image.LANCZOS)
    a_img = a_img.resize(size, Image.LANCZOS)
    rgb = np.asarray(pm_img).astype(np.float32)
    a = np.asarray(a_img).astype(np.float32)[..., None] / 255.0
    out = np.zeros((size[1], size[0], 4), dtype=np.uint8)
    with np.errstate(divide="ignore", invalid="ignore"):
        rgb = np.where(a > 0.004, rgb / np.maximum(a, 1e-6), 0.0)
    out[..., :3] = np.clip(rgb + 0.5, 0, 255).astype(np.uint8)
    out[..., 3] = np.clip(a[..., 0] * 255.0 + 0.5, 0, 255).astype(np.uint8)
    return Image.fromarray(out, "RGBA")


# --------------------------------------------------------------------- images


def display_size(item: dict) -> tuple[int, int]:
    """4:3 display size of a texture (the GS doubles every 240-line row)."""
    return item["width"], item["height"] * DISPLAY_ROW_SCALE


def upscale_images(factor: int, max_dim: int, force: bool = False) -> list[dict]:
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    src_dir = OUT / "png"
    dst_dir = OUT / "png-hd"
    dst_dir.mkdir(parents=True, exist_ok=True)
    results = []
    for item in manifest["images"]:
        src = ROOT / item["png"]
        dw, dh = display_size(item)
        # Keep the requested factor on the stored pixels while never letting
        # the 4:3 display image exceed max_dim on either side.
        scale = max(1.0, min(factor, max_dim / max(dw, dh)))
        size = (round(dw * scale), round(dh * scale))
        dst = dst_dir / (src.stem + f"@{size[0]}x{size[1]}.png")
        if force or not dst.exists():
            with Image.open(src) as img:
                hd = resize_rgba(img, size)
            rgb = hd.convert("RGB").filter(ImageFilter.UnsharpMask(radius=1.0, percent=45, threshold=2))
            hd = Image.merge("RGBA", (*rgb.split(), hd.split()[3]))
            hd.save(dst, optimize=True)
        results.append({
            "source": item["source"],
            "block": item["block"],
            "src_png": item["png"],
            "src_sha256": item.get("png_sha256"),
            "hd_png": str(dst.relative_to(ROOT)).replace("\\", "/"),
            "hd_sha256": sha256(dst),
            "src_size": [item["width"], item["height"]],
            "src_display_size": [dw, dh],
            "hd_size": list(size),
            "factor": round(scale, 3),
        })
    print(f"[upscale] {len(results)} images -> {dst_dir}")
    return results


# --------------------------------------------------------------------- videos


def run(cmd: list[str], cwd: Path | None = None, timeout: int = 14400) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, errors="replace",
                          timeout=timeout, cwd=str(cwd) if cwd else None)


def probe(path: Path) -> dict:
    r = run(["ffprobe", "-v", "error", "-print_format", "json",
             "-show_format", "-show_streams", str(path)])
    try:
        return json.loads(r.stdout or "{}")
    except json.JSONDecodeError:
        return {}


def extract_frames(src: Path, dst: Path) -> int:
    if dst.exists():
        shutil.rmtree(dst)
    dst.mkdir(parents=True)
    r = run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(src),
             "-vsync", "0", str(dst / "%05d.png")])
    if r.returncode != 0:
        raise RuntimeError(f"frame extraction failed: {r.stderr[-300:]}")
    return len(list(dst.glob("*.png")))


def sr_batch(frames: Path, sr: Path) -> int:
    if not REALESRGAN.exists():
        raise RuntimeError(f"real-esrgan not found: {REALESRGAN} (set CHOBITS_SR_TOOLS)")
    if sr.exists():
        shutil.rmtree(sr)
    sr.mkdir(parents=True)
    t0 = time.time()
    r = run([str(REALESRGAN), "-i", str(frames), "-o", str(sr),
             "-n", "realesr-animevideov3", "-s", "3", "-g", "0"])
    got = len(list(sr.glob("*.png")))
    if got == 0:
        raise RuntimeError(f"super resolution failed: {(r.stderr or r.stdout)[-300:]}")
    print(f"    sr {got} frames, {time.time() - t0:.0f}s")
    return got


def detect_cuts(src: Path, fps: float, total: int) -> list[int]:
    """Frame indices of hard cuts (interpolating across them creates ghosts)."""
    r = run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(src),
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


def rife_segments(frames: Path, seq: Path, cuts: list[int], total: int) -> int:
    """RIFE 2x interpolation per scene segment; every segment yields 2N frames."""
    if not RIFE.exists():
        raise RuntimeError(f"rife not found: {RIFE} (set CHOBITS_SR_TOOLS)")
    if seq.exists():
        shutil.rmtree(seq)
    seq.mkdir(parents=True)
    names = sorted(p.name for p in frames.glob("*.png"))
    bounds = [0] + cuts + [total]
    seg_root = WORK / "_seg"
    produced = 0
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
            os.link(frames / name, seg_in / f"{k:05d}.png")
        r = run([str(RIFE), "-i", str(seg_in), "-o", str(seg_out),
                 "-m", "rife-anime", "-g", "0", "-j", "1:2:2"], cwd=RIFE_DIR)
        outs = sorted(seg_out.glob("*.png"))
        if len(outs) != 2 * n:
            raise RuntimeError(f"rife produced {len(outs)} of {2 * n} frames for "
                               f"segment {si + 1}: {(r.stderr or r.stdout)[-300:]}")
        for out in outs:
            produced += 1
            os.link(out, seq / f"{produced:06d}.png")
    shutil.rmtree(seg_root, ignore_errors=True)
    return produced


def encode_hd(seq: Path, src: Path, dst: Path, width: int, height: int, fps: str) -> None:
    vf = (f"scale={width}:{height}:flags=lanczos+accurate_rnd+full_chroma_int,"
          "unsharp=5:5:0.7:5:5:0.35,setsar=1")
    r = run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
             "-framerate", fps, "-i", str(seq / "%06d.png"),
             "-i", str(src), "-map", "0:v:0", "-map", "1:a:0",
             "-vf", vf, "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
             "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
             "-movflags", "+faststart", str(dst)])
    if not dst.exists() or dst.stat().st_size == 0:
        raise RuntimeError(f"encode failed: {(r.stderr or r.stdout)[-400:]}")


def upscale_videos(width: int, height: int, fps: str, ai: bool, force: bool,
                   only: list[str] | None = None) -> list[dict]:
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    dst_dir = OUT / "video-hd"
    dst_dir.mkdir(parents=True, exist_ok=True)
    WORK.mkdir(parents=True, exist_ok=True)
    fps_tag = "60fps" if fps.startswith(("60000/1001", "60")) else fps.replace("/", "-")
    results = []
    for item in manifest["videos"]:
        if only and not any(k in item["source"] for k in only):
            continue
        src = ROOT / item["mkv"]
        stem = src.stem
        dst = dst_dir / f"{stem}@{width}x{height}_{fps_tag}.mp4"
        work = WORK / stem
        t0 = time.time()
        info = probe(src)
        streams = info.get("streams") or []
        v = next((s for s in streams if s.get("codec_type") == "video"), {})
        fps_in = eval_rate(v.get("avg_frame_rate") or v.get("r_frame_rate") or "30000/1001")
        if force or not dst.exists():
            frames = work / "frames"
            n = extract_frames(src, frames)
            print(f"  {stem}: {n} frames")
            seq_src = frames
            if ai:
                seq_src = work / "sr"
                sr_batch(frames, seq_src)
            cuts = detect_cuts(src, fps_in, n)
            seq = work / "seq"
            got = rife_segments(seq_src, seq, cuts, n)
            print(f"    rife {n} -> {got} frames, {len(cuts)} cuts")
            encode_hd(seq, src, dst, width, height, fps)
            shutil.rmtree(work, ignore_errors=True)
        else:
            got, cuts = None, []
            print(f"  {stem}: already encoded")
        hd_info = probe(dst)
        hd_v = next((s for s in (hd_info.get("streams") or [])
                     if s.get("codec_type") == "video"), {})
        if got is None:
            # Resumed run: recover the frame count from the finished encode so
            # the manifest stays complete for files this pass did not rebuild.
            try:
                got = int(hd_v.get("nb_frames") or 0) or None
            except (TypeError, ValueError):
                got = None
        results.append({
            "source": item["source"],
            "src_mkv": item["mkv"],
            "hd_mp4": str(dst.relative_to(ROOT)).replace("\\", "/"),
            "hd_sha256": sha256(dst),
            "width": width,
            "height": height,
            "display_aspect_ratio": "4:3",
            "fps": fps,
            "interpolation": "rife-anime 2x, scene-cut split",
            "super_resolution": "realesr-animevideov3 x3" if ai else None,
            "src_frames": got // 2 if got else None,
            "hd_frames": got,
            "cuts": len(cuts),
            "duration": item["duration"],
            "src_width": item["width"],
            "src_height": item["height"],
            "src_display_aspect_ratio": item.get("display_aspect_ratio", "4:3"),
            "proc_seconds": round(time.time() - t0, 1),
            "hd_fps_probed": hd_v.get("r_frame_rate"),
        })
        print(f"    {dst.name}  {dst.stat().st_size / 1048576:.1f} MB  "
              f"{(time.time() - t0) / 60:.1f} min")
    return results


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


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("command", choices=["images", "video", "all"])
    ap.add_argument("--factor", type=int, default=4, help="image upscale factor (default 4)")
    ap.add_argument("--max-dim", type=int, default=2048, help="do not exceed this many pixels on a side")
    ap.add_argument("--width", type=int, default=1440)
    ap.add_argument("--height", type=int, default=1080)
    ap.add_argument("--fps", default="60000/1001", help="output frame rate (default 59.94)")
    ap.add_argument("--ai", action="store_true",
                    help="run realesr-animevideov3 x3 before RIFE (much slower)")
    ap.add_argument("--only", nargs="*", default=None,
                    help="restrict videos to these source names (e.g. A900/A900)")
    ap.add_argument("--force", action="store_true", help="rebuild even if the output exists")
    args = ap.parse_args(argv)

    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    if args.command in ("images", "all"):
        manifest["images_hd"] = upscale_images(args.factor, args.max_dim, args.force)
    if args.command in ("video", "all"):
        manifest["videos_hd"] = upscale_videos(args.width, args.height, args.fps,
                                               args.ai, args.force, args.only)
    manifest.setdefault("_note", {})["upscale"] = {
        "display_aspect": "GS framebuffer doubles each 240-line row: textures and "
                          "FMVs are stored 1:2 and displayed 4:3",
        "images": "Lanczos + unsharp on premultiplied alpha, RGBA PNG at the 4:3 display size",
        "videos": f"frames -> (optional realesr-animevideov3 x3) -> rife-anime 2x "
                  f"-> {args.width}x{args.height} @ {args.fps} fps, x264 crf 18, AAC 192k",
    }
    # Merge with whatever the extractor wrote while this job was running.
    disk = json.loads(MANIFEST.read_text(encoding="utf-8"))
    disk.update(manifest)
    MANIFEST.write_text(json.dumps(disk, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
