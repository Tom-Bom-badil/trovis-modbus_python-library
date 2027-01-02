"""Tests for TROVIS address ranges as field-availability maps."""

from __future__ import annotations

import pytest
from modbus_connection.mock import MockModbusUnit

from trovis_modbus import OperatingMode, Trovis557x, TrovisValueValidationError
from trovis_modbus.addresses import coil_address
from trovis_modbus.configurations.address_ranges import (
    COIL_RANGES_2_RK,
    COIL_RANGES_3_RK,
    COIL_RANGES_5573_55731,
    COIL_RANGES_5575_5576,
    REGISTER_RANGES_3_RK,
    control_circuit_count,
    is_span_readable,
    ranges_for_model,
)

from .conftest import COILS, HOLDING


def test_span_must_fit_completely_inside_one_range() -> None:
    ranges = ((0, 5), (10, 20))

    assert is_span_readable(0, 1, ranges)
    assert is_span_readable(3, 3, ranges)
    assert is_span_readable(10, 11, ranges)
    assert not is_span_readable(5, 2, ranges)
    assert not is_span_readable(6, 1, ranges)


def test_5575_5576_add_room_panel_coils_without_widening_5573_ranges() -> None:
    """CL703/704 are safe only on the documented two-Rk model family."""
    cl703 = coil_address(703)
    cl704 = coil_address(704)

    assert not is_span_readable(cl703, 1, COIL_RANGES_2_RK)
    assert not is_span_readable(cl704, 1, COIL_RANGES_2_RK)
    assert is_span_readable(cl703, 1, COIL_RANGES_5575_5576)
    assert is_span_readable(cl704, 1, COIL_RANGES_5575_5576)
    assert ranges_for_model(5573)[1] is COIL_RANGES_5573_55731
    assert ranges_for_model(55731)[1] is COIL_RANGES_5573_55731
    assert ranges_for_model(5575)[1] is COIL_RANGES_5575_5576
    assert ranges_for_model(5576)[1] is COIL_RANGES_5575_5576


def test_extended_model_raw_values_use_family_ranges() -> None:
    assert ranges_for_model(55781) == (REGISTER_RANGES_3_RK, COIL_RANGES_3_RK)
    assert control_circuit_count(55781) == 3
    assert control_circuit_count(55731) == 2


def test_ranges_must_be_configured_before_read_layout(
    mock_modbus_unit,
) -> None:
    from trovis_modbus import Functions

    functions = Functions(mock_modbus_unit)
    _ = functions._read_items  # build and cache the read layout

    register_ranges, coil_ranges = ranges_for_model(5578)
    try:
        functions.configure_readable_ranges(register_ranges, coil_ranges)
    except RuntimeError as err:
        assert "before the first read layout" in str(err)
    else:
        raise AssertionError("late range configuration must fail")


@pytest.mark.parametrize("model", (5573, 55731, 5575, 5576, 5578, 55781, 5579))
@pytest.mark.parametrize("firmware", (None, 212, 263))
async def test_rk3_availability_follows_model_capacity(
    mock_modbus_unit: MockModbusUnit, model: int, firmware: int | None
) -> None:
    mock_modbus_unit.holding.update(HOLDING | {0: model, 2: firmware or 263})
    mock_modbus_unit.coil.update(COILS)
    device = Trovis557x(mock_modbus_unit, model=model, firmware_reference=firmware)
    has_rk3 = control_circuit_count(model) == 3
    assert (device.rk3 in device.control_circuits) == has_rk3
    assert (device.rk3 in device.components) == has_rk3
    assert device.rk1.readable_field_names
    assert device.rk2.readable_field_names
    assert device.rk4.readable_field_names

    await device.async_update()
    if has_rk3:
        assert device.rk3.is_field_readable("manual_active")
        assert device.rk3.resolved_fields["manual_active"].address == 6
        assert device.rk3.is_field_readable("flow_setpoint")
        assert device.rk3.is_field_readable("valve_setpoint")
        return

    # The attribute remains, but no register/coil can be accessed through it.
    assert device.rk3.readable_field_names == frozenset()
    assert device.rk3.resolved_fields == {}
    assert device.rk3.register_ranges == ()
    assert device.rk3.coil_ranges == ()
    assert device.rk3.valve_setpoint is None
    assert not device.rk3.is_field_readable("mode")

    # The model's existing CL6–8 gap is independent of the placeholder.
    coil_reads = {
        (event.address, event.count)
        for event in mock_modbus_unit.read_events
        if event.register_type == "coil"
    }
    if model in (5573, 55731):
        assert (0, 5) in coil_reads
        assert (8, 1) in coil_reads
        assert all(
            {5, 6, 7}.isdisjoint(range(address, address + count))
            for address, count in coil_reads
        )
    else:
        assert (0, 9) in coil_reads

    # Even explicitly addressing the inactive placeholder sends no Modbus IO,
    # including no global access-code write.
    writes = []
    mock_modbus_unit.on_write(writes.append)
    mock_modbus_unit.read_events.clear()
    await device.rk3.async_update()
    with pytest.raises(AttributeError, match="not available"):
        await device.rk3.write("valve_setpoint", 50)
    with pytest.raises(AttributeError, match="not available"):
        await device.rk3.async_write_datapoint("valve_setpoint", 50)
    with pytest.raises((AttributeError, TrovisValueValidationError)):
        await device.rk3.async_set_operating_mode(OperatingMode.DAY)
    assert not mock_modbus_unit.read_events
    assert not writes
