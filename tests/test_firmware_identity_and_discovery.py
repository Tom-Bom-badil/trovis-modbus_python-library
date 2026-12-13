"""New firmware identity and strict Modbus 0x02 diagnostic contract tests."""

from __future__ import annotations

import pytest
from modbus_connection import IllegalDataAddressError, ModbusTimeoutError, ReadBlock
from modbus_connection.mock import MockModbusUnit

from trovis_modbus import Trovis557x
from trovis_modbus.utils import (
    MAX_DIAGNOSTIC_BLOCK_SIZE,
    async_confirm_illegal_addresses,
    async_read_identity,
    illegal_address_block,
)

from .conftest import HOLDING


async def test_safe_identity_before_first_poll(
    mock_modbus_unit: MockModbusUnit,
) -> None:
    mock_modbus_unit.holding.update(HOLDING)
    identity = await async_read_identity(mock_modbus_unit)
    assert (identity.model, identity.firmware) == (5579, 305)
    assert len(mock_modbus_unit.read_events) == 2
    assert [(e.address, e.count) for e in mock_modbus_unit.read_events] == [
        (0, 1),
        (2, 1),
    ]
    probe = await Trovis557x.async_probe(mock_modbus_unit)
    assert probe.model == 5579
    assert probe.firmware == 305


async def test_async_factory_rejects_mismatching_identity(
    mock_modbus_unit: MockModbusUnit,
) -> None:
    mock_modbus_unit.holding.update(HOLDING)
    with pytest.raises(ValueError, match="reconfigure"):
        await Trovis557x.async_create(mock_modbus_unit, model=5578)
    device = await Trovis557x.async_create(mock_modbus_unit, model=5579)
    assert device.firmware_reference == 305


def test_diagnostic_accepts_only_clean_single_space_0x02() -> None:
    block = ReadBlock("holding", 100, 6)
    assert illegal_address_block(IllegalDataAddressError(block=block)) == block
    assert illegal_address_block(ModbusTimeoutError("timeout")) is None
    assert illegal_address_block(IllegalDataAddressError()) is None
    assert (
        illegal_address_block(
            IllegalDataAddressError(
                block=ReadBlock("holding", 0, MAX_DIAGNOSTIC_BLOCK_SIZE + 1)
            )
        )
        is None
    )
    assert (
        illegal_address_block(
            IllegalDataAddressError(block=ReadBlock("discrete", 5, 2))
        )
        is None
    )


async def test_diagnostic_only_excludes_confirmed_addresses() -> None:
    class Unit:
        def __init__(self):
            self.seen = []

        async def read_holding_registers(self, address: int, count: int):
            self.seen.append(("holding", address, count))
            if address in {21, 24}:
                raise IllegalDataAddressError()
            return [0]

        async def read_coils(self, address: int, count: int):
            self.seen.append(("coil", address, count))
            return [False]

    unit = Unit()
    confirmed = await async_confirm_illegal_addresses(unit, ReadBlock("holding", 20, 5))
    assert confirmed == {21, 24}
    assert unit.seen == [("holding", address, 1) for address in range(20, 25)]
    assert not await async_confirm_illegal_addresses(unit, ReadBlock("coil", 50, 2))


async def test_diagnostic_aborts_without_learning_from_timeouts() -> None:
    class Unit:
        async def read_holding_registers(self, address: int, count: int):
            raise ModbusTimeoutError("lost link")

    with pytest.raises(ModbusTimeoutError):
        await async_confirm_illegal_addresses(Unit(), ReadBlock("holding", 0, 2))


@pytest.mark.parametrize(("model", "firmware"), [(5573, 212), (5575, 200)])
@pytest.mark.parametrize("excluded", [False, True])
async def test_legacy_sensor_probe_retains_readable_fields(
    mock_modbus_unit: MockModbusUnit,
    model: int,
    firmware: int,
    excluded: bool,
) -> None:
    mock_modbus_unit.holding.update(HOLDING)
    mock_modbus_unit.holding.update({0: model, 2: firmware, 16: 350})
    mock_modbus_unit.fail_read(41, IllegalDataAddressError())

    probe = await Trovis557x.async_probe(
        mock_modbus_unit,
        excluded_registers=(41,) if excluded else (),
    )

    assert (probe.model, probe.firmware) == (model, firmware)
    assert {"af1", "vf1", "ruef1"} <= set(probe.detected_sensors)
    assert "analog_input_voltage" not in probe.detected_sensors
    if excluded:
        assert all(
            not event.address <= 41 < event.address + event.count
            for event in mock_modbus_unit.read_events
        )
    else:
        assert any(
            event.address <= 41 < event.address + event.count
            for event in mock_modbus_unit.read_events
        )


async def test_probe_reuses_fresh_identity_without_reading_it_twice(
    mock_modbus_unit: MockModbusUnit,
) -> None:
    mock_modbus_unit.holding.update(HOLDING)
    identity = await Trovis557x.async_identify(mock_modbus_unit)
    mock_modbus_unit.read_events.clear()
    probe = await Trovis557x.async_probe(
        mock_modbus_unit,
        identity=identity,
        excluded_registers=(41,),
    )
    assert (probe.model, probe.firmware) == (identity.model, identity.firmware)
    assert "af1" in probe.detected_sensors
    assert all(
        event.address not in {0, 2}
        and not event.address <= 41 < event.address + event.count
        for event in mock_modbus_unit.read_events
    )


async def test_legacy_sensor_probe_keeps_values_before_transport_failure(
    mock_modbus_unit: MockModbusUnit,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mock_modbus_unit.holding.update(HOLDING)
    mock_modbus_unit.holding.update({0: 5573, 2: 212})
    mock_modbus_unit.fail_read(41, IllegalDataAddressError())
    original_read = mock_modbus_unit.read_holding_registers
    fallback_started = False

    async def read_with_timeout(address: int, count: int) -> list[int]:
        nonlocal fallback_started
        if fallback_started and address == 12 and count == 1:
            raise ModbusTimeoutError("link interrupted during discovery")
        try:
            return await original_read(address, count)
        except IllegalDataAddressError:
            fallback_started = True
            raise

    monkeypatch.setattr(mock_modbus_unit, "read_holding_registers", read_with_timeout)
    probe = await Trovis557x.async_probe(mock_modbus_unit)
    assert fallback_started
    assert "af1" in probe.detected_sensors
    assert "vf1" not in probe.detected_sensors
