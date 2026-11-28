"""Decode the scenario stream's control flow and cut it into WebGAL scenes.

The VM (``scenario_seq`` at ELF ``0x14a560``) walks a byte stream of
``0x10``..``0x16`` commands and inline text records.  This module decodes the
whole executable region linearly (``0x1032d4``..``0x1dffad``), which is the
only way to see jumps that sit *inside* a multi-line text record, and then
cuts the dialogue into scenes at every real entry/exit:

* every ``story_change_table`` target starts a scene
* every weekly-scenario entry from ``map_scenario_ptr`` starts a scene
* every ``11 3b`` (goto) and every choice ends its scene
* ``11 3c`` (gosub) stays inline: the called block's ``00`` becomes ``return``

Why the linear pass matters
---------------------------
``scenario_get_param_value`` (``0x14beb0``, called with ``a1 == 0``) returns the
advanced pointer for an ``11`` command.  ``s0`` starts at the opcode, the
prologue does ``s0 += 2``, then each case adds its operand size:

===========  ==========================================================
sub          length
===========  ==========================================================
0x1f 0x21    +0  -> 2 bytes
0x22 0x32 0x33
0x14..0x1b   +3  -> 5 bytes
0x38         +3  -> 5 bytes
0x37         +5  -> 7 bytes
0x10 0x11    +4  -> 6 bytes
0x12 0x29
0x2d 0x31
0x34 0x35
0x3a         +0x10 -> 18 bytes
0x3e         4 + u16 at +2 (variable)
0x2a         variant (see :func:`command_length`)
everything    +2  -> 4 bytes (this includes 0x00..0x0f)
else
===========  ==========================================================

The old ``visual.SUB_LEN`` table had 0x3e fixed at 18 and the 0x01..0x0f
family at 14..22 bytes; both are wrong and caused 125 misaligned blocks.
"""

from __future__ import annotations

import bisect
from dataclasses import dataclass, field

from tools.port.elf import ElfImage
from tools.port.visual import fade_retires_figure, iter_gaps

STORY_TABLE_ADDR = 0x2CABA0  # `story_change_table`
STORY_TABLE_ENTRIES = 1416  # 5664 bytes / 4
STREAM_DELTA = 0xFFF80  # vaddr = file offset + delta
STREAM_START = 0x103000
STREAM_END = 0x1E9900

CODE_START = 0x1032D4  # first command; the preamble sets up the block
CODE_END = 0x1DFFAD  # last text record terminator; after this are pointer/UI tables
WEEKLY_TABLE = 0x296E80  # `map_scenario_ptr`
WEEKLY_SLOTS = 222

# Parameter lengths (payload bytes after the 2-byte ``11 <sub>`` header).
LEN2 = {0x1F, 0x21, 0x22, 0x32, 0x33}
LEN5 = set(range(0x14, 0x1C)) | {0x38}
LEN6 = {0x10, 0x11, 0x12, 0x29, 0x2D, 0x31, 0x34, 0x35}


def command_length(data: bytes, pos: int) -> int:
    """Length of the ``11`` command at ``pos`` (see the module docstring)."""
    sub = data[pos + 1]
    if sub in LEN2:
        return 2
    if sub in LEN5:
        return 5
    if sub in LEN6:
        return 6
    if sub == 0x37:
        return 7
    if sub == 0x3A:
        return 18
    if sub == 0x3E:
        return 4 + int.from_bytes(data[pos + 2:pos + 4], "big")
    if sub == 0x2A:
        variant = data[pos + 2]
        if variant in {4, 5, 6, 13, 14, 15}:
            return 11
        if variant == 21:
            return 9
        if variant == 24:
            return 5
        return 7
    return 4  # includes 0x00..0x0F, 0x13, 0x1c, 0x1e, 0x24..0x28, ...


def change_target(elf: ElfImage, change_id: int) -> int | None:
    """Resolve ``story_change_table[change_id]`` to a stream file offset."""
    if not 0 <= change_id < STORY_TABLE_ENTRIES:
        return None
    vaddr = elf.u32(STORY_TABLE_ADDR + change_id * 4)
    if not vaddr:
        return None
    target = vaddr - STREAM_DELTA
    if not STREAM_START <= target <= STREAM_END:
        return None
    return target


