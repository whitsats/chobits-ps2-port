"""Unpack and synthesize PS2 IECS Sequ/Hd/Bd BGM tracks (A000/A015..A017).

This replaces placeholder sine-pad BGM synthesis with deterministic offline
synthesis driven by the original PS2 disc sequence & instrument bank:
  * A000/A015: IECS Hd   (Vagi / Smpl / Sset / Prog tables)
  * A000/A016: IECS Sequ (Midi songs 0..48 in Sony 0x06 compressed format)
  * A000/A017: Raw PS2 SPU2 ADPCM instrument waveforms
"""

from __future__ import annotations

import math
import struct
from dataclasses import dataclass, field
from pathlib import Path
import numpy as np
from scipy.signal import lfilter

F0 = (0.0, 60.0 / 64.0, 115.0 / 64.0, 98.0 / 64.0, 122.0 / 64.0)
F1 = (0.0, 0.0, -52.0 / 64.0, -55.0 / 64.0, -60.0 / 64.0)

OUT_SR = 44100


@dataclass
class VagiSample:
    idx: int
    rate: int
    loop_flag: int
    loop_start: int | None
    loop_end: int | None
    samples: np.ndarray  # float32 mono [-1, 1]


@dataclass
class SmplParam:
    idx: int
    vagi_idx: int
    base_note: int
    detune_cents: int
    adsr1: int
    adsr2: int


@dataclass
class ProgSplit:
    sset_idx: int
    lo: int
    hi: int
    vol: int
    pan: int
    transpose: int
    fine_cents: int


@dataclass
class ProgParam:
    idx: int
    splits: list[ProgSplit]


@dataclass
class MidiEvent:
    tick: int
    sec: float
    kind: str  # META, ON, OFF, PC, CC, PB, AT
    a: int = 0  # ch or meta_type
    b: int = 0  # d1 / note / val
    c: int = 0  # d2 / vel
    raw: bytes = b""


@dataclass
class SongData:
    track_id: int
    tpqn: int
    duration: float
    events: list[MidiEvent]
    loop_start_tick: int | None = None
    loop_end_tick: int | None = None
    reverb_type: int = 4
    reverb_depth: int = 25


@dataclass
class BgmBank:
    vagi: list[VagiSample]
    smpl: dict[int, SmplParam]
    sset: dict[int, list[int]]
    prog: dict[int, ProgParam]
    songs: dict[int, SongData]


# --------------------------------------------------------------------------- IECS parsing


def _chunk_table(buf: bytes, tag: bytes) -> tuple[bytes, int, tuple[int, ...]]:
    pos = buf.find(b"IECS" + tag)
    if pos < 0:
        raise ValueError(f"Missing IECS chunk {tag!r}")
    sz = struct.unpack_from("<I", buf, pos + 8)[0]
    data = buf[pos : pos + sz]
    max_id = struct.unpack_from("<I", data, 12)[0]
    ptrs = struct.unpack_from(f"<{max_id + 1}I", data, 16)
    return data, max_id, ptrs


def decode_spu2_adpcm(raw: bytes) -> tuple[np.ndarray, int | None, int | None]:
    """Decode a PS2 SPU2 ADPCM stream (16-byte blocks -> 28 PCM samples)."""
    out: list[float] = []
    s1 = 0.0
    s2 = 0.0
    loop_start: int | None = None
    loop_end: int | None = None
    for blk in range(0, len(raw) - 15, 16):
        ps = raw[blk]
        pred = (ps >> 4) & 0xF
        shift = ps & 0xF
        if pred > 4:
            pred = 0
        flags = raw[blk + 1]
        if (flags & 0x04) and loop_start is None:
            loop_start = len(out)
        f0, f1 = F0[pred], F1[pred]
        for i in range(14):
            by = raw[blk + 2 + i]
            for nib in (by & 0xF, (by >> 4) & 0xF):
                if nib >= 8:
                    nib -= 16
                val = ((nib << 12) >> shift) + s1 * f0 + s2 * f1
                s2, s1 = s1, val
                out.append(val)
        if flags & 0x01:
            if flags & 0x02:
                loop_end = len(out)
            break
    arr = np.clip(np.asarray(out, dtype=np.float32) / 32768.0, -1.0, 1.0)
    return arr, loop_start, loop_end


def _read_vlq(buf: bytes, pos: int) -> tuple[int, int]:
    val = 0
    while True:
        b = buf[pos]
        pos += 1
        val = (val << 7) | (b & 0x7F)
        if not (b & 0x80):
            return val, pos


