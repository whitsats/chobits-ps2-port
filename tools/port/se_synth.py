"""Unpack and synthesize PS2 IECS Setb/Sesq/Vagi sound effects (SE).

Reads the PS2 ``vab_data`` table (``0x00201bc0``, 184 banks x 8 bytes) directly
from ``SLPM_652.55`` and the disc ISO, decodes SPU2 ADPCM waveforms (``igaV``),
tone patches (``bteS``), and microsecond/millisecond SE event sequences
(``qseS``), and renders deterministic Vorbis ``.ogg`` clips into
``port/webgal/game/vocal/se/``.
"""

from __future__ import annotations

import json
import math
import struct
import subprocess
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from tools.assets.extract import Disc
from tools.port.bgm_synth import (
    OUT_SR,
    VagiSample,
    _chunk_table,
    _render_adsr,
    _resample_vag,
    decode_spu2_adpcm,
)
from tools.port.elf import ElfImage

VAB_DATA_VA = 0x00201BC0
VAB_BANK_COUNT = 184
SE_VERSION = 1


@dataclass
class SeTone:
    vagi_idx: int
    vol: int
    pan: int
    transpose: int
    fine: int
    adsr1: int
    adsr2: int


@dataclass
class SeEvent:
    sec: float
    kind: str  # "ON" | "OFF" | "CC"
    set_idx: int
    tone_idx: int
    val: int = 0


def _iso_path_from_id(fid: int) -> str:
    return f"A{fid & ~0x1F:03X}/A{fid:03X}"


def _vab_entry(elf: ElfImage, bank: int) -> tuple[int, int, str, str, str] | None:
    if not (0 <= bank < VAB_BANK_COUNT):
        return None
    off = elf.vaddr_to_offset(VAB_DATA_VA + bank * 8)
    smin, smax, hd_id, sq_id, bd_id = struct.unpack_from("<BBHHH", elf.data, off)
    if hd_id == 0 or sq_id == 0 or bd_id == 0:
        return None
    return smin, smax, _iso_path_from_id(hd_id), _iso_path_from_id(sq_id), _iso_path_from_id(bd_id)


def se_filename(code: int) -> str:
    """Return WebGAL playEffect-relative filename (under ``game/vocal/``)."""
    bank = (code >> 16) & 0x1FF
    sub_id = (code >> 8) & 0x7F
    seq_id = code & 0x7F
    return f"se/se_{bank:02x}_{seq_id:02x}_{sub_id:02x}.ogg"


