"""Extract verified native PS2 (SLPM_65255) UI atlases, room Chi poses, and map art.

Reads packed TIM2 resources and the ``A000/A003`` AD2 animation container
directly from the user's PS2 disc image (matching ``formats.lz_decompress`` and
the GS TEX0 / CLUT word tables from the game ELF) plus existing upscaled PNG
portraits/panoramas in ``local/assets/png-hd``, staging crisp RGBA assets into
``port/webgal/game/ui/``.
"""

from __future__ import annotations

import json
import struct
from pathlib import Path
from typing import Any

from PIL import Image

from tools.assets import formats
from tools.port.elf import ElfImage, load_elf

FACE_EFFECT_OBJ_VA = 0x002CC610
FACE_EF_DATA_VA = 0x002CCCF0
FACE_EFFECT_COUNT = 19

# Full-width (x2 display height) PS2 crop specs:
# (filename, tim2_index_in_pack, palette_index, u, v, w, h)
A001_CROPS: tuple[tuple[str, int, int, int, int, int, int], ...] = (
    # Top 8-icon menu in exact PS2 ELF order (str_pull_down_menu: 901..907, 900)
    ("icon_0.png", 2, 48, 0, 366, 48, 24),
    ("icon_1.png", 2, 50, 96, 438, 48, 24),
    ("icon_2.png", 2, 49, 48, 390, 48, 24),
    ("icon_3.png", 2, 51, 0, 462, 48, 24),
    ("icon_4.png", 2, 52, 288, 462, 48, 24),
    ("icon_5.png", 2, 55, 96, 534, 48, 24),
    ("icon_6.png", 2, 54, 192, 486, 48, 24),
    ("icon_7.png", 2, 53, 48, 486, 48, 24),
    ("icon_back_0.png", 2, 60, 0, 90, 48, 24),
    ("icon_back_1.png", 2, 60, 48, 90, 48, 24),
    # HUD widgets: piggy bank, pill tracks, morning/evening/night weather
    ("piggy.png", 2, 20, 120, 116, 41, 15),
    ("piggy_plate.png", 2, 0, 0, 119, 116, 14),
    ("date_pill.png", 1, 1, 3, 38, 205, 11),
    ("money_pill.png", 1, 1, 3, 54, 205, 11),
    ("weather_0.png", 1, 0, 7, 7, 66, 22),
    ("weather_1.png", 1, 0, 82, 1, 76, 33),
    ("weather_2.png", 1, 0, 162, 3, 76, 29),
    # Cursors & wing frames
    ("cursor_orb.png", 1, 3, 16, 216, 48, 24),
    ("cursor_heart.png", 2, 20, 100, 606, 32, 16),
    ("cursor_star.png", 2, 20, 256, 134, 32, 16),
    ("cursor_chibi.png", 2, 20, 100, 622, 32, 16),
    ("wait_icon.png", 2, 14, 100, 582, 36, 24),
    ("wing_panel_blue.png", 1, 3, 240, 0, 126, 62),
    ("wing_panel_pink.png", 1, 2, 240, 0, 126, 62),
    # Weekly schedule & slot cards
    ("weekly_header.png", 2, 11, 52, 72, 176, 14),
    ("weekly_chi_badge.png", 1, 6, 368, 0, 40, 22),
    ("weekly_end_cell.png", 2, 18, 160, 218, 60, 22),
    ("wday_0.png", 2, 1, 0, 34, 48, 10),
    ("wday_1.png", 2, 1, 48, 34, 48, 10),
    ("wday_2.png", 2, 1, 96, 34, 48, 10),
    ("wday_3.png", 2, 1, 144, 34, 48, 10),
    ("wday_4.png", 2, 1, 192, 34, 48, 10),
    ("wday_5.png", 2, 1, 240, 34, 48, 10),
    ("wday_6.png", 2, 1, 288, 34, 48, 10),
    ("wcard_blank.png", 2, 4, 0, 54, 52, 18),
    ("wcard_1.png", 2, 4, 52, 54, 52, 18),   # ACT_JOB (打工/バイト)
    ("wcard_2.png", 2, 4, 104, 54, 52, 18),  # ACT_SCHOOL (补习班/予備校)
    ("wcard_4.png", 2, 4, 208, 54, 52, 18),  # ACT_OUT (外出)
    ("wcard_5.png", 2, 4, 260, 54, 52, 18),  # ACT_OUT_CHII (和小唧外出)
    ("wcard_6.png", 2, 4, 0, 72, 52, 18),    # ACT_ROOM (休息/お休み)
    ("wcard_7.png", 2, 4, 228, 72, 52, 18),  # ACT_EXAM (考试/テスト)
    # Chi touch emotion reaction bubbles (A000/A001 t10)
    ("emot_bulb.png", 10, 0, 64, 0, 32, 16),
    ("emot_heart.png", 10, 1, 160, 0, 32, 16),
    ("emot_exclaim.png", 10, 1, 96, 0, 32, 16),
    ("emot_question.png", 10, 3, 32, 80, 32, 16),
    ("emot_sweat.png", 10, 7, 192, 48, 32, 16),
    ("emot_anger.png", 10, 10, 0, 80, 32, 16),
    ("emot_music.png", 10, 11, 0, 128, 28, 36),
    ("emot_chat.png", 10, 14, 224, 80, 32, 16),
)

