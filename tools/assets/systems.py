"""Map the disc's asset groups and ELF subsystems.

    python -B -m tools.assets.systems

Writes:
  local/analysis/asset-map.json   - per resource group: kinds, counts, bytes,
                                    and the bank -> sample/sequence cross
                                    references found in the IECS "Head" chunk.
  local/analysis/elf-systems.json - ELF symbols of the gameplay subsystems
                                    (scenario, weekly, slot, param, item,
                                    album, save, sound, movie) with addresses.

This is deliberately read-only analysis of the user's own disc.
"""

from __future__ import annotations

import json
import struct
from collections import Counter, defaultdict
from pathlib import Path

from . import formats
from .extract import ISO, OUT, Disc

ROOT = Path(__file__).resolve().parents[2]
ANALYSIS = ROOT / "local/analysis"

KEYWORDS = {
    "scenario": ("scenario", "scen_", "event", "script"),
    "weekly": ("weekly", "week_", "schedule"),
    "slot": ("slot", "bonus", "rand"),
    "stats": ("param", "status", "condition", "love", "intel"),
    "items": ("item", "shop", "money", "buy", "sell"),
    "album": ("album", "cg_", "gallery", "replay", "movie"),
    "save": ("save", "memcard", "mc_", "savedata"),
    "sound": ("snd", "sound", "se_", "bgm", "voice", "vag", "sshd"),
}


def parse_elf(data: bytes) -> tuple[list[dict], list[dict]]:
    shoff = struct.unpack_from("<I", data, 0x20)[0]
    shentsize, shnum, shstrndx = struct.unpack_from("<HHH", data, 0x2E)
    secs = []
    for i in range(shnum):
        o = shoff + i * shentsize
        name, typ, flags, addr, offset, size, link, info, align, entsize = struct.unpack_from(
            "<IIIIIIIIII", data, o
        )
        secs.append(dict(name_off=name, type=typ, addr=addr, offset=offset, size=size,
                         link=link, entsize=entsize))
    shstr = secs[shstrndx]
    names = data[shstr["offset"] : shstr["offset"] + shstr["size"]]

    def cstr(blob: bytes, off: int) -> str:
        end = blob.find(b"\0", off)
        return blob[off:end].decode("utf-8", "replace")

    for s in secs:
        s["name"] = cstr(names, s["name_off"])
    symsec = next(s for s in secs if s["name"] == ".symtab")
    strsec = secs[symsec["link"]]
    strtab = data[strsec["offset"] : strsec["offset"] + strsec["size"]]
    syms = []
    for i in range(symsec["size"] // 16):
        o = symsec["offset"] + i * 16
        nm, val, sz, info, other, shndx = struct.unpack_from("<IIIBBH", data, o)
        syms.append({"name": cstr(strtab, nm) if nm else "", "value": val, "size": sz,
                     "type": info & 0xF, "shndx": shndx})
    return secs, syms


def elf_systems(disc: Disc) -> dict:
    data = disc.read("SLPM_652.55")
    secs, syms = parse_elf(data)
    groups: dict[str, list[dict]] = defaultdict(list)
    for sym in syms:
        if not sym["name"] or sym["shndx"] in (0, 0xFFF1):
            continue
        name = sym["name"]
        if name.startswith(("sce", "RFU", "_sce", "iSet", "iGet", "iRefer", "Refer",
                            "Set", "Get", "_Load", "_close")):
            continue
        lname = name.lower()
        for group, words in KEYWORDS.items():
            if any(w in lname for w in words):
                groups[group].append({
                    "name": sym["name"],
                    "address": f"0x{sym['value']:08x}",
                    "size": sym["size"],
                    "type": "func" if sym["type"] == 2 else "object" if sym["type"] == 1 else sym["type"],
                })
                break
    for g in groups.values():
        g.sort(key=lambda s: (s["address"], s["name"]))
    return {
        "elf": "SLPM_652.55",
        "elf_sha256": disc.files["SLPM_652.55"]["sha256"],
        "symbol_count": len([s for s in syms if s["name"]]),
        "groups": {k: v for k, v in sorted(groups.items())},
    }


def asset_map(disc: Disc) -> dict:
    inventory = json.loads((OUT / "inventory.json").read_text(encoding="utf-8"))
    by_group: dict[str, dict] = {}
    for entry in inventory["files"]:
        group = entry["path"].split("/")[0]
        slot = by_group.setdefault(group, {"files": 0, "bytes": 0, "kinds": Counter()})
        slot["files"] += 1
        slot["bytes"] += entry["size"]
        slot["kinds"][entry["kind"]] += 1
    for g in by_group.values():
        g["kinds"] = dict(g["kinds"])

    # IECS banks: the "Head" chunk carries sizes of the companion files.
    files = {e["path"]: e for e in inventory["files"]}
    size_index: dict[int, list[str]] = defaultdict(list)
    for path, meta in files.items():
        size_index[meta["size"]].append(path)
    for cands in size_index.values():
        cands.sort(key=lambda p: files[p]["lba"])
    banks = []
    for path, meta in sorted(files.items()):
        if meta["kind"] != "iecs-sound":
            continue
        data = disc.read(path)
        chunks = formats.parse_iecs(data)
        ids = [c.chunk_id for c in chunks]
        if "daeH" not in ids:
            continue
        head = next(c for c in chunks if c.chunk_id == "daeH")
        body = head.data[12:]
        sizes = [int.from_bytes(body[i : i + 4], "little") for i in range(0, min(len(body), 32), 4)]
        refs = []
        bank_lba = meta["lba"]
        for size in sizes:
            if not 1024 <= size <= 100_000_000:
                continue
            cands = [c for c in size_index.get(size, []) if c != path]
            if not cands:
                continue
            following = [c for c in cands if files[c]["lba"] > bank_lba]
            pick = following[0] if following else cands[-1]
            refs.append({"bytes": size, "path": pick})
        banks.append({
            "bank": path,
            "chunks": ids,
            "head_sizes": sizes,
            "companions": refs,
        })
    return {
        "groups": by_group,
        "iecs_banks": banks,
        "iecs_sequences": sorted(
            p for p, m in files.items() if m["kind"] == "iecs-sound" and "uqeS" in m.get("chunks", [])
        ),
    }


def main() -> int:
    ANALYSIS.mkdir(parents=True, exist_ok=True)
    disc = Disc()
    systems = elf_systems(disc)
    amap = asset_map(disc)
    disc.close()
    (ANALYSIS / "elf-systems.json").write_text(
        json.dumps(systems, indent=1, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    (ANALYSIS / "asset-map.json").write_text(
        json.dumps(amap, indent=1, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(f"symbols {systems['symbol_count']}")
    for group, syms in systems["groups"].items():
        print(f"  {group:9s} {len(syms):4d} symbols")
    print("asset groups:")
    for group, info in sorted(amap["groups"].items(), key=lambda kv: -kv[1]["bytes"]):
        print(f"  {group}  {info['files']:3d} files  {info['bytes'] / 1e6:8.1f} MB  {info['kinds']}")
    print(f"IECS banks with companions: {sum(1 for b in amap['iecs_banks'] if b['companions'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
