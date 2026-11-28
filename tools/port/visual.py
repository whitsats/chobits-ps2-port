"""Decode the visual commands of the PS2 scenario stream.

Recovered from ``scenario_get_param_value`` (ELF ``0x14beb0``) and the
background loader chain (see docs/webgal-port.md §"11 2c"):

* ``11 2c <u16 bg>``   -> ``scenario_bg`` (``0x002e9d44``)
* ``11 2d <u32 id>``   -> ``scenario_chara`` (``0x002e9d40``); low 16 bits are
  the character sprite index (0..282, see ``tools/port/characters.py``)
* ``11 2e <u16 id>``   -> album still via ``album_backload`` (``0x155380``)
* ``11 2f <u16 id>``   -> ``scenario_movie`` (``0x002e9d48``)
* ``11 2b <u16 id>``   -> append to ``face_ef_no[]`` (``0x002e9d98``)

``scenario_bg`` is consumed by ``scenario_seq`` (``0x0014aea4``), which calls
``joint_bg_backload(scenario_bg)``.  That function rejects ``a0 < 0`` and
``a0 >= 159`` and indexes an 8-byte-stride table at ``0x002ce2d0`` holding
``(offset, size)`` little-endian pairs inside ``A020/A021`` (159 TIM2 blocks,
the story backgrounds).  Values with bit 15 set are room-composite commands
handled by ``room_bg_scenario`` instead and are not single images.
"""

from __future__ import annotations

import json
import struct
from dataclasses import dataclass
from pathlib import Path

from tools.port.elf import ElfImage

BG_TABLE_ADDR = 0x2CE290  # `lui 0x2d` + `addiu -7536` in joint_bg_backload
BG_SLOTS = 159  # `sltiu at,a0,159` in joint_bg_backload
CHAR_TABLE_ADDR = 0x2DD5C0  # upchr_data: 283 entries x 20 bytes
CHAR_SLOTS = 283


# Command length table for `11 <sub>` inside the scenario stream.  Verified
# against scenario_get_param_value's argument reader (each sub reads a fixed
# number of bytes) and against every inter-text gap in the script.
# Command length table for ``11 <sub>``.  The 0x00..0x0f family takes a
# two-byte argument (4 bytes total), 0x3e is ``4 + u16`` and 0x2a has four
# variants; those three cases are handled in :func:`scan_commands`.
SUB_LEN = {
    0x00: 4, 0x01: 4, 0x02: 4, 0x03: 4, 0x04: 4, 0x05: 4, 0x06: 4, 0x07: 4,
    0x08: 4, 0x09: 4, 0x0A: 4, 0x0B: 4, 0x0C: 4, 0x0D: 4, 0x0E: 4, 0x0F: 4,
    0x10: 6, 0x11: 6, 0x12: 6, 0x13: 4,
    0x14: 5, 0x15: 5, 0x16: 5, 0x17: 5, 0x18: 5, 0x19: 5, 0x1A: 5, 0x1B: 5,
    0x1C: 4, 0x1E: 4, 0x1F: 2, 0x21: 2, 0x22: 2, 0x24: 4, 0x25: 4, 0x26: 4,
    0x27: 4, 0x28: 4, 0x29: 6, 0x2B: 4, 0x2C: 4, 0x2D: 6, 0x2E: 4,
    0x2F: 4, 0x30: 4, 0x31: 6, 0x32: 2, 0x33: 2, 0x34: 6, 0x35: 6, 0x36: 4,
    0x37: 7, 0x38: 5, 0x39: 4, 0x3A: 18, 0x3B: 4, 0x3C: 4, 0x3D: 4,
}
PLAIN_LEN = {0x10: 4, 0x15: 2}


@dataclass
class BgEntry:
    index: int
    offset: int
    size: int
    block: int

    @property
    def png(self) -> str:
        return f"A020_A021.b{self.block:02d}p00@2048x1536.png"


def _le32(elf: ElfImage, addr: int) -> int:
    off = elf.vaddr_to_offset(addr)
    return struct.unpack("<I", elf.data[off:off + 4])[0]