A00F_CROPS: tuple[tuple[str, int, int, int, int, int, int], ...] = (
    ("map_banner.png", 2, 0, 1, 1, 253, 26),
    ("map_sky.png", 3, 0, 0, 0, 640, 240),
    # 6 district islands in MAP_OBJ order (page 0..5)
    ("map_island_0.png", 1, 0, 0, 0, 223, 140),
    ("map_island_1.png", 1, 0, 240, 116, 288, 84),
    ("map_island_2.png", 1, 0, 240, 200, 270, 98),
    ("map_island_3.png", 1, 0, 224, 1, 295, 115),
    ("map_island_4.png", 1, 0, 2, 140, 235, 172),
    ("map_island_5.png", 1, 0, 0, 312, 407, 82),
    # 6 character chibi badges (pr0..pr5 in A00F t00) + node orb + arrow
    ("map_char_0.png", 0, 0, 1, 0, 42, 24),
    ("map_char_1.png", 0, 0, 44, 0, 42, 22),
    ("map_char_2.png", 0, 0, 88, 0, 44, 23),
    ("map_char_3.png", 0, 0, 1, 24, 49, 21),
    ("map_char_4.png", 0, 0, 52, 24, 40, 22),
    ("map_char_5.png", 0, 0, 1, 46, 65, 27),
    ("map_badge.png", 0, 0, 68, 46, 48, 24),
    ("map_dot.png", 0, 0, 92, 36, 14, 9),
)

# MAP_OBJ screen placements on the 640x480 PS2 stage: (x, y, w, h)
MAP_ISLAND_RECTS: list[dict[str, int]] = [
    {"page": 0, "x": 32, "y": 32, "w": 223, "h": 280},
    {"page": 1, "x": 32, "y": 280, "w": 288, "h": 168},
    {"page": 2, "x": 135, "y": 32, "w": 270, "h": 196},
    {"page": 3, "x": 313, "y": 220, "w": 295, "h": 230},
    {"page": 4, "x": 373, "y": 32, "w": 235, "h": 344},
    {"page": 5, "x": 32, "y": 206, "w": 407, "h": 164},
]

# Key room Chi poses in A000/A003: anim index -> output png name
A003_POSES: dict[str, int] = {
    "chi_stand.png": 0,
    "chi_side.png": 4,
    "chi_gesture.png": 24,
    "chi_happy.png": 26,
    "chi_wave.png": 30,
    "chi_sit.png": 36,
    "chi_sit_shy.png": 76,
    "chi_lie.png": 92,
}

