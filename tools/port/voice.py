"""Extract and attach all PS2 voiced dialogue lines from 11 31 bytecode & TBL_A980."""

from __future__ import annotations

import json
import os
import struct
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from tools.port.elf import ElfImage
from tools.port import visual

TBL_A980 = 0x00201AA0  # 18 entries x 16 bytes -> sector offset arrays for A980/A980..A991
NUM_BANKS = 18
VOICE_VERSION = 1


def voice_filename(bank: int, idx: int) -> str:
    return f"v_{bank:02d}_{idx:04d}.ogg"


def load_voice_table(elf: ElfImage) -> dict[int, list[int]]:
    """Read sector offset tables for all 18 PS2 A980 voice banks from SLPM_652.55."""
    table: dict[int, list[int]] = {}
    for bank in range(NUM_BANKS):
        ptr = elf.u32(TBL_A980 + bank * 16 + 8)
        offs: list[int] = []
        prev = -1
        for slot in range(3000):
            val = elf.u32(ptr + slot * 4)
            if val == 0xFFFFFFFF or (val == 0 and slot > 0) or (prev >= 0 and val < prev):
                break
            offs.append(val)
            prev = val
        table[bank] = offs
    return table


def _extract_gap_voice(
    elf: ElfImage, start: int, end: int, voice_table: dict[int, list[int]]
) -> tuple[int, int] | None:
    """Return the last valid (bank, idx) triggered in the gap right before a text line."""
    # Never bleed across an earlier 0x15 0x02 wait-for-button boundary.
    win_start = max(start, end - 128)
    cut = elf.data.rfind(b"\x15\x02", win_start, end)
    if cut >= 0:
        win_start = cut + 2

    commands = visual.scan_commands(elf, win_start, end)
    if commands:
        chosen: tuple[int, int] | None = None
        for _, sub, payload in commands:
            if sub == 0x31 and len(payload) >= 4:
                bank, idx = struct.unpack(">HH", payload[:4])
                bank &= 0x0FFF
                if bank in voice_table and 0 <= idx < len(voice_table[bank]):
                    chosen = (bank, idx)
            elif sub == 0x32:
                chosen = None
        return chosen

    # Fallback byte scan when gap includes unparsed control opcodes.
    chosen = None
    pos = win_start
    while pos + 6 <= end:
        if elf.data[pos] == 0x11 and elf.data[pos + 1] == 0x31:
            bank, idx = struct.unpack_from(">HH", elf.data, pos + 2)
            bank &= 0x0FFF
            if bank in voice_table and 0 <= idx < len(voice_table[bank]):
                chosen = (bank, idx)
                pos += 6
                continue
        pos += 1
    return chosen


def attach_voices(elf: ElfImage, lines: list, voice_table: dict[int, list[int]]) -> dict:
    """Assign exact PS2 11 31 voice filenames to all matching dialogue lines."""
    for line in lines:
        line.voice = None

    gaps = list(visual.iter_gaps(elf, lines))
    unique_pairs: set[tuple[int, int]] = set()
    chi_voiced = 0
    matched = 0
    oob = 0

    for idx, line in enumerate(lines):
        g_start, _ = gaps[idx]
        gap_end = line.offset
        # Some records start 1 byte early on the 0x0A low byte of ``11 31 <bank> <idx>``.
        if (
            gap_end < len(elf.data)
            and elf.data[gap_end] == 0x0A
            and gap_end >= 5
            and elf.data[gap_end - 5] == 0x11
            and elf.data[gap_end - 4] == 0x31
        ):
            gap_end += 1
        pair = _extract_gap_voice(elf, g_start, gap_end, voice_table)
        if pair is None:
            continue
        bank, clip_idx = pair
        if bank not in voice_table or clip_idx >= len(voice_table[bank]):
            oob += 1
            continue
        line.voice = voice_filename(bank, clip_idx)
        unique_pairs.add(pair)
        matched += 1
        if line.character in ("Chii", "唧"):
            chi_voiced += 1

    return {
        "voice_lines": matched,
        "voice_unique": len(unique_pairs),
        "voice_oob": oob,
        "chi_voiced": chi_voiced,
    }


