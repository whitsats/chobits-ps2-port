"""Rebuild character figures from the original software compositor's part table.

``upchr_data`` (``0x002dd5c0``, 283 entries x 20 bytes) points every sprite
index at a list of 20-byte part records consumed by ``up_chr_image_rewite``
(``0x00159a10``)::

    u16 tex0_lo, u16 tex0_hi, u16 6|5, u16 0x2000,   # GS texture descriptor
    i16 w, i16 h,                                    # part size (sheet pixels)
    i16 dx, i16 dy,                                  # where it lands on screen
    i16 sx, i16 sy                                   # where it sits on the sheet

Records are 4-byte aligned and sometimes padded, so they are found by the
descriptor signature rather than by a fixed stride; a list ends where the next
sprite's list begins.  The first record is the body.  The others come in
layers that share a screen position: the eye strip (blink frames) and the
mouth strip (lip-sync frames).  Variant 0 of each layer is the resting face.

Screen space is the 640x240 field (lines are doubled on output), so every
sprite lands on a fixed 640x240 frame.  The port renders that frame onto the
1440x1080 4:3 art area, which WebGAL places 1:1 inside the 1920x1080 stage
(``addFigure`` scales by ``min(stageW/w, stageH/h)`` = 1 and centres it), so the
original framing and size are kept exactly.

The HD sheets are 4x Real-ESRGAN upscales with the 1:2 pixel aspect already
corrected: x scale = ``factor``, y scale = ``2 * factor`` (``image_hd_map.json``).
"""

from __future__ import annotations

import json
import struct
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from PIL import Image

UPCHR_DATA = 0x002DD5C0
UPCHR_STRIDE = 20
SPRITE_COUNT = 283
SCREEN = (640, 240)  # field coordinates used by the part table
ART = (1440, 1080)  # 4:3 art area on the WebGAL stage
LIST_LIMIT = 400  # bytes scanned per list at most

Reader = Callable[[int, int], bytes]


@dataclass(frozen=True)
class Part:
    w: int
    h: int
    dx: int
    dy: int
    sx: int
    sy: int


@dataclass
class Layout:
    index: int
    body: Part
    layers: list[list[Part]]  # each layer: its variants, in table order
    eyes: list[Part] = None  # type: ignore[assignment]
    mouths: list[Part] = None  # type: ignore[assignment]

    def __post_init__(self) -> None:
        # Two layers: the upper one is the eye strip, the lower one the mouth.
        # A lone layer is an eye strip only when it is a wide band (sprites
        # 252/254: 180x24); small or squat strips are mouths (63/81/106/166).
        self.eyes, self.mouths = [], []
        if len(self.layers) >= 2:
            self.eyes, self.mouths = self.layers[0], self.layers[1]
        elif self.layers:
            first = self.layers[0][0]
            if first.w * first.h >= 3000 and first.w >= 5 * first.h:
                self.eyes = self.layers[0]
            else:
                self.mouths = self.layers[0]


def _pointers(read: Reader) -> list[int]:
    raw = read(UPCHR_DATA, SPRITE_COUNT * UPCHR_STRIDE)
    return [struct.unpack_from("<I", raw, i * UPCHR_STRIDE)[0] for i in range(SPRITE_COUNT)]


def load_layouts(read: Reader, symbol_sizes: dict[int, int] | None = None) -> dict[int, Layout]:
    """Parse every sprite's part list.  ``read(vaddr, size)`` returns ELF bytes."""
    pointers = _pointers(read)
    starts = sorted(set(pointers))
    layouts: dict[int, Layout] = {}
    for index, start in enumerate(pointers):
        following = [p for p in starts if p > start]
        end = min(following[0] if following else start + LIST_LIMIT, start + LIST_LIMIT)
        if symbol_sizes and symbol_sizes.get(start, 0) > 0:
            end = min(end, start + symbol_sizes[start])
        try:
            blob = read(start, end - start)
        except KeyError:
            continue
        parts: list[Part] = []
        cursor = 0
        while cursor + 20 <= len(blob):
            s = struct.unpack_from("<10h", blob, cursor)
            if s[2] in (5, 6) and s[3] == 0x2000 and 0 < s[4] <= 1024 and 0 < s[5] <= 512:
                parts.append(Part(s[4], s[5], s[6], s[7], s[8], s[9]))
                cursor += 20
            else:
                cursor += 4
        if not parts:
            continue
        body, rest = parts[0], parts[1:]
        groups: dict[tuple[int, int], list[Part]] = {}
        for part in rest:
            groups.setdefault((part.dy, part.h), []).append(part)
        layers = sorted(groups.values(), key=lambda g: (g[0].dy, -g[0].w))
        layouts[index] = Layout(index, body, layers)
    return layouts