class SeBankReader:
    """Cached reader/synthesizer for PS2 IECS SE banks."""

    def __init__(self, elf: ElfImage, disc: Disc) -> None:
        self.elf = elf
        self.disc = disc
        self._banks: dict[int, tuple[list[VagiSample], dict[int, list[SeTone]], bytes, int] | None] = {}

    def _load_bank(self, bank: int):
        if bank in self._banks:
            return self._banks[bank]
        entry = _vab_entry(self.elf, bank)
        if entry is None:
            self._banks[bank] = None
            return None
        _, _, hp, sp, bp = entry
        hd = self.disc.read(hp)
        sq = self.disc.read(sp)
        bd = self.disc.read(bp)

        v_data, v_max, v_ptrs = _chunk_table(hd, b"igaV")
        vagi: list[VagiSample] = []
        for vi in range(v_max + 1):
            o = v_ptrs[vi]
            if o == 0xFFFFFFFF:
                vagi.append(VagiSample(vi, 12000, 0, None, None, np.zeros(0, dtype=np.float32)))
                continue
            bd_off, rate, lf, _ = struct.unpack_from("<IHBB", v_data, o)
            nxt = len(bd)
            for j in range(vi + 1, v_max + 1):
                if v_ptrs[j] != 0xFFFFFFFF:
                    nxt = struct.unpack_from("<I", v_data, v_ptrs[j])[0]
                    break
            arr, ls, le = decode_spu2_adpcm(bd[bd_off:nxt])
            vagi.append(VagiSample(vi, max(1000, rate), lf, ls, le, arr))

        sb_data, sb_max, sb_ptrs = _chunk_table(hd, b"bteS")
        sb_sz = struct.unpack_from("<I", hd, hd.find(b"IECSbteS") + 8)[0]
        sets: dict[int, list[SeTone]] = {}
        for si in range(sb_max + 1):
            o = sb_ptrs[si]
            if o == 0xFFFFFFFF:
                continue
            nxt = next((sb_ptrs[j] for j in range(si + 1, sb_max + 1) if sb_ptrs[j] != 0xFFFFFFFF), sb_sz)
            stride = struct.unpack_from("<H", sb_data, o + 12)[0] or 50
            max_tone = sb_data[o + 14]
            tones: list[SeTone] = []
            for ti in range(max_tone + 1):
                base = o + 16 + ti * stride
                if base + 18 > nxt:
                    break
                t = sb_data[base : base + stride]
                vagi_idx = struct.unpack_from("<H", t, 0)[0]
                vol, pan = t[3], t[4]
                tr, fine = struct.unpack_from("<bb", t, 5)
                adsr1, adsr2 = struct.unpack_from("<HH", t, 14)
                tones.append(SeTone(vagi_idx, vol, pan, tr, fine, adsr1, adsr2))
            sets[si] = tones

        qs = sq.find(b"IECSqseS")
        if qs < 0:
            self._banks[bank] = None
            return None
        loaded = (vagi, sets, sq, qs)
        self._banks[bank] = loaded
        return loaded

    def resolve_stream(self, code: int) -> bytes | None:
        if not (code & 0x80000000):
            return None
        bank = (code >> 16) & 0x1FF
        sub_id = (code >> 8) & 0x7F
        seq_id = code & 0x7F
        loaded = self._load_bank(bank)
        if loaded is None:
            return None
        _, _, sq, qs = loaded
        max_seq = struct.unpack_from("<I", sq, qs + 12)[0]
        if seq_id > max_seq:
            return None
        seq_off = struct.unpack_from("<I", sq, qs + 32 + 4 * seq_id)[0]
        if seq_off == 0xFFFFFFFF:
            return None
        max_sub = struct.unpack_from("<I", sq, qs + seq_off)[0]
        if sub_id > max_sub:
            return None
        sub_off = struct.unpack_from("<I", sq, qs + seq_off + 16 + 4 * sub_id)[0]
        if sub_off == 0xFFFFFFFF:
            return None
        hdr_sz = struct.unpack_from("<I", sq, qs + sub_off)[0]
        slen = struct.unpack_from("<I", sq, qs + sub_off + 8)[0]
        return sq[qs + sub_off + hdr_sz : qs + sub_off + hdr_sz + slen]

    def synthesize(self, code: int, is_loop: bool = False, sr: int = OUT_SR) -> np.ndarray | None:
        stream = self.resolve_stream(code)
        if stream is None:
            return None
        bank = (code >> 16) & 0x1FF
        vagi, sets, _, _ = self._load_bank(bank)  # type: ignore[misc]

        events: list[SeEvent] = []
        tick = 0
        p = 0
        end_sec = 0.0
        while p < len(stream):
            delta = 0
            while p < len(stream):
                b = stream[p]
                p += 1
                delta = (delta << 7) | (b & 0x7F)
                if not (b & 0x80):
                    break
            tick += delta
            sec = tick * 0.001
            if p >= len(stream):
                end_sec = sec
                break
            op = stream[p]
            p += 1
            if op == 0xFF:
                end_sec = sec
                break
            if op == 0x90 and p + 3 <= len(stream):
                events.append(SeEvent(sec, "ON", stream[p], stream[p + 1], stream[p + 2]))
                p += 3
            elif op == 0xA0 and p + 3 <= len(stream):
                events.append(SeEvent(sec, "OFF", stream[p], stream[p + 1], stream[p + 2]))
                p += 3
            elif op == 0xB0 and p + 5 <= len(stream):
                p += 5
            else:
                break

        # Pair NoteOn -> NoteOff per (set_idx, tone_idx)
        active: dict[tuple[int, int], SeEvent] = {}
        spans: list[tuple[SeEvent, float | None]] = []
        for ev in events:
            key = (ev.set_idx, ev.tone_idx)
            if ev.kind == "ON":
                if key in active:
                    spans.append((active.pop(key), ev.sec))
                active[key] = ev
            elif ev.kind == "OFF" and key in active:
                spans.append((active.pop(key), ev.sec))
        for key, ev in active.items():
            spans.append((ev, None))

        if not spans:
            return np.zeros((int(0.05 * sr), 2), dtype=np.float32)

        rendered: list[tuple[int, np.ndarray, float, float]] = []
        max_end = max(1, int(end_sec * sr))
        for ev, off_sec in spans:
            tones = sets.get(ev.set_idx) or next(iter(sets.values()), [])
            if not (0 <= ev.tone_idx < len(tones)):
                continue
            tone = tones[ev.tone_idx]
            if not (0 <= tone.vagi_idx < len(vagi)):
                continue
            vg = vagi[tone.vagi_idx]
            if len(vg.samples) == 0:
                continue

            pitch_ratio = (vg.rate / sr) * (2.0 ** (tone.transpose / 12.0 + tone.fine / 1200.0))
            natural_dur = len(vg.samples) / max(1.0, vg.rate * (2.0 ** (tone.transpose / 12.0 + tone.fine / 1200.0)))
            has_loop = vg.loop_flag != 0 and vg.loop_start is not None and vg.loop_end is not None and vg.loop_end > vg.loop_start
            if off_sec is not None:
                hold_sec = max(0.02, off_sec - ev.sec)
            elif is_loop and has_loop:
                hold_sec = max(4.0, natural_dur * 3.0)
            elif has_loop:
                hold_sec = min(2.6, max(1.2, end_sec - ev.sec + 0.8))
            else:
                hold_sec = natural_dur

            hold_smp = max(64, int(hold_sec * sr))
            tail_smp = 0 if (is_loop and off_sec is None) else int(0.45 * sr)
            tot_smp = min(int(8.0 * sr), hold_smp + tail_smp)

            if is_loop and off_sec is None:
                env = np.ones(tot_smp, dtype=np.float32)
            else:
                env = _render_adsr(tone.adsr1, tone.adsr2, hold_smp, tot_smp, sr)
            if len(env) < 16:
                continue
            wav = _resample_vag(vg, pitch_ratio, len(env))
            n_mix = min(len(wav), len(env))
            wav = wav[:n_mix] * env[:n_mix]

            gain = (tone.vol / 127.0) * (max(1, ev.val) / 127.0)
            pan = max(0, min(127, tone.pan)) / 127.0
            l_gain = gain * math.cos(pan * math.pi * 0.5)
            r_gain = gain * math.sin(pan * math.pi * 0.5)
            start_smp = max(0, int(ev.sec * sr))
            rendered.append((start_smp, wav, l_gain, r_gain))
            max_end = max(max_end, start_smp + len(wav))

        out = np.zeros((max_end, 2), dtype=np.float32)
        for start_smp, wav, l_gain, r_gain in rendered:
            out[start_smp : start_smp + len(wav), 0] += wav * l_gain
            out[start_smp : start_smp + len(wav), 1] += wav * r_gain

        if len(out) == 0:
            return np.zeros((int(0.05 * sr), 2), dtype=np.float32)

        if is_loop and len(out) > int(0.08 * sr):
            # Crossfade end -> start (40ms) for click-free <audio loop> playback
            xf = min(int(0.04 * sr), len(out) // 6)
            if xf >= 16:
                t = np.linspace(0.0, 1.0, xf, dtype=np.float32)[:, None]
                head = out[:xf].copy()
                tail = out[-xf:].copy()
                out[:xf] = head * t + tail * (1.0 - t)
                out = out[:-xf]
        else:
            # Tiny 4ms de-click fade out at buffer end
            f = min(int(0.004 * sr), len(out))
            if f > 4:
                out[-f:] *= np.linspace(1.0, 0.0, f, dtype=np.float32)[:, None]

        peak = float(np.max(np.abs(out)))
        if peak > 0.90:
            out *= 0.90 / peak
        elif 0.0 < peak < 0.25:
            out *= min(3.5, 0.55 / peak)
        return np.clip(out, -0.95, 0.95).astype(np.float32)


def _write_wav(path: Path, stereo: np.ndarray, sr: int = OUT_SR) -> None:
    pcm16 = (stereo * 32767.0).clip(-32768, 32767).astype("<i2")
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(2)
        handle.setsampwidth(2)
        handle.setframerate(sr)
        handle.writeframes(pcm16.tobytes())


def prepare(codes: set[tuple[int, bool]], elf: ElfImage, vocal_dir: Path, root: Path) -> dict[str, Any]:
    """Render requested SE ``(code, is_loop)`` pairs to ``vocal_dir/se/*.ogg``."""
    se_dir = vocal_dir / "se"
    se_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = se_dir / "se-map.json"
    previous: dict[str, Any] = {}
    if manifest_path.exists():
        try:
            previous = json.loads(manifest_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            previous = {}

    # Deduplicate by code; if ever used as loop, preserve loop=True rendering
    by_code: dict[int, bool] = {}
    for code, is_loop in sorted(codes):
        by_code[code] = by_code.get(code, False) or bool(is_loop)

    disc = Disc()
    reader = SeBankReader(elf, disc)
    try:
        mapping: dict[str, Any] = {"version": SE_VERSION, "source": "vab_data"}
        written = 0
        cached = 0
        invalid: list[str] = []
        valid_files: set[str] = set()
        for code, is_loop in sorted(by_code.items()):
            rel = se_filename(code)
            name = Path(rel).name
            dest = se_dir / name
            if (
                dest.exists()
                and dest.stat().st_size > 0
                and previous.get("version") == SE_VERSION
                and previous.get(f"{code:#010x}") == rel
                and previous.get("loop_flags", {}).get(f"{code:#010x}") == is_loop
            ):
                mapping[f"{code:#010x}"] = rel
                valid_files.add(name)
                cached += 1
                continue
            audio_arr = reader.synthesize(code, is_loop=is_loop)
            if audio_arr is None:
                invalid.append(f"{code:#010x}")
                continue
            wav = se_dir / f".{code:08x}.wav"
            _write_wav(wav, audio_arr)
            subprocess.run(
                ["ffmpeg", "-y", "-loglevel", "error", "-i", str(wav),
                 "-c:a", "libvorbis", "-q:a", "5", str(dest)],
                check=True,
            )
            wav.unlink(missing_ok=True)
            mapping[f"{code:#010x}"] = rel
            valid_files.add(name)
            written += 1

        for old in se_dir.glob("se_*.ogg"):
            if old.name not in valid_files:
                old.unlink()
        mapping["loop_flags"] = {f"{c:#010x}": bool(lp) for c, lp in sorted(by_code.items()) if f"{c:#010x}" in mapping}
        manifest_path.write_text(json.dumps(mapping, indent=1, ensure_ascii=False), encoding="utf-8")
        return {
            "se_total": len(valid_files),
            "se_written": written,
            "se_cached": cached,
            "se_invalid": invalid,
        }
    finally:
        disc.close()


class SeValidator:
    """Lightweight O(1) validator for PS2 SE codes (``11 34`` / ``11 37``).

    Caches only the ``IECSqseS`` sequence-offset header table per bank without
    decoding ADPCM waveforms so ``simflow.build`` can filter invalid disc codes
    in milliseconds.
    """

    def __init__(self, elf: ElfImage) -> None:
        self.elf = elf
        self._disc: Disc | None = None
        self._banks: dict[int, tuple[bytes, int] | None] = {}

    def __enter__(self) -> "SeValidator":
        self._disc = Disc()
        return self

    def __exit__(self, *_args: Any) -> None:
        if self._disc is not None:
            self._disc.close()
            self._disc = None

    def _get_sq(self, bank: int) -> tuple[bytes, int] | None:
        if bank in self._banks:
            return self._banks[bank]
        entry = _vab_entry(self.elf, bank)
        if entry is None or self._disc is None:
            self._banks[bank] = None
            return None
        _, _, _, sq_path, _ = entry
        sq = self._disc.read(sq_path)
        qs = sq.find(b"IECSqseS")
        res = (sq, qs) if qs >= 0 else None
        self._banks[bank] = res
        return res

    def is_valid(self, code: int) -> bool:
        if not (code & 0x80000000):
            return False
        bank = (code >> 16) & 0x1FF
        sub_id = (code >> 8) & 0x7F
        seq_id = code & 0x7F
        loaded = self._get_sq(bank)
        if loaded is None:
            return False
        sq, qs = loaded
        if qs + 16 > len(sq):
            return False
        max_seq = struct.unpack_from("<I", sq, qs + 12)[0]
        if seq_id > max_seq or qs + 32 + 4 * seq_id + 4 > len(sq):
            return False
        seq_off = struct.unpack_from("<I", sq, qs + 32 + 4 * seq_id)[0]
        if seq_off == 0xFFFFFFFF or qs + seq_off + 4 > len(sq):
            return False
        max_sub = struct.unpack_from("<I", sq, qs + seq_off)[0]
        if sub_id > max_sub or qs + seq_off + 16 + 4 * sub_id + 4 > len(sq):
            return False
        sub_off = struct.unpack_from("<I", sq, qs + seq_off + 16 + 4 * sub_id)[0]
        return sub_off != 0xFFFFFFFF
