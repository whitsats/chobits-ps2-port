"""Read the PS2 ELF (`SLPM_652.55`) out of the Japanese ISO.

The disc manifest lists every ISO 9660 file with its LBA and SHA-256, so the
ELF is pulled straight from the image and verified instead of keeping a copy
on disk.  Only the pieces the port needs are implemented: section lookup and
address/file-offset translation.
"""

from __future__ import annotations

import hashlib
import json
import struct
from dataclasses import dataclass
from pathlib import Path

SECTOR_SIZE = 2048
ELF_PATH = "SLPM_652.55"


@dataclass(frozen=True)
class Section:
    name: str
    addr: int
    offset: int
    size: int
    etype: int


@dataclass(frozen=True)
class ElfImage:
    data: bytes
    sections: tuple[Section, ...]

    def vaddr_to_offset(self, vaddr: int) -> int:
        for section in self.sections:
            if section.etype == 8:  # SHT_NOBITS has no file bytes
                continue
            if section.addr <= vaddr < section.addr + section.size:
                return section.offset + (vaddr - section.addr)
        raise KeyError(f"vaddr {vaddr:#x} is outside every loaded section")

    def offset_to_vaddr(self, offset: int) -> int:
        for section in self.sections:
            if section.etype == 8:
                continue
            if section.offset <= offset < section.offset + section.size:
                return section.addr + (offset - section.offset)
        raise KeyError(f"offset {offset:#x} is outside every loaded section")

    def read(self, vaddr: int, size: int) -> bytes:
        start = self.vaddr_to_offset(vaddr)
        return self.data[start:start + size]

    def u32(self, vaddr: int) -> int:
        return struct.unpack_from("<I", self.data, self.vaddr_to_offset(vaddr))[0]

    def u16(self, vaddr: int) -> int:
        return struct.unpack_from("<H", self.data, self.vaddr_to_offset(vaddr))[0]

    def s16(self, vaddr: int) -> int:
        return struct.unpack_from("<h", self.data, self.vaddr_to_offset(vaddr))[0]

    def u32_table(self, vaddr: int, count: int) -> list[int]:
        start = self.vaddr_to_offset(vaddr)
        return list(struct.unpack_from(f"<{count}I", self.data, start))


def load_elf(image_path: Path, manifest_path: Path) -> ElfImage:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    entry = next(
        item for item in manifest["iso9660"]["files"] if item["path"] == ELF_PATH
    )
    with image_path.open("rb") as image:
        image.seek(entry["lba"] * SECTOR_SIZE)
        data = image.read(entry["size"])
    if hashlib.sha256(data).hexdigest() != entry["sha256"]:
        raise ValueError("ELF on the ISO does not match the disc manifest")
    if not data.startswith(b"\x7fELF"):
        raise ValueError("The manifest entry is not an ELF file")

    shoff = struct.unpack_from("<I", data, 0x20)[0]
    shentsize, shnum, shstrndx = struct.unpack_from("<HHH", data, 0x2E)
    raw = []
    for index in range(shnum):
        base = shoff + index * shentsize
        fields = struct.unpack_from("<IIIIIIIIII", data, base)
        raw.append(dict(zip(
            ("name_off", "type", "flags", "addr", "offset", "size",
             "link", "info", "align", "entsize"), fields,
        )))
    strings = raw[shstrndx]
    names = data[strings["offset"]:strings["offset"] + strings["size"]]
    sections = []
    for item in raw:
        end = names.index(b"\0", item["name_off"])
        sections.append(Section(
            name=names[item["name_off"]:end].decode("latin-1"),
            addr=item["addr"],
            offset=item["offset"],
            size=item["size"],
            etype=item["type"],
        ))
    return ElfImage(data=data, sections=tuple(sections))


def disc_image(root: Path) -> tuple[Path, Path]:
    """Default ISO and manifest locations for the working tree."""
    return root / "local/disc/SLPM-65255-JP.iso", root / "local/disc/manifest.json"