def hd_scale(index: int, hd_map: dict, root: Path) -> tuple[Path, float, float] | None:
    entry = hd_map.get(f"A020_A020.b{index:02d}p00.png")
    if not entry:
        return None
    path = root / entry["hd_file"]
    if not path.exists():
        return None
    factor = float(entry["factor"])
    return path, factor, factor * 2.0


def _crop(sheet: Image.Image, part: Part, fx: float, fy: float) -> Image.Image | None:
    x0, y0 = round(part.sx * fx), round(part.sy * fy)
    x1 = min(round((part.sx + part.w) * fx), sheet.width)
    y1 = min(round((part.sy + part.h) * fy), sheet.height)
    if x1 <= x0 or y1 <= y0:
        return None
    return sheet.crop((x0, y0, x1, y1))


# The HD sheets were upscaled as whole images, so the rectangle of every
# spare part carries a halo from whatever sat next to it on the sheet, and the
# body's cut-outs got soft rims.  Pasting a whole rectangle therefore shows a
# box around eyes and mouths.  The original compositor copied the rectangle,
# but outside the cut-out the part is the same drawing as the body; so the
# port pastes a part only where it matters -- the body's hole plus pixels
# where the part really differs (a blink, an open mouth) -- grown by a couple
# of source pixels to cover the rim.  The mask is computed on the original
# low-resolution sheet (``local/assets/png``, pixel exact, lines doubled) and
# scaled up, so it follows the drawing instead of a rectangle.

LOW_DIR = "local/assets/png"
GROW = 2  # low-res pixels added around the mask (covers the HD rim)
DIFF = 40  # summed RGB difference that counts as "the part changes this"


def _low_sheet(root: Path, index: int) -> Image.Image | None:
    path = root / LOW_DIR / f"A020_A020.b{index:02d}p00.png"
    if not path.exists():
        return None
    with Image.open(path) as image:
        return image.convert("RGBA")


def _part_mask(low: Image.Image, body: Part, part: Part) -> Image.Image | None:
    """Where a part must be drawn, on the low-res sheet grid (L, 0/255)."""
    import numpy as np
    from PIL import ImageFilter

    src = np.asarray(low.crop((part.sx, part.sy * 2, part.sx + part.w, (part.sy + part.h) * 2)),
                     dtype=np.int32)
    # the body pixels under the part, or transparent where the body has none
    under = np.zeros_like(src)
    ox, oy = part.dx - body.dx, part.dy - body.dy  # part origin inside the body
    x0, y0 = max(0, ox), max(0, oy)
    x1, y1 = min(body.w, ox + part.w), min(body.h, oy + part.h)
    if x1 > x0 and y1 > y0:
        region = np.asarray(low.crop((body.sx + x0, (body.sy + y0) * 2,
                                      body.sx + x1, (body.sy + y1) * 2)), dtype=np.int32)
        under[(y0 - oy) * 2:(y1 - oy) * 2, x0 - ox:x1 - ox] = region
    drawn = src[:, :, 3] > 8
    hole = under[:, :, 3] < 250
    differs = np.abs(src[:, :, :3] - under[:, :, :3]).sum(axis=2) > DIFF
    need = drawn & (hole | differs)
    if not need.any():
        return None
    mask = Image.fromarray((need * 255).astype(np.uint8), "L")
    return mask.filter(ImageFilter.MaxFilter(2 * GROW + 1))


