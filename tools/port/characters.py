"""Character sprite index: script ``11 2d`` -> A020/A020 block -> figure PNG.

Recovered chain (see docs/webgal-port.md §"11 2d"):

* ``11 2d <u32>`` writes ``scenario_chara`` (``0x002e9d40``); its low 16 bits are
  the character sprite index.  ``up_character_init`` (``0x00158c00``) stores the
  high half at ``obj+10`` (the 12-entry definition id ``0x144``-``0x14f`` of the
  table at ``0x002ded20``) and the low half at ``obj+4`` (the sprite index).
* ``upchr_data`` (``0x002dd5c0``, 283 entries of 20 bytes) is indexed by that
  sprite index and holds the 168-byte part list (``G_01_*_OBJ``) used by the
  software compositor ``up_chr_image_rewite`` (``0x00159a10``).
* The sprite sheet for index *i* is TIM2 block *i* of the ``A020/A020`` archive;
  blocks 0-282 are characters, the rest are props.

Each sheet holds the body (with a transparent face-shaped hole) plus the
swappable face parts: either a column/row of face variants or strips of eyes and
mouths.  ``compose`` pastes the parts into the hole, reproducing what the
original software compositor drew at run time.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage as ndi

ROOT = Path(__file__).resolve().parents[2]
HD = ROOT / "local" / "assets" / "png-hd"
SPRITE_COUNT = 283  # upchr_data entries; A020/A020 blocks 0..282


@dataclass
class Sprite:
    index: int
    block: int
    sheet: Path

    @property
    def name(self) -> str:
        return f"chr{self.index:03d}.png"


def find_sheet(index: int) -> Path | None:
    matches = sorted(HD.glob(f"A020_A020.b{index:02d}p00@*.png"))
    return matches[0] if matches else None


WORK_HEIGHT = 1400  # sheets are 2048 tall; the stage only needs 1080


def _load(index: int) -> tuple[Image.Image, np.ndarray]:
    """Open a sheet, scaled down once so every later pass is cheaper."""
    sheet = find_sheet(index)
    if sheet is None:
        raise FileNotFoundError(f"A020/A020 block {index} has no sheet")
    image = Image.open(sheet).convert("RGBA")
    if image.height > WORK_HEIGHT:
        width = max(1, round(image.width * WORK_HEIGHT / image.height))
        image = image.resize((width, WORK_HEIGHT), Image.LANCZOS)
    return image, np.array(image)


def skin_mask(a: np.ndarray) -> np.ndarray:
    r = a[:, :, 0].astype(int)
    g = a[:, :, 1].astype(int)
    b = a[:, :, 2].astype(int)
    return (a[:, :, 3] > 8) & (r > 195) & (g > 170) & (b > 145) & ((r - b) > 20) & ((r - b) < 80)


def bbox_of(mask: np.ndarray, x0: int = 0, y0: int = 0) -> tuple[int, int, int, int]:
    ys, xs = np.where(mask)
    return int(xs.min()) + x0, int(ys.min()) + y0, int(xs.max()) + x0, int(ys.max()) + y0


def enclosed_holes(a: np.ndarray, min_area: int = 300) -> list[tuple[int, int, int, int]]:
    """Transparent regions not touching the sheet border, largest first."""
    trans = a[:, :, 3] < 8
    lab, n = ndi.label(trans)
    border = set(lab[0, :]) | set(lab[-1, :]) | set(lab[:, 0]) | set(lab[:, -1])
    holes = []
    for k in range(1, n + 1):
        if k in border:
            continue
        ys, xs = np.where(lab == k)
        if len(xs) < min_area:
            continue
        holes.append((len(xs), int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())))
    holes.sort(reverse=True)
    return [h[1:] for h in holes]


def part_cells(a: np.ndarray, hole: tuple[int, int, int, int]) -> list[tuple[int, int, int, int]]:
    """Split the spare sprites (everything but the body) into grid cells."""
    opaque = a[:, :, 3] > 8
    lab, n = ndi.label(opaque)
    if n == 0:
        return []
    sizes = ndi.sum(opaque, lab, range(1, n + 1))
    body = lab == (int(np.argmax(sizes)) + 1)
    rest = opaque & ~ndi.binary_dilation(body, iterations=3)
    lab2, n2 = ndi.label(rest)
    hw, hh = hole[2] - hole[0] + 1, hole[3] - hole[1] + 1
    cells: list[tuple[int, int, int, int]] = []
    for k in range(1, n2 + 1):
        m = lab2 == k
        if m.sum() < 1500:
            continue
        x0, y0, x1, y1 = bbox_of(m)
        cw, ch = x1 - x0 + 1, y1 - y0 + 1
        nx = max(1, round(cw / hw))
        ny = max(1, round(ch / hh))
        if nx * ny > 1:
            for j in range(ny):
                for i in range(nx):
                    cells.append((
                        x0 + i * cw // nx,
                        y0 + j * ch // ny,
                        x0 + (i + 1) * cw // nx - 1,
                        y0 + (j + 1) * ch // ny - 1,
                    ))
        else:
            cells.append((x0, y0, x1, y1))
    return cells


def _paste_mouth(canvas: Image.Image, src: Image.Image, src_box, hole) -> None:
    """Place a mouth part at its natural aspect inside the mouth cut-out."""
    x0, y0, x1, y1 = src_box
    crop = src.crop((x0, y0, x1 + 1, y1 + 1))
    mask = np.array(crop)[:, :, 3] > 8
    if not mask.any():
        return
    ys, xs = np.where(mask)
    crop = crop.crop((int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1))
    target = max(2, round((hole[2] - hole[0] + 1) * 0.55))
    scale = target / crop.width
    crop = crop.resize((target, max(1, round(crop.height * scale))), Image.LANCZOS)
    left = hole[0] + ((hole[2] - hole[0] + 1) - crop.width) // 2
    top = hole[1] + round((hole[3] - hole[1] + 1) * 0.68) - crop.height // 2
    canvas.alpha_composite(crop, (max(0, left), max(0, top)))


def _paste(canvas: Image.Image, src: Image.Image, src_box, dst_box) -> None:
    x0, y0, x1, y1 = src_box
    crop = src.crop((x0, y0, x1 + 1, y1 + 1))
    m = np.array(crop)[:, :, 3] > 8
    if not m.any():
        return
    ys, xs = np.where(m)
    crop = crop.crop((int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1))
    dw, dh = dst_box[2] - dst_box[0] + 1, dst_box[3] - dst_box[1] + 1
    crop = crop.resize((max(1, dw), max(1, dh)), Image.LANCZOS)
    canvas.alpha_composite(crop, (max(0, dst_box[0]), max(0, dst_box[1])))


@dataclass
class FaceSet:
    """Where the face cut-out is and which spare parts can fill it."""

    hole: tuple[int, int, int, int] | None = None
    variants: list[tuple[int, int, int, int]] = field(default_factory=list)
    mouths: list[tuple[int, int, int, int]] = field(default_factory=list)
    source: str = "none"
    band_top: int | None = None


_face_cache: dict[tuple[int, float], FaceSet] = {}


def _bottom_band(a: np.ndarray, hole: tuple[int, int, int, int]) -> tuple[list[tuple[int, int, int, int]], list[tuple[int, int, int, int]]]:
    """Spare face rows packed against the bottom edge of the sheet.

    Some sheets (e.g. sprite 41, 唧) pack the expression variants below the
    body, touching the image border, so ``part_cells`` cannot split them: the
    long hair merges with the band.  The band is exactly one face-hole tall and
    spans the full width, which is what this checks.
    """
    height, width = a.shape[:2]
    hw = hole[2] - hole[0] + 1
    hh = hole[3] - hole[1] + 1
    if hh <= 0 or hh > height or hw <= 0:
        return [], []
    y0 = height - hh
    mask = a[:, :, 3] > 8
    band = mask[y0:]
    if band.mean() < 0.90:
        return [], []
    if (band.mean(axis=1) < 0.80).any():
        return [], []
    count = max(1, width // hw)
    cells = [(i * hw, y0, min(width - 1, (i + 1) * hw - 1), height - 1) for i in range(count)]
    signatures = set()
    for cell in cells:
        crop = Image.fromarray(a[cell[1] : cell[3] + 1, cell[0] : cell[2] + 1]).convert("RGBA")
        signatures.add(crop.resize((8, 8)).tobytes())
    if len(signatures) <= 1:
        return [], []
    # Mouth pieces sit on the leftover patch right of the variants; they are
    # painted on an opaque cream block, so they are found by their pink ink.
    mouths = _pink_mouths(a, y0, count * hw)
    return cells, mouths


def _pink_mouths(a: np.ndarray, y0: int, x0: int) -> list[tuple[int, int, int, int]]:
    patch = a[y0:, x0:].astype(int)
    if patch.size == 0:
        return []
    r, g, b, alpha = patch[:, :, 0], patch[:, :, 1], patch[:, :, 2], patch[:, :, 3]
    pink = (alpha > 8) & (r > 110) & ((r - g) > 28) & ((r - b) > 0) & (g < 200)
    labels, count = ndi.label(pink)
    boxes: list[tuple[int, int, int, int]] = []
    for k in range(1, count + 1):
        blob = labels == k
        if blob.sum() < 120:
            continue
        ys, xs = np.where(blob)
        bw, bh = int(xs.max() - xs.min()) + 1, int(ys.max() - ys.min()) + 1
        if bw < 16 or bh < 6 or bw > 260:
            continue
        boxes.append((int(xs.min()) + x0, int(ys.min()) + y0, int(xs.max()) + x0, int(ys.max()) + y0))
    boxes.sort(key=lambda c: (c[1], c[0]))
    return boxes


def _split_boxes(mask: np.ndarray, depth: int = 0) -> list[tuple[int, int, int, int]]:
    """Split a packed mask into boxes by projecting away empty rows and columns."""
    ys = np.where(mask.any(axis=1))[0]
    xs = np.where(mask.any(axis=0))[0]
    if len(ys) == 0 or len(xs) == 0:
        return []
    sub = mask[ys.min() : ys.max() + 1, xs.min() : xs.max() + 1]
    rows = sub.any(axis=1)
    row_gaps = np.where(~rows)[0]
    cols = sub.any(axis=0)
    col_gaps = np.where(~cols)[0]
    boxes: list[tuple[int, int, int, int]] = []
    if depth < 4 and (len(row_gaps) or len(col_gaps)):
        if len(row_gaps):
            start = 0
            for gap in list(row_gaps) + [sub.shape[0]]:
                if gap - start > 2:
                    boxes.extend(_split_boxes(sub[start:gap], depth + 1))
                start = gap + 1
        else:
            start = 0
            for gap in list(col_gaps) + [sub.shape[1]]:
                if gap - start > 2:
                    boxes.extend(_split_boxes(sub[:, start:gap], depth + 1))
                start = gap + 1
        # Re-add the offset of this sub-window
        adjusted = []
        for box in boxes:
            adjusted.append((box[0] + xs.min(), box[1] + ys.min(), box[2] + xs.min(), box[3] + ys.min()))
        return adjusted
    return [(int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max()))]


def _face_hole(a: np.ndarray) -> tuple[int, int, int, int] | None:
    """Pick the face cut-out: the top-most wide hole, not the biggest one.

    Sheets also cut out arms, legs and props; those are tall and close to the
    bottom, so area alone would pick the wrong region (sprite 100 has a
    439x1373 leg hole that dwarfs its 382x158 eye band).
    """
    height, width = a.shape[:2]
    best = None
    for hole in enclosed_holes(a, min_area=2000):
        hw, hh = hole[2] - hole[0] + 1, hole[3] - hole[1] + 1
        if hw * hh > 0.10 * width * height:
            continue
        if hw < width * 0.12 or hh < 8:
            continue
        if hw / hh < 1.2:
            continue
        score = (hole[1], -hw)
        if best is None or score < best[0]:
            best = (score, hole)
    return best[1] if best else None


def _detect_faces(a: np.ndarray) -> FaceSet:
    hole = _face_hole(a)
    if hole is None:
        return FaceSet()
    cells = part_cells(a, hole)
    skin = skin_mask(a)
    hw, hh = hole[2] - hole[0] + 1, hole[3] - hole[1] + 1
    variants: list[tuple[int, int, int, int]] = []
    mouths: list[tuple[int, int, int, int]] = []
    for cell in cells:
        x0, y0, x1, y1 = cell
        cw, ch = x1 - x0 + 1, y1 - y0 + 1
        if cw < 20 or ch < 10:
            continue
        share = float(skin[y0 : y1 + 1, x0 : x1 + 1].mean())
        if share > 0.12 and ch >= hh * 0.55 and cw >= hw * 0.55:
            variants.append(cell)
        elif cw > 2 * ch and ch < hh * 0.4:
            mouths.append(cell)
    variants.sort(key=lambda c: (c[1] // 40, c[0]))
    if variants:
        return FaceSet(hole, variants, mouths, "cells")
    band, band_mouths = _bottom_band(a, hole)
    if band:
        return FaceSet(hole, band, mouths + band_mouths, "band", band[0][1])
    return FaceSet(hole, [], mouths, "portrait")


def face_set(index: int) -> FaceSet:
    """Detected face cut-out and spare parts of a sprite sheet (cached)."""
    sheet = find_sheet(index)
    if sheet is None:
        return FaceSet()
    key = (index, sheet.stat().st_mtime)
    cached = _face_cache.get(key)
    if cached is not None:
        return cached
    _, a = _load(index)
    found = _detect_faces(a)
    _face_cache[key] = found
    return found


def _mouth_hole(a: np.ndarray, hole: tuple[int, int, int, int]) -> tuple[int, int, int, int] | None:
    for cut in enclosed_holes(a, min_area=200):
        if cut == hole:
            continue
        if cut[1] >= hole[1] and cut[3] <= min(a.shape[0], hole[3] + (hole[3] - hole[1]) * 2):
            return cut
    return None


def _base(index: int) -> tuple[Image.Image, np.ndarray, dict]:
    sheet = find_sheet(index)
    im, a = _load(index)
    canvas = im.copy()
    sk = skin_mask(a)
    info = {"index": index, "block": index, "sheet": sheet.name}
    opaque = a[:, :, 3] > 8
    labels, count = ndi.label(opaque)
    if count:
        body_id = int(np.argmax(ndi.sum(opaque, labels, range(1, count + 1)))) + 1
        info["body"] = bbox_of(labels == body_id)
    px = a[sk][:, :3]
    if len(px):
        skin_col = tuple(int(v) for v in np.median(px, axis=0)) + (255,)
        for cut in enclosed_holes(a, min_area=300):
            local = _local_skin(a, sk, cut, skin_col)
            x0, y0, x1, y1 = cut
            cw, ch = x1 - x0 + 1, y1 - y0 + 1
            hole_alpha = (a[y0 : y1 + 1, x0 : x1 + 1, 3] < 8).astype(np.uint8) * 255
            # fill the hole's own shape, never its bounding box: arm and leg
            # cut-outs are irregular and a box would paint over the art
            canvas.paste(Image.new("RGBA", (cw, ch), local), (x0, y0), Image.fromarray(hole_alpha))
    small = [
        cut for cut in enclosed_holes(a, min_area=300)
        if (cut[2] - cut[0] + 1) * (cut[3] - cut[1] + 1) <= 0.05 * a.shape[0] * a.shape[1]
    ]
    canvas = _inpaint_holes(canvas, a, small[:1])
    return canvas, a, info


def _inpaint_holes(canvas: Image.Image, a: np.ndarray, cuts, rounds: int = 64) -> Image.Image:
    """Soften every flat hole fill into its surroundings with a tiny inpaint."""
    image = np.array(canvas).astype(np.float32)
    for x0, y0, x1, y1 in cuts:
        if max(x1 - x0, y1 - y0) > 400:
            continue
        pad = 4
        top, left = max(0, y0 - pad), max(0, x0 - pad)
        bottom, right = min(a.shape[0], y1 + pad + 1), min(a.shape[1], x1 + pad + 1)
        window = image[top:bottom, left:right]
        unknown = a[top:bottom, left:right, 3] < 8
        for _ in range(rounds):
            known = ~unknown
            total = np.zeros(window.shape[:2], np.float32)
            acc = np.zeros(window.shape[:2] + (3,), np.float32)
            for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (-1, 1), (1, -1), (1, 1)):
                shifted = np.roll(np.roll(window, dy, axis=0), dx, axis=1)
                kmask = np.roll(np.roll(known, dy, axis=0), dx, axis=1).astype(np.float32)
                acc += shifted[:, :, :3] * kmask[:, :, None]
                total += kmask
            fill = unknown & (total > 0)
            if not fill.any():
                break
            window[fill, :3] = acc[fill] / total[fill, None]
            unknown = unknown & ~fill
    return Image.fromarray(np.clip(image, 0, 255).astype(np.uint8), "RGBA")


def _local_skin(a: np.ndarray, skin: np.ndarray, box, fallback) -> tuple[int, int, int, int]:
    """Median skin tone in a ring around a cut-out, so patches do not show."""
    x0, y0, x1, y1 = box
    pad = max(6, (x1 - x0) // 6)
    ys = slice(max(0, y0 - pad), min(a.shape[0], y1 + pad + 1))
    xs = slice(max(0, x0 - pad), min(a.shape[1], x1 + pad + 1))
    ring = skin[ys, xs].copy()
    inner = np.zeros_like(ring)
    inner[max(0, y0 - ys.start) : y1 - ys.start + 1, max(0, x0 - xs.start) : x1 - xs.start + 1] = True
    ring &= ~inner
    px = a[ys, xs][ring][:, :3]
    # the chin directly under a mouth cut-out is the best colour reference
    below = skin[min(a.shape[0], y1 + 2) : min(a.shape[0], y1 + pad * 3 + 2), x0 : x1 + 1]
    under = a[min(a.shape[0], y1 + 2) : min(a.shape[0], y1 + pad * 3 + 2), x0 : x1 + 1][below][:, :3]
    if len(under) >= 24:
        px = under
    if len(px) < 24:
        return fallback
    return tuple(int(v) for v in np.median(px, axis=0)) + (255,)


def compose_variants(index: int, faces: list[int | None]) -> list[tuple[int | None, Image.Image, dict]]:
    """Render one image per expression id used by the script.

    ``face`` is the ``face_ef_no`` argument of ``11 2b``.  The original picks a
    face part through a 19-entry descriptor table (``0x002cc610``) and installs
    it into render slot 22; the part art itself lives in the sprite sheet, so the
    port selects the sheet's own spare face cells in order.
    """
    canvas, a, info = _base(index)
    src = Image.fromarray(a, "RGBA")
    found = face_set(index)
    results: list[tuple[int | None, Image.Image, dict]] = []
    hole = found.hole
    mouth_hole = _mouth_hole(a, hole) if hole else None
    for face in faces:
        image = canvas.copy()
        report = dict(info)
        report["face_kind"] = found.source
        report["face_variants"] = len(found.variants)
        report["mouths"] = len(found.mouths)
        report["band_top"] = found.band_top
        report["face"] = False
        report["mouth"] = False
        report["portrait"] = False
        if hole and found.variants:
            index_into = (face or 0) % len(found.variants)
            _paste(image, src, found.variants[index_into], hole)
            report["face"] = True
            if found.mouths and mouth_hole:
                _paste_mouth(image, src, found.mouths[(face or 0) % len(found.mouths)], mouth_hole)
                report["mouth"] = True
        elif hole and attach_portrait(image, a, [hole], hole, face or 0):
            report["portrait"] = True
            report["face"] = True
        results.append((face, image, report))
    return results


def compose(index: int, face: int | None = None) -> tuple[Image.Image, dict]:
    """Return the composed sprite and a small report about what was detected."""
    variants = compose_variants(index, [face])
    return variants[0][1], variants[0][2]


def enclosed_holes_for(a: np.ndarray, box, min_area: int = 300):
    x0, y0, x1, y1 = box
    sub = a[y0 : y1 + 1, x0 : x1 + 1]
    return enclosed_holes(sub, min_area)


PORTRAIT_DIR = HD
_portrait_cache: list[tuple[int, tuple[int, int, int], Path]] | None = None


def _hair_colour(a: np.ndarray, body: np.ndarray | None = None) -> tuple[int, int, int] | None:
    """Dominant non-skin colour of the upper quarter (the hair)."""
    top = a[: a.shape[0] // 4]
    limit = body[: a.shape[0] // 4] if body is not None else np.ones(top.shape[:2], bool)
    mask = skin_mask(top) | (top[:, :, 3] < 8) | ~limit
    px = top[~mask][:, :3].astype(int)
    if len(px) == 0:
        return None
    quantised = (px // 24) * 24
    values, counts = np.unique(quantised, axis=0, return_counts=True)
    return tuple(int(v) for v in values[np.argmax(counts)])


def portraits() -> list[tuple[int, tuple[int, int, int], Path]]:
    """A000/A004 speech-window portraits with their dominant hair colour."""
    global _portrait_cache
    if _portrait_cache is not None:
        return _portrait_cache
    found = []
    for index in range(137):
        paths = sorted(PORTRAIT_DIR.glob(f"A000_A004.b{index:02d}p*.png"))
        if not paths:
            continue
        with Image.open(paths[0]) as image:
            colour = _hair_colour(np.array(image.convert("RGBA")))
        if colour is not None:
            found.append((index, colour, paths[0]))
    _portrait_cache = found
    return found


PORTRAIT_TOLERANCE = 24  # max RGB distance for a hair-colour match to be trusted


def portrait_group(colour: tuple[int, int, int]) -> list[tuple[int, tuple[int, int, int], Path]]:
    """The portraits of one character: every entry as close as the best match."""
    entries = portraits()
    if not entries:
        return []
    scored = sorted(entries, key=lambda p: sum(abs(p[1][i] - colour[i]) for i in range(3)))
    best = sum(abs(scored[0][1][i] - colour[i]) for i in range(3))
    return [p for p in scored if sum(abs(p[1][i] - colour[i]) for i in range(3)) <= best + 8]


def attach_portrait(canvas: Image.Image, a: np.ndarray, holes, hole, face: int = 0) -> bool:
    """Paste a speech-window portrait over the head when the hair colour matches."""
    opaque = a[:, :, 3] > 8
    labels, count = ndi.label(opaque)
    body = None
    if count:
        body_id = int(np.argmax(ndi.sum(opaque, labels, range(1, count + 1)))) + 1
        body = labels == body_id
    colour = _hair_colour(a, body)
    if colour is None:
        return False
    group = portrait_group(colour)
    if not group:
        return False
    best = group[face % len(group)]
    with Image.open(best[2]) as image:
        portrait = image.convert("RGBA")
    mask = np.array(portrait)[:, :, 3] > 8
    if not mask.any():
        return False
    ys, xs = np.where(mask)
    portrait = portrait.crop((int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1))
    # align the portrait's face (skin area) onto the sheet's face cut-out
    pskin = skin_mask(np.array(portrait))
    if not pskin.any():
        return False
    py, px = np.where(pskin)
    # the cut-out is the eye band; the whole face is roughly twice as wide
    target = (hole[2] - hole[0] + 1) * 2.0
    scale = target / (int(px.max()) - int(px.min()) + 1)
    portrait = portrait.resize(
        (max(1, round(portrait.width * scale)), max(1, round(portrait.height * scale))), Image.LANCZOS
    )
    centre_x = (hole[0] + hole[2]) / 2
    centre_y = (hole[1] + hole[3]) / 2
    canvas.alpha_composite(
        portrait,
        (
            round(centre_x - (int(px.min()) + int(px.max())) / 2 * scale),
            round(centre_y - (int(py.min()) + int(py.max())) / 2 * scale),
        ),
    )
    return True


def crop_content(im: Image.Image) -> Image.Image:
    bbox = im.getchannel("A").getbbox()
    return im.crop(bbox) if bbox else im


def _finish(image: Image.Image, info: dict, height: int) -> Image.Image:
    if info.get("band_top") is not None:
        image = image.crop((0, 0, image.width, max(1, int(info["band_top"]))))
    body = info.get("body")
    if body and (body[2] - body[0] + 1) * (body[3] - body[1] + 1) < 0.95 * image.width * image.height:
        image = image.crop((body[0], body[1], body[2] + 1, body[3] + 1))
    else:
        # Spare face parts are packed against the body: drop the tail band.
        image = image.crop((0, 0, image.width, max(1, int(image.height * 0.88))))
    image = crop_content(image)
    if image.height > height:
        width = max(1, round(image.width * height / image.height))
        image = image.resize((width, height), Image.LANCZOS)
    return image


def build(variants: set[tuple[int, int | None]], target: Path, height: int = 1080) -> dict:
    """Compose every used ``(sprite, face)`` pair and write ``chr-map.json``."""
    target.mkdir(parents=True, exist_ok=True)
    manifest_path = target / "chr-map.json"
    mapping: dict[str, str] = {}
    report = {
        "sprites": 0, "faces": 0, "mouths": 0, "portraits": 0, "cached": 0,
        "variants": 0, "kinds": {}, "missing": [],
    }
    by_sprite: dict[int, set[int | None]] = {}
    for index, face in variants:
        by_sprite.setdefault(index, set()).add(face)
    for index in sorted(by_sprite):
        sheet = find_sheet(index)
        if sheet is None:
            report["missing"].append(index)
            continue
        wanted = sorted(by_sprite[index], key=lambda f: (-1 if f is None else f))
        targets = [
            (face, target / (f"chr{index:03d}.png" if face is None else f"chr{index:03d}_f{face:02d}.png"))
            for face in wanted
        ]
        if all(path.exists() and path.stat().st_mtime >= sheet.stat().st_mtime for _, path in targets):
            for face, path in targets:
                mapping[f"{index}" if face is None else f"{index}:{face}"] = path.name
            report["sprites"] += len(targets)
            report["cached"] += len(targets)
            continue
        for face, image, info in compose_variants(index, wanted):
            key = f"{index}" if face is None else f"{index}:{face}"
            name = f"chr{index:03d}.png" if face is None else f"chr{index:03d}_f{face:02d}.png"
            destination = target / name
            mapping[key] = name
            kind = info.get("face_kind", "none")
            report["kinds"][kind] = report["kinds"].get(kind, 0) + 1
            if destination.exists() and destination.stat().st_mtime >= sheet.stat().st_mtime:
                report["sprites"] += 1
                report["cached"] += 1
                continue
            image = _finish(image, info, height)
            image.save(destination)
            report["sprites"] += 1
            report["variants"] += 1
            report["faces"] += int(info.get("face", False))
            report["mouths"] += int(info.get("mouth", False))
            report["portraits"] += int(info.get("portrait", False))
    manifest_path.write_text(json.dumps(mapping, indent=1), encoding="utf-8")
    return report
