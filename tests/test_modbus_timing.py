"""Modbus timing defaults, overrides and initialization order."""

from __future__ import annotations

import pytest
from modbus_connection.mock import MockModbusUnit

from trovis_modbus import (
    DEFAULT_MODBUS_CONNECT_DELAY,
    DEFAULT_MODBUS_MESSAGE_SPACING,
    DEFAULT_MODBUS_TIMEOUT,
    Trovis557x,
)

from .conftest import COILS, HOLDING


def _timing(unit: MockModbusUnit) -> tuple[float | None, float | None, float]:
    return (
        unit.required_timeout,
        unit.required_connect_delay,
        unit.message_spacing,
    )


def test_public_timing_defaults() -> None:
    assert (
        DEFAULT_MODBUS_TIMEOUT,
        DEFAULT_MODBUS_CONNECT_DELAY,
        DEFAULT_MODBUS_MESSAGE_SPACING,
    ) == (5.0, 0.0, 0.2)


@pytest.mark.parametrize(
    "entry_point",
    ["constructor", "identify", "probe", "probe_with_identity", "create"],
)
@pytest.mark.parametrize(
    ("overrides", "expected"),
    [
        ({}, (5.0, 0.0, 0.2)),
        ({"timeout": 1.0}, (1.0, 0.0, 0.2)),
        ({"connect_delay": 0.15}, (5.0, 0.15, 0.2)),
        ({"message_spacing": 0.0}, (5.0, 0.0, 0.0)),
        (
            {"timeout": 3.5, "connect_delay": 0.1, "message_spacing": 0.05},
            (3.5, 0.1, 0.05),
        ),
        (
            {"timeout": 1.0, "connect_delay": 0.0, "message_spacing": 0.0},
            (1.0, 0.0, 0.0),
        ),
    ],
)
async def test_timing_applies_before_reads_and_survives_initialization(
    mock_modbus_unit: MockModbusUnit,
    monkeypatch: pytest.MonkeyPatch,
    entry_point: str,
    overrides: dict[str, float],
    expected: tuple[float, float, float],
) -> None:
    unit = mock_modbus_unit
    unit.holding.update(HOLDING)
    unit.coil.update(COILS)

    identity = None
    if entry_point == "probe_with_identity":
        identity = await Trovis557x.async_identify(unit, **overrides)
        unit.read_events.clear()

    # Start with different values to verify that requested values, including
    # zero and omitted parameters, are actually applied to the unit.
    unit.require_timeout(9.0)
    unit.require_connect_delay(0.9)
    unit.set_message_spacing(0.9)

    read_addresses: list[int] = []
    original_read = unit.read_holding_registers

    async def read_with_timing_check(address: int, count: int) -> list[int]:
        assert _timing(unit) == expected
        read_addresses.append(address)
        return await original_read(address, count)

    monkeypatch.setattr(unit, "read_holding_registers", read_with_timing_check)

    if entry_point == "constructor":
        device = Trovis557x(unit, model=5579, **overrides)
        await device.sensors.async_update(notify=False)
    elif entry_point == "identify":
        result = await Trovis557x.async_identify(unit, **overrides)
        assert (result.model, result.firmware) == (5579, 305)
        assert read_addresses == [0, 2]
    elif entry_point in {"probe", "probe_with_identity"}:
        probe = await Trovis557x.async_probe(unit, identity=identity, **overrides)
        assert (probe.model, probe.firmware) == (5579, 305)
        if entry_point == "probe_with_identity":
            assert not {0, 2}.intersection(read_addresses)
        else:
            assert read_addresses[:2] == [0, 2]
        assert "af1" in probe.detected_sensors
    else:
        device = await Trovis557x.async_create(unit, **overrides)
        assert (device.model, device.firmware_reference) == (5579, 305)
        assert read_addresses == [0, 2]
        await device.sensors.async_update(notify=False)

    assert read_addresses
    assert _timing(unit) == expected


@pytest.mark.parametrize("parameter", ["timeout", "connect_delay", "message_spacing"])
@pytest.mark.parametrize("value", [-0.1, float("nan"), float("inf")])
async def test_invalid_timing_does_not_change_unit_or_start_reads(
    mock_modbus_unit: MockModbusUnit,
    parameter: str,
    value: float,
) -> None:
    unit = mock_modbus_unit
    unit.require_timeout(9.0)
    unit.require_connect_delay(0.9)
    unit.set_message_spacing(0.9)

    with pytest.raises(ValueError, match=parameter):
        await Trovis557x.async_identify(unit, **{parameter: value})

    assert _timing(unit) == (9.0, 0.9, 0.9)
    assert not unit.read_events


def test_timing_methods_remain_optional(
    mock_modbus_unit: MockModbusUnit,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    unit = mock_modbus_unit
    monkeypatch.setattr(unit, "require_timeout", None)
    monkeypatch.setattr(unit, "require_connect_delay", None)
    monkeypatch.setattr(unit, "set_message_spacing", None)

    device = Trovis557x(unit, timeout=1.0, connect_delay=0.1, message_spacing=0.0)

    assert device.model == 5578
    assert _timing(unit) == (None, None, 0.0)
