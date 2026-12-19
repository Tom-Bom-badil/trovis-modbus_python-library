"""Mandatory topology discovery independently of pooled Modbus reads."""

from __future__ import annotations

import pytest
from modbus_connection import IllegalDataAddressError
from modbus_connection.mock import MockModbusUnit

from trovis_modbus import Trovis557x

from .conftest import HOLDING


@pytest.mark.parametrize(
    ("model", "system", "control_slots", "valve_slots"),
    [
        (5576, 21, (1, 4), (1,)),
        (5578, 110, (1, 4), (1, 2)),
        (5579, 40, (1, 2), (1, 2)),
    ],
)
async def test_single_system_code_read_caches_topology(
    mock_modbus_unit: MockModbusUnit,
    model: int,
    system: int,
    control_slots: tuple[int, ...],
    valve_slots: tuple[int, ...],
) -> None:
    mock_modbus_unit.holding.update(HOLDING)
    mock_modbus_unit.holding.update({0: model, 1: system})
    device = Trovis557x(mock_modbus_unit, model=model)

    assert device.configuration_topology is None
    assert await device.async_read_system_code() == pytest.approx(system / 10)
    assert device.info.system_code == pytest.approx(system / 10)
    assert device.control_circuit_indices == control_slots
    assert device.valve_control_circuit_indices == valve_slots
    assert [(e.address, e.count) for e in mock_modbus_unit.read_events] == [(1, 1)]


async def test_system_code_read_recovers_after_failed_pool(
    mock_modbus_unit: MockModbusUnit,
) -> None:
    mock_modbus_unit.holding.update(HOLDING)
    mock_modbus_unit.holding[0] = 5576
    mock_modbus_unit.fail_read(0, IllegalDataAddressError())
    device = Trovis557x(mock_modbus_unit, model=5576)

    with pytest.raises(IllegalDataAddressError):
        await device.async_update()
    assert device.configuration_topology is None

    mock_modbus_unit.read_events.clear()
    await device.async_read_system_code()
    assert device.control_circuit_indices == (1, 4)
    assert device.valve_control_circuit_indices == (1,)
    assert [(e.address, e.count) for e in mock_modbus_unit.read_events] == [(1, 1)]


async def test_system_code_read_does_not_ignore_exclusions(
    mock_modbus_unit: MockModbusUnit,
) -> None:
    device = Trovis557x(mock_modbus_unit, model=5576, excluded_registers={1})

    with pytest.raises(ValueError, match="HR40002"):
        await device.async_read_system_code()
    assert not mock_modbus_unit.read_events


async def test_system_code_failure_does_not_invent_topology(
    mock_modbus_unit: MockModbusUnit,
) -> None:
    mock_modbus_unit.fail_read(1, IllegalDataAddressError())
    device = Trovis557x(mock_modbus_unit, model=5576)

    with pytest.raises(IllegalDataAddressError):
        await device.async_read_system_code()
    assert device.configuration_topology is None
