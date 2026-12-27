"""Explicit TROVIS weekly program queries and verified single-day edits."""

from unittest.mock import AsyncMock

import pytest
from modbus_connection import ModbusExceptionError, ModbusTimeoutError
from modbus_connection.mock import MockModbusUnit, WriteEvent

from trovis_modbus import (
    Trovis557x,
    TrovisValueValidationError,
    TrovisWriteAccessDisabledError,
    TrovisWriteAccessError,
    TrovisWriteVerificationError,
    WeeklyProgram,
    supports_weekly_programs,
)


@pytest.mark.parametrize(
    ("model", "system", "keys"),
    [
        (5573, 116, ("rk1", "dhw")),  # DHW without circulation
        (55731, 19, ("dhw", "zp")),  # Rk2 is a DHW valve
        (5575, 30, ("rk2",)),  # Rk1 is a pre-controller
        (5576, 40, ("rk1", "rk2")),
        (5578, 61, ("rk1", "rk2", "rk3", "dhw", "zp")),
        (55781, 200, ("rk3", "dhw", "zp")),  # Rk1 is a buffer tank
        (5579, 136, ("rk1", "rk3", "dhw")),
        (5576, 61, ()),  # known system, unsupported model
        (5578, 999, ()),  # unknown system
    ],
)
async def test_program_keys_follow_technical_slots(
    unit: MockModbusUnit, model: int, system: int, keys: tuple[str, ...]
) -> None:
    device = Trovis557x(unit, model=model, firmware_reference=262)
    assert device.weekly_program_keys == ()
    unit.holding[1] = system
    await device.async_read_system_code()
    assert device.weekly_program_keys == keys
    assert [(e.address, e.count) for e in unit.read_events] == [(1, 1)]


async def test_explicit_reads_cover_only_the_requested_program(
    unit: MockModbusUnit,
) -> None:
    unit.holding.update({0: 5578, 1: 61, 2: 262})
    writes = []
    unit.on_write(writes.append)
    device = await Trovis557x.async_create(unit)
    await device.async_update()
    assert all(
        e.address + e.count <= 2999 or e.address >= 3209 for e in unit.read_events
    )

    starts = {"rk1": 2999, "rk2": 3041, "rk3": 3083, "dhw": 3125, "zp": 3167}
    for key, start in starts.items():
        unit.read_events.clear()
        program = await device.async_read_weekly_program(key)
        assert program.hours == 0
        assert [(e.register_type, e.address, e.count) for e in unit.read_events] == [
            ("holding", start + offset, 14) for offset in (0, 14, 28)
        ]
    assert not writes


async def test_windows_span_blocks_and_end_at_midnight(unit: MockModbusUnit) -> None:
    device = Trovis557x(unit, model=5573, firmware_reference=186)
    unit.holding[1] = 21
    await device.async_read_system_code()
    words = [0] * 42
    words[0] = 0b1101
    words[13:15] = [0x8000, 3]  # Wednesday crosses an FC03 request boundary.
    words[36:] = [0xFFFF] * 6
    unit.holding[2999] = words
    program = await device.async_read_weekly_program("rk1")
    assert isinstance(program, WeeklyProgram)
    assert program.hours == 25.5
    assert program.days == {
        "monday": ["00:00-00:15", "00:30-01:00"],
        "tuesday": [],
        "wednesday": ["07:45-08:30"],
        "thursday": [],
        "friday": [],
        "saturday": [],
        "sunday": ["00:00-24:00"],
    }


async def test_unsupported_programs_never_touch_the_bus(unit: MockModbusUnit) -> None:
    assert supports_weekly_programs(186)
    for invalid in (None, "233", True, 184, 185):
        assert not supports_weekly_programs(invalid)
    unit.holding[1] = 21
    for firmware, keys in [(None, ()), (185, ()), (186, ("rk1", "zp"))]:
        device = Trovis557x(
            unit, model=5573, firmware_reference=firmware, excluded_registers={3166}
        )
        await device.async_read_system_code()
        unit.read_events.clear()
        assert device.weekly_program_keys == keys
        for key in ("rk1", "rk2", "dhw", "unknown"):
            if key in keys:
                continue
            with pytest.raises(ValueError):
                await device.async_read_weekly_program(key)
        assert not unit.read_events


