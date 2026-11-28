"""Create clean-named HD images directory using NTFS hardlinks (0 bytes overhead)

Enables drop-in replacement for visual novel engines (WebGAL / Ren'Py):
- local/assets/png-hd-clean/{original_stem}.png (direct hardlink to 4x AI upscaled image)
- local/assets/image_hd_map.json (lookup table from standard name to HD asset)
"""

import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MANIFEST_PATH = ROOT / "local/assets/manifest.json"
CLEAN_DIR = ROOT / "local/assets/png-hd-clean"
MAP_PATH = ROOT / "local/assets/image_hd_map.json"

def main():
    m = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    images_hd = m.get("images_hd", [])
    print(f"Creating clean drop-in HD image mapping for {len(images_hd)} images...")

    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    mapping = {}
    created_links = 0

    for item in images_hd:
        src_name = Path(item["src_png"]).name
        hd_path = ROOT / item["hd_png"]
        clean_target = CLEAN_DIR / src_name

        mapping[src_name] = {
            "hd_file": item["hd_png"],
            "clean_file": str(clean_target.relative_to(ROOT)).replace("\\", "/"),
            "width": item["hd_size"][0],
            "height": item["hd_size"][1],
            "factor": item["factor"],
            "sha256": item["hd_sha256"]
        }

        if not clean_target.exists():
            try:
                os.link(hd_path, clean_target)
                created_links += 1
            except Exception as e:
                import shutil
                shutil.copyfile(hd_path, clean_target)
                created_links += 1

    MAP_PATH.write_text(json.dumps(mapping, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Successfully populated {CLEAN_DIR} ({len(list(CLEAN_DIR.iterdir()))} items, {created_links} links created).")
    print(f"Saved complete image lookup map to {MAP_PATH}!")

if __name__ == "__main__":
    main()
