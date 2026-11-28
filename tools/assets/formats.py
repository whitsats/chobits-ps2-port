"""Parsers for the container formats found on the Chobits (SLPM-65255) disc.

Everything here is derived from bytes on the user's own disc plus public format
documentation; no extracted asset is embedded.  See docs/assets-pipeline.md for
provenance and for the parts that are still hypotheses.

Formats
-------
* ``lz``      - the game's own LZ77 variant (first bit 0: literal run, first bit
                1: 16-bit back reference).  Each stream is prefixed with a
                3-byte big-endian decompressed size.  Multi-stream files zero-pad
                every stream to the next 0x800-byte boundary.
* ``TIM2``    - Sony PS2 texture container (OpenKH layout).
* ``IECS``    - chunked sound container ("Vers"/"Head"/"Vagi"/"Setb"/"Sequ"...).
* ``SPU2``    - PS2 SPU-ADPCM, 16-byte blocks: 2 header bytes + 14 bytes (28
                samples).  Used for the voice/sound-effect streams.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass, field
from typing import Iterator

LZ_ALIGNMENT = 0x800
MAX_STREAM = 64 * 1024 * 1024


class FormatError(ValueError):
    pass


# --------------------------------------------------------------------------- LZ


def lz_decompress(data: bytes, offset: int = 0, size: int | None = None) -> tuple[bytes, int]:
    """Decompress one stream that starts at ``offset``.

    ``size`` is the expected output size (the 3-byte prefix).  Returns the
    output and the offset just past the compressed bytes.
    """
    out = bytearray()
    p = offset
    n = len(data)
    while (size is None or len(out) < size) and p < n:
        b = data[p]
        if b < 0x80:
            count = b + 1
            if p + 1 + count > n:
                raise FormatError("truncated literal run")
            out += data[p + 1 : p + 1 + count]
            p += 1 + count
        else:
            if p + 1 >= n:
                raise FormatError("truncated back reference")
            v = (b << 8) | data[p + 1]
            length = ((v >> 10) & 0x1F) + 3
            distance = (v & 0x3FF) + 1
            if distance > len(out):
                raise FormatError(f"back reference before start ({distance} > {len(out)})")
            for _ in range(length):
                out.append(out[-distance])
            p += 2
    if size is not None and len(out) < size:
        raise FormatError(f"short stream ({len(out)} < {size})")
    if size is not None:
        del out[size:]
    return bytes(out), p


@dataclass
class LzBlock:
    offset: int
    compressed_size: int
    declared_size: int
    data: bytes


def lz_blocks(data: bytes) -> list[LzBlock]:
    """Split a compressed resource into its 3-byte-prefixed LZ streams."""
    blocks: list[LzBlock] = []
    p = 0
    n = len(data)
    while p + 3 <= n:
        declared = int.from_bytes(data[p : p + 3], "big")
        if declared == 0 or declared > MAX_STREAM:
            break
        payload, end = lz_decompress(data, p + 3, declared)
        blocks.append(LzBlock(p, end - p - 3, declared, payload))
        # Streams in multi-stream files are zero-padded to the next 0x800 boundary.
        aligned = (end + LZ_ALIGNMENT - 1) // LZ_ALIGNMENT * LZ_ALIGNMENT
        if aligned > end and aligned <= n and data[end:aligned].strip(b"\0") == b"":
            p = aligned
        else:
            p = end
    return blocks


def looks_like_lz_stream(data: bytes, offset: int = 0) -> bool:
    if offset + 3 > len(data):
        return False
    declared = int.from_bytes(data[offset : offset + 3], "big")
    if not 16 <= declared <= MAX_STREAM:
        return False
    try:
        out, _ = lz_decompress(data, offset + 3, declared)
    except FormatError:
        return False
    return out[:4] == b"TIM2"


# ------------------------------------------------------------------------- TIM2

TIM2_FORMATS = {
    0: "PSMCT32",
    1: "PSMCT24",
    2: "PSMCT16",
    10: "PSMCT16S",
    19: "PSMT8",
    20: "PSMT4",
    27: "PSMT8H",
    26: "PSMT4HL",
    44: "PSMT4HH",
}

TIM2_COLOR_TYPES = {
    0: "undefined",
    1: "RGBA16",
    2: "RGB24",
    3: "RGBA32",
    4: "indexed4",
    5: "indexed8",
}


@dataclass
class Tim2Picture:
    index: int
    offset: int
    total_size: int
    clut_size: int
    image_size: int
    header_size: int
    clut_colors: int
    mipmaps: int
    clut_type: int
    image_type: int
    width: int
    height: int
    tex0: int
    data: bytes = field(repr=False)

    @property
    def pixel_format(self) -> str:
        psm = (self.tex0 >> 20) & 0x3F
        return TIM2_FORMATS.get(psm, f"PSM{psm}")

    def summary(self) -> dict:
        return {
            "index": self.index,
            "offset": self.offset,
            "total_size": self.total_size,
            "clut_size": self.clut_size,
            "image_size": self.image_size,
            "header_size": self.header_size,
            "clut_colors": self.clut_colors,
            "mipmaps": self.mipmaps,
            "clut_type": TIM2_COLOR_TYPES.get(self.clut_type, self.clut_type),
            "image_type": TIM2_COLOR_TYPES.get(self.image_type, self.image_type),
            "width": self.width,
            "height": self.height,
            "pixel_format": self.pixel_format,
        }


@dataclass
class Tim2File:
    version: int
    format_id: int
    picture_count: int
    pictures: list[Tim2Picture]
    data: bytes = field(repr=False)

    def summary(self) -> dict:
        return {
            "version": self.version,
            "format_id": self.format_id,
            "picture_count": self.picture_count,
            "pictures": [p.summary() for p in self.pictures],
        }


def parse_tim2(data: bytes) -> Tim2File:
    if len(data) < 0x30 or data[:4] != b"TIM2":
        raise FormatError("not a TIM2 file")
    version, format_id, count = struct.unpack_from("<BBH", data, 4)
    if not 1 <= count <= 64:
        raise FormatError(f"implausible TIM2 picture count {count}")
    pictures: list[Tim2Picture] = []
    p = 0x10
    for i in range(count):
        if p + 0x30 > len(data):
            raise FormatError("truncated TIM2 picture header")
        total, clut, image, header_size, colors = struct.unpack_from("<IIIHH", data, p)
        mipmaps = data[p + 0x11]
        clut_type = data[p + 0x12]
        image_type = data[p + 0x13]
        width, height = struct.unpack_from("<HH", data, p + 0x14)
        tex0 = struct.unpack_from("<Q", data, p + 0x18)[0]
        if total < 0x30 or p + total > len(data):
            raise FormatError(f"picture {i} total size {total} exceeds data")
        pictures.append(
            Tim2Picture(
                index=i,
                offset=p,
                total_size=total,
                clut_size=clut,
                image_size=image,
                header_size=header_size,
                clut_colors=colors,
                mipmaps=mipmaps,
                clut_type=clut_type,
                image_type=image_type,
                width=width,
                height=height,
                tex0=tex0,
                data=data[p : p + total],
            )
        )
        p += total
    return Tim2File(version, format_id, count, pictures, data)


def split_tim2(data: bytes) -> list[tuple[bytes, Tim2Picture]]:
    """Return one standalone single-picture TIM2 per picture."""
    parsed = parse_tim2(data)
    header = bytearray(data[:0x10])
    struct.pack_into("<H", header, 6, 1)
    out = []
    for pic in parsed.pictures:
        blob = bytes(header) + pic.data
        out.append((blob, pic))
    return out


# ------------------------------------------------------------------------- IECS


@dataclass
class IecsChunk:
    chunk_id: str
    size: int
    offset: int
    data: bytes = field(repr=False)


def parse_iecs(data: bytes) -> list[IecsChunk]:
    """Walk the IECS chunk list.  ``size`` includes the 12-byte chunk header."""
    chunks: list[IecsChunk] = []
    p = 0
    n = len(data)
    while p + 12 <= n and data[p : p + 4] == b"IECS":
        chunk_id = data[p + 4 : p + 8].decode("latin-1")
        size = int.from_bytes(data[p + 8 : p + 12], "little")
        if size < 12 or p + size > n:
            break
        chunks.append(IecsChunk(chunk_id, size, p, data[p : p + size]))
        p += size
    if not chunks:
        raise FormatError("not an IECS file")
    return chunks


# --------------------------------------------------------------------- SPU2 ADPCM

_SPU2_COEFS = ((0, 0), (60, 0), (115, -52), (98, -55), (122, -60))


def spu2_decode(data: bytes, start: int = 0, sample_limit: int | None = None) -> bytes:
    """Decode PS2 SPU-ADPCM to signed 16-bit little-endian mono samples."""
    out = bytearray()
    hist1 = hist2 = 0
    p = start
    n = len(data)
    produced = 0
    while p + 16 <= n:
        block = data[p : p + 16]
        shift = block[0] & 0x0F
        filt = block[0] >> 4
        if filt > 4:
            filt = 0
        c0, c1 = _SPU2_COEFS[filt]
        for byte in block[2:16]:
            for nib in (byte & 0x0F, byte >> 4):
                s = (nib << 12) >> shift
                if s & 0x8000:
                    s -= 0x10000
                s = s + ((hist1 * c0 + hist2 * c1) >> 6)
                s = max(-32768, min(32767, s))
                hist2, hist1 = hist1, s
                out += struct.pack("<h", s)
                produced += 1
        p += 16
        if sample_limit and produced >= sample_limit:
            break
    return bytes(out)


def spu2_rms(samples: bytes) -> tuple[float, int]:
    import array

    a = array.array("h")
    a.frombytes(samples[: len(samples) // 2 * 2])
    if not a:
        return 0.0, 0
    peak = max(max(a), -min(a))
    rms = (sum(x * x for x in a) / len(a)) ** 0.5
    return rms, peak


def iter_spu2_blocks(data: bytes, start: int = 0) -> Iterator[int]:
    for p in range(start, len(data) - 15, 16):
        yield p
