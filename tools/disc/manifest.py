"""Inventory a Chobits DVD and optionally materialize its ISO data track."""

import argparse
import binascii
from dataclasses import asdict, dataclass
import hashlib
import json
from pathlib import Path
import struct
import tempfile


SECTOR_SIZE = 2048
CHUNK_SIZE = 8 * 1024 * 1024


@dataclass(frozen=True)
class DiscFile:
    path: str
    lba: int
    size: int


def read_at(image, offset, size):
    image.seek(offset)
    data = image.read(size)
    if len(data) != size:
        raise ValueError(f"Unexpected end of image at {offset:#x} ({size} bytes)")
    return data


def dual_endian(data, offset, size):
    little = int.from_bytes(data[offset:offset + size], "little")
    big = int.from_bytes(data[offset + size:offset + 2 * size], "big")
    if little != big:
        raise ValueError(f"ISO 9660 byte orders disagree at record offset {offset:#x}")
    return little


def directory_entry(record, sector_count):
    lba = dual_endian(record, 2, 4)
    size = dual_endian(record, 10, 4)
    # The extended attribute area precedes the file data.
    lba += record[1]
    if lba * SECTOR_SIZE + size > sector_count * SECTOR_SIZE:
        raise ValueError(f"ISO 9660 extent escapes the data track: LBA {lba}, size {size}")
    return lba, size, record[25]