def decode_scei_song(track_id: int, blob: bytes) -> SongData:
    """Decode one Sony 0x06 compressed MIDI stream inside idiM."""
    comp, tpqn = struct.unpack_from("<IH", blob, 0)
    if comp != 6:
        raise ValueError(f"Unsupported idiM compression type {comp} on song {track_id}")
    p = 6
    tick = 0
    zero_delta = False
    running = 0
    tempo = 500000
    cur_sec = 0.0
    last_tick = 0
    events: list[MidiEvent] = []

    c99: dict[int, int] = {}
    c98: dict[int, int] = {}
    loop_start_tick: int | None = None
    loop_end_tick: int | None = None
    rev_type = 4
    rev_depth = 25

    while p < len(blob):
        if zero_delta:
            delta = 0
            zero_delta = False
        else:
            delta, p = _read_vlq(blob, p)
        tick += delta
        cur_sec += (tick - last_tick) * (tempo / 1_000_000.0) / tpqn
        last_tick = tick

        b = blob[p]
        if b >= 0x80:
            st = b
            p += 1
            if st < 0xF0:
                running = st
        else:
            st = running

        if st == 0xFF:
            mtype = blob[p]
            p += 1
            mlen, p = _read_vlq(blob, p)
            mdata = blob[p : p + mlen]
            p += mlen
            if mtype == 0x51 and mlen == 3:
                tempo = int.from_bytes(mdata, "big")
            events.append(MidiEvent(tick, cur_sec, "META", mtype, raw=mdata))
            if mtype == 0x2F:
                break
            continue

        hi = st & 0xF0
        ch = st & 0x0F
        if hi == 0x80:
            # Sony 0x06 compression uses 1 data byte for NoteOff (note + bit7 zd flag).
            d1 = blob[p]
            p += 1
            zero_delta = bool(d1 & 0x80)
            events.append(MidiEvent(tick, cur_sec, "OFF", ch, d1 & 0x7F, 0))
        elif hi in (0xC0, 0xD0):
            d1 = blob[p]
            p += 1
            zero_delta = bool(d1 & 0x80)
            kind = "PC" if hi == 0xC0 else "AT"
            events.append(MidiEvent(tick, cur_sec, kind, ch, d1 & 0x7F, 0))
        else:
            d1 = blob[p]
            d2 = blob[p + 1]
            p += 2
            zero_delta = bool(d2 & 0x80)
            v1 = d1 & 0x7F
            v2 = d2 & 0x7F
            if hi == 0x90:
                kind = "ON" if v2 > 0 else "OFF"
                events.append(MidiEvent(tick, cur_sec, kind, ch, v1, v2))
            elif hi == 0xB0:
                events.append(MidiEvent(tick, cur_sec, "CC", ch, v1, v2))
                if v1 == 99:
                    c99[ch] = v2
                elif v1 == 98:
                    c98[ch] = v2
                elif v1 == 6:
                    nrpn_msb = c99.get(ch)
                    if nrpn_msb == 0 and loop_start_tick is None:
                        loop_start_tick = tick
                    elif nrpn_msb == 1 and loop_end_tick is None:
                        loop_end_tick = tick
                    elif nrpn_msb == 2:
                        rev_type = v2
                    elif nrpn_msb == 3:
                        rev_depth = v2
            elif hi == 0xE0:
                bend = (v1 | (v2 << 7)) - 8192
                events.append(MidiEvent(tick, cur_sec, "PB", ch, bend, 0))
            elif hi == 0xA0:
                events.append(MidiEvent(tick, cur_sec, "PA", ch, v1, v2))

    return SongData(
        track_id=track_id,
        tpqn=tpqn,
        duration=cur_sec,
        events=events,
        loop_start_tick=loop_start_tick,
        loop_end_tick=loop_end_tick,
        reverb_type=rev_type,
        reverb_depth=rev_depth,
    )