def _mend_seams(canvas, box: tuple[int, int, int, int], width: int) -> None:
    """Blend across a pasted rectangle's edges, where both sides are opaque.

    Most cut-outs are exact rectangles, so the upscaler's rim sits right on
    the edge, half on the body and half on the part.  Inside a band of
    ``width`` pixels on each side, every pixel is replaced by a linear blend
    between the clean pixels just beyond the band (body outside, part
    inside).  Columns/rows that touch transparency are left alone so the
    silhouette never changes.  ``canvas`` is a float32 RGBA array.
    """
    import numpy as np

    x0, y0, x1, y1 = box
    h, w = canvas.shape[:2]
    t = (np.arange(2 * width, dtype=np.float32) + 0.5) / (2 * width)

    # horizontal edges (top, bottom): blend along y for every column
    for edge, inward in ((y0, 1), (y1, -1)):
        lo, hi = edge - width, edge + width
        if lo - 1 < 0 or hi >= h:
            continue
        outer = canvas[lo - 1 if inward > 0 else hi, max(0, x0):min(w, x1)]
        inner = canvas[hi if inward > 0 else lo - 1, max(0, x0):min(w, x1)]
        ok = (outer[:, 3] >= 250) & (inner[:, 3] >= 250)
        first, last = (outer, inner) if inward > 0 else (inner, outer)
        band = first[None, :, :] * (1 - t)[:, None, None] + last[None, :, :] * t[:, None, None]
        view = canvas[lo:hi, max(0, x0):min(w, x1)]
        view[:, ok] = band[:, ok]
    # vertical edges (left, right): blend along x for every row
    for edge, inward in ((x0, 1), (x1, -1)):
        lo, hi = edge - width, edge + width
        if lo - 1 < 0 or hi >= w:
            continue
        outer = canvas[max(0, y0):min(h, y1), lo - 1 if inward > 0 else hi]
        inner = canvas[max(0, y0):min(h, y1), hi if inward > 0 else lo - 1]
        ok = (outer[:, 3] >= 250) & (inner[:, 3] >= 250)
        first, last = (outer, inner) if inward > 0 else (inner, outer)
        band = first[:, None, :] * (1 - t)[None, :, None] + last[:, None, :] * t[None, :, None]
        view = canvas[max(0, y0):min(h, y1), lo:hi]
        view[ok] = band[ok]


def render(layout: Layout, sheet: Image.Image, fx: float, fy: float,
           eye: int = 0, mouth: int = 0, low: Image.Image | None = None) -> Image.Image:
    """Compose one frame and place it on the 1440x1080 art area.

    ``low`` is the original low-res sheet; without it parts are pasted as
    whole rectangles (the original compositor's behaviour, seams included).
    """
    import numpy as np

    width, height = round(SCREEN[0] * fx), round(SCREEN[1] * fy)
    canvas = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    chosen = [layout.body]
    for layer in layout.layers:
        pick = eye if layer is layout.eyes else mouth if layer is layout.mouths else 0
        chosen.append(layer[min(pick, len(layer) - 1)])
    seams: list[tuple[int, int, int, int]] = []
    for position, part in enumerate(chosen):
        crop = _crop(sheet, part, fx, fy)
        if crop is None:
            continue
        if position and low is not None:
            mask = _part_mask(low, layout.body, part)
            if mask is None:
                continue  # identical to the body: nothing to draw
            mask = mask.resize(crop.size, Image.BILINEAR)
            alpha = np.asarray(crop.getchannel("A"), np.float32) * np.asarray(mask, np.float32) / 255.0
            crop.putalpha(Image.fromarray(alpha.astype(np.uint8), "L"))
        at = (round(part.dx * fx), round(part.dy * fy))
        canvas.alpha_composite(crop, at)
        if position:
            seams.append((at[0], at[1], at[0] + crop.width, at[1] + crop.height))
    if seams:
        array = np.asarray(canvas, dtype=np.float32).copy()
        for box in seams:
            _mend_seams(array, box, max(2, int(round(fx * 1.2))))
        canvas = Image.fromarray(np.clip(array, 0, 255).astype(np.uint8), "RGBA")
    return canvas.resize(ART, Image.LANCZOS)


def _ink(image: Image.Image) -> int:
    """Dark pixels (pupils, lashes): closed eyes have far fewer of them."""
    grey = image.convert("LA")
    return sum(1 for lum, alpha in grey.getdata() if alpha > 128 and lum < 90)


