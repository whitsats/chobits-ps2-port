"""Extract and index the media assets of the Chobits PS2 disc.

Usage (from the project root, Git Bash):

    python -B -m tools.assets.extract inventory
    python -B -m tools.assets.extract images
    python -B -m tools.assets.extract video
    python -B -m tools.assets.extract audio
    python -B -m tools.assets.extract specials
    python -B -m tools.assets.extract all

Every run is reproducible from ``local/disc/SLPM-65255-JP.iso`` +
``local/disc/manifest.json`` and writes ``local/assets/manifest.json`` with the
ISO path, LBA, size, SHA-256 and the in-file offset of every extracted item.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import shutil
import struct
import subprocess
import sys
import wave
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from . import formats

ROOT = Path(__file__).resolve().parents[2]
ISO = ROOT / "local/disc/SLPM-65255-JP.iso"
DISC_MANIFEST = ROOT / "local/disc/manifest.json"
OUT = ROOT / "local/assets"
MANIFEST = OUT / "manifest.json"
VENDOR = ROOT / "tools/assets/vendor/ps2_tim2_tool.py"

RAW_GROUPS = ("A980/",)

# Two files the generic classifier cannot place; see docs/assets-pipeline.md §1.6.
PALETTE_PATH = "A000/A000"
CONTAINER_PATH = "A000/A003"
CONTAINER_MAGIC = 0x25321DA0  # bytes a0 1d 32 25, read little-endian
ADPCM_GROUPS = tuple(f"A{i:03X}/" for i in range(0xA0, 0x241, 0x20))

VIDEO_GROUPS = ("A900/", "A920/", "A940/")
FORCE = False


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load_disc_manifest() -> dict:
    return json.loads(DISC_MANIFEST.read_text(encoding="utf-8"))


class Disc:
    def __init__(self) -> None:
        self.manifest = load_disc_manifest()
        self.files = {f["path"]: f for f in self.manifest["iso9660"]["files"]}
        self.handle = ISO.open("rb")
        self.iso_sha256 = (self.manifest.get("data_track") or {}).get("sha256") or self.manifest.get("source", {}).get("sha256")

    def read(self, path: str) -> bytes:
        f = self.files[path]
        self.handle.seek(f["lba"] * 2048)
        return self.handle.read(f["size"])

    def close(self) -> None:
        self.handle.close()


# ------------------------------------------------------------------ classify


def classify(data: bytes) -> tuple[str, dict]:
    """Best-effort format identification from the bytes themselves."""
    if data[:4] == b"IECS":
        chunks = formats.parse_iecs(data)
        return "iecs-sound", {"chunks": [c.chunk_id for c in chunks], "chunk_count": len(chunks)}
    if data[:4] == b"\x00\x00\x01\xba":
        return "mpeg-ps", {}
    if data[:4] == b"TIM2":
        return "tim2-raw", {}
    if formats.looks_like_lz_stream(data, 0):
        return "tim2-lz", {}
    if len(data) > 0x40 and data[:16] == b"\0" * 16 and looks_like_spu2(data, 16):
        return "spu2-adpcm", {}
    if len(data) > 0x40 and data[:4] == b"\x00\x10\x00\x00" and looks_like_spu2(data, 0x20):
        return "spu2-adpcm", {"header_bytes": 0x20}
    # Table-prefixed texture packs (u32 table size, then u32 offsets).
    pack = table_pack_offsets(data)
    if pack:
        return "tim2-table", {"table_offsets": len(pack)}
    if len(data) > 0x40 and looks_like_spu2(data, 0x10):
        return "spu2-adpcm", {"header_bytes": 0x10}
    for off in range(0, min(len(data) - 16, 0x400)):
        if formats.looks_like_lz_stream(data, off):
            return "tim2-lz", {"stream_offset": off}
    return "unknown", {}


def looks_like_spu2(data: bytes, start: int) -> bool:
    """SPU2 ADPCM blocks are 16 bytes with a plausible shift/filter byte and a
    zero/flags-only second byte."""
    blocks = min(32, (len(data) - start) // 16)
    if blocks < 4:
        return False
    good = 0
    for i in range(blocks):
        b0 = data[start + i * 16]
        b1 = data[start + i * 16 + 1]
        if (b0 >> 4) <= 4 and b1 in (0, 1, 2, 3, 4, 6, 7):
            good += 1
    return good >= blocks - 1


def table_pack_offsets(data: bytes) -> list[int] | None:
    if len(data) < 16:
        return None
    table_bytes = int.from_bytes(data[:4], "little")
    if not (16 <= table_bytes <= 0x8000) or table_bytes % 4:
        return None
    count = table_bytes // 4
    offsets = [int.from_bytes(data[i * 4 : i * 4 + 4], "little") for i in range(count)]
    if offsets[0] != table_bytes or any(b <= a for a, b in zip(offsets, offsets[1:])):
        return None
    if offsets[-1] >= len(data):
        return None
    for off in offsets[:8]:
        if not formats.looks_like_lz_stream(data, off):
            return None
    return offsets


# --------------------------------------------------------------- LZ containers


@dataclass
class Block:
    offset: int
    layout: str
    blob: bytes


def collect_lz_blocks(data: bytes) -> tuple[list[Block], str]:
    """Return all LZ-compressed sub-streams of a resource."""
    # 1. One or more streams starting at offset 0.
    try:
        blocks = formats.lz_blocks(data)
    except formats.FormatError:
        blocks = []
    if blocks:
        return [Block(b.offset, "direct", b.data) for b in blocks], "direct"

    # 2. Offset table at the start of the file.
    offsets = table_pack_offsets(data)
    if offsets:
        out = []
        for off in offsets:
            size = int.from_bytes(data[off : off + 3], "big")
            try:
                blob, _ = formats.lz_decompress(data, off + 3, size)
            except formats.FormatError:
                out = []
                break
            out.append(Block(off, "table", blob))
        if out:
            return out, "table"

    # 3. Small fixed header, then a stream.
    for off in range(0, min(len(data) - 16, 0x400)):
        if formats.looks_like_lz_stream(data, off):
            try:
                blocks = formats.lz_blocks(data[off:])
            except formats.FormatError:
                continue
            return [Block(off + b.offset, "offset", b.data) for b in blocks], "offset"
    return [], "none"


# --------------------------------------------------------------------- images


_VENDOR_MOD = None


def _vendor():
    """Import the vendored MIT-licensed TIM2 extractor once (in-process is ~4x
    faster than spawning Python for every picture)."""
    global _VENDOR_MOD
    if _VENDOR_MOD is None:
        spec = importlib.util.spec_from_file_location("ps2_tim2_tool", VENDOR)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _VENDOR_MOD = mod
    return _VENDOR_MOD


# The GS framebuffer is 640x240 and every scanline is output twice, so a
# 240-line texture is shown 640x480 (4:3).  The stored pixels are therefore
# anamorphic (pixel aspect 1:2) and a 1:1 PNG looks horizontally stretched;
# duplicating each row reproduces exactly what the console displays without
# inventing a single pixel.  Proven by local/ps2/shots/*.png: the 640x480
# screenshots repeat each row (mean |row2k-row2k+1| = 0.6-6 for identical
# scene art) and a 640x240 event CG matches the screenshot's odd rows.
DISPLAY_ROW_SCALE = 2


def apply_display_aspect(png_path: Path) -> tuple[int, int]:
    """Duplicate each row so the PNG carries the 4:3 display proportion."""
    from PIL import Image

    with Image.open(png_path) as im:
        img = im.convert("RGBA")
    w, h = img.size
    out = img.resize((w, h * DISPLAY_ROW_SCALE), Image.NEAREST)
    out.save(png_path, optimize=True)
    return out.size


def tim2_png(tm2_path: Path, png_path: Path) -> tuple[int, int] | None:
    produced = tm2_path.with_suffix(".png")
    try:
        _vendor().extract_tm2(tm2_path, ".png")
    except Exception as exc:  # noqa: BLE001 - report and continue with other files
        print(f"  ! TIM2 conversion failed: {tm2_path.name}: {exc}")
        return None
    if not produced.exists():
        return None
    if produced != png_path:
        shutil.move(produced, png_path)
    return apply_display_aspect(png_path)


def extract_images(disc: Disc, inventory: dict) -> list[dict]:
    tim2_dir = OUT / "tim2"
    png_dir = OUT / "png"
    tim2_dir.mkdir(parents=True, exist_ok=True)
    png_dir.mkdir(parents=True, exist_ok=True)
    results: list[dict] = []

    jobs = [e for e in inventory["files"] if e["kind"] in ("tim2-lz", "tim2-raw", "tim2-table")]
    print(f"[images] {len(jobs)} texture resources")
    for entry in jobs:
        path = entry["path"]
        data = disc.read(path)
        if entry["kind"] == "tim2-raw":
            blocks = [Block(0, "raw", data)]
        else:
            blocks, _ = collect_lz_blocks(data)
        if not blocks:
            print(f"  ! no TIM2 block in {path}")
            continue
        for bi, block in enumerate(blocks):
            if block.blob[:4] != b"TIM2":
                continue
            try:
                pictures = formats.split_tim2(block.blob)
            except formats.FormatError as exc:
                print(f"  ! {path} block {bi}: {exc}")
                continue
            for pi, (tm2, pic) in enumerate(pictures):
                stem = f"{path.replace('/', '_')}.b{bi:02d}p{pi:02d}"
                tm2_path = tim2_dir / f"{stem}.tm2"
                png_path = png_dir / f"{stem}.png"
                if FORCE or not tm2_path.exists():
                    tm2_path.write_bytes(tm2)
                size = None
                if FORCE or not png_path.exists():
                    size = tim2_png(tm2_path, png_path)
                elif png_path.exists():
                    from PIL import Image
                    with Image.open(png_path) as im:
                        size = im.size
                ok = size is not None
                rec = {
                    "source": path,
                    "lba": disc.files[path]["lba"],
                    "source_size": disc.files[path]["size"],
                    "source_sha256": disc.files[path]["sha256"],
                    "block": bi,
                    "block_offset": block.offset,
                    "layout": block.layout,
                    "decompressed_size": len(block.blob),
                    "tm2": str(tm2_path.relative_to(ROOT)).replace("\\", "/"),
                    "tm2_sha256": sha256(tm2),
                    "png": str(png_path.relative_to(ROOT)).replace("\\", "/") if ok else None,
                    **pic.summary(),
                }
                if ok:
                    rec["display_width"], rec["display_height"] = size
                    rec["png_sha256"] = sha256(png_path.read_bytes())
                results.append(rec)
    print(f"[images] wrote {len(results)} pictures")
    return results


# ---------------------------------------------------------------------- video


def pes_audio(data: bytes) -> tuple[bytes, int, int | None]:
    """Pull the LPCM payload out of the 0xBD private stream of a PS2 FMV.

    The payloads are concatenated **as the decoder sees them**: 16-bit stereo
    frames straddle PES packet boundaries (in ``A900/A900`` only 1 of 4,251
    packets ends on a 4-byte boundary), so rounding every packet down to a
    multiple of 4 drops 1-3 bytes per packet.  That shifts the byte parity of
    every following packet and turns the track into noise (peak +-32768,
    sample-to-sample correlation ~0, L/R correlation 0.04) - the defect fixed
    here.  Concatenated verbatim the same stream measures lag-1 correlation
    0.93, spectral flatness 0.03 and L/R correlation 0.98.

    The first packet repeats the ``SShd`` (24-byte sound header: format, rate,
    channels, block size) and ``SSbd`` (whose u32 is the exact audio byte
    count) chunks before the PCM; the concatenation is trimmed to that count
    and only then rounded down to whole 16-bit stereo frames.
    """
    out = bytearray()
    packets = 0
    declared = None
    p = 0
    n = len(data)
    while True:
        i = data.find(b"\x00\x00\x01\xbd", p)
        if i < 0 or i + 6 > n:
            break
        length = int.from_bytes(data[i + 4 : i + 6], "big")
        end = i + 6 + length
        body = data[i + 6 : end]
        if len(body) >= 16:
            # PES header (3 + header_data_length), then 1-5 bytes of 0xFF
            # stuffing, then the Sony sub-header 0xA0 0x00 0x00.
            payload = body[3 + body[2] :]
            tag = payload.find(b"\xa0\x00\x00", 0, 6)
            if tag >= 0:
                payload = payload[tag + 3 :]
            # The first packet repeats the SShd/SSbd header before the PCM.
            if payload[:4] == b"SShd":
                sbd = payload.find(b"SSbd")
                if sbd >= 0:
                    declared = int.from_bytes(payload[sbd + 4 : sbd + 8], "little") or None
                    payload = payload[sbd + 8 :]
                else:
                    payload = b""
            out += payload
            packets += 1
        p = end
    audio = bytes(out)
    if declared is not None and 0 < declared <= len(audio):
        audio = audio[:declared]

    # De-interleave 512-byte blocks (Sony SShd stereo interleave = 512 bytes = 256 samples)
    block_size = 512
    frame_block_size = block_size * 2
    if len(audio) >= frame_block_size:
        import numpy as np
        num_blocks = len(audio) // frame_block_size
        usable_bytes = num_blocks * frame_block_size
        raw_arr = np.frombuffer(audio[:usable_bytes], dtype=np.uint8)
        raw_blocks = raw_arr.reshape(-1, 2, block_size)
        left = raw_blocks[:, 0, :].view(np.int16).reshape(-1)
        right = raw_blocks[:, 1, :].view(np.int16).reshape(-1)
        stereo = np.empty((len(left), 2), dtype=np.int16)
        stereo[:, 0] = left
        stereo[:, 1] = right
        audio = stereo.tobytes()

    return audio[: len(audio) // 4 * 4], packets, declared


def sshd_rate(data: bytes) -> int | None:
    """Sample rate declared by the SShd chunk of the 0xBD stream.

    Layout: ``SShd`` + u32 size (0x18) + u32 format (1 = LPCM) + u32 rate +
    u32 channels + u32 block size + two 0xFFFFFFFF.  Three films (A900/A913,
    A918, A919) really are 44.1 kHz; the rest are 48 kHz.
    """
    i = data.find(b"SShd")
    if i < 0 or i + 0x10 > len(data):
        return None
    rate = int.from_bytes(data[i + 0x0C : i + 0x10], "little")
    return rate if 8000 <= rate <= 96000 else None


def probe(path: Path) -> dict:
    proc = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries",
         "stream=codec_name,width,height,r_frame_rate,sample_aspect_ratio:format=duration,size",
         "-of", "json", str(path)],
        capture_output=True, text=True,
    )
    if proc.returncode != 0:
        return {}
    return json.loads(proc.stdout or "{}")


def extract_video(disc: Disc, inventory: dict) -> list[dict]:
    video_dir = OUT / "video"
    video_dir.mkdir(parents=True, exist_ok=True)
    jobs = [e for e in inventory["files"] if e["kind"] == "mpeg-ps"]
    print(f"[video] {len(jobs)} MPEG-PS resources")
    results: list[dict] = []
    for entry in jobs:
        path = entry["path"]
        data = disc.read(path)
        mpg = video_dir / f"{path.replace('/', '_')}.mpg"
        mpg.write_bytes(data)
        info = probe(mpg)
        duration = float(info.get("format", {}).get("duration", 0) or 0)
        audio, packets, declared = pes_audio(data)
        frames = len(audio) // 4
        rate = sshd_rate(data)
        rate_source = "SShd"
        if rate is None:
            rate = 48000
            rate_source = "duration-fit"
            if duration > 0 and frames:
                rate = min((32000, 44100, 48000), key=lambda r: abs(frames / r - duration))
        wav = video_dir / f"{path.replace('/', '_')}.wav"
        with wave.open(str(wav), "wb") as w:
            w.setnchannels(2)
            w.setsampwidth(2)
            w.setframerate(rate)
            w.writeframes(audio)
        mkv = video_dir / f"{path.replace('/', '_')}.mkv"
        if FORCE or not mkv.exists():
            # ``-aspect 4:3`` writes the display aspect into the container so
            # players that ignore the MPEG-2 sequence's 1:2 sample aspect still
            # show the 640x240 picture at the 640x480 shape the console uses.
            cmd = ["ffmpeg", "-v", "error", "-y", "-fflags", "+genpts",
                   "-i", str(mpg), "-i", str(wav),
                   "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy",
                   "-aspect", "4:3", "-c:a", "flac", str(mkv)]
            subprocess.run(cmd, check=True)
        wav.unlink()
        stream = (info.get("streams") or [{}])[0]
        results.append({
            "source": path,
            "lba": disc.files[path]["lba"],
            "source_size": disc.files[path]["size"],
            "source_sha256": disc.files[path]["sha256"],
            "mkv": str(mkv.relative_to(ROOT)).replace("\\", "/"),
            "mkv_sha256": sha256(mkv.read_bytes()),
            "duration": round(duration, 3),
            "width": stream.get("width"),
            "height": stream.get("height"),
            "display_aspect_ratio": "4:3",
            "frame_rate": stream.get("r_frame_rate"),
            "video_codec": stream.get("codec_name"),
            "audio_packets": packets,
            "audio_frames": frames,
            "audio_bytes": len(audio),
            "audio_declared_bytes": declared,
            "audio_rate": rate,
            "audio_rate_source": rate_source,
            "audio_seconds": round(frames / rate, 3) if rate else None,
        })
        print(f"  {path}  {duration:7.2f}s  audio {frames / rate:7.2f}s @ {rate}")
    return results


# ---------------------------------------------------------------------- audio


def write_vag(raw: bytes, rate: int, path: Path) -> None:
    header = bytearray(0x30)
    header[0:4] = b"VAGp"
    struct.pack_into(">I", header, 4, 0x20)
    struct.pack_into(">I", header, 0x0C, len(raw))
    struct.pack_into(">I", header, 0x10, rate)
    path.write_bytes(bytes(header) + raw)


def audio_source_offset(data: bytes) -> int:
    if data[:4] == b"\x00\x10\x00\x00":
        return 0x20
    if data[:16] == b"\0" * 16:
        return 16
    return 0x10


def extract_audio(disc: Disc, inventory: dict) -> list[dict]:
    audio_dir = OUT / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)
    jobs = [e for e in inventory["files"] if e["kind"] == "spu2-adpcm"]
    print(f"[audio] {len(jobs)} SPU2 ADPCM resources")
    results: list[dict] = []
    tmp = OUT / "tmp"
    tmp.mkdir(exist_ok=True)
    for entry in jobs:
        path = entry["path"]
        data = disc.read(path)
        start = audio_source_offset(data)
        raw = data[start:]
        rate = 48000
        vag = tmp / "in.vag"
        write_vag(raw, rate, vag)
        stem = path.replace("/", "_")
        flac = audio_dir / f"{stem}.flac"
        if FORCE or not flac.exists():
            subprocess.run(
                ["ffmpeg", "-v", "error", "-y", "-f", "vag", "-i", str(vag),
                 "-c:a", "flac", "-compression_level", "5", str(flac)],
                check=True,
            )
        seconds = (len(raw) // 16 * 28) / rate
        body = raw[: 1 << 20]
        nonzero = sum(1 for b in body if b) / max(1, len(body))
        results.append({
            "source": path,
            "lba": disc.files[path]["lba"],
            "source_size": disc.files[path]["size"],
            "source_sha256": disc.files[path]["sha256"],
            "codec": "SPU2 ADPCM",
            "header_bytes": start,
            "header_u32": [int.from_bytes(data[i : i + 4], "little") for i in (0, 4, 8, 12)],
            "assumed_rate": rate,
            "flac": str(flac.relative_to(ROOT)).replace("\\", "/"),
            "flac_sha256": sha256(flac.read_bytes()),
            "seconds": round(seconds, 2),
            "nonzero_byte_ratio_head": round(nonzero, 3),
            "likely_silent": nonzero < 0.05,
        })
    vag.unlink(missing_ok=True)
    print(f"[audio] wrote {len(results)} FLAC files")
    return results


# -------------------------------------------------------------------- specials


def extract_palette(disc: Disc) -> dict:
    """``A000/A000``: 512 bytes of raw RGBA8888, no header.

    128 colours laid out as 8x16; each row is a colour ramp and the alpha
    column steps 0x00,0x11,0x3d,0x5c,0x6a,0x80 (a fade table, not an image).
    """
    from PIL import Image

    raw = disc.read(PALETTE_PATH)
    if len(raw) % 4 or len(raw) != 128 * 4:
        raise ValueError(f"A000/A000 is {len(raw)} bytes, expected 128 RGBA entries")
    pal_dir = OUT / "palette"
    pal_dir.mkdir(parents=True, exist_ok=True)
    rgba = pal_dir / "A000_A000.rgba"
    png = pal_dir / "A000_A000.png"
    rgba.write_bytes(raw)
    img = Image.frombytes("RGBA", (8, 16), raw)
    img.save(png)
    return {
        "source": PALETTE_PATH,
        "lba": disc.files[PALETTE_PATH]["lba"],
        "source_size": disc.files[PALETTE_PATH]["size"],
        "source_sha256": disc.files[PALETTE_PATH]["sha256"],
        "format": "raw RGBA8888",
        "entries": len(raw) // 4,
        "width": 8,
        "height": 16,
        "rgba": str(rgba.relative_to(ROOT)).replace("\\", "/"),
        "rgba_sha256": sha256(raw),
        "png": str(png.relative_to(ROOT)).replace("\\", "/"),
        "png_sha256": sha256(png.read_bytes()),
    }


def container_chain(data: bytes) -> dict:
    """Walk the LZ block chain of ``A000/A003``.

    Header (8 u32): magic 0xA01D3225, 0x20000006, 0x1FC40, 122, 0x960,
    0x208, data_end, tail offset.  At 0x208 sits the start offset of a chain
    of 3-byte-BE-size + LZ blocks that runs exactly to ``data_end``.
    """
    if len(data) < 0x20:
        raise ValueError("A000/A003 too short for the 32-byte header")
    magic, tag, field08, count, count2, table_off, data_end, tail_off = struct.unpack_from("<IIIIIIII", data, 0)
    if magic != CONTAINER_MAGIC:
        raise ValueError(f"A000/A003 magic {magic:#x} != {CONTAINER_MAGIC:#x}")
    if not 0x20 <= table_off < data_end <= len(data):
        raise ValueError("A000/A003 header offsets out of range")
    offsets = [int.from_bytes(data[0x20 + i * 4 : 0x24 + i * 4], "little") for i in range(count)]
    if any(b <= a for a, b in zip(offsets, offsets[1:])):
        raise ValueError("A000/A003 offset table is not increasing")
    p = int.from_bytes(data[table_off : table_off + 4], "little")
    blocks = 0
    payload = bytearray()
    while p < data_end:
        if p + 3 > data_end:
            raise ValueError(f"A000/A003 truncated block header at {p:#x}")
        size = int.from_bytes(data[p : p + 3], "big")
        if not 16 <= size <= 4_000_000:
            raise ValueError(f"A000/A003 implausible block size {size} at {p:#x}")
        blob, end = formats.lz_decompress(data, p + 3, size)
        if end > data_end:
            raise ValueError(f"A000/A003 block at {p:#x} overruns data_end")
        payload += blob
        blocks += 1
        p = end
    if p != data_end:
        raise ValueError(f"A000/A003 chain ended at {p:#x}, expected {data_end:#x}")
    return {
        "magic": f"0x{magic:08X}",
        "magic_bytes": data[:4].hex(),
        "tag": f"0x{tag:08X}",
        "field_08": field08,
        "entry_count": count,
        "field_10": count2,
        "table_offset": table_off,
        "data_start": int.from_bytes(data[table_off : table_off + 4], "little"),
        "data_end": data_end,
        "tail_offset": tail_off,
        "offset_table": offsets,
        "blocks": blocks,
        "payload": bytes(payload),
    }


def extract_container(disc: Disc) -> dict:
    data = disc.read(CONTAINER_PATH)
    chain = container_chain(data)
    payload = chain.pop("payload")
    data_dir = OUT / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    out = data_dir / "A000_A003.payload.bin"
    out.write_bytes(payload)
    return {
        "source": CONTAINER_PATH,
        "lba": disc.files[CONTAINER_PATH]["lba"],
        "source_size": disc.files[CONTAINER_PATH]["size"],
        "source_sha256": disc.files[CONTAINER_PATH]["sha256"],
        "container": "custom engine data (magic 0xA01D3225)",
        "media_asset": False,
        **chain,
        "payload_path": str(out.relative_to(ROOT)).replace("\\", "/"),
        "payload_size": len(payload),
        "payload_sha256": sha256(payload),
    }


def extract_specials(disc: Disc, inventory: dict) -> dict:
    print("[specials] A000/A000 palette + A000/A003 container")
    palette = extract_palette(disc)
    container = extract_container(disc)
    print(f"  palette {palette['entries']} x RGBA -> {palette['png']}")
    print(f"  container {container['blocks']} LZ blocks -> {container['payload_size']:,} bytes")
    return {"palette": palette, "container": container}


# -------------------------------------------------------------------- inventory


def build_inventory(disc: Disc) -> dict:
    files = []
    kinds = Counter()
    for path, meta in sorted(disc.files.items()):
        if path in ("SYSTEM.CNF", "SLPM_652.55") or path.startswith("MODULES/"):
            continue
        data = disc.read(path)
        kind, info = classify(data)
        kinds[kind] += 1
        entry = {
            "path": path,
            "lba": meta["lba"],
            "size": meta["size"],
            "sha256": meta["sha256"],
            "kind": kind,
            **info,
        }
        if kind == "tim2-lz":
            blocks, layout = collect_lz_blocks(data)
            entry["blocks"] = len(blocks)
            entry["layout"] = layout
            if blocks:
                entry["decompressed_bytes"] = sum(len(b.blob) for b in blocks)
        if kind in ("mpeg-ps", "tim2-lz", "tim2-table", "tim2-raw", "unknown"):
            mpeg = data.find(b"\x00\x00\x01\xba")
            if mpeg > 0 and (kind != "mpeg-ps"):
                entry["embedded_mpeg_offset"] = mpeg
        files.append(entry)
    return {
        "iso": str(ISO.relative_to(ROOT)).replace("\\", "/"),
        "iso_sha256": disc.iso_sha256,
        "file_count": len(files),
        "kinds": dict(kinds),
        "files": files,
    }


# ------------------------------------------------------------------- manifest


def load_manifest() -> dict:
    if MANIFEST.exists():
        return json.loads(MANIFEST.read_text(encoding="utf-8"))
    return {"iso": None, "images": [], "videos": [], "audio": []}


def save_manifest(m: dict) -> None:
    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    MANIFEST.write_text(json.dumps(m, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("command", choices=["inventory", "images", "video", "audio", "specials", "all"])
    ap.add_argument("--force", action="store_true", help="re-extract even if outputs exist")
    args = ap.parse_args(argv)
    global FORCE
    FORCE = args.force

    OUT.mkdir(parents=True, exist_ok=True)
    disc = Disc()
    inv_path = OUT / "inventory.json"
    if inv_path.exists():
        inventory = json.loads(inv_path.read_text(encoding="utf-8"))
    else:
        inventory = build_inventory(disc)
        inv_path.write_text(json.dumps(inventory, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    if args.command in ("inventory", "all"):
        inventory = build_inventory(disc)
        inv_path.write_text(json.dumps(inventory, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        print(json.dumps(inventory["kinds"], indent=1))

    manifest = load_manifest()
    manifest["iso"] = str(ISO.relative_to(ROOT)).replace("\\", "/")
    manifest["iso_sha256"] = disc.iso_sha256
    manifest["inventory"] = str(inv_path.relative_to(ROOT)).replace("\\", "/")

    if args.command in ("images", "all"):
        manifest["images"] = extract_images(disc, inventory)
    if args.command in ("video", "all"):
        manifest["videos"] = extract_video(disc, inventory)
    if args.command in ("audio", "all"):
        manifest["audio"] = extract_audio(disc, inventory)
    if args.command in ("specials", "all"):
        manifest["specials"] = extract_specials(disc, inventory)
    save_manifest(manifest)
    disc.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