PNG_HD_AVATARS: tuple[tuple[str, str], ...] = (
    ("sumomo_normal.png", "A000_A004.b85p00@512x512.png"),
    ("sumomo_happy.png", "A000_A004.b88p00@512x512.png"),
    ("chibi_chi_smile.png", "A000_A004.b92p00@512x512.png"),
)


def _read_disc_file(iso_path: Path, manifest: Path | dict[str, Any], arc_path: str) -> bytes:
    data = json.loads(manifest.read_text(encoding="utf-8")) if isinstance(manifest, Path) else manifest
    entry = next(item for item in data["iso9660"]["files"] if item["path"] == arc_path)
    with iso_path.open("rb") as handle:
        handle.seek(entry["lba"] * 2048)
        return handle.read(entry["size"])


def decode_tim2_rgba(tm2_bytes: bytes, pal_idx: int = 0) -> Image.Image:
    """Decode one TIM2 buffer with a specific CLUT palette index into 2x-height RGBA."""
    pic = formats.parse_tim2(tm2_bytes).pictures[0]
    w, h = pic.width, pic.height
    img_off = 16 + pic.header_size
    clut_off = img_off + pic.image_size
    clut_type = tm2_bytes[16 + 18]
    ncols = 16 if pic.pixel_format == "PSMT4" else 256
    bpp = pic.clut_size // max(1, pic.clut_colors)
    c_start = clut_off + pal_idx * ncols * bpp
    clut_raw = tm2_bytes[c_start : c_start + ncols * bpp]

    def unswizzle(index: int) -> int:
        if pic.pixel_format == "PSMT8" and (clut_type & 0x80) == 0:
            rem = index & 31
            if 8 <= rem < 16:
                return index + 8
            if 16 <= rem < 24:
                return index - 8
        return index

    palette: list[tuple[int, int, int, int]] = []
    for i in range(ncols):
        o = unswizzle(i) * bpp
        if bpp == 4:
            r, g, b, a = clut_raw[o], clut_raw[o + 1], clut_raw[o + 2], clut_raw[o + 3]
            a = 255 if a >= 128 else min(255, a * 2)
        elif bpp == 3:
            r, g, b, a = clut_raw[o], clut_raw[o + 1], clut_raw[o + 2], 255
        else:
            v = clut_raw[o] | (clut_raw[o + 1] << 8)
            r, g, b = (v & 31) * 8, ((v >> 5) & 31) * 8, ((v >> 10) & 31) * 8
            a = 255 if (v >> 15) else 0
        palette.append((r, g, b, a))

    img_raw = tm2_bytes[img_off:clut_off]
    out = bytearray(w * h * 4)
    if pic.pixel_format == "PSMT4":
        k = 0
        for by in img_raw[: (w * h) // 2]:
            for nib in (by & 0xF, by >> 4):
                r, g, b, a = palette[nib]
                out[k] = r
                out[k + 1] = g
                out[k + 2] = b
                out[k + 3] = a
                k += 4
    else:
        for i in range(w * h):
            r, g, b, a = palette[img_raw[i]]
            k = i * 4
            out[k] = r
            out[k + 1] = g
            out[k + 2] = b
            out[k + 3] = a
    return Image.frombytes("RGBA", (w, h), bytes(out)).resize(
        (w, h * 2), Image.Resampling.NEAREST
    )


def _cps(src: bytes, offset: int) -> bytes:
    size = int.from_bytes(src[offset : offset + 3], "big")
    return formats.lz_decompress(src, offset + 3, size)[0]


def _apply_rle(buf: bytearray, dst: int, rle: bytes, first: bool) -> None:
    p = 0
    end = len(rle)
    while p < end:
        tag = rle[p]
        op = tag & 0xC0
        if op == 0xC0:
            break
        if op == 0x00:
            cnt = tag & 0x3F
            p += 1
            if first:
                buf[dst : dst + cnt] = b"\x00" * cnt
            dst += cnt
        elif op == 0x40:
            cnt = tag & 0x3F
            p += 1
            buf[dst : dst + cnt] = rle[p : p + cnt]
            p += cnt
            dst += cnt
        else:
            skip_bytes = (tag & 3) + 1
            copy_bytes = ((tag >> 2) & 3) + 1
            p += 1
            skip = 0
            for _ in range(skip_bytes):
                skip = (skip << 8) | rle[p]
                p += 1
            dst += skip
            copy = 0
            for _ in range(copy_bytes):
                copy = (copy << 8) | rle[p]
                p += 1
            if copy:
                buf[dst : dst + copy] = rle[p : p + copy]
                p += copy
                dst += copy


def _extract_a003_chi(raw: bytes, chi_dir: Path) -> list[str]:
    """Decode key room Chi poses from the A000/A003 AD2 animation archive."""
    chi_dir.mkdir(parents=True, exist_ok=True)
    _, buf_sz, anim_cnt, rect_off, img_off, base_off, clut_off, _ = struct.unpack_from(
        "<Q7I", raw, 0
    )
    frame_cnt = (rect_off - img_off) // 4
    anim_ptrs = struct.unpack_from(f"<{anim_cnt}I", raw, 0x20)
    frame_ptrs = struct.unpack_from(f"<{frame_cnt}I", raw, img_off)

    base_raw = _cps(raw, base_off)
    clut_raw = _cps(raw, clut_off)
    base_buf = bytearray(max(buf_sz, len(base_raw) + len(clut_raw)))
    base_buf[: len(base_raw)] = base_raw
    _, p_clut_sz, p_img_sz, p_hdr_sz = struct.unpack_from("<IIIH", base_buf, 16)
    img_start = 16 + p_hdr_sz
    clut_start = img_start + p_img_sz
    base_buf[clut_start : clut_start + len(clut_raw)] = clut_raw
    total_len = clut_start + p_clut_sz

    decoded: dict[str, Image.Image] = {}
    union: list[int] | None = None
    for filename, anim_id in A003_POSES.items():
        p = anim_ptrs[anim_id]
        fidx = None
        for _ in range(32):
            cmd = struct.unpack_from("<H", raw, p)[0]
            p += 2
            op = cmd & 0xF000
            if op == 0x1000:
                fidx = cmd & 0xFFF
                break
            if op == 0x4000:
                p += 4
            elif op == 0 and cmd > 0:
                break
        if fidx is None:
            continue
        buf = bytearray(base_buf[:total_len])
        _apply_rle(buf, img_start, _cps(raw, frame_ptrs[fidx]), first=True)
        im = decode_tim2_rgba(bytes(buf), 0)
        decoded[filename] = im
        bb = im.getbbox()
        if bb:
            if union is None:
                union = list(bb)
            else:
                union = [
                    min(union[0], bb[0]),
                    min(union[1], bb[1]),
                    max(union[2], bb[2]),
                    max(union[3], bb[3]),
                ]
    written = []
    if union is None:
        return written
    # Pad union crop slightly and keep a uniform stage frame across all room poses.
    crop_box = (
        max(0, union[0] - 8),
        max(0, union[1] - 8),
        min(504, union[2] + 8),
        min(512, union[3] + 4),
    )
    for filename, im in decoded.items():
        im.crop(crop_box).save(chi_dir / filename)
        written.append(filename)
    return written


def _split_tim2_pack(blob: bytes) -> list[bytes]:
    """Split a decompressed PS2 TIM2 pack following ``joint_tm2_cps_tarns_exe``."""
    out: list[bytes] = []
    pos = 0
    end = len(blob)
    while pos + 32 <= end and blob[pos : pos + 4] == b"TIM2":
        file_hdr = 128 if blob[pos + 5] else 16
        if pos + file_hdr + 4 > end:
            break
        total_size = struct.unpack_from("<I", blob, pos + file_hdr)[0]
        step = file_hdr + ((total_size + 15) & ~15)
        out.append(blob[pos : min(end, pos + file_hdr + total_size)])
        pos += step
    return out


def _upscale_face_effects_hd(ui_dir: Path, names: set[str]) -> None:
    """Upscale exported ``face_ef_*.png`` 4x with edge-bleed RGB Real-ESRGAN + clean Lanczos alpha."""
    if not names:
        return
    import os
    import shutil
    import subprocess
    import tempfile

    sr_root = Path(os.environ.get("CHOBITS_SR_TOOLS", r"E:\Entertainment\IS\is-pure-zh\工具\超分"))
    exe = sr_root / "realesrgan-ncnn-vulkan.exe"
    sorted_names = sorted(names)
    if not exe.is_file():
        for name in sorted_names:
            p = ui_dir / name
            with Image.open(p) as im:
                im.resize((im.width * 4, im.height * 4), Image.Resampling.LANCZOS).save(p, optimize=True)
        return

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        in_rgb = tmp_path / "in_rgb"
        out_rgb = tmp_path / "out_rgb"
        in_rgb.mkdir()
        out_rgb.mkdir()
        alphas: dict[str, Image.Image] = {}
        for name in sorted_names:
            with Image.open(ui_dir / name) as im:
                rgba = im.convert("RGBA")
                w, h = rgba.size
                alphas[name] = rgba.getchannel("A")
                # Bleed nearest visible RGB into transparent pixels so 4x SR has zero dark fringe.
                px = rgba.load()
                rgb = Image.new("RGB", (w, h), (255, 255, 255))
                out_px = rgb.load()
                opaque = [(x, y, px[x, y][:3]) for y in range(h) for x in range(w) if px[x, y][3] > 0]
                if opaque:
                    for y in range(h):
                        for x in range(w):
                            if px[x, y][3] > 0:
                                out_px[x, y] = px[x, y][:3]
                            else:
                                _, _, c = min(opaque, key=lambda p2: (p2[0] - x) ** 2 + (p2[1] - y) ** 2)
                                out_px[x, y] = c
                rgb.save(in_rgb / name)

        res = subprocess.run(
            [str(exe), "-i", str(in_rgb), "-o", str(out_rgb), "-n", "realesr-animevideov3", "-s", "4", "-g", "0"],
            capture_output=True,
            text=True,
        )
        if res.returncode != 0:
            raise RuntimeError(f"Real-ESRGAN face_ef upscale failed: {(res.stderr or res.stdout)[-300:]}")

        for name in sorted_names:
            sr_rgb = Image.open(out_rgb / name).convert("RGB")
            sr_alpha = alphas[name].resize(sr_rgb.size, Image.Resampling.LANCZOS)
            sr_rgb.putalpha(sr_alpha)
            sr_rgb.save(ui_dir / name, optimize=True)


def _export_face_effects(
    tim10_bytes: bytes,
    elf: ElfImage,
    ui_dir: Path,
) -> list[dict[str, Any]]:
    """Decode all 19 animated comic emotion icons (``11 2b`` 0..18) from ``A000/A001`` TIM2 #10."""
    # De-duplicate (tm_pal, u, v, w, h) sheet crops across frames while exporting clean PNG frames
    pal_sheets: dict[int, Image.Image] = {}
    effects: list[dict[str, Any]] = []
    used_pngs: set[str] = set()

    for ef_id in range(FACE_EFFECT_COUNT):
        obj_off = elf.vaddr_to_offset(FACE_EFFECT_OBJ_VA + ef_id * 24)
        _, _, _, _, w, h, dx, dy, base_u, base_v, _, _ = struct.unpack_from(
            "<HHHHHHhhHHHH", elf.data, obj_off
        )
        dat_off = elf.vaddr_to_offset(FACE_EF_DATA_VA + ef_id * 8)
        w0, aptr = struct.unpack_from("<II", elf.data, dat_off)
        pal_idx = ((w0 - 0x2D3C0) >> 6) * 16 + ((w0 - 0x2D3C0) & 0xF)
        if pal_idx not in pal_sheets:
            pal_sheets[pal_idx] = decode_tim2_rgba(tim10_bytes, pal_idx)
        sheet = pal_sheets[pal_idx]

        anm_off = elf.vaddr_to_offset(aptr)
        raw_anm = struct.unpack_from("<30h", elf.data, anm_off)
        frames: list[dict[str, Any]] = []
        loop = True
        pos = 0
        k = 0
        while pos + 2 < len(raw_anm):
            dur_frames = raw_anm[pos]
            if dur_frames < 0:
                loop = dur_frames == -2
                break
            du, dv = raw_anm[pos + 1], raw_anm[pos + 2]
            u = base_u + du
            v = base_v + dv
            fname = f"face_ef_{ef_id:02d}_f{k}.png"
            # Note sheet height is 2x PS2 VRAM height
            sheet.crop((u, v * 2, u + w, (v + h) * 2)).save(ui_dir / fname)
            used_pngs.add(fname)
            frames.append({"src": f"./game/ui/{fname}", "ms": max(34, round(dur_frames * 1000 / 60))})
            pos += 3
            k += 1

        effects.append({
            "id": ef_id,
            "w": w,
            "h": h * 2,
            "dx": dx,
            "dy": dy * 2,
            "loop": loop,
            "frames": frames,
        })

    for stale in ui_dir.glob("face_ef_*.png"):
        if stale.name not in used_pngs:
            stale.unlink()
    _upscale_face_effects_hd(ui_dir, used_pngs)
    (ui_dir / "face-effects.json").write_text(
        json.dumps({"effects": effects}, ensure_ascii=False, indent=1),
        encoding="utf-8",
    )
    return effects


def prepare_ui(
    iso_path: Path,
    manifest: Path | dict[str, Any],
    game_dir: Path,
    root: Path,
    elf: ElfImage | None = None,
) -> dict[str, Any]:
    """Extract PS2 native UI sprites and room Chi animations into ``game_dir/ui``."""
    ui_dir = game_dir / "ui"
    ui_dir.mkdir(parents=True, exist_ok=True)
    exported = 0
    if elf is None:
        elf = load_elf(iso_path, manifest)

    for arc_path, specs in (("A000/A001", A001_CROPS), ("A000/A00F", A00F_CROPS)):
        pack = _read_disc_file(iso_path, manifest, arc_path)
        blob = formats.lz_blocks(pack)[0].data
        tim2_slices = _split_tim2_pack(blob)
        if arc_path == "A000/A001" and len(tim2_slices) > 10:
            face_effects = _export_face_effects(tim2_slices[10], elf, ui_dir)
            exported += sum(len(ef["frames"]) for ef in face_effects)
        cache: dict[tuple[int, int], Image.Image] = {}
        for filename, tm_idx, pal_idx, u, v, w, h in specs:
            key = (tm_idx, pal_idx)
            if key not in cache:
                cache[key] = decode_tim2_rgba(tim2_slices[tm_idx], pal_idx)
            cache[key].crop((u, v * 2, u + w, (v + h) * 2)).save(ui_dir / filename)
            exported += 1

    # Extract PS2 Parameter Screen pink circuit-board Chobits backdrop (A000/A009 t00)
    a009 = _read_disc_file(iso_path, manifest, "A000/A009")
    a009_tms = _split_tim2_pack(formats.lz_blocks(a009)[0].data)
    if a009_tms:
        decode_tim2_rgba(a009_tms[0], 0).save(ui_dir / "param_bg.png")
        exported += 1

    hd_dir = root / "local/assets/png-hd"
    for out_name, src_name in PNG_HD_AVATARS:
        src = hd_dir / src_name
        if src.exists():
            im = Image.open(src).convert("RGBA")
            bb = im.getbbox()
            if bb:
                im = im.crop(bb)
            im.save(ui_dir / out_name)
            exported += 1

    a003 = _read_disc_file(iso_path, manifest, "A000/A003")
    chi_written = _extract_a003_chi(a003, ui_dir / "chi")
    exported += len(chi_written)
    return {"ui_sprites": exported, "chi_poses": chi_written}
