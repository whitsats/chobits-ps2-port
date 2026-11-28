import json
import subprocess
from pathlib import Path

def get_pts(path):
    cmd = [
        "ffprobe", "-v", "error", "-select_streams", "v:0",
        "-show_entries", "frame=pts_time,pkt_dts_time,duration_time",
        "-print_format", "json", str(path)
    ]
    r = subprocess.run(cmd, capture_output=True, text=True)
    frames = json.loads(r.stdout or "{}").get("frames", [])
    pts = [float(f["pts_time"]) for f in frames if "pts_time" in f]
    return pts

raw_mkv = Path("local/assets/video/A900_A917.mkv")
hd_mp4 = Path("local/assets/video-hd/A900_A917@1440x1080_60fps.mp4")

r_pts = get_pts(raw_mkv)
h_pts = get_pts(hd_mp4)

print(f"Raw MKV: {len(r_pts)} frames, total duration {r_pts[-1] if r_pts else 0:.3f}s")
print(f"HD MP4:  {len(h_pts)} frames, total duration {h_pts[-1] if h_pts else 0:.3f}s")

if len(r_pts) > 1:
    r_diffs = [r_pts[i+1] - r_pts[i] for i in range(len(r_pts)-1)]
    print(f"Raw frame delta: min={min(r_diffs):.4f}s, max={max(r_diffs):.4f}s, avg={sum(r_diffs)/len(r_diffs):.4f}s")

if len(h_pts) > 1:
    h_diffs = [h_pts[i+1] - h_pts[i] for i in range(len(h_pts)-1)]
    print(f"HD frame delta:  min={min(h_diffs):.4f}s, max={max(h_diffs):.4f}s, avg={sum(h_diffs)/len(h_diffs):.4f}s")

# 检查原始视频里是否有静止帧 / 一拍二 / 一拍三（即有限动画重复帧）
# 提取帧并计算相近度
work = Path("local/assets/work/stutter_check")
if work.exists():
    import shutil
    shutil.rmtree(work)
work.mkdir(parents=True)

subprocess.run([
    "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
    "-i", str(raw_mkv), "-vframes", "30", str(work / "%03d.png")
], check=True)

from PIL import Image
import numpy as np

imgs = sorted(work.glob("*.png"))
print(f"\nAnalyzing first {len(imgs)} raw frames for duplicates (Anime 1-beat-2 / 1-beat-3):")
diffs = []
for i in range(len(imgs)-1):
    a = np.asarray(Image.open(imgs[i])).astype(np.float32)
    b = np.asarray(Image.open(imgs[i+1])).astype(np.float32)
    mad = np.mean(np.abs(a - b))
    diffs.append(mad)
    is_static = mad < 1.0
    print(f"  Frame {i:02d} -> {i+1:02d}: MAD = {mad:6.2f} {'(DUPLICATE/STATIC)' if is_static else '(MOTION)'}")

dup_ratio = sum(1 for d in diffs if d < 1.0) / len(diffs)
print(f"\nRaw video static/duplicate frame ratio: {dup_ratio*100:.1f}%")