@dataclass(frozen=True)
class Jump:
    offset: int  # file offset of the ``11 3b`` / ``11 3c`` command
    kind: str  # "goto" (0x3b) or "gosub" (0x3c)
    change_id: int
    target: int | None  # file offset the VM would continue at
    source: int  # line index whose gap holds the jump (-1 before line 0)
    line: int  # first line index at/after the target
    # ``16 00`` guard: the jump only runs when the condition holds, otherwise
    # the VM skips to ``guard_skip``.  A guarded ``11 3b`` in the linear build
    # must not become an unconditional ``changeScene`` (see compile.write_scene),
    # or ``S_02_U05``/``S_02_U06`` turn into a s1479..s1482 loop.
    guarded: bool = False


@dataclass(frozen=True)
class Choice:
    """A ``16 00 1e`` answer diamond followed by two ``11 3b`` commands."""

    offset: int
    source: int  # line whose gap holds the test
    compare: int
    code: int
    targets: tuple[int, int]  # (true branch line, false branch line)
    target_offsets: tuple[int | None, int | None] = (None, None)


@dataclass
class Decoded:
    jumps: list[Jump]
    choices: list[Choice]
    zeros: list[int]
    text_spans: list[tuple[int, int]]
    errors: list[str]
    end: int
    # ``10 <chara> <expr> <flag>`` speaker-portrait commands:
    # (file offset, chara, expr, flag); see tools/port/portrait.py
    faces: list[tuple[int, int, int, int]] = field(default_factory=list)
    figure_retirements: list[int] = field(default_factory=list)


def _clamp_line(offsets: list[int], target: int) -> int:
    if not offsets:
        return 0
    return min(bisect.bisect_right(offsets, target), len(offsets) - 1)


def decode(elf: ElfImage) -> Decoded:
    """Walk the executable stream exactly once and collect its commands."""
    data = elf.data
    pos = CODE_START
    jumps: list[Jump] = []
    guards: list[tuple[int, int]] = []  # (if offset, skip target)
    choices: list[Choice] = []
    zeros: list[int] = []
    spans: list[tuple[int, int]] = []
    errors: list[str] = []
    faces: list[tuple[int, int, int, int]] = []
    figure_retirements: list[int] = []

    def text_end(start: int) -> int | None:
        found = data.find(b"\x0a\x00", start)
        return None if found < 0 else found + 2

    while pos < CODE_END:
        op = data[pos]
        if op == 0x11 and data[pos + 1] == 0x31:
            end = text_end(pos + 6)
            if end is None:
                errors.append(f"text at 0x{pos:06x} has no 0a00 terminator")
                break
            spans.append((pos + 6, end))
            pos = end
            continue
        if op == 0x11:
            sub = data[pos + 1]
            length = command_length(data, pos)
            if length < 2 or pos + length > CODE_END:
                errors.append(f"11 {sub:02x} at 0x{pos:06x} bad length {length}")
                break
            if sub in (0x3B, 0x3C):
                change_id = int.from_bytes(data[pos + 2:pos + 4], "big")
                jumps.append(Jump(
                    offset=pos,
                    kind="goto" if sub == 0x3B else "gosub",
                    change_id=change_id,
                    target=change_target(elf, change_id),
                    source=-1,
                    line=0,
                ))
            if sub == 0x29 and fade_retires_figure(int.from_bytes(data[pos + 2:pos + 4], "big")):
                figure_retirements.append(pos)
            elif pos == 0x1034A5 and sub == 0x2F:
                # The skipped opening insert cuts from the double figure to an empty storefront.
                figure_retirements.append(pos)
            pos += length
            continue
        if op == 0x16:
            payload = data[pos + 1]
            length = 10 if payload == 0 else (4 if payload == 3 else 1)
            if payload not in (0, 3):
                errors.append(f"16 {payload:02x} at 0x{pos:06x} unknown length")
            elif payload == 0:
                guards.append((pos, pos + 10 + int.from_bytes(data[pos + 8:pos + 10], "big")))
            if (payload == 0 and data[pos + 2] == 0x1E
                    and int.from_bytes(data[pos + 8:pos + 10], "big") == 4
                    and data[pos + 10:pos + 12] == b"\x11\x3b"
                    and data[pos + 14:pos + 16] == b"\x11\x3b"):
                code = int.from_bytes(data[pos + 4:pos + 8], "big")
                first = change_target(elf, int.from_bytes(data[pos + 12:pos + 14], "big"))
                second = change_target(elf, int.from_bytes(data[pos + 16:pos + 18], "big"))
                choices.append(Choice(
                    offset=pos,
                    source=-1,
                    compare=data[pos + 3],
                    code=code,
                    targets=(-1, -1),
                    target_offsets=(first, second),
                ))
            pos += length
            continue
        if op == 0x12:
            end = data.find(b"\0", pos + 1)
            if end < 0:
                errors.append(f"string at 0x{pos:06x} has no NUL")
                break
            # 0x12 carries an inline string.  The port lists item names from
            # these, so count it as text for line attribution.
            spans.append((pos + 1, end + 1))
            pos = end + 1
            continue
        if op == 0x10:
            faces.append((pos, data[pos + 1], data[pos + 2], data[pos + 3]))
            pos += 4
            continue
        if op in (0x13, 0x14):
            pos += 1
            continue
        if op == 0x00:
            zeros.append(pos)
            pos += 1
            continue
        if op == 0x15:
            pos += 2
            continue
        # Text without a fresh 11 31 header (a record split by 15 02).
        end = text_end(pos)
        if end is None:
            errors.append(f"inline text at 0x{pos:06x} has no 0a00 terminator")
            break
        spans.append((pos, end))
        pos = end

    if pos != CODE_END:
        errors.append(f"linear pass stopped at 0x{pos:06x}, expected 0x{CODE_END:06x}")
    if guards:
        jumps = [
            Jump(**{**jump.__dict__, "guarded": any(
                guard_start < jump.offset < skip for guard_start, skip in guards)})
            for jump in jumps
        ]
    return Decoded(jumps=jumps, choices=choices, zeros=zeros, text_spans=spans,
                   errors=errors, end=pos, faces=faces, figure_retirements=figure_retirements)


