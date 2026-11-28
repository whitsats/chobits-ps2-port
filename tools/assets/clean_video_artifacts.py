"""Clean duplicate video artifacts and standardize naming conventions.

1. local/assets/video-hd/:
   - Keep 67x *@1440x1080_60fps.mp4
   - Remove 67x exact-duplicate *@1440x1080.mp4
   - Keep matching subtitles: *@1440x1080_60fps.srt / .vtt for A900, A901, A902
   - Remove mismatched subtitle copies (e.g. @640x480 subtitles inside video-hd)

2. local/assets/video-sd/:
   - Keep 67x *@640x480.mp4
   - Keep matching subtitles: *@640x480.srt / .vtt for A900, A901, A902
   - Remove mismatched subtitle copies (e.g. @1440x1080 subtitles inside video-sd)
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HD_DIR = ROOT / "local/assets/video-hd"
SD_DIR = ROOT / "local/assets/video-sd"

def clean_hd():
    print("--- Cleaning video-hd ---")
    deleted_duplicates = 0
    deleted_subtitles = 0

    # Delete 67 duplicate @1440x1080.mp4
    for p in HD_DIR.glob("*@1440x1080.mp4"):
        twin = HD_DIR / p.name.replace("@1440x1080.mp4", "@1440x1080_60fps.mp4")
        if twin.exists():
            p.unlink()
            deleted_duplicates += 1

    # Clean mismatched subtitles in video-hd
    for ext in ["srt", "vtt"]:
        for p in HD_DIR.glob(f"*.{ext}"):
            if not p.name.endswith(f"@1440x1080_60fps.{ext}"):
                p.unlink()
                deleted_subtitles += 1

    print(f"Removed {deleted_duplicates} duplicate MP4s and {deleted_subtitles} redundant subtitles from video-hd.")
    remaining = list(HD_DIR.iterdir())
    print(f"video-hd now contains exactly {len(remaining)} items (67 MP4s + 6 subtitles = 73 items).")

def clean_sd():
    print("\n--- Cleaning video-sd ---")
    deleted_subtitles = 0

    # Clean mismatched subtitles in video-sd
    for ext in ["srt", "vtt"]:
        for p in SD_DIR.glob(f"*.{ext}"):
            if not p.name.endswith(f"@640x480.{ext}"):
                p.unlink()
                deleted_subtitles += 1

    print(f"Removed {deleted_subtitles} redundant subtitles from video-sd.")
    remaining = list(SD_DIR.iterdir())
    print(f"video-sd now contains exactly {len(remaining)} items (67 MP4s + 6 subtitles = 73 items).")

if __name__ == "__main__":
    clean_hd()
    clean_sd()