def _build_vag_payload(bank_data: bytes, offs: list[int], idx: int) -> bytes:
    """Slice one A980 VAG/ADPCM clip and wrap it in a 48-byte PS2 VAGp header."""
    pos = offs[idx] * 2048
    if pos + 0x20 > len(bank_data):
        return b""
    pitch_reg, num_sec = struct.unpack_from("<II", bank_data, pos)
    rate = int(round(48000 * pitch_reg / 0x1000)) if 0x100 <= pitch_reg <= 0x4000 else 48000
    next_pos = offs[idx + 1] * 2048 if idx + 1 < len(offs) else len(bank_data)
    end_pos = min(len(bank_data), pos + max(1, num_sec) * 2048) if num_sec else min(len(bank_data), next_pos)
    adpcm = bank_data[pos + 0x20 : end_pos]
    if len(adpcm) < 32:
        return b""

    # Trim zero-padded sector tail right after the SPU2 end flag block.
    trimmed_len = len(adpcm) - (len(adpcm) % 16)
    for off in range(0, trimmed_len, 16):
        if adpcm[off + 1] & 0x01:
            if off + 16 >= 64:
                trimmed_len = off + 16
            break
    adpcm = adpcm[:trimmed_len]

    hdr = bytearray(0x30)
    hdr[0:4] = b"VAGp"
    struct.pack_into(">I", hdr, 4, 0x20)
    struct.pack_into(">I", hdr, 0x0C, len(adpcm))
    struct.pack_into(">I", hdr, 0x10, rate)
    return bytes(hdr) + adpcm


def _encode_one(task: tuple[bytes, Path]) -> str | None:
    vag_bytes, dest = task
    tmp = dest.with_suffix(".tmp.ogg")
    proc = subprocess.run(
        [
            "ffmpeg", "-v", "error", "-y",
            "-f", "vag", "-i", "pipe:0",
            "-ar", "24000", "-ac", "1",
            "-c:a", "libvorbis", "-q:a", "2",
            str(tmp),
        ],
        input=vag_bytes,
        capture_output=True,
    )
    if proc.returncode != 0 or not tmp.exists() or tmp.stat().st_size == 0:
        tmp.unlink(missing_ok=True)
        return f"{dest.name}: ffmpeg failed ({proc.returncode})"
    tmp.replace(dest)
    return None


def prepare_voices(
    iso: Path, manifest: Path, voice_table: dict[int, list[int]],
    used: set[tuple[int, int]], target: Path,
) -> dict:
    """Extract and transcode all referenced PS2 voice clips to target/*.ogg."""
    target.mkdir(parents=True, exist_ok=True)
    manifest_path = target / "voice-map.json"
    previous: dict = {}
    if manifest_path.exists():
        try:
            previous = json.loads(manifest_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            previous = {}
    stale = previous.get("version") != VOICE_VERSION or previous.get("codec") != "libvorbis"

    needed_names = {voice_filename(bank, idx) for bank, idx in used}
    for old in list(target.glob("*.wav")) + list(target.glob("A980_*.flac")):
        old.unlink(missing_ok=True)
    for old in target.glob("v_*.ogg"):
        if old.name not in needed_names:
            old.unlink(missing_ok=True)

    pending_by_bank: dict[int, list[int]] = {}
    for bank, idx in sorted(used):
        dest = target / voice_filename(bank, idx)
        if stale or not dest.exists() or dest.stat().st_size == 0:
            pending_by_bank.setdefault(bank, []).append(idx)

    written = 0
    errors: list[str] = []
    if pending_by_bank:
        disc_files = {
            f["path"]: f
            for f in json.loads(manifest.read_text(encoding="utf-8"))["iso9660"]["files"]
        }
        workers = min(16, os.cpu_count() or 8)
        with iso.open("rb") as iso_handle, ThreadPoolExecutor(max_workers=workers) as pool:
            for bank, indices in sorted(pending_by_bank.items()):
                arc_path = f"A980/A9{0x80 + bank:02X}"
                info = disc_files.get(arc_path)
                if not info:
                    errors.append(f"missing {arc_path}")
                    continue
                iso_handle.seek(info["lba"] * 2048)
                bank_data = iso_handle.read(info["size"])
                offs = voice_table.get(bank, [])
                tasks: list[tuple[bytes, Path]] = []
                for clip_idx in indices:
                    if clip_idx >= len(offs):
                        errors.append(f"oob {bank}:{clip_idx}")
                        continue
                    vag_bytes = _build_vag_payload(bank_data, offs, clip_idx)
                    if not vag_bytes:
                        errors.append(f"empty {bank}:{clip_idx}")
                        continue
                    tasks.append((vag_bytes, target / voice_filename(bank, clip_idx)))
                for err in pool.map(_encode_one, tasks):
                    if err:
                        errors.append(err)
                    else:
                        written += 1

    missing = sum(
        1 for bank, idx in used
        if not (target / voice_filename(bank, idx)).exists()
    )
    manifest_path.write_text(
        json.dumps(
            {"version": VOICE_VERSION, "codec": "libvorbis", "rate": 24000, "count": len(used)},
            indent=1,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    return {
        "voice_files": len(used),
        "voice_written": written,
        "voice_missing": missing,
        "voice_errors": errors[:10],
    }
