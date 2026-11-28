"""Batch AI Super-Resolution for extracted Chobits textures using Real-ESRGAN.

Upgrades textures from simple Lanczos interpolation to true anime AI super-resolution
using realesrgan-ncnn-vulkan with the realesr-animevideov3 model.
High-speed processing with GPU batch inference and optimized file persistence.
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
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "local/assets"
PNG_DIR = OUT / "png"
HD_DIR = OUT / "png-hd"
MANIFEST = OUT / "manifest.json"
WORK = OUT / "work/sr_images"

SR_TOOLS = Path(os.environ.get(
    "CHOBITS_SR_TOOLS", r"E:\Entertainment\IS\is-pure-zh\工具\超分"))
REALESRGAN = SR_TOOLS / "realesrgan-ncnn-vulkan.exe"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def run_ai_upscale_batch(in_dir: Path, out_dir: Path, scale: int = 4, model: str = "realesr-animevideov3") -> None:
    if not REALESRGAN.exists():
        raise RuntimeError(f"Real-ESRGAN binary not found: {REALESRGAN}")
    cmd = [
        str(REALESRGAN),
        "-i", str(in_dir),
        "-o", str(out_dir),
        "-n", model,
        "-s", str(scale),
        "-g", "0",
    ]
    t0 = time.time()
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"Real-ESRGAN batch failed: {(res.stderr or res.stdout)[-300:]}")
    print(f"  [AI batch] {len(list(in_dir.glob('*.png')))} images in {time.time() - t0:.1f}s", flush=True)


def process_all_images(max_dim: int = 2048, batch_size: int = 150, force: bool = False) -> list[dict]:
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    HD_DIR.mkdir(parents=True, exist_ok=True)
    WORK.mkdir(parents=True, exist_ok=True)
    in_batch = WORK / "in"
    out_batch = WORK / "out"

    images_meta = manifest.get("images", [])
    print(f"Total images to process: {len(images_meta)}", flush=True)

    results = []
    pending_items = []

    for item in images_meta:
        src = ROOT / item["png"]
        dw, dh = item["width"], item["height"] * 2
        scale_factor = max(1.0, min(4.0, max_dim / max(dw, dh)))
        target_size = (round(dw * scale_factor), round(dh * scale_factor))
        dst_name = src.stem + f"@{target_size[0]}x{target_size[1]}.png"
        dst_path = HD_DIR / dst_name

        if force or not dst_path.exists():
            pending_items.append((item, src, dst_path, target_size, scale_factor, dw, dh))
        else:
            results.append({
                "source": item["source"],
                "block": item["block"],
                "src_png": item["png"],
                "src_sha256": item.get("png_sha256"),
                "hd_png": str(dst_path.relative_to(ROOT)).replace("\\", "/"),
                "hd_sha256": sha256_file(dst_path),
                "src_size": [item["width"], item["height"]],
                "src_display_size": [dw, dh],
                "hd_size": list(target_size),
                "factor": round(scale_factor, 3),
                "ai_model": "realesr-animevideov3",
            })

    print(f"Already up-to-date: {len(results)}, Pending AI super-res: {len(pending_items)}", flush=True)

    # Process in batches
    total_batches = (len(pending_items) + batch_size - 1) // batch_size
    for b_idx in range(0, len(pending_items), batch_size):
        batch = pending_items[b_idx : b_idx + batch_size]
        print(f"\nProcessing batch {b_idx // batch_size + 1} / {total_batches} ({len(batch)} images)...", flush=True)
        if in_batch.exists(): shutil.rmtree(in_batch)
        if out_batch.exists(): shutil.rmtree(out_batch)
        in_batch.mkdir(parents=True)
        out_batch.mkdir(parents=True)

        for _, src, _, _, _, _, _ in batch:
            shutil.copyfile(src, in_batch / src.name)

        run_ai_upscale_batch(in_batch, out_batch, scale=4, model="realesr-animevideov3")

        t_save = time.time()
        for item, src, dst_path, target_size, scale_factor, dw, dh in batch:
            sr_out = out_batch / src.name
            if not sr_out.exists():
                raise FileNotFoundError(f"Missing super-resolved output for {src.name}")

            with Image.open(sr_out) as sr_img:
                if sr_img.size != target_size:
                    sr_img = sr_img.resize(target_size, Image.LANCZOS)
                # Fast save without CPU-intensive optimize=True
                sr_img.save(dst_path, compress_level=3)

            results.append({
                "source": item["source"],
                "block": item["block"],
                "src_png": item["png"],
                "src_sha256": item.get("png_sha256"),
                "hd_png": str(dst_path.relative_to(ROOT)).replace("\\", "/"),
                "hd_sha256": sha256_file(dst_path),
                "src_size": [item["width"], item["height"]],
                "src_display_size": [dw, dh],
                "hd_size": list(target_size),
                "factor": round(scale_factor, 3),
                "ai_model": "realesr-animevideov3",
            })
        print(f"  [Saved batch] {len(batch)} images in {time.time() - t_save:.1f}s", flush=True)

    shutil.rmtree(WORK, ignore_errors=True)
    manifest["images_hd"] = results
    manifest.setdefault("_note", {})["images_hd"] = "Real-ESRGAN AnimeVideoV3 4x AI Super-Resolution"
    MANIFEST.write_text(json.dumps(manifest, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"\n[ai_upscale] SUCCESS! Finished {len(results)} images in {HD_DIR}", flush=True)
    return results


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--max-dim", type=int, default=2048)
    ap.add_argument("--batch-size", type=int, default=150)
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    process_all_images(args.max_dim, args.batch_size, args.force)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