def weekly_entries(elf: ElfImage) -> list[int]:
    """Read the 222 ``map_scenario_ptr`` entries as file offsets."""
    found: list[int] = []
    for slot in range(WEEKLY_SLOTS):
        vaddr = elf.u32(WEEKLY_TABLE + slot * 4)
        if not vaddr:
            continue
        offset = vaddr - STREAM_DELTA
        if STREAM_START <= offset < CODE_END:
            found.append(offset)
    return found


def scan_choices(elf: ElfImage, lines) -> list[Choice]:
    """Find ``if (answer ...) goto A else goto B`` diamonds between lines.

    The linear pass sees most commands, but one large binary dispatch table
    before the 0x154580 diamond is data, not bytecode.  The gap scanner still
    sees the diamond's bytes; the choice is attached to the dialogue line that
    precedes it, exactly as the original block does.
    """
    offsets = [line.offset for line in lines]
    found: list[Choice] = []
    for start, end in iter_gaps(elf, lines):
        pos = start
        while pos + 18 <= end:
            if (elf.data[pos] == 0x16 and elf.data[pos + 1] == 0x00
                    and elf.data[pos + 2] == 0x1E
                    and elf.data[pos + 3] in {0, 1, 2, 3}
                    and int.from_bytes(elf.data[pos + 8:pos + 10], "big") == 4
                    and elf.data[pos + 10:pos + 12] == b"\x11\x3b"
                    and elf.data[pos + 14:pos + 16] == b"\x11\x3b"):
                code = int.from_bytes(elf.data[pos + 4:pos + 8], "big")
                first = change_target(elf, int.from_bytes(elf.data[pos + 12:pos + 14], "big"))
                second = change_target(elf, int.from_bytes(elf.data[pos + 16:pos + 18], "big"))
                if first is not None and second is not None:
                    source = min(max(bisect.bisect_right(offsets, pos) - 1, 0), len(lines) - 1)
                    found.append(Choice(
                        offset=pos,
                        source=source,
                        compare=elf.data[pos + 3],
                        code=code,
                        targets=(
                            _clamp_line(offsets, first),
                            _clamp_line(offsets, second),
                        ),
                        target_offsets=(first, second),
                    ))
                    pos += 18
                    continue
            pos += 1
    return found


@dataclass
class Event:
    offset: int
    kind: str  # line / goto / gosub / choice / zero
    line: object | None = None
    jump: Jump | None = None
    choice: Choice | None = None


@dataclass
class Range:
    start: int
    end: int
    lines: list = field(default_factory=list)
    events: list[Event] = field(default_factory=list)
    is_sub: bool = False
    name: str = ""
    choice: Choice | None = None
    three_way: tuple[Choice, ...] = ()
    index: int = 0

    def add_event(self, event: Event) -> None:
        self.events.append(event)

    def sort_events(self) -> None:
        order = {"goto": 0, "gosub": 0, "choice": 0, "zero": 0, "line": 1}
        self.events.sort(key=lambda event: (event.offset, order.get(event.kind, 2)))


