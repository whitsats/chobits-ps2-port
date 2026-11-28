"""Speaker portraits for the dialogue window (WebGAL ``miniAvatar``).

Recovered from ``scenario_seq`` (ELF ``0x0014b2c0``, top-level opcode 16)::

    10 <chara:u8> <expr:u8> <flag:u8>          4 bytes

* ``chara == 0`` hides the face window.
* Otherwise the portrait is ``FACE_TABLE[(chara - 1) * 28 + expr]``
  (``lui 0x2d / addiu -14368`` = ``0x002cc7e0``; ``chara * 7 * 4`` then
  ``lbu -28(v0 + expr)``).  With gp = ``0x2f05f0`` the portrait byte is
  stored in ``face_no`` (``gp-26700`` = ``0x002e9da4``) and ``chara`` in
  ``face_chara`` (``gp-26704`` = ``0x002e9da0``).
* The portrait byte indexes an 8-byte ``(offset, size)`` table at
  ``0x002cc1c0`` (``lui 0x2d / addiu -15936``) that the loader at
  ``0x00151bb0`` reads; those are the 137 TIM2 blocks of ``A000/A004``,
  extracted as ``local/assets/png-hd/A000_A004.bNNp00@512x512.png``.
* ``flag`` goes to ``0x001499e0`` (window/name-plate handling); the port does
  not need it.

21 characters are defined (rows 1..21; later rows of the table are other
data).  The state is global: it holds until the next ``10`` command, so a
line takes the portrait of the last ``10`` before it in stream order, the same
rule the port uses for sprites and backgrounds.
"""

from __future__ import annotations

import json
from pathlib import Path

from PIL import Image

FACE_TABLE = 0x002CC7E0
FACE_ROW = 28
FACE_CHARAS = 21
PORTRAIT_COUNT = 137
PORTRAIT_SIZE = 512  # HD portraits are 4x of the original 128x128


def load_table(read) -> dict[int, list[int]]:
    """``{chara: [portrait for expr 0..27]}`` for the 21 defined characters."""
    raw = read(FACE_TABLE, FACE_ROW * FACE_CHARAS)
    return {c: list(raw[(c - 1) * FACE_ROW:c * FACE_ROW]) for c in range(1, FACE_CHARAS + 1)}


def resolve(table: dict[int, list[int]], chara: int, expr: int) -> int | None:
    """Portrait index for a ``10`` command, or None when the window is hidden."""
    if chara == 0:
        return None
    row = table.get(chara)
    if row is None or not 0 <= expr < FACE_ROW:
        return None
    value = row[expr]
    return value if value < PORTRAIT_COUNT else None


def attach(lines, faces, table) -> dict:
    """Set ``line.portrait`` from the decoded ``10`` commands (stream order)."""
    stats = {"commands": len(faces), "hides": 0, "unresolved": 0, "lines": 0, "distinct": 0}
    changes: list[tuple[int, int | None]] = []
    for offset, chara, expr, _flag in faces:
        value = resolve(table, chara, expr)
        if chara == 0:
            stats["hides"] += 1
        elif value is None:
            stats["unresolved"] += 1
            continue
        changes.append((offset, value))
    changes.sort(key=lambda item: item[0])
    current = None
    pointer = 0
    for line in sorted(lines, key=lambda l: l.offset):
        while pointer < len(changes) and changes[pointer][0] < line.offset:
            current = changes[pointer][1]
            pointer += 1
        line.portrait = current
    stats["lines"] = sum(1 for line in lines if line.portrait is not None)
    stats["distinct"] = len({line.portrait for line in lines if line.portrait is not None})
    return stats


def file_name(portrait: int) -> str:
    return f"face{portrait:03d}.png"


def build(used: set[int], target: Path, root: Path) -> dict:
    """Copy the used portraits into ``game/figure`` as ``faceNNN.png``."""
    source_dir = root / "local/assets/png-hd"
    target.mkdir(parents=True, exist_ok=True)
    report = {"portraits": 0, "written": 0, "missing": []}
    mapping: dict[str, str] = {}
    for portrait in sorted(used):
        matches = sorted(source_dir.glob(f"A000_A004.b{portrait:02d}p00@*.png"))
        if not matches:
            report["missing"].append(portrait)
            continue
        source = matches[0]
        destination = target / file_name(portrait)
        mapping[str(portrait)] = destination.name
        report["portraits"] += 1
        if destination.exists() and destination.stat().st_mtime >= source.stat().st_mtime:
            continue
        with Image.open(source) as image:
            image = image.convert("RGBA")
            if image.size != (PORTRAIT_SIZE, PORTRAIT_SIZE):
                image = image.resize((PORTRAIT_SIZE, PORTRAIT_SIZE), Image.LANCZOS)
            image.save(destination, optimize=True)
        report["written"] += 1
    for old in target.glob("face*.png"):
        if old.name not in mapping.values():
            old.unlink()
    (target / "face-map.json").write_text(json.dumps(mapping, indent=1), encoding="utf-8")
    return report