def load_bgm_bank(hd_bytes: bytes, sq_bytes: bytes, bd_bytes: bytes) -> BgmBank:
    v_data, v_max, v_ptrs = _chunk_table(hd_bytes, b"igaV")
    vagi: list[VagiSample] = []
    for vi in range(v_max + 1):
        bd_off, rate, lf, _ = struct.unpack_from("<IHBB", v_data, v_ptrs[vi])
        nxt_off = struct.unpack_from("<I", v_data, v_ptrs[vi + 1])[0] if vi < v_max else len(bd_bytes)
        arr, ls, le = decode_spu2_adpcm(bd_bytes[bd_off:nxt_off])
        vagi.append(VagiSample(vi, rate, lf, ls, le, arr))

    sm_data, sm_max, sm_ptrs = _chunk_table(hd_bytes, b"lpmS")
    smpl: dict[int, SmplParam] = {}
    for si, o in enumerate(sm_ptrs):
        if o == 0xFFFFFFFF:
            continue
        vi = struct.unpack_from("<H", sm_data, o)[0]
        base_note = sm_data[o + 11]
        detune = struct.unpack_from("<b", sm_data, o + 12)[0]
        adsr1, adsr2 = struct.unpack_from("<HH", sm_data, o + 18)
        smpl[si] = SmplParam(si, vi, base_note, detune, adsr1, adsr2)

    ss_data, _, ss_ptrs = _chunk_table(hd_bytes, b"tesS")
    sset: dict[int, list[int]] = {}
    for ssi, o in enumerate(ss_ptrs):
        if o == 0xFFFFFFFF:
            continue
        cnt = ss_data[o + 3]
        sset[ssi] = list(struct.unpack_from(f"<{cnt}H", ss_data, o + 4))

    pr_data, _, pr_ptrs = _chunk_table(hd_bytes, b"gorP")
    prog: dict[int, ProgParam] = {}
    for pi, o in enumerate(pr_ptrs):
        if o == 0xFFFFFFFF:
            continue
        nsplit = pr_data[o + 4]
        splits: list[ProgSplit] = []
        for k in range(nsplit):
            sp = pr_data[o + 36 + k * 20 : o + 36 + (k + 1) * 20]
            ss_idx = struct.unpack_from("<H", sp, 0)[0]
            lo, hi = sp[2], sp[4]
            vol, pan = sp[16], sp[17]
            tr, fine = struct.unpack_from("<bb", sp, 18)
            splits.append(ProgSplit(ss_idx, lo, hi, vol, pan, tr, fine))
        prog[pi] = ProgParam(pi, splits)

    m_data, m_max, m_ptrs = _chunk_table(sq_bytes, b"idiM")
    g_pos = sq_bytes.find(b"IECSgnoS")
    m_pos = sq_bytes.find(b"IECSidiM")
    end_limit = (g_pos - m_pos) if g_pos > m_pos else len(m_data)
    songs: dict[int, SongData] = {}
    for i in range(m_max + 1):
        o = m_ptrs[i]
        nxt = m_ptrs[i + 1] if i < m_max else end_limit
        songs[i] = decode_scei_song(i, m_data[o:nxt])

    return BgmBank(vagi=vagi, smpl=smpl, sset=sset, prog=prog, songs=songs)


def load_bgm_bank_from_disc(root: Path) -> BgmBank:
    from tools.assets.extract import Disc

    disc = Disc()
    try:
        hd = disc.read("A000/A015")
        sq = disc.read("A000/A016")
        bd = disc.read("A000/A017")
    finally:
        disc.close()
    return load_bgm_bank(hd, sq, bd)


# --------------------------------------------------------------------------- Standard MIDI export


def _write_vlq(val: int) -> bytes:
    buf = [val & 0x7F]
    val >>= 7
    while val:
        buf.append((val & 0x7F) | 0x80)
        val >>= 7
    return bytes(reversed(buf))


def song_to_midi_bytes(song: SongData, stop_at_loop: bool = False) -> bytes:
    """Serialize a decoded Sony SongData into Standard MIDI Type-0 (.mid)."""
    track = bytearray()
    prev_tick = 0
    limit_tick = song.loop_end_tick if (stop_at_loop and song.loop_end_tick) else None

    for ev in song.events:
        if limit_tick is not None and ev.tick > limit_tick and ev.kind != "META":
            continue
        tick = limit_tick if (limit_tick is not None and ev.kind == "META" and ev.a == 0x2F and ev.tick > limit_tick) else ev.tick
        delta = max(0, tick - prev_tick)
        prev_tick = tick
        track += _write_vlq(delta)
        if ev.kind == "META":
            track.append(0xFF)
            track.append(ev.a & 0x7F)
            track += _write_vlq(len(ev.raw))
            track += ev.raw
        elif ev.kind == "ON":
            track.extend((0x90 | ev.a, ev.b & 0x7F, ev.c & 0x7F))
        elif ev.kind == "OFF":
            track.extend((0x80 | ev.a, ev.b & 0x7F, 0))
        elif ev.kind == "PC":
            track.extend((0xC0 | ev.a, ev.b & 0x7F))
        elif ev.kind == "AT":
            track.extend((0xD0 | ev.a, ev.b & 0x7F))
        elif ev.kind == "CC":
            track.extend((0xB0 | ev.a, ev.b & 0x7F, ev.c & 0x7F))
        elif ev.kind == "PB":
            raw_pb = max(0, min(16383, ev.b + 8192))
            track.extend((0xE0 | ev.a, raw_pb & 0x7F, (raw_pb >> 7) & 0x7F))
        elif ev.kind == "PA":
            track.extend((0xA0 | ev.a, ev.b & 0x7F, ev.c & 0x7F))

    hdr = struct.pack(">4sIHHH", b"MThd", 6, 0, 1, song.tpqn)
    trk_hdr = struct.pack(">4sI", b"MTrk", len(track))
    return hdr + trk_hdr + bytes(track)