async def test_malformed_block_or_timeout_stops_the_read(
    unit: MockModbusUnit, monkeypatch: pytest.MonkeyPatch
) -> None:
    device = Trovis557x(unit, model=5573, firmware_reference=233)
    unit.holding[1] = 21
    await device.async_read_system_code()
    for block in (None, [0] * 13, [0] * 15, [-1] * 14, [65536] * 14, [True] * 14):
        read = AsyncMock(side_effect=[[0] * 14, block])
        monkeypatch.setattr(unit, "read_holding_registers", read)
        with pytest.raises(ValueError):
            await device.async_read_weekly_program("zp")
        assert read.await_count == 2

    read = AsyncMock(side_effect=ModbusTimeoutError())
    monkeypatch.setattr(unit, "read_holding_registers", read)
    with pytest.raises(ModbusTimeoutError):
        await device.async_read_weekly_program("zp")
    read.assert_awaited_once()


@pytest.fixture
async def editor(unit: MockModbusUnit) -> Trovis557x:
    device = Trovis557x(unit, model=5573, firmware_reference=233)
    unit.holding.update({0: 5573, 1: 21, 2: 233})
    await device.async_read_system_code()
    await device.async_enable_writing(42)
    return device


@pytest.mark.parametrize(("address", "changed"), [(0, 5576), (2, 185), (2, 234)])
async def test_polled_identity_mismatch_disables_programs(
    editor: Trovis557x, unit: MockModbusUnit, address: int, changed: int
) -> None:
    expected = await editor.async_read_weekly_program("zp")
    unit.holding[address] = changed
    await editor.async_update()
    unit.read_events.clear()
    assert editor.weekly_program_keys == ()
    with pytest.raises(TrovisValueValidationError):
        await editor.async_write_weekly_program_day(
            "zp", "monday", ["06:00-20:00"], expected, 42
        )
    assert not unit.read_events


@pytest.mark.parametrize(
    ("address", "changed"), [(0, 55731), (1, 10), (1, 22), (2, 185), (2, 234)]
)
async def test_changed_profile_between_polls_blocks_access_refresh(
    editor: Trovis557x, unit: MockModbusUnit, address: int, changed: int
) -> None:
    expected = await editor.async_read_weekly_program("zp")
    unit.holding[address] = changed
    writes = []
    unit.on_write(writes.append)
    with pytest.raises(TrovisValueValidationError):
        await editor.async_write_weekly_program_day(
            "zp", "monday", ["06:00-20:00"], expected, 42
        )
    assert not writes


@pytest.mark.parametrize("excluded", [0, 2, 144])
async def test_excluded_write_prerequisite_still_allows_program_reads(
    unit: MockModbusUnit, excluded: int
) -> None:
    unit.holding.update({0: 5573, 1: 21, 2: 233})
    device = Trovis557x(
        unit, model=5573, firmware_reference=233, excluded_registers={excluded}
    )
    await device.async_read_system_code()
    await device.async_enable_writing(42)
    unit.read_events.clear()
    writes = []
    unit.on_write(writes.append)
    expected = await device.async_read_weekly_program("zp")
    with pytest.raises(TrovisValueValidationError):
        await device.async_write_weekly_program_day(
            "zp", "monday", ["06:00-20:00"], expected, 42
        )
    assert not writes
    assert all(
        excluded not in range(e.address, e.address + e.count) for e in unit.read_events
    )


@pytest.mark.parametrize(
    ("key", "start", "day", "offset", "windows", "words"),
    [
        ("rk1", 2999, "monday", 0, ["00:00-24:00"], [0xFFFF] * 6),
        (
            "dhw",
            3125,
            "wednesday",
            12,
            ["00:00-00:15", "07:45-08:30", "23:45-24:00"],
            [1, 0x8000, 3, 0, 0, 0x8000],
        ),
        ("zp", 3167, "sunday", 36, [], [0] * 6),
    ],
)
async def test_write_only_one_day_and_verify_week(
    editor: Trovis557x,
    unit: MockModbusUnit,
    key: str,
    start: int,
    day: str,
    offset: int,
    windows: list[str],
    words: list[int],
) -> None:
    unit.holding[start + offset] = 2
    unit.holding[start + 6] = 1  # Unrelated Tuesday.
    expected = await editor.async_read_weekly_program(key)
    writes = []
    unit.on_write(writes.append)
    unit.read_events.clear()

    result = await editor.async_write_weekly_program_day(
        key, day, windows, expected, 42
    )

    assert [(e.address, e.values, e.function_code) for e in writes] == [
        (144, [42], 6),
        (start + offset, words, 16),
    ]
    week = [(start + index, 14) for index in (0, 14, 28)]
    reads = [(e.address, e.count) for e in unit.read_events]
    assert reads == week + [(0, 3), (144, 1)] + week
    assert expected.days[day] == ["00:15-00:30"]
    assert result.days == {**expected.days, day: windows}
    assert result.hours == (1 + sum(word.bit_count() for word in words)) / 4