def closed_eye(layout: Layout, sheet: Image.Image, fx: float, fy: float) -> int | None:
    """Index of the closed-eye frame, or None when the strip only moves the gaze.

    Several sheets (51, 251, 253, 256, 264) carry gaze frames but no closed
    eyes; blinking with those would look like twitching, so they get none.
    """
    if len(layout.eyes) < 2:
        return None
    inks = []
    for part in layout.eyes:
        crop = _crop(sheet, part, fx, fy)
        inks.append(_ink(crop) if crop is not None else 0)
    base = inks[0]
    best = min(range(1, len(inks)), key=lambda k: inks[k])
    if base == 0 or inks[best] > 0.6 * base:
        return None
    return best


def frames(layout: Layout, sheet: Image.Image | None = None, fx: float = 1.0,
           fy: float = 1.0) -> dict[str, tuple[int, int]]:
    """Named (eye, mouth) variant pairs to write for one sprite.

    ``base`` is the resting face (variant 0 of every layer).  The mouth strip
    runs closed -> half -> open; the closed-eye frame is detected by ink.
    """
    names = {"base": (0, 0)}
    if sheet is not None:
        closed = closed_eye(layout, sheet, fx, fy)
        if closed is not None:
            names["blink"] = (closed, 0)
    if len(layout.mouths) >= 3:
        names["mouth_half"] = (0, 1)
        names["mouth_open"] = (0, 2)
    return names


RENDER_VERSION = 4  # bump when render() changes so cached figures are redrawn


def build(indices: set[int], target: Path, root: Path, read: Reader,
          force: bool = False, symbol_sizes: dict[int, int] | None = None) -> dict:
    """Write ``chr###.png`` (+ animation frames) for every used sprite and
    remove figure PNGs left over from older builds."""
    hd_map = json.loads((root / "local/assets/image_hd_map.json").read_text(encoding="utf-8"))
    layouts = load_layouts(read, symbol_sizes=symbol_sizes)
    target.mkdir(parents=True, exist_ok=True)
    cache_dir = root / "local/port/figcache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    report = {"sprites": 0, "frames": 0, "cached": 0, "missing": [], "blink": 0, "lipsync": 0,
              "stale_removed": 0, "low_res_masks": 0}
    manifest: dict[str, dict[str, str]] = {}
    for index in sorted(indices):
        layout = layouts.get(index)
        scale = hd_scale(index, hd_map, root)
        if layout is None or scale is None:
            report["missing"].append(index)
            continue
        sheet_path, fx, fy = scale
        cache = cache_dir / f"chr{index:03d}.frames.json"
        wanted = None
        if not force and cache.exists() and cache.stat().st_mtime >= sheet_path.stat().st_mtime:
            try:
                stored = json.loads(cache.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                stored = {}
            if isinstance(stored, dict) and stored.get("version") == RENDER_VERSION:
                wanted = {k: tuple(v) for k, v in stored["frames"].items()}
        files = None
        if wanted is not None:
            files = {name: f"chr{index:03d}.png" if name == "base" else f"chr{index:03d}_{name}.png"
                     for name in wanted}
            if all((target / name).exists() for name in files.values()):
                manifest[str(index)] = files
                report["sprites"] += 1
                report["cached"] += len(files)
                report["blink"] += int("blink" in wanted)
                report["lipsync"] += int("mouth_open" in wanted)
                continue
        with Image.open(sheet_path) as image:
            sheet = image.convert("RGBA")
        low = _low_sheet(root, index)
        report["low_res_masks"] += int(low is not None)
        wanted = frames(layout, sheet, fx, fy)
        files = {name: f"chr{index:03d}.png" if name == "base" else f"chr{index:03d}_{name}.png"
                 for name in wanted}
        for name, (eye, mouth) in wanted.items():
            render(layout, sheet, fx, fy, eye, mouth, low).save(target / files[name], optimize=True)
            report["frames"] += 1
        cache.write_text(json.dumps({"version": RENDER_VERSION, "frames": wanted}), encoding="utf-8")
        manifest[str(index)] = files
        report["sprites"] += 1
        report["blink"] += int("blink" in wanted)
        report["lipsync"] += int("mouth_open" in wanted)
    keep = {name for files in manifest.values() for name in files.values()}
    for old in target.glob("chr*.png"):
        if old.name not in keep:
            old.unlink()
            report["stale_removed"] += 1
    (target / "chr-map.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    return {**report, "manifest": manifest}
