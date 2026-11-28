import json
import subprocess
from pathlib import Path

op_path = Path("local/assets/video-hd/A900_A900@1440x1080_60fps.mp4")
print(f"OP Video File: {op_path}")
print(f"Size: {op_path.stat().st_size / 1048576:.2f} MB ({op_path.stat().st_size} bytes)")

cmd = ["ffprobe", "-v", "error", "-show_format", "-show_streams", "-print_format", "json", str(op_path)]
r = subprocess.run(cmd, capture_output=True, text=True)
data = json.loads(r.stdout or "{}")

for s in data.get("streams", []):
    t = s.get("codec_type")
    c = s.get("codec_name")
    if t == "video":
        w = s.get("width")
        h = s.get("height")
        sar = s.get("sample_aspect_ratio")
        dar = s.get("display_aspect_ratio")
        fps = s.get("r_frame_rate")
        frames = s.get("nb_frames")
        print(f"Video Stream: {c}, {w}x{h}, SAR {sar}, DAR {dar}, FPS {fps}, Frames {frames}")
    elif t == "audio":
        rate = s.get("sample_rate")
        ch = s.get("channels")
        layout = s.get("channel_layout")
        br = int(s.get("bit_rate", 0)) // 1000
        print(f"Audio Stream: {c}, {rate}Hz, {ch}ch {layout}, Bitrate {br}kbps")

srt = op_path.with_suffix(".srt")
vtt = op_path.with_suffix(".vtt")
print(f"SRT Subtitle exists: {srt.exists()} ({srt.stat().st_size if srt.exists() else 0} bytes)")
print(f"VTT Subtitle exists: {vtt.exists()} ({vtt.stat().st_size if vtt.exists() else 0} bytes)")
