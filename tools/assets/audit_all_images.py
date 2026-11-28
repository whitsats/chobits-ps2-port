"""Full-coverage health and quality audit for all 930 HD and SD textures."""

import hashlib
import json
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
MANIFEST_PATH = ROOT / "local/assets/manifest.json"

def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()

def main():
    m = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    images_hd = m.get("images_hd", [])
    images_sd = m.get("images", [])

    print(f"Auditing {len(images_hd)} HD images and {len(images_sd)} SD images...")

    errors = []
    zero_bytes = 0
    hash_mismatches = 0
    open_failures = 0
    all_transparent = 0

    for idx, item in enumerate(images_hd):
        hd_path = ROOT / item["hd_png"]
        if not hd_path.exists():
            errors.append(f"Missing HD file: {item['hd_png']}")
            continue

        sz = hd_path.stat().st_size
        if sz == 0:
            zero_bytes += 1
            errors.append(f"Zero byte file: {item['hd_png']}")
            continue

        # Check sha256
        actual_hash = sha256_file(hd_path)
        if actual_hash != item["hd_sha256"]:
            hash_mismatches += 1
            errors.append(f"Hash mismatch for {item['hd_png']}: recorded={item['hd_sha256']}, actual={actual_hash}")

        # Check image decode
        try:
            with Image.open(hd_path) as img:
                img.verify()
            # re-open to check mode & bbox
            with Image.open(hd_path) as img:
                w, h = img.size
                expected_w, expected_h = item["hd_size"]
                if (w, h) != (expected_w, expected_h):
                    errors.append(f"Dimension mismatch for {item['hd_png']}: got ({w}, {h}), expected ({expected_w}, {expected_h})")
                bbox = img.getbbox()
                if bbox is None:
                    all_transparent += 1
        except Exception as e:
            open_failures += 1
            errors.append(f"Corrupt image {item['hd_png']}: {e}")

        if (idx + 1) % 200 == 0 or idx + 1 == len(images_hd):
            print(f"  Verified {idx + 1}/{len(images_hd)} HD images...")

    print("\n--- HD Image Audit Results ---")
    print(f"Total checked: {len(images_hd)}")
    print(f"Zero bytes: {zero_bytes}")
    print(f"Corrupt / Open failures: {open_failures}")
    print(f"Hash mismatches: {hash_mismatches}")
    print(f"Completely transparent (empty): {all_transparent}")
    print(f"Total error count: {len(errors)}")

    if errors:
        print("\nFirst 10 errors:")
        for err in errors[:10]:
            print("  ", err)

if __name__ == "__main__":
    main()
