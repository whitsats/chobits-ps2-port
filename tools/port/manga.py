"""Convert all 8 Chobits manga PDF volumes into offline WebP pages and manifest.json."""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
from io import BytesIO
import json
from pathlib import Path
import re
import time

import fitz
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_INPUT = Path(r"E:\BackUp\Books\漫画\Chobits")
DEFAULT_OUTPUT = ROOT / "port/webgal/game/manga"
EXPECTED_VOLUMES = set(range(1, 9))


def page_image(document: fitz.Document, page: fitz.Page) -> Image.Image:
    """Extract embedded upright full-page image directly, falling back to rasterization."""
    images = page.get_images()
    if len(images) == 1 and images[0][1] == 0 and page.rotation == 0:
        xref = images[0][0]
        placements = page.get_image_rects(xref, transform=True)
        if len(placements) == 1:
            rect, transform = placements[0]
            fills_page = max(abs(a - b) for a, b in zip(rect, page.rect)) < 1
            upright = transform.a > 0 and transform.d > 0 and not (transform.b or transform.c)
            if fills_page and upright:
                embedded = document.extract_image(xref)
                img = Image.open(BytesIO(embedded["image"]))
                return img if img.mode in ("RGB", "L") else img.convert("RGB")

    scale = 2200 / max(page.rect.width, page.rect.height)
    pixmap = page.get_pixmap(matrix=fitz.Matrix(scale, scale), colorspace=fitz.csRGB, alpha=False)
    return Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples)


def is_injected_ad_page(volume: int, page_number: int, total_pages: int, width: int, height: int) -> bool:
    """Drop known scan-group advertisement pages appended after the official colophon."""
    return volume == 4 and page_number + 1 == total_pages and width == 1358 and height == 2035


def convert_volume(volume: int, pdf: Path, output: Path, quality: int, reuse_existing: bool = False) -> dict[str, object]:
    """Convert one PDF volume into sequential WebP files and return its manifest entry."""
    directory = output / f"vol_{volume:02d}"
    directory.mkdir(parents=True, exist_ok=True)
    pages: list[dict[str, object]] = []
    with fitz.open(pdf) as document:
        total_pages = len(document)
        for page in document:
            name = f"{page.number + 1:03d}.webp"
            target = directory / name
            if reuse_existing and target.is_file() and target.stat().st_size > 0:
                with Image.open(target) as existing:
                    width, height = existing.size
                if is_injected_ad_page(volume, page.number, total_pages, width, height):
                    target.unlink()
                    continue
                pages.append({
                    "file": name,
                    "width": width,
                    "height": height,
                    "bytes": target.stat().st_size,
                })
                continue
            with page_image(document, page) as image:
                src = image if image.mode in ("RGB", "L") else image.convert("RGB")
                width, height = src.size
                if is_injected_ad_page(volume, page.number, total_pages, width, height):
                    target.unlink(missing_ok=True)
                    continue
                temporary = target.with_suffix(".webp.tmp")
                src.save(temporary, format="WEBP", quality=quality, method=4)
                temporary.replace(target)
                pages.append({
                    "file": name,
                    "width": width,
                    "height": height,
                    "bytes": target.stat().st_size,
                })
    keep = {p["file"] for p in pages}
    for leftover in directory.glob("*.webp"):
        if leftover.name not in keep:
            leftover.unlink()
    print(f"第 {volume:02d} 卷完成，{len(pages)} 页", flush=True)
    return {"id": volume, "title": f"人形电脑天使心 爱藏版 第{volume:02d}卷", "pages": pages}


def verify_manifest(output: Path) -> None:
    """Validate manifest.json and confirm every listed WebP page exists with exact byte size."""
    manifest_path = output / "manifest.json"
    if not manifest_path.is_file():
        raise FileNotFoundError(f"Missing manifest: {manifest_path}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("version") != 1:
        raise ValueError(f"Unexpected manifest version: {manifest.get('version')}")
    volumes = manifest.get("volumes")
    if not isinstance(volumes, list) or {v.get("id") for v in volumes} != EXPECTED_VOLUMES:
        raise ValueError("Manifest volumes must cover ids 1..8")
    total_pages = 0
    total_bytes = 0
    for vol in volumes:
        vol_dir = output / f"vol_{int(vol['id']):02d}"
        pages = vol.get("pages") or []
        if not pages:
            raise ValueError(f"Empty pages for volume {vol.get('id')}")
        for page in pages:
            p = vol_dir / page["file"]
            if not p.is_file():
                raise FileNotFoundError(f"Missing manga page: {p}")
            actual = p.stat().st_size
            if actual != page["bytes"] or actual <= 0:
                raise ValueError(f"Size mismatch for {p}: expected {page['bytes']}, got {actual}")
            total_pages += 1
            total_bytes += actual
    print(f"OK: {len(volumes)} volumes, {total_pages} pages, {total_bytes / (1024 * 1024):.1f} MiB")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--quality", type=int, default=85, choices=range(1, 101), metavar="1..100")
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--reuse-existing", action="store_true", help="Reuse non-empty existing WebP pages and prune excluded pages")
    parser.add_argument("--check", action="store_true", help="Verify existing manifest and WebP pages")
    args = parser.parse_args()

    if args.check:
        verify_manifest(args.output)
        return

    if args.workers < 1:
        parser.error("--workers 必须大于 0")
    if not args.input.is_dir():
        raise FileNotFoundError(f"Missing input PDF directory: {args.input}")

    sources: dict[int, Path] = {}
    for pdf in sorted(args.input.glob("*.pdf")):
        match = re.search(r"_(\d{2})$", pdf.stem)
        if not match:
            continue
        volume = int(match[1])
        if volume in sources:
            raise ValueError(f"第 {volume} 卷有多份源文件")
        sources[volume] = pdf
    if set(sources) != EXPECTED_VOLUMES:
        raise ValueError(f"需要第 01–08 卷，现有卷号 {sorted(sources)}")

    t0 = time.time()
    args.output.mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor(max_workers=args.workers) as executor:
        jobs = [
            executor.submit(convert_volume, volume, sources[volume], args.output, args.quality, args.reuse_existing)
            for volume in sorted(sources)
        ]
        volumes = [job.result() for job in jobs]

    manifest = {"version": 1, "volumes": volumes}
    temporary = args.output / "manifest.json.tmp"
    temporary.write_text(json.dumps(manifest, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    temporary.replace(args.output / "manifest.json")

    total_pages = sum(len(v["pages"]) for v in volumes)
    total_bytes = sum(p["bytes"] for v in volumes for p in v["pages"])
    print(f"完成 {len(volumes)} 卷，共 {total_pages} 页，{total_bytes / (1024 * 1024):.1f} MiB，耗时 {time.time() - t0:.1f}s")


if __name__ == "__main__":
    main()
