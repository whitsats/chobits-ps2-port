"""Consolidate and reconstruct local/assets/manifest.json as the Single Source of Truth.

- Updates videos_hd (67x 1440x1080 60fps MP4s + subtitles)
- Updates videos_sd (67x 640x480 30fps MP4s + subtitles)
- Purges the 202 legacy raw audio entries into 'legacy_audio_archived'
- Injects native-rate sfx_samples (364 items) and sliced dialogue voices (965 items)
"""

import json
import hashlib
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MANIFEST_PATH = ROOT / "local/assets/manifest.json"
AUDIO_MANIFEST_PATH = ROOT / "local/assets/audio_manifest.json"
HD_DIR = ROOT / "local/assets/video-hd"
SD_DIR = ROOT / "local/assets/video-sd"

def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()

def update_manifest():
    print("Loading existing manifest.json...")
    m = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    audio_m = json.loads(AUDIO_MANIFEST_PATH.read_text(encoding="utf-8"))

    # 1. Update videos_hd
    print(f"Updating {len(m.get('videos_hd', []))} videos_hd entries...")
    for item in m.get("videos_hd", []):
        src_stem = Path(item["src_mkv"]).stem
        mp4_path = HD_DIR / f"{src_stem}@1440x1080_60fps.mp4"
        if not mp4_path.exists():
            print(f"  Warning: missing HD file {mp4_path}")
            continue

        item["mp4"] = str(mp4_path.relative_to(ROOT)).replace("\\", "/")
        item["hd_mp4_60fps"] = item["mp4"]
        item.pop("hd_mp4", None) # Remove obsolete duplicate
        item["sha256"] = sha256_file(mp4_path)
        item["hd_sha256"] = item["sha256"]
        item["sar"] = "1:1"
        item["display_aspect_ratio"] = "4:3"

        # Check subtitles
        srt_p = HD_DIR / f"{src_stem}@1440x1080_60fps.srt"
        vtt_p = HD_DIR / f"{src_stem}@1440x1080_60fps.vtt"
        if srt_p.exists() and vtt_p.exists():
            item["subtitles"] = {
                "srt": str(srt_p.relative_to(ROOT)).replace("\\", "/"),
                "vtt": str(vtt_p.relative_to(ROOT)).replace("\\", "/"),
                "languages": ["ja", "zh-CN"]
            }
        else:
            item["subtitles"] = None

    # 2. Update videos_sd
    print(f"Updating {len(m.get('videos_sd', []))} videos_sd entries...")
    for item in m.get("videos_sd", []):
        src_stem = Path(item["sd_mp4"]).stem.split("@")[0]
        mp4_path = SD_DIR / f"{src_stem}@640x480.mp4"
        if not mp4_path.exists():
            print(f"  Warning: missing SD file {mp4_path}")
            continue

        item["mp4"] = str(mp4_path.relative_to(ROOT)).replace("\\", "/")
        item["sd_mp4"] = item["mp4"]
        item["sar"] = "1:1"
        item["display_aspect_ratio"] = "4:3"

        # Check subtitles
        srt_p = SD_DIR / f"{src_stem}@640x480.srt"
        vtt_p = SD_DIR / f"{src_stem}@640x480.vtt"
        if srt_p.exists() and vtt_p.exists():
            item["subtitles"] = {
                "srt": str(srt_p.relative_to(ROOT)).replace("\\", "/"),
                "vtt": str(vtt_p.relative_to(ROOT)).replace("\\", "/"),
                "languages": ["ja", "zh-CN"]
            }
        else:
            item["subtitles"] = None

    # 3. Restructure Audio
    print("Reconstructing Audio section (purging 202 legacy unsegmented streams)...")
    legacy_count = len(m.get("audio", []))
    m["legacy_audio_archived"] = {
        "count": legacy_count,
        "archive_directory": "local/assets/audio/.legacy_raw/",
        "reason": "Unsegmented SPU2 streams with hardcoded 48kHz and noisy concatenated bank instruments."
    }
    m.pop("audio", None) # Purge root-level obsolete audio array

    m["sfx_samples"] = audio_m.get("bank_samples", [])
    m["voices"] = audio_m.get("voice_lines", [])

    m["schema_version"] = "2.0.0"
    m["last_updated"] = datetime.now(timezone.utc).isoformat()
    m["standards"] = {
        "video_aspect_ratio": "4:3 (Square Pixels 1:1, non-anamorphic)",
        "hd_video_resolution": "1440x1080 @ 60fps (RIFE Anime v4)",
        "sd_video_resolution": "640x480 @ 29.97fps (H.264 High)",
        "audio_sfx_format": "Native-rate isolated FLAC (12k/16k/24k/48k)",
        "audio_voice_format": "Per-line isolated dialogue FLAC (48k SPU2 sliced)",
        "bgm_spec": "Native Lossless recording specification documented in docs/audio-porting-guide.md"
    }

    # Write back manifest
    MANIFEST_PATH.write_text(json.dumps(m, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Successfully updated {MANIFEST_PATH}!")
    print(f"  Images HD: {len(m.get('images_hd', []))}")
    print(f"  Videos HD: {len(m.get('videos_hd', []))}")
    print(f"  Videos SD: {len(m.get('videos_sd', []))}")
    print(f"  SFX Samples: {len(m.get('sfx_samples', []))}")
    print(f"  Voices: {len(m.get('voices', []))}")

if __name__ == "__main__":
    update_manifest()
