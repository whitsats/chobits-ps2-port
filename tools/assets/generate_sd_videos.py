"""Generate 640x480 4:3 (Square Pixels SAR 1:1) standard-definition MP4 videos.

Fixes the 8:3 anamorphic distortion issue for low-end, web, and mobile game engines.
Converts each clean MKV in local/assets/video/ to:
local/assets/video-sd/{stem}@640x480.mp4
"""

import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC_DIR = ROOT / "local/assets/video"
DST_DIR = ROOT / "local/assets/video-sd"
MANIFEST = ROOT / "local/assets/manifest.json"


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def probe(path: Path) -> dict:
    r = subprocess.run(
        ["ffprobe", "-v", "error", "-print_format", "json",
         "-show_format", "-show_streams", str(path)],
        capture_output=True, text=True
    )
    return json.loads(r.stdout or "{}")


def main():
    DST_DIR.mkdir(parents=True, exist_ok=True)
    mkvs = sorted(SRC_DIR.glob("*.mkv"))
    print(f"Found {len(mkvs)} MKVs to convert to SD 640x480 4:3...")

    sd_entries = []
    for idx, mkv in enumerate(mkvs, 1):
        stem = mkv.stem
        dst_mp4 = DST_DIR / f"{stem}@640x480.mp4"
        if not dst_mp4.exists() or dst_mp4.stat().st_size == 0:
            vf = "scale=640:480:flags=lanczos,setsar=1"
            cmd = [
                "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                "-i", str(mkv),
                "-vf", vf,
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
                "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
                "-movflags", "+faststart", str(dst_mp4)
            ]
            subprocess.run(cmd, check=True)
            print(f"  [{idx}/{len(mkvs)}] Converted {dst_mp4.name}")
        else:
            print(f"  [{idx}/{len(mkvs)}] Exists: {dst_mp4.name}")

        info = probe(dst_mp4)
        v = next((s for s in info.get("streams", []) if s.get("codec_type") == "video"), {})
        a = next((s for s in info.get("streams", []) if s.get("codec_type") == "audio"), {})

        sd_entries.append({
            "source": stem.replace("_", "/"),
            "sd_mp4": str(dst_mp4.relative_to(ROOT)).replace("\\", "/"),
            "sd_sha256": sha256_file(dst_mp4),
            "width": 640,
            "height": 480,
            "display_aspect_ratio": "4:3",
            "sar": "1:1",
            "fps": v.get("r_frame_rate", "30000/1001"),
            "frames": int(v.get("nb_frames") or 0),
            "audio_codec": a.get("codec_name"),
            "audio_sample_rate": int(a.get("sample_rate") or 48000),
            "audio_channels": int(a.get("channels") or 2),
        })

    # Update manifest
    if MANIFEST.exists():
        manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
        manifest["videos_sd"] = sd_entries
        MANIFEST.write_text(json.dumps(manifest, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"Updated manifest.json with {len(sd_entries)} SD 640x480 entries.")


if __name__ == "__main__":
    main()