async def test_invalid_edits_never_touch_the_bus(
    editor: Trovis557x, unit: MockModbusUnit
) -> None:
    expected = await editor.async_read_weekly_program("rk1")
    unit.read_events.clear()
    writes = []
    unit.on_write(writes.append)
    for windows in (
        None,
        "06:00-09:00",
        [None],
        ["6:00-09:00"],
        ["06:05-09:00"],
        ["24:00-24:00"],
        ["23:45-24:15"],
        ["22:00-01:00"],
        ["00:00-00:00"],
        ["00:00-02:00", "01:45-03:00"],
        ["00:00-02:00", "02:00-04:00"],
        ["10:00-11:00", "00:00-01:00"],
        ["00:00-01:00", "02:00-03:00", "04:00-05:00", "06:00-07:00"],
    ):
        with pytest.raises(TrovisValueValidationError):
            await editor.async_write_weekly_program_day(
                "rk1", "monday", windows, expected, 42
            )
    for args in (
        ("rk2", "monday", expected, 42),
        ("rk1", "Monday", expected, 42),
        ("rk1", "monday", None, 42),
        ("rk1", "monday", expected, 0),
    ):
        key, day, snapshot, code = args
        with pytest.raises(ValueError):
            await editor.async_write_weekly_program_day(key, day, [], snapshot, code)
    assert not unit.read_events
    assert not writes


async def test_no_access_refresh_for_identical_stale_or_locked_edits(
    editor: Trovis557x,
    unit: MockModbusUnit,
) -> None:
    expected = await editor.async_read_weekly_program("zp")
    writes = []
    unit.on_write(writes.append)
    write = editor.async_write_weekly_program_day
    assert await write("zp", "monday", [], expected, 42) == expected
    unit.holding[3167 + 41] = 1
    with pytest.raises(TrovisValueValidationError, match="changed"):
        await write("zp", "monday", [], expected, 42)
    assert not writes
    await editor.async_disable_writing()
    writes.clear()
    unit.read_events.clear()
    with pytest.raises(TrovisWriteAccessDisabledError):
        await write("zp", "monday", ["01:00-02:00"], expected, 42)
    assert not writes
    assert not unit.read_events


