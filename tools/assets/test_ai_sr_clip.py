"""Test end-to-end Real-ESRGAN + RIFE pipeline on 1 second of A900_A900."""

import subprocess
import shutil
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WORK = ROOT / "local/assets/work/test_ai_clip"
if WORK.exists():
    shutil.rmtree(WORK)
WORK.mkdir(parents=True)

# 1. Extract first 30 frames (1s)
frames = WORK / "frames"
frames.mkdir()
src_mkv = ROOT / "local/assets/video/A900_A900.mkv"
subprocess.run([
    "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
    "-i", str(src_mkv), "-t", "1", "-vsync", "0",
    str(frames / "%05d.png")
], check=True)
n_frames = len(list(frames.glob("*.png")))
print(f"Extracted {n_frames} frames.")

# 2. Real-ESRGAN AnimeVideoV3 3x
sr = WORK / "sr"
sr.mkdir()
exe = r"E:\Entertainment\IS\is-pure-zh\工具\超分\realesrgan-ncnn-vulkan.exe"
t0 = time.time()
subprocess.run([
    exe, "-i", str(frames), "-o", str(sr),
    "-n", "realesr-animevideov3", "-s", "3", "-g", "0"
], check=True)
print(f"Real-ESRGAN completed in {time.time()-t0:.2f}s ({len(list(sr.glob('*.png')))} frames).")

# 3. RIFE 2x interpolation
rife_dir = Path(r"E:\Entertainment\IS\is-pure-zh\工具\超分\rife-ncnn-vulkan-20221029-windows")
rife_exe = rife_dir / "rife-ncnn-vulkan.exe"
rife_out = WORK / "rife"
rife_out.mkdir()
t1 = time.time()
subprocess.run([
    str(rife_exe), "-i", str(sr), "-o", str(rife_out),
    "-m", "rife-anime", "-g", "0"
], cwd=rife_dir, check=True)
rife_count = len(list(rife_out.glob("*.png")))
print(f"RIFE completed in {time.time()-t1:.2f}s ({rife_count} frames).")

# 4. Encode to 1440x1080 60fps MP4
out_mp4 = WORK / "test_ai_1080p.mp4"
vf = "scale=1440:1080:flags=lanczos+accurate_rnd+full_chroma_int,unsharp=5:5:0.7:5:5:0.35,setsar=1"
subprocess.run([
    "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
    "-framerate", "60000/1001", "-i", str(rife_out / "%08d.png"),
    "-i", str(src_mkv), "-t", "1",
    "-map", "0:v:0", "-map", "1:a:0",
    "-vf", vf, "-c:v", "libx264", "-crf", "18",
    "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
    "-movflags", "+faststart", str(out_mp4)
], check=True)
print(f"Encode successful! Output file: {out_mp4} ({out_mp4.stat().st_size} bytes)")