def list_iso_files(image, descriptor, sector_count):
    root_size = descriptor[156]
    if root_size < 34:
        raise ValueError("ISO 9660 primary descriptor has an invalid root record")
    root_lba, root_bytes, _ = directory_entry(descriptor[156:156 + root_size], sector_count)
    folders = [("", root_lba, root_bytes)]
    visited = set()
    files = []
    while folders:
        prefix, lba, size = folders.pop()
        if (lba, size) in visited:
            raise ValueError(f"Repeated ISO directory extent: {prefix!r}")
        visited.add((lba, size))
        listing = read_at(image, lba * SECTOR_SIZE, size)
        offset = 0
        while offset < len(listing):
            length = listing[offset]
            if length == 0:
                offset = (offset // SECTOR_SIZE + 1) * SECTOR_SIZE
                continue
            record = listing[offset:offset + length]
            offset += length
            if len(record) != length or length < 34 or 33 + record[32] > length:
                raise ValueError(f"Invalid ISO directory record under {prefix!r}")
            identifier = record[33:33 + record[32]]
            if identifier in (b"\x00", b"\x01"):
                continue
            name = identifier.decode("ascii").split(";", 1)[0].rstrip(".")
            entry_lba, entry_size, flags = directory_entry(record, sector_count)
            path = f"{prefix}/{name}" if prefix else name
            if flags & 0x80 or record[26] or record[27]:
                raise ValueError(f"Multi-extent or interleaved ISO file: {path}")
            if flags & 2:
                folders.append((path, entry_lba, entry_size))
            else:
                files.append(DiscFile(path, entry_lba, entry_size))
    if len({entry.path for entry in files}) != len(files):
        raise ValueError("Duplicate normalized ISO paths")
    return sorted(files, key=lambda entry: entry.path)


def inspect_udf_anchors(image, sector_count):
    recognition = []
    for lba in range(16, min(80, sector_count)):
        identifier = read_at(image, lba * SECTOR_SIZE + 1, 5)
        if identifier in (b"BEA01", b"NSR02", b"NSR03", b"TEA01"):
            recognition.append({"lba": lba, "id": identifier.decode("ascii")})
    anchors = []
    if any(record["id"] in ("NSR02", "NSR03") for record in recognition):
        for lba in sorted({256, sector_count - 257, sector_count - 1}):
            if not 0 <= lba < sector_count:
                continue
            block = read_at(image, lba * SECTOR_SIZE, SECTOR_SIZE)
            tag, _, checksum, _, _, crc, length, location = struct.unpack_from("<HHBBHHHI", block)
            if tag != 2 or location != lba:
                continue
            if not 16 <= length <= SECTOR_SIZE - 16:
                raise ValueError(f"Invalid UDF anchor descriptor length at LBA {lba}")
            if (sum(block[:4] + block[5:16]) & 0xFF) != checksum:
                raise ValueError(f"Invalid UDF anchor checksum at LBA {lba}")
            if binascii.crc_hqx(block[16:16 + length], 0) != crc:
                raise ValueError(f"Invalid UDF anchor CRC at LBA {lba}")
            main_size, main_lba, reserve_size, reserve_lba = struct.unpack_from("<4I", block, 16)
            anchors.append({
                "lba": lba,
                "main_sequence": {"lba": main_lba, "bytes": main_size},
                "reserve_sequence": {"lba": reserve_lba, "bytes": reserve_size},
            })
        if not anchors:
            raise ValueError("UDF recognition sequence exists without a valid anchor")
    return {"recognition": recognition, "anchors": anchors}


def sha256_extent(image, offset, size):
    digest = hashlib.sha256()
    image.seek(offset)
    while size:
        chunk = image.read(min(size, CHUNK_SIZE))
        if not chunk:
            raise ValueError("Unexpected end of image while hashing a file")
        digest.update(chunk)
        size -= len(chunk)
    return digest.hexdigest()


def hash_and_copy_track(image, track_size, footer, output):
    track_sha1 = hashlib.sha1()
    track_sha256 = hashlib.sha256()
    image.seek(0)
    remaining = track_size
    while remaining:
        chunk = image.read(min(remaining, CHUNK_SIZE))
        if not chunk:
            raise ValueError("Unexpected end of image while copying the data track")
        if output:
            output.write(chunk)
        track_sha1.update(chunk)
        track_sha256.update(chunk)
        remaining -= len(chunk)
    source_sha1 = track_sha1.copy()
    source_sha1.update(footer)
    return source_sha1.hexdigest(), track_sha1.hexdigest(), track_sha256.hexdigest()


def verify_track(path, track_size, digest):
    with path.open("rb") as track:
        if path.stat().st_size != track_size or sha256_extent(track, 0, track_size) != digest:
            raise ValueError(f"Working ISO does not match the source data track: {path}")


def inspect(image_path, working_iso):
    if working_iso and image_path.resolve() == working_iso.resolve():
        raise ValueError("Choose a separate output path for the working ISO")
    with image_path.open("rb") as image:
        image_size = image.seek(0, 2)
        primary = read_at(image, 16 * SECTOR_SIZE, SECTOR_SIZE)
        if primary[:7] != b"\x01CD001\x01" or dual_endian(primary, 128, 2) != SECTOR_SIZE:
            raise ValueError("Expected a 2048-byte ISO 9660 primary descriptor at LBA 16")
        sector_count = dual_endian(primary, 80, 4)
        track_size = sector_count * SECTOR_SIZE
        if not 17 * SECTOR_SIZE <= track_size <= image_size:
            raise ValueError("Primary volume size escapes the source image")
        footer_size = image_size - track_size
        footer = b""
        if footer_size:
            trailer = read_at(image, image_size - 12, 12)
            if trailer[:4] != b"NER5" or int.from_bytes(trailer[4:], "big") != track_size:
                raise ValueError("Trailing data is not a Nero v2 footer at the ISO track boundary")
            footer = read_at(image, track_size, footer_size)

        files = list_iso_files(image, primary, sector_count)
        udf = inspect_udf_anchors(image, sector_count)
        inventory = [
            {**asdict(entry), "sha256": sha256_extent(image, entry.lba * SECTOR_SIZE, entry.size)}
            for entry in files
        ]
        system = next(entry for entry in files if entry.path == "SYSTEM.CNF")
        system_cnf = read_at(image, system.lba * SECTOR_SIZE, system.size).decode("ascii")

        if working_iso and not working_iso.exists():
            working_iso.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(dir=working_iso.parent, prefix="track-") as folder:
                staged = Path(folder) / "track.iso"
                with staged.open("wb") as output:
                    hashes = hash_and_copy_track(image, track_size, footer, output)
                verify_track(staged, track_size, hashes[2])
                if working_iso.exists():
                    verify_track(working_iso, track_size, hashes[2])
                else:
                    staged.rename(working_iso)
        else:
            hashes = hash_and_copy_track(image, track_size, footer, None)
            if working_iso:
                verify_track(working_iso, track_size, hashes[2])

    source_sha1, track_sha1, track_sha256 = hashes
    return {
        "source": {
            "filename": image_path.name,
            "bytes": image_size,
            "sha1": source_sha1,
            "nrg_footer_bytes": footer_size,
        },
        "data_track": {
            "bytes": track_size,
            "sectors": sector_count,
            "sector_bytes": SECTOR_SIZE,
            "sha1": track_sha1,
            "sha256": track_sha256,
        },
        "system_cnf": system_cnf.splitlines(),
        "iso9660": {"file_count": len(inventory), "files": inventory},
        "udf": udf,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("--working-iso", type=Path, help="Write and verify an unmodified data track")
    parser.add_argument("--manifest", required=True, type=Path)
    args = parser.parse_args()
    outputs = [path.resolve() for path in (args.working_iso, args.manifest) if path]
    if args.image.resolve() in outputs or len(outputs) != len(set(outputs)):
        parser.error("Source image, working ISO and manifest must have distinct paths")
    try:
        result = inspect(args.image, args.working_iso)
    except (OSError, ValueError, StopIteration) as error:
        parser.exit(1, f"Disc inventory failed: {error}\n")
    args.manifest.parent.mkdir(parents=True, exist_ok=True)
    with args.manifest.open("w", encoding="utf-8", newline="\n") as destination:
        json.dump(result, destination, ensure_ascii=False, indent=2)
        destination.write("\n")
    print(f"Indexed {result['iso9660']['file_count']} files.")
    print(f"ISO SHA-1: {result['data_track']['sha1']}")


if __name__ == "__main__":
    main()