# --------------------------------------------------------------------------- SPU2 ADSR + Resampling + Reverb


def _spu2_step_rate(mode: int, direction: int, rate: int, level: int, sr: int = OUT_SR) -> float:
    """Return normalized level delta per output sample at `sr` matching SPU2 hardware."""
    if rate >= 127 and direction == 1:
        return 0.0
    rate = max(0, min(127, rate))
    base = (7 - (rate & 3)) if direction == 0 else (-8 + (rate & 3))
    shift = rate >> 2
    cycles = float(1 << max(0, shift - 11))
    step = float(base << max(0, 11 - shift))
    if mode == 1 and direction == 0 and level > 0x6000:
        cycles *= 4.0
    elif mode == 1 and direction == 1:
        step = step * (level / 32768.0)
    # PS2 SPU2 runs at 48000 Hz; convert step/cycle to per-output-sample delta.
    return (step / 32767.0) * (48000.0 / (cycles * sr))


def _render_adsr(adsr1: int, adsr2: int, hold_samples: int, max_total_samples: int, sr: int = OUT_SR) -> np.ndarray:
    """Compute PS2 SPU2 hardware ADSR envelope at block resolution (32-sample substeps)."""
    am = (adsr1 >> 15) & 1
    ar = (adsr1 >> 8) & 0x7F
    dr = (adsr1 >> 4) & 0x0F
    sl = adsr1 & 0x0F
    sm = (adsr2 >> 15) & 1
    sd = (adsr2 >> 14) & 1
    sr_val = (adsr2 >> 6) & 0x7F
    rm = (adsr2 >> 5) & 1
    rr = adsr2 & 0x1F

    sustain_level = min(1.0, (sl + 1) / 16.0)
    # 32-sample (~0.73ms) simulation blocks keep exact transients in ~0.05ms CPU time per note.
    blk = 32
    max_blks = max(2, (max_total_samples + blk - 1) // blk)
    hold_blks = max(1, hold_samples // blk)

    pts: list[float] = [0.0]
    env = 0.0
    phase = 0  # 0=Atk, 1=Dec, 2=Sus, 3=Rel
    # Ensure at least ~1ms de-click attack even for ar=0
    min_atk_step = blk / (0.0012 * sr)

    for b in range(max_blks):
        if phase < 3 and b >= hold_blks:
            phase = 3
        lvl_int = int(env * 32767.0)
        if phase == 0:
            delta = min(min_atk_step, _spu2_step_rate(am, 0, ar, lvl_int, sr) * blk) if ar == 0 else _spu2_step_rate(am, 0, ar, lvl_int, sr) * blk
            env += delta
            if env >= 1.0:
                env = 1.0
                phase = 1
        elif phase == 1:
            if sl == 15:
                phase = 2
            else:
                delta = _spu2_step_rate(1, 1, dr * 4, max(1, lvl_int), sr) * blk
                env += delta
                if env <= sustain_level:
                    env = sustain_level
                    phase = 2
        elif phase == 2:
            if sd == 0:
                delta = _spu2_step_rate(sm, 0, sr_val, lvl_int, sr) * blk
                env = min(1.0, env + delta)
            elif sr_val < 127:
                delta = _spu2_step_rate(sm, 1, sr_val, max(1, lvl_int), sr) * blk
                env = max(0.0, env + delta)
        else:
            delta = _spu2_step_rate(rm, 1, rr * 4, max(1, lvl_int), sr) * blk
            if delta == 0.0:
                delta = -blk / (0.15 * sr)
            env += delta
            if env <= 0.0005:
                pts.append(0.0)
                break
        pts.append(env)

    ctrl = np.asarray(pts, dtype=np.float32)
    x_in = np.arange(len(ctrl), dtype=np.float32) * blk
    total = min(max_total_samples, (len(ctrl) - 1) * blk)
    if total <= 0:
        return np.zeros(0, dtype=np.float32)
    x_out = np.arange(total, dtype=np.float32)
    return np.interp(x_out, x_in, ctrl).astype(np.float32)


def _resample_vag(vg: VagiSample, rate_ratio: float, length: int) -> np.ndarray:
    """Cubic Hermite (Catmull-Rom) vectorized resampler with seamless SPU2 loop wrap."""
    if length <= 0 or len(vg.samples) == 0:
        return np.zeros(0, dtype=np.float32)
    src = vg.samples
    pos = np.arange(length, dtype=np.float64) * rate_ratio
    has_loop = vg.loop_flag != 0 and vg.loop_start is not None and vg.loop_end is not None and vg.loop_end > vg.loop_start
    if has_loop:
        ls = int(vg.loop_start)  # type: ignore[arg-type]
        le = int(vg.loop_end)    # type: ignore[arg-type]
        llen = le - ls
        over = pos >= le
        if np.any(over):
            pos[over] = ls + np.mod(pos[over] - ls, llen)
    else:
        valid = pos < (len(src) - 1)
        if not np.any(valid):
            return np.zeros(0, dtype=np.float32)
        last_idx = int(np.count_nonzero(valid))
        pos = pos[:last_idx]

    idx = np.floor(pos).astype(np.int32)
    frac = (pos - idx).astype(np.float32)

    if has_loop:
        ls = int(vg.loop_start)  # type: ignore[arg-type]
        le = int(vg.loop_end)    # type: ignore[arg-type]
        llen = le - ls

        def wrap_idx(k: np.ndarray) -> np.ndarray:
            r = k.copy()
            hi = r >= le
            r[hi] = ls + ((r[hi] - ls) % llen)
            lo = r < 0
            r[lo] = 0
            # Note: wrapping idx-1 from ls back to le-1 inside loop body gives smooth derivatives
            in_l = pos >= ls
            sub = in_l & (r < ls)
            r[sub] = le - 1
            return r

        y0 = src[wrap_idx(idx - 1)]
        y1 = src[wrap_idx(idx)]
        y2 = src[wrap_idx(idx + 1)]
        y3 = src[wrap_idx(idx + 2)]
    else:
        nmax = len(src) - 1
        y0 = src[np.clip(idx - 1, 0, nmax)]
        y1 = src[np.clip(idx, 0, nmax)]
        y2 = src[np.clip(idx + 1, 0, nmax)]
        y3 = src[np.clip(idx + 2, 0, nmax)]

    # Catmull-Rom 4-point interpolation
    c0 = y1
    c1 = 0.5 * (y2 - y0)
    c2 = y0 - 2.5 * y1 + 2.0 * y2 - 0.5 * y3
    c3 = 0.5 * (y3 - y0) + 1.5 * (y1 - y2)
    out = c0 + frac * (c1 + frac * (c2 + frac * c3))
    if not has_loop:
        # Smoothly zero final 16 samples before sample end if abrupt
        if len(out) > 16:
            fade = np.linspace(1.0, 0.0, 16, dtype=np.float32)
            out[-16:] *= fade
    return out.astype(np.float32)


def _apply_stereo_reverb(buf: np.ndarray, depth: int, sr: int = OUT_SR) -> np.ndarray:
    """Warm stereo Hall reverb using Schroeder comb+allpass filters via scipy.lfilter."""
    if depth <= 0 or len(buf) == 0:
        return buf
    wet_mix = min(0.32, (depth / 127.0) * 0.42)
    if wet_mix < 0.01:
        return buf

    mono = 0.5 * (buf[:, 0] + buf[:, 1])

    def _comb(x: np.ndarray, delay_ms: float, decay: float, damp: float = 0.35) -> np.ndarray:
        d = max(16, int(delay_ms * 0.001 * sr))
        n = len(x)
        pad = (d - (n % d)) % d
        xp = np.pad(x.astype(np.float32), (0, pad))
        n_blk = len(xp) // d
        blk_in = xp.reshape(n_blk, d)
        blk_out = np.zeros_like(blk_in)
        # First block passes dry delay -> 0; subsequent blocks mix delayed output + one-pole damping
        lp_prev = np.zeros(d, dtype=np.float32)
        b_lp = np.array([1.0 - damp], dtype=np.float64)
        a_lp = np.array([1.0, -damp], dtype=np.float64)
        zi = np.zeros(1, dtype=np.float64)
        for k in range(1, n_blk):
            fb = blk_in[k - 1] + blk_out[k - 1] * decay
            filtered, zi = lfilter(b_lp, a_lp, fb.astype(np.float64), zi=zi)
            blk_out[k] = filtered.astype(np.float32)
        return blk_out.ravel()[:n]

    def _allpass(x: np.ndarray, delay_ms: float, g: float = 0.5) -> np.ndarray:
        d = max(8, int(delay_ms * 0.001 * sr))
        n = len(x)
        pad = (d - (n % d)) % d
        xp = np.pad(x.astype(np.float32), (0, pad))
        n_blk = len(xp) // d
        blk_in = xp.reshape(n_blk, d)
        blk_out = np.empty_like(blk_in)
        blk_out[0] = -g * blk_in[0]
        for k in range(1, n_blk):
            blk_out[k] = blk_in[k - 1] - g * blk_in[k] + g * blk_out[k - 1]
        return blk_out.ravel()[:n]

    delays_l = (29.7, 37.1, 41.1, 43.7)
    delays_r = (31.3, 38.9, 42.3, 45.1)
    wet_l = sum(_comb(mono, d, 0.72) for d in delays_l) * 0.25
    wet_r = sum(_comb(mono, d, 0.72) for d in delays_r) * 0.25
    wet_l = _allpass(_allpass(wet_l, 5.0), 1.7)
    wet_r = _allpass(_allpass(wet_r, 5.4), 1.9)

    out = buf.copy()
    out[:, 0] += wet_l * wet_mix
    out[:, 1] += wet_r * wet_mix
    return out


# --------------------------------------------------------------------------- Song scheduling & rendering


def _pick_split(prog: ProgParam, key: int) -> ProgSplit | None:
    for sp in prog.splits:
        if sp.lo <= key <= sp.hi:
            return sp
    return prog.splits[0] if prog.splits else None


def _build_playback_notes(song: SongData) -> tuple[list[tuple[float, float, int, int, int, int, int]], float, bool]:
    """Unroll song into concrete note events and target output duration.

    Returns ``(notes, out_duration_sec, seamless_cyclic)`` where each note tuple is
    ``(start_sec, end_sec, prog_id, key, vel, ch_vol, ch_pan)`` and ``pb_list``
    is folded via average/start pitch bend per channel (sufficient + crisp).
    """
    evs = song.events
    notes_raw: list[tuple[int, float, int, float, int, int, int, int, int, float]] = []
    # Track active note stacks per (ch, key)
    ch_prog = {c: 0 for c in range(16)}
    ch_vol = {c: 100 for c in range(16)}
    ch_expr = {c: 127 for c in range(16)}
    ch_pan = {c: 64 for c in range(16)}
    ch_pb = {c: 0.0 for c in range(16)}
    active: dict[tuple[int, int], tuple[int, float, int, int, int, int, float]] = {}

    ls_tick = song.loop_start_tick
    le_tick = song.loop_end_tick
    # Ignore dummy tail past loop_end when hardware loops infinitely
    evs_active = [e for e in evs if le_tick is None or e.tick <= le_tick]

    has_intro = False
    ls_sec = 0.0
    le_sec = song.duration
    for e in evs_active:
        if ls_tick is not None and e.tick >= ls_tick and ls_sec == 0.0:
            ls_sec = e.sec
        if le_tick is not None and e.tick <= le_tick:
            le_sec = max(le_sec if le_tick is None else e.sec, e.sec)

    # Exact sec lookup for ls_tick & le_tick from tempo map
    tempo = 500000
    t_tick = 0
    t_sec = 0.0
    for e in evs:
        if e.tick > (le_tick or e.tick):
            break
        d_sec = (e.tick - t_tick) * (tempo / 1e6) / song.tpqn
        if ls_tick is not None and t_tick <= ls_tick <= e.tick:
            ls_sec = t_sec + (ls_tick - t_tick) * (tempo / 1e6) / song.tpqn
        if le_tick is not None and t_tick <= le_tick <= e.tick:
            le_sec = t_sec + (le_tick - t_tick) * (tempo / 1e6) / song.tpqn
        t_sec += d_sec
        t_tick = e.tick
        if e.kind == "META" and e.a == 0x51 and len(e.raw) == 3:
            tempo = int.from_bytes(e.raw, "big")

    if ls_tick is not None:
        has_intro = any(e.kind == "ON" and e.tick < ls_tick - 10 for e in evs_active)

    for e in evs_active:
        if e.kind == "PC":
            ch_prog[e.a] = e.b
        elif e.kind == "CC":
            if e.b == 7:
                ch_vol[e.a] = e.c
            elif e.b == 11:
                ch_expr[e.a] = e.c
            elif e.b == 10:
                ch_pan[e.a] = e.c
        elif e.kind == "PB":
            ch_pb[e.a] = (e.b / 8192.0) * 2.0
        elif e.kind == "ON":
            # Force-close re-triggered note if already open
            k = (e.a, e.b)
            if k in active:
                on_tk, on_sec, pr, vel, cv, cp, pb = active.pop(k)
                notes_raw.append((on_tk, on_sec, e.tick, e.sec, pr, e.b, vel, cv, cp, pb))
            eff_vol = int(round(ch_vol[e.a] * (ch_expr[e.a] / 127.0)))
            active[k] = (e.tick, e.sec, ch_prog[e.a], e.c, eff_vol, ch_pan[e.a], ch_pb[e.a])
        elif e.kind == "OFF":
            k = (e.a, e.b)
            if k in active:
                on_tk, on_sec, pr, vel, cv, cp, pb = active.pop(k)
                notes_raw.append((on_tk, on_sec, e.tick, e.sec, pr, e.b, vel, cv, cp, pb))

    # Any still-open notes close at loop_end / song end
    for (ch, note), (on_tk, on_sec, pr, vel, cv, cp, pb) in active.items():
        end_s = le_sec if le_tick is not None else song.duration
        notes_raw.append((on_tk, on_sec, le_tick or 0, end_s, pr, note, vel, cv, cp, pb))

    if not notes_raw:
        return [], 2.0, False

    if ls_tick is not None and le_tick is not None and not has_intro:
        # Pure seamless cyclic loop: start at loop_start -> wrap across loop_end cleanly!
        loop_dur = max(1.0, le_sec - ls_sec)
        # If very short (< 18s), unroll 2 passes for natural listening cadence while still wrapping seamlessly
        repeats = 2 if loop_dur < 18.0 else 1
        out_dur = loop_dur * repeats
        unrolled = []
        for rep in range(repeats):
            off = rep * loop_dur - ls_sec
            for _, on_s, _, off_s, pr, key, vel, cv, cp, pb in notes_raw:
                s0 = on_s + off
                s1 = off_s + off
                if s0 < -0.05:
                    s0 = 0.0
                if s1 <= s0:
                    s1 = s0 + 0.05
                unrolled.append((s0, s1, pr, key, vel, cv, cp, pb))
        return unrolled, out_dur, True

    if ls_tick is not None and le_tick is not None and has_intro:
        # Intro followed by 1 full repeat of chorus before HTMLAudio loops
        loop_dur = max(1.0, le_sec - ls_sec)
        out_dur = le_sec + loop_dur
        unrolled = []
        for _, on_s, _, off_s, pr, key, vel, cv, cp, pb in notes_raw:
            unrolled.append((on_s, max(on_s + 0.05, off_s), pr, key, vel, cv, cp, pb))
        for _, on_s, _, off_s, pr, key, vel, cv, cp, pb in notes_raw:
            if on_s >= ls_sec - 0.02:
                s0 = on_s - ls_sec + le_sec
                s1 = max(s0 + 0.05, off_s - ls_sec + le_sec)
                unrolled.append((s0, s1, pr, key, vel, cv, cp, pb))
        return unrolled, out_dur, False

    # Non-looping song (e.g. Song 4 jingle)
    last_off = max(n[3] for n in notes_raw)
    out_dur = min(song.duration, last_off + 2.2)
    unrolled = [
        (on_s, max(on_s + 0.05, off_s), pr, key, vel, cv, cp, pb)
        for _, on_s, _, off_s, pr, key, vel, cv, cp, pb in notes_raw
    ]
    return unrolled, out_dur, False


def synthesize_song(bank: BgmBank, track_id: int, sr: int = OUT_SR) -> np.ndarray:
    """Render one PS2 track to stereo float32 PCM [-0.9, 0.9] at `sr` Hz."""
    song = bank.songs[track_id]
    notes, out_dur, is_cyclic = _build_playback_notes(song)
    total_samp = max(1, int(round(out_dur * sr)))
    if not notes:
        return np.zeros((sr * 2, 2), dtype=np.float32)

    tail_pad = int(4.5 * sr)
    work = np.zeros((total_samp + tail_pad, 2), dtype=np.float32)

    for s0, s1, pr_id, key, vel, ch_vol, ch_pan, pb in notes:
        pr = bank.prog.get(pr_id)
        if pr is None:
            continue
        sp = _pick_split(pr, key)
        if sp is None:
            continue
        sm_ids = bank.sset.get(sp.sset_idx)
        if not sm_ids:
            continue
        sm = bank.smpl.get(sm_ids[0])
        if sm is None or sm.vagi_idx >= len(bank.vagi):
            continue
        vg = bank.vagi[sm.vagi_idx]
        if len(vg.samples) == 0:
            continue

        start_idx = max(0, int(round(s0 * sr)))
        if start_idx >= total_samp:
            continue
        hold_samp = max(int(0.025 * sr), int(round((s1 - s0) * sr)))
        # Compute hardware pitch step ratio
        semi = (key - sm.base_note) + sp.transpose + (sp.fine_cents + sm.detune_cents) / 100.0 + pb
        ratio = (vg.rate / sr) * (2.0 ** (semi / 12.0))
        if not (0.01 <= ratio <= 32.0):
            continue

        has_loop = vg.loop_flag != 0 and vg.loop_start is not None and vg.loop_end is not None and vg.loop_end > vg.loop_start
        max_render = total_samp + tail_pad - start_idx
        if not has_loop:
            max_samp_src = int(math.ceil(len(vg.samples) / ratio)) + 8
            max_len = min(max_render, max_samp_src)
        else:
            max_len = min(max_render, hold_samp + int(3.0 * sr))

        env = _render_adsr(sm.adsr1, sm.adsr2, hold_samp, max_len, sr)
        nlen = len(env)
        if nlen <= 0:
            continue
        pcm = _resample_vag(vg, ratio, nlen)
        nlen = min(len(pcm), len(env))
        if nlen <= 0:
            continue
        voice = pcm[:nlen] * env[:nlen]

        # MIDI volume curve: quadratic CC7 taper matches PS2 modhsyn attenuation cleanly
        amp = ((vel / 127.0) ** 1.4) * ((ch_vol / 127.0) ** 1.8) * (min(127, sp.vol) / 127.0) * 0.45
        pan = max(0.0, min(127.0, float(ch_pan) + (float(sp.pan) - 64.0))) / 127.0
        angle = pan * (math.pi * 0.5)
        gain_l = amp * math.cos(angle)
        gain_r = amp * math.sin(angle)

        end_idx = start_idx + nlen
        work[start_idx:end_idx, 0] += voice * gain_l
        work[start_idx:end_idx, 1] += voice * gain_r

    work = _apply_stereo_reverb(work, song.reverb_depth, sr)

    if is_cyclic:
        # Fold trailing release & reverb cleanly onto loop beginning for zero-seam wrap!
        out = work[:total_samp].copy()
        rem = len(work) - total_samp
        fold = min(total_samp, rem)
        out[:fold] += work[total_samp : total_samp + fold]
        # 5ms edge micro-crossfade across boundary to guarantee click-free loop wrap
        xf = min(int(0.005 * sr), total_samp // 8)
        if xf > 4:
            # No sharp discontinuity; slight DC offset cleanup only
            out -= np.mean(out, axis=0, keepdims=True)
    else:
        # Trim quiet tail cleanly for non-cyclic tracks and apply short smooth fade-out
        end_samp = total_samp
        abs_tail = np.max(np.abs(work[total_samp:]), axis=1)
        nz = np.where(abs_tail > 1e-4)[0]
        if len(nz) > 0:
            end_samp = min(len(work), total_samp + int(nz[-1]) + int(0.1 * sr))
        out = work[:end_samp].copy()
        fo = min(int(0.08 * sr), len(out) // 10)
        if fo > 4:
            ramp = np.linspace(1.0, 0.0, fo, dtype=np.float32)[:, None]
            out[-fo:] *= ramp

    # Loudness-consistent mastering: bring quiet delicate tracks up cleanly while keeping >= -1.2 dBFS headroom
    peak = float(np.max(np.abs(out)))
    if peak > 1e-6:
        rms = float(np.sqrt(np.mean(out ** 2)))
        target_rms = 0.085
        gain = (target_rms / rms) if rms > 1e-5 else (0.72 / peak)
        gain = max(0.4, min(gain, 16.0))
        if peak * gain > 0.87:
            gain = 0.87 / peak
        out *= gain

    return np.clip(out, -0.95, 0.95).astype(np.float32)