def load_bg_table(elf: ElfImage) -> list[BgEntry]:
    """Read the 159 background descriptors and resolve each to an A021 block."""
    raw = [
        (_le32(elf, BG_TABLE_ADDR + i * 8), _le32(elf, BG_TABLE_ADDR + i * 8 + 4))
        for i in range(BG_SLOTS)
    ]
    # Block boundaries come from the TIM2 signatures in the A021 archive.
    manifest = json.loads((Path("local/disc/manifest.json")).read_text(encoding="utf-8"))
    iso_entry = next(x for x in manifest["iso9660"]["files"] if x["path"] == "A020/A021")
    with open("local/disc/SLPM-65255-JP.iso", "rb") as handle:
        handle.seek(iso_entry["lba"] * 2048)
        archive = handle.read(iso_entry["size"])
    starts: dict[int, int] = {}
    cursor = archive.find(b"TIM2")
    block = 0
    while cursor >= 0:
        starts[cursor - 4] = block
        block += 1
        cursor = archive.find(b"TIM2", cursor + 4)

    entries: list[BgEntry] = []
    for index, (offset, size) in enumerate(raw):
        if not size:
            continue  # slot 0 is a real entry: offset 0, size 0x1b002
        entries.append(BgEntry(index=index, offset=offset, size=size,
                               block=starts.get(offset, -1)))
    return entries


def scan_commands(elf: ElfImage, start: int, end: int) -> list[tuple[int, int, bytes]]:
    """Parse ``[start, end)`` into commands; returns (offset, sub, payload)."""
    out: list[tuple[int, int, bytes]] = []
    pos = start
    while pos < end:
        op = elf.data[pos]
        if op == 0x11:
            if pos + 1 >= end:
                break
            sub = elf.data[pos + 1]
            if sub == 0x3E:
                if pos + 4 > end:
                    return []
                length = 4 + int.from_bytes(elf.data[pos + 2:pos + 4], "big")
            elif sub == 0x2A:
                variant = elf.data[pos + 2] if pos + 2 < end else 0
                if variant in {4, 5, 6, 13, 14, 15}:
                    length = 11
                elif variant == 21:
                    length = 9
                elif variant == 24:
                    length = 5
                else:
                    length = 7
            else:
                length = SUB_LEN.get(sub)
            if not length or pos + length > end:
                return []
            out.append((pos, sub, elf.data[pos + 2:pos + length]))
            pos += length
        else:
            length = PLAIN_LEN.get(op, 1)
            pos += length
    return out


def scan_gap(elf: ElfImage, start: int, end: int) -> list[tuple[int, str, int]]:
    """Return (offset, kind, value) visual commands in a gap.

    Tries the exact length table first; if the gap does not parse (padding or
    an opcode missing from the table) falls back to a constrained byte scan for
    ``11 2c`` (story backgrounds).
    """
    commands = scan_commands(elf, start, end)
    found: list[tuple[int, str, int]] = []
    if commands:
        for offset, sub, payload in commands:
            if sub == 0x2C and len(payload) >= 2:
                found.append((offset, "bg", int.from_bytes(payload[:2], "big")))
            elif sub == 0x2D and len(payload) >= 4:
                found.append((offset, "chara", int.from_bytes(payload[:4], "big")))
            elif sub == 0x2E and len(payload) >= 2:
                found.append((offset, "album", int.from_bytes(payload[:2], "big")))
            elif sub == 0x2F and len(payload) >= 2:
                found.append((offset, "movie", int.from_bytes(payload[:2], "big")))
        return found
    pos = start
    while pos + 3 < end:
        if elf.data[pos] == 0x11 and elf.data[pos + 1] == 0x2C:
            value = int.from_bytes(elf.data[pos + 2:pos + 4], "big")
            if value < BG_SLOTS or value & 0x8000:
                found.append((pos, "bg", value))
                pos += 4
                continue
        pos += 1
    return found