@dataclass
class Program:
    ranges: list[Range]
    jumps: list[Jump]
    choices: list[Choice]
    decoded: Decoded
    weekly: list[int]
    gosub_targets: set[int]
    emitted_choices: list[Choice]
    skipped_choices: list[tuple[Choice, str]]
    line_to_range: dict[int, int]
    name_of_offset: dict[int, str]
    errors: list[str]

    def scene_at(self, offset: int | None) -> Range | None:
        if offset is None:
            return None
        for rng in self.ranges:
            if rng.start <= offset < rng.end:
                return rng
        return self.ranges[-1] if self.ranges else None


def _line_span_end(line) -> int:
    return int(line.text_id.split(":")[1].split("-")[1], 16)


def build_program(elf: ElfImage, lines) -> Program:
    """Decode the stream and build scene ranges / events / names."""
    decoded = decode(elf)
    data_offset = [line.offset for line in lines]
    zeros = decoded.zeros

    # Resolve jump line indexes now that the dialogue list is known.
    jumps: list[Jump] = []
    for jump in decoded.jumps:
        source = bisect.bisect_right(data_offset, jump.offset) - 1
        target = jump.target
        jumps.append(Jump(
            offset=jump.offset,
            kind=jump.kind,
            change_id=jump.change_id,
            target=target,
            source=source,
            line=_clamp_line(data_offset, target) if target is not None else -1,
            guarded=jump.guarded,
        ))
    decoded = Decoded(jumps=jumps, choices=decoded.choices, zeros=zeros,
                      text_spans=decoded.text_spans, errors=decoded.errors,
                      end=decoded.end, faces=decoded.faces,
                      figure_retirements=decoded.figure_retirements)

    choices = scan_choices(elf, lines)
    weekly = weekly_entries(elf)
    gosub_targets = {j.target for j in jumps if j.kind == "gosub" and j.target is not None}

    # Every real entry is a cut.  Every goto/choice cuts after its prompt line.
    cuts: set[int] = {CODE_START, CODE_END}
    for jump in jumps:
        if jump.target is not None and jump.target < CODE_END:
            cuts.add(jump.target)
    cuts.update(weekly)
    source_counts: dict[int, int] = {}
    for choice in choices:
        source_counts[choice.source] = source_counts.get(choice.source, 0) + 1
    for choice in choices:
        for target in choice.target_offsets:
            if target is not None and target < CODE_END:
                cuts.add(target)
        # A three-way dispatch needs the prompt to stop before its branch
        # bodies; a two-way choice is split naturally by the choice event.
        if source_counts[choice.source] > 1:
            if 0 <= choice.source + 1 < len(lines):
                cuts.add(lines[choice.source + 1].offset)
            else:
                cuts.add(CODE_END)
    for jump in jumps:
        if jump.kind != "goto":
            continue
        if 0 <= jump.source + 1 < len(lines):
            cuts.add(lines[jump.source + 1].offset)
        else:
            cuts.add(CODE_END)
    cuts = sorted(c for c in cuts if CODE_START <= c <= CODE_END)
    if CODE_END not in cuts:
        cuts.append(CODE_END)

    ranges: list[Range] = []
    for index, start in enumerate(cuts):
        end = cuts[index + 1] if index + 1 < len(cuts) else STREAM_END
        if index + 1 == len(cuts):
            end = STREAM_END
        lo = bisect.bisect_left(data_offset, start)
        hi = bisect.bisect_left(data_offset, end)
        rng = Range(start=start, end=end, lines=lines[lo:hi], index=index)
        rng.is_sub = start in gosub_targets
        ranges.append(rng)

    # Attach events that live in this range's byte interval.
    for rng in ranges:
        for line in rng.lines:
            rng.add_event(Event(offset=line.offset, kind="line", line=line))
        for jump in jumps:
            if rng.start <= jump.offset < rng.end:
                rng.add_event(Event(offset=jump.offset,
                                    kind="goto" if jump.kind == "goto" else "gosub",
                                    jump=jump))
        for zero in zeros:
            if rng.start <= zero < rng.end:
                rng.add_event(Event(offset=zero, kind="zero"))

    line_to_range: dict[int, int] = {}
    for rng in ranges:
        for line in rng.lines:
            line_to_range[line.index] = rng.index

    # Group choices by prompt line.  Three diamonds on the same line are the
    # 0x1a48ec three-way dispatch and cannot be expressed by a two-way choose.
    groups: dict[int, list[Choice]] = {}
    for choice in choices:
        groups.setdefault(choice.source, []).append(choice)
    emitted: list[Choice] = []
    skipped: list[tuple[Choice, str]] = []
    for source, group in groups.items():
        if len(group) > 1:
            for choice in group:
                skipped.append((choice, "three-way dispatch on the same prompt"))
            rng = ranges[line_to_range[lines[source].index]]
            rng.three_way = tuple(group)
            floor = _line_span_end(lines[source])
            rng.events = [
                event for event in rng.events
                if not (event.kind in ("goto", "zero") and event.offset > floor)
            ]
            continue
        choice = group[0]
        emitted.append(choice)
        rng = ranges[line_to_range[lines[choice.source].index]]
        rng.choice = choice
        prompt = lines[choice.source]
        # The choice is the exit of the prompt scene.  Gotchas:
        # - the 0x154580 diamond sits after a binary dispatch table, so its
        #   offset is far outside the prompt scene's byte interval;
        # - the 0x14f8be prompt and diamond are separated by a jump target.
        # In both cases the prompt line is the authoritative attachment point.
        floor = _line_span_end(prompt)
        rng.events = [
            event for event in rng.events
            if not (event.kind in ("goto", "zero") and event.offset > floor)
        ]
        rng.add_event(Event(offset=choice.offset, kind="choice", choice=choice))

    # A direct entry to the diamond's own range (0x14f8be) must also show the
    # choice; the prompt scene above is the normal path.
    for choice in emitted:
        diamond_range = None
        for rng in ranges:
            if rng.start <= choice.offset < rng.end:
                diamond_range = rng
                break
        if diamond_range is None or diamond_range.choice is choice:
            continue
        # Only add it when the diamond is inside an otherwise empty range.
        if not any(event.kind == "line" for event in diamond_range.events):
            diamond_range.choice = choice
            diamond_range.events = [
                event for event in diamond_range.events
                if not (event.kind in ("goto", "zero") and event.offset > choice.offset)
            ]
            diamond_range.add_event(Event(offset=choice.offset, kind="choice", choice=choice))

    for rng in ranges:
        rng.sort_events()

    # Default names, then stable names for the two verified choices.
    name_of_offset: dict[int, str] = {}
    used: set[str] = set()
    overrides: dict[int, str] = {}
    for choice in emitted:
        source_range = ranges[line_to_range[lines[choice.source].index]]
        if choice.offset == 0x14F8BE:
            overrides[source_range.start] = "s0424"
            names = ("s0426", "s0425")
        elif choice.offset == 0x154580:
            overrides[source_range.start] = "s0432"
            names = ("s0501", "s0503")
        else:
            continue
        for position, target in enumerate(choice.target_offsets):
            if target is None:
                continue
            target_range = None
            for rng in ranges:
                if rng.start <= target < rng.end:
                    target_range = rng
                    break
            if target_range is None or target_range is source_range:
                continue
            overrides[target_range.start] = names[position]
    used.update(overrides.values())
    for rng in ranges:
        if rng.start in overrides:
            name = overrides[rng.start]
        else:
            default = f"s{rng.index + 1:04d}"
            name = default if default not in used else f"s{rng.start:06x}"
        used.add(name)
        rng.name = name
        name_of_offset[rng.start] = name

    errors = list(decoded.errors)
    for jump in jumps:
        if jump.target is None:
            errors.append(f"jump 0x{jump.offset:06x} id {jump.change_id} unresolved")
        elif jump.target >= CODE_END:
            errors.append(f"jump 0x{jump.offset:06x} id {jump.change_id} "
                          f"targets data 0x{jump.target:06x}")
    return Program(
        ranges=ranges,
        jumps=jumps,
        choices=choices,
        decoded=decoded,
        weekly=weekly,
        gosub_targets=gosub_targets,
        emitted_choices=emitted,
        skipped_choices=skipped,
        line_to_range=line_to_range,
        name_of_offset=name_of_offset,
        errors=errors,
    )


def flow_report(elf: ElfImage, lines) -> dict:
    """Summarise the control-flow graph without changing the compiled script."""
    program = build_program(elf, lines)
    jumps = program.jumps
    return {
        "jumps": len(jumps),
        "gotos": sum(1 for jump in jumps if jump.kind == "goto"),
        "gosubs": sum(1 for jump in jumps if jump.kind == "gosub"),
        "targets": len({jump.target for jump in jumps if jump.target is not None}),
        "weekly_entries": len(program.weekly),
        "scenes": len(program.ranges),
        "choices": len(program.choices),
        "choices_emitted": len(program.emitted_choices),
        "choices_skipped": len(program.skipped_choices),
        "decode_errors": len(program.decoded.errors),
        "data_end": f"0x{program.decoded.end:06x}",
    }
