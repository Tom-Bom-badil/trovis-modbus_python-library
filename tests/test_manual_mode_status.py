"""Model-specific manual-mode flags and safe coil polling."""

from __future__ import annotations

import pytest
from modbus_connection import ModbusTimeoutError
from modbus_connection.mock import MockModbusUnit

from trovis_modbus import Trovis557x
from trovis_modbus.configurations.address_ranges import (
    COIL_RANGES_2_RK,
    is_span_readable,
    ranges_for_model,
)

from .conftest import COILS, HOLDING


@pytest.mark.parametrize("model", (5573, 55731))
@pytest.mark.parametrize("firmware", (None, 190, 212, 263))
async def test_common_manual_mode(
    mock_modbus_unit: MockModbusUnit, model: int, firmware: int | None
) -> None:
    mock_modbus_unit.holding.update(HOLDING)
    mock_modbus_unit.coil.update(COILS)
    mock_modbus_unit.coil[4] = True
    mock_modbus_unit.coil[8] = True

    device = Trovis557x(mock_modbus_unit, model=model, firmware_reference=firmware)
    # The coarse base profile has no hand-mode special case; the effective
    # gaps are derived from the explicit coil overrides.
    assert ranges_for_model(model)[1] is COIL_RANGES_2_RK
    assert device.controller.coil_ranges[:2] == ((0, 4), (8, 8))
    assert not device.excluded_coils
    for address in (5, 6, 7):
        mock_modbus_unit.fail_read(
            address,
            ModbusTimeoutError("Unsupported manual status"),
            register_type="coil",
        )
    assert device.controller.is_field_readable("manual_active")
    assert device.controller.resolved_fields["manual_active"].address == 4
    assert device.controller.require_metadata_for("manual_active").maker_reference == 5
    for component in (device.rk1, device.rk2, device.rk3, device.rk4):
        assert not component.is_field_readable("manual_active")

    await device.async_update()

    assert device.controller.manual_active is True
    assert device.controller.summer_active is True
    coil_reads = {
        (event.address, event.count)
        for event in mock_modbus_unit.read_events
        if event.register_type == "coil"
    }
    assert (0, 5) in coil_reads
    assert (8, 1) in coil_reads
    assert all(
        {5, 6, 7}.isdisjoint(range(address, address + count))
        for address, count in coil_reads
    )


@pytest.mark.parametrize("model", (5575, 5576, 5578, 55781, 5579))
def test_other_models_keep_circuit_flags(
    mock_modbus_unit: MockModbusUnit, model: int
) -> None:
    device = Trovis557x(mock_modbus_unit, model=model, firmware_reference=263)
    ranges = device.controller.coil_ranges
    if model in (5575, 5576):
        assert is_span_readable(0, 6, ranges)
        assert not is_span_readable(6, 1, ranges)
        assert is_span_readable(7, 2, ranges)
    else:
        assert is_span_readable(0, 9, ranges)
    assert not device.controller.is_field_readable("manual_active")
    for address, component in enumerate(
        (device.rk1, device.rk2, device.rk3, device.rk4), start=4
    ):
        if component not in device.components:
            assert not component.is_field_readable("manual_active")
            continue
        assert component.is_field_readable("manual_active")
        assert component.resolved_fields["manual_active"].address == address


@pytest.mark.parametrize("model", (5573, 55731))
async def test_cl5_explicit_exclusion_is_respected(
    mock_modbus_unit: MockModbusUnit, model: int
) -> None:
    mock_modbus_unit.holding.update(HOLDING)
    mock_modbus_unit.coil.update(COILS)
    device = Trovis557x(mock_modbus_unit, model=model, excluded_coils={4})

    assert not device.controller.is_field_readable("manual_active")
    await device.async_update()

    for event in mock_modbus_unit.read_events:
        if event.register_type == "coil":
            assert {4, 5, 6, 7}.isdisjoint(
                range(event.address, event.address + event.count)
            )