def scan_characters(elf: ElfImage, start: int, end: int) -> list[tuple[int, int]]:
    """Byte-scan a gap for ``11 2d`` and return (offset, sprite index).

    A low half of ``0xFFFF`` (19 uses in the script) clears the character
    object; it is returned as ``HIDE_SPRITE`` so the port can take the figure
    off stage instead of leaving the previous one up.
    """
    found: list[tuple[int, int]] = []
    pos = start
    while pos + 5 < end:
        if elf.data[pos] == 0x11 and elf.data[pos + 1] == 0x2D:
            value = int.from_bytes(elf.data[pos + 2:pos + 6], "big")
            sprite = value & 0xFFFF
            if sprite < CHAR_SLOTS:
                found.append((pos, sprite))
            elif sprite == 0xFFFF:
                found.append((pos, HIDE_SPRITE))
            pos += 6
            continue
        pos += 1
    return found


HIDE_SPRITE = -1
FIGURE_CLEAR = "changeFigure:none -next;"


def fade_retires_figure(flags: int) -> bool:
    """Scene fades can discard the figure. The ordinary 0x0400 fade preserves it."""
    return bool(flags & 0x0400) and (flags & 0x6400) != 0x0400


def group_figure_clears(rows: list[str]) -> None:
    """Normalize explicit figure clears without forcing changeBg into -next."""
    for index, row in enumerate(rows):
        if row in ("changeFigure:none;", FIGURE_CLEAR):
            rows[index] = FIGURE_CLEAR


def attach_characters(elf: ElfImage, lines, retirements=()) -> dict:
    """Project the displayed figure while retaining the legacy command positions."""
    changes: list[tuple[int, int, bool]] = []
    for start, stop in iter_gaps(elf, lines):
        changes.extend((offset, sprite, False)
                       for offset, sprite in scan_characters(elf, start, stop))
    changes.extend((offset, HIDE_SPRITE, True) for offset in retirements)
    changes.sort()

    stats = {"changes": len(changes), "lines": 0, "distinct": 0, "hides": 0}
    current = None
    on_stage = None
    pointer = 0
    for line in lines:
        while pointer < len(changes) and changes[pointer][0] <= line.offset:
            _, value, fade_only = changes[pointer]
            on_stage = None if value == HIDE_SPRITE else value
            if not fade_only:
                current = on_stage
            stats["hides"] += int(value == HIDE_SPRITE)
            pointer += 1
        line.sprite = current
        line.stage_sprite = on_stage
    stats["lines"] = sum(1 for line in lines if line.stage_sprite is not None)
    stats["distinct"] = len({line.stage_sprite for line in lines if line.stage_sprite is not None})
    return stats


def iter_gaps(elf: ElfImage, lines):
    """Yield ``(start, end)`` byte ranges between consecutive text records."""
    if lines:
        yield max(0, lines[0].offset - 0x120), lines[0].offset
    for position, line in enumerate(lines):
        end = int(line.text_id.split(":")[1].split("-")[1], 16)
        stop = lines[position + 1].offset if position + 1 < len(lines) else end + 64
        if end < len(elf.data) and elf.data[end] == 0x0A:
            end += 1
        if end < len(elf.data) and elf.data[end] == 0x00:
            end += 1
        yield end, stop


def _scan_bytes(elf: ElfImage, start: int, end: int, sub: int, length: int, check) -> list[tuple[int, bytes]]:
    """Fallback for gaps whose command stream does not parse: find ``11 <sub>``."""
    found: list[tuple[int, bytes]] = []
    pos = start
    while pos + length <= end:
        if elf.data[pos] == 0x11 and elf.data[pos + 1] == sub:
            payload = elf.data[pos + 2:pos + length]
            if check(payload):
                found.append((pos, payload))
                pos += length
                continue
        pos += 1
    return found