async def test_access_denial_prevents_day_write(
    editor: Trovis557x,
    unit: MockModbusUnit,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    expected = await editor.async_read_weekly_program("dhw")
    unit.holding[144] = 0
    monkeypatch.setattr(unit, "write_register", AsyncMock())
    write = AsyncMock()
    monkeypatch.setattr(unit, "write_registers", write)
    with pytest.raises(TrovisWriteAccessError):
        await editor.async_write_weekly_program_day(
            "dhw", "friday", ["06:00-22:00"], expected, 42
        )
    write.assert_not_awaited()


@pytest.mark.parametrize("outcome", ["lost_ack", "ignored", "other_day", "unreadable"])
async def test_uncertain_edits_never_retry(
    editor: Trovis557x,
    unit: MockModbusUnit,
    monkeypatch: pytest.MonkeyPatch,
    outcome: str,
) -> None:
    expected = await editor.async_read_weekly_program("rk1")
    original = unit.write_registers

    async def simulate(address: int, words: list[int]) -> None:
        if outcome != "ignored":
            await original(address, words)
        if outcome == "other_day":
            unit.holding[2999 + 41] = 1
            return
        if outcome == "unreadable":
            monkeypatch.setattr(
                unit,
                "read_holding_registers",
                AsyncMock(side_effect=ModbusTimeoutError()),
            )
        raise ModbusTimeoutError()

    write = AsyncMock(side_effect=simulate)
    monkeypatch.setattr(unit, "write_registers", write)
    edit = editor.async_write_weekly_program_day(
        "rk1", "monday", ["06:00-22:00"], expected, 42
    )
    if outcome == "lost_ack":
        assert (await edit).hours == 16
    else:
        with pytest.raises(TrovisWriteVerificationError):
            await edit
    write.assert_awaited_once_with(2999, [0, 0xFF00, 0xFFFF, 0xFFFF, 0xFFFF, 0xFF])


@pytest.mark.parametrize("code", [5, 11])
@pytest.mark.parametrize("applied", [True, False])
async def test_ambiguous_exception_verifies_instead_of_resending(
    editor: Trovis557x, unit: MockModbusUnit, code: int, applied: bool
) -> None:
    expected = await editor.async_read_weekly_program("zp")
    writes = []

    def ambiguous(event: WriteEvent) -> None:
        if event.function_code == 16:
            writes.append(event)
            if not applied:
                unit.holding.update({event.address + i: 0 for i in range(6)})
            raise ModbusExceptionError(code)

    unit.on_write(ambiguous)
    edit = editor.async_write_weekly_program_day(
        "zp", "monday", ["06:00-20:00"], expected, 42
    )
    if applied:
        assert (await edit).hours == 14
    else:
        with pytest.raises(TrovisWriteVerificationError):
            await edit
    assert len(writes) == 1


async def test_definite_rejection_does_not_read_back(
    editor: Trovis557x, unit: MockModbusUnit
) -> None:
    expected = await editor.async_read_weekly_program("zp")
    unit.fail_write(3167, ModbusExceptionError(2))
    with pytest.raises(ModbusExceptionError) as exc:
        await editor.async_write_weekly_program_day(
            "zp", "monday", ["06:00-20:00"], expected, 42
        )
    assert exc.value.exception_code == 2
    assert unit.read_events[-1].address == 144


@pytest.mark.parametrize("lock_at", [2999 + 28, 0, 144])
async def test_lock_during_preflight_prevents_further_writes(
    editor: Trovis557x,
    unit: MockModbusUnit,
    monkeypatch: pytest.MonkeyPatch,
    lock_at: int,
) -> None:
    expected = await editor.async_read_weekly_program("rk1")
    original = unit.read_holding_registers
    writes = []
    unit.on_write(writes.append)

    async def disable_after_read(address: int, count: int) -> list[int]:
        block = await original(address, count)
        if address == lock_at:
            monkeypatch.setattr(unit, "read_holding_registers", original)
            await editor.async_disable_writing()
            writes.clear()
        return block

    monkeypatch.setattr(unit, "read_holding_registers", disable_after_read)
    with pytest.raises(TrovisWriteAccessDisabledError):
        await editor.async_write_weekly_program_day(
            "rk1", "monday", ["06:00-22:00"], expected, 42
        )
    assert not writes


async def test_single_attempt_writer_replaces_transport_even_when_busy(
    editor: Trovis557x, unit: MockModbusUnit
) -> None:
    expected = await editor.async_read_weekly_program("rk1")
    write_once = AsyncMock(side_effect=ModbusExceptionError(6))
    writes = []
    unit.on_write(writes.append)
    with pytest.raises(ModbusExceptionError):
        await editor.async_write_weekly_program_day(
            "rk1",
            "monday",
            ["00:00-00:15"],
            expected,
            42,
            write_once=write_once,
        )
    write_once.assert_awaited_once_with(2999, [1, 0, 0, 0, 0, 0])
    assert [event.function_code for event in writes] == [6]


@pytest.mark.parametrize("stop_at", [0, 144])
async def test_consumer_unload_during_preflight(
    editor: Trovis557x,
    unit: MockModbusUnit,
    monkeypatch: pytest.MonkeyPatch,
    stop_at: int,
) -> None:
    expected = await editor.async_read_weekly_program("rk1")
    original = unit.read_holding_registers
    writes = []
    unit.on_write(writes.append)
    unloading = False

    async def read(address: int, count: int) -> list[int]:
        nonlocal unloading
        values = await original(address, count)
        unloading |= address == stop_at
        # The revoked grant must not be re-sent after a negative readback.
        return [0] if address == 144 and unloading else values

    def check_ready() -> None:
        if unloading:
            raise RuntimeError("unloading")

    monkeypatch.setattr(unit, "read_holding_registers", read)
    with pytest.raises(RuntimeError, match="unloading"):
        await editor.async_write_weekly_program_day(
            "rk1",
            "monday",
            ["00:00-00:15"],
            expected,
            42,
            check_ready=check_ready,
        )
    assert [event.function_code for event in writes] == ([] if stop_at == 0 else [6])
