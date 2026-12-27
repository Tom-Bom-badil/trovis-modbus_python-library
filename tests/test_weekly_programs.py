"""Explicit, read-only TROVIS weekly program queries."""

from unittest.mock import AsyncMock

import pytest
from modbus_connection import ModbusTimeoutError
from modbus_connection.mock import MockModbusUnit

from trovis_modbus import Trovis557x, WeeklyProgram, supports_weekly_programs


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