def attach_faces(elf: ElfImage, lines) -> dict:
    """Set ``line.face`` from ``11 2b`` (``face_ef_no``).

    The decoder (case 0x2B of the ``11`` parameter dispatcher, ``0x0014c784``)
    appends each argument to ``face_ef_no[]`` (``0x002e9d98``, four slots) and
    bumps ``face_ef_no_index`` (``0x002e9d90``).  A line can carry several
    effects; the port keeps the last one as the displayed expression.
    """
    changes: list[tuple[int, int]] = []
    for start, end in iter_gaps(elf, lines):
        commands = scan_commands(elf, start, end)
        rows = [(offset, payload) for offset, sub, payload in commands if sub == 0x2B]
        if not rows and not commands:
            rows = _scan_bytes(elf, start, end, 0x2B, 4, lambda p: int.from_bytes(p[:2], "big") <= 0x600)
        for offset, payload in rows:
            changes.append((offset, int.from_bytes(payload[:2], "big")))
    changes.sort()
    stats = {"changes": len(changes), "lines": 0, "distinct": 0}
    current = None
    pointer = 0
    for line in lines:
        while pointer < len(changes) and changes[pointer][0] <= line.offset:
            current = changes[pointer][1]
            pointer += 1
        line.face = current
    stats["lines"] = sum(1 for line in lines if line.face is not None)
    stats["distinct"] = len({line.face for line in lines if line.face is not None})
    return stats


def attach_bgm(elf: ElfImage, lines) -> dict:
    """Set ``line.bgm`` from ``11 35`` (play) and ``11 36`` (stop).

    ``11 35`` goes through ``SetFadeBGM`` (``0x00147d60``): first word is the
    channel (always 1), second the track id.  ``11 36`` calls
    ``SetFadeBGMscenario`` (``0x00147d00``) and stops the channel, so it is
    stored as ``STOP``.
    """
    STOP = -1
    changes: list[tuple[int, int]] = []
    for start, end in iter_gaps(elf, lines):
        commands = scan_commands(elf, start, end)
        rows: list[tuple[int, int]] = []
        for offset, sub, payload in commands:
            if sub == 0x35:
                rows.append((offset, int.from_bytes(payload[2:4], "big")))
            elif sub == 0x36:
                rows.append((offset, STOP))
        if not commands:
            for offset, payload in _scan_bytes(elf, start, end, 0x35, 6, lambda p: p[0] == 0 and p[1] == 1):
                rows.append((offset, int.from_bytes(payload[2:4], "big")))
            for offset, _ in _scan_bytes(elf, start, end, 0x36, 4, lambda p: int.from_bytes(p[:2], "big") <= 0xFF):
                rows.append((offset, STOP))
        changes.extend(rows)
    changes.sort()
    stats = {"changes": len(changes), "plays": 0, "stops": 0, "lines": 0, "tracks": 0}
    current = None
    pointer = 0
    for line in lines:
        while pointer < len(changes) and changes[pointer][0] <= line.offset:
            value = changes[pointer][1]
            if value == STOP:
                stats["stops"] += 1
            else:
                stats["plays"] += 1
            current = value
            pointer += 1
        line.bgm = current
    stats["lines"] = sum(1 for line in lines if line.bgm is not None)
    stats["tracks"] = len({line.bgm for line in lines if line.bgm not in (None, STOP)})
    return stats


def attach_backgrounds(elf: ElfImage, lines) -> dict:
    """Set ``line.bg`` (table index or None) for every line, in script order."""
    changes: list[tuple[int, int]] = []
    # The opening scene is set up by a command block *before* the first text
    # record (0x1032d4..0x103353: six `11 2c` bg changes separated by fades),
    # so scan a short window ahead of the first line as well.
    if lines:
        preamble = max(0, lines[0].offset - 0x120)
        for offset, kind, value in scan_gap(elf, preamble, lines[0].offset):
            if kind == "bg":
                changes.append((offset, value))
    for position, line in enumerate(lines):
        end = int(line.text_id.split(":")[1].split("-")[1], 16)
        if position + 1 < len(lines):
            stop = lines[position + 1].offset
        else:
            stop = end + 64
        if elf.data[end] == 0x0A:
            end += 1
        if elf.data[end] == 0x00:
            end += 1
        for offset, kind, value in scan_gap(elf, end, stop):
            if kind == "bg":
                changes.append((offset, value))
    changes.sort()

    stats = {"changes": len(changes), "story": 0, "room": 0, "located": 0}
    current = None
    pointer = 0
    for line in lines:
        while pointer < len(changes) and changes[pointer][0] <= line.offset:
            value = changes[pointer][1]
            if value & 0x8000:
                stats["room"] += 1  # room composite, not a single image
            else:
                current = value
                stats["story"] += 1
            pointer += 1
        line.bg = None if 0x19F330 <= line.offset < 0x19F640 else current
    stats["located"] = sum(1 for line in lines if line.bg is not None)
    stats["distinct"] = len({line.bg for line in lines if line.bg is not None})
    return stats


STAGE_BG_SIZE = (1920, 1080)
STAGE_ART_SIZE = (1440, 1080)
STAGE_STYLE_VERSION = 2


def stage_style_stale(background_dir: Path) -> bool:
    """Return True when exported 16:9 JPGs predate the current edge-fill version."""
    marker = background_dir / ".stage_style"
    if not marker.is_file():
        return True
    try:
        return json.loads(marker.read_text(encoding="utf-8")).get("version") != STAGE_STYLE_VERSION
    except (json.JSONDecodeError, OSError):
        return True


def write_stage_style_marker(background_dir: Path) -> None:
    """Record that exported BGs match STAGE_STYLE_VERSION."""
    marker = background_dir / ".stage_style"
    marker.write_text(json.dumps({"version": STAGE_STYLE_VERSION}) + "\n", encoding="utf-8")


def write_edgefilled_bg(source: Path, destination: Path) -> None:
    """Place a 4:3 asset in center 1440x1080 and fill 240px side wings via blurred mirror extension."""
    import numpy as np
    from PIL import Image, ImageEnhance, ImageFilter, ImageOps

    width, height = STAGE_BG_SIZE
    art_w, art_h = STAGE_ART_SIZE
    margin = (width - art_w) // 2

    with Image.open(source) as raw:
        art = raw.convert("RGB").resize((art_w, art_h), Image.Resampling.LANCZOS)

    left_strip = ImageOps.mirror(art.crop((0, 0, margin, art_h)))
    right_strip = ImageOps.mirror(art.crop((art_w - margin, 0, art_w, art_h)))

    wing_canvas = Image.new("RGB", STAGE_BG_SIZE)
    wing_canvas.paste(left_strip, (0, 0))
    wing_canvas.paste(art, (margin, 0))
    wing_canvas.paste(right_strip, (margin + art_w, 0))

    blurred = wing_canvas.filter(ImageFilter.GaussianBlur(radius=28))
    blurred = ImageEnhance.Brightness(blurred).enhance(0.74)
    blurred = ImageEnhance.Color(blurred).enhance(0.92)

    arr = np.asarray(blurred, dtype=np.float32).copy()
    art_arr = np.asarray(art, dtype=np.float32)

    # Gentle outer vignette toward screen edges while matching inner edge luminance
    arr[:, :margin, :] *= np.linspace(0.76, 0.96, margin, dtype=np.float32)[None, :, None]
    arr[:, margin + art_w:, :] *= np.linspace(0.96, 0.76, margin, dtype=np.float32)[None, :, None]

    # Soft reflected feather bridge next to center seam for seamless transition
    blend_w = 24
    alpha = np.linspace(0.0, 0.56, blend_w, dtype=np.float32)[None, :, None]
    left_edge = art_arr[:, :blend_w, :][:, ::-1, :] * 0.88
    arr[:, margin - blend_w:margin, :] = arr[:, margin - blend_w:margin, :] * (1.0 - alpha) + left_edge * alpha
    right_edge = art_arr[:, -blend_w:, :][:, ::-1, :] * 0.88
    alpha_r = alpha[:, ::-1, :]
    arr[:, margin + art_w:margin + art_w + blend_w, :] = (
        arr[:, margin + art_w:margin + art_w + blend_w, :] * (1.0 - alpha_r) + right_edge * alpha_r
    )

    # Keep exact 1440x1080 center pixels untouched so hotspots/figures remain aligned
    arr[:, margin:margin + art_w, :] = art_arr

    destination.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB").save(
        destination, "JPEG", quality=90, subsampling=1,
    )
