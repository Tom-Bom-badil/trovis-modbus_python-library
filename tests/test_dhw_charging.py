"""CO4 parameters and independent pump outputs on the TROVIS 5573."""

from __future__ import annotations

import pytest
from modbus_connection.mock import MockModbusUnit

from trovis_modbus import PumpControlMode, Trovis557x, TrovisValueValidationError

from .conftest import COILS, HOLDING


def _device(
    unit: MockModbusUnit, firmware: int = 233, system: int = 21, **kwargs
) -> Trovis557x:
    unit.holding.update(HOLDING)
    unit.holding.update({0: 5573, 1: system, 2: firmware, 1833: 10, 1834: 405})
    unit.coil.update(COILS)
    unit.coil.update(
        {56: True, 59: True, 95: True, 1829: False, 1830: True, 1834: False}
    )
    return Trovis557x(unit, model=5573, firmware_reference=firmware, **kwargs)


@pytest.mark.parametrize("firmware", (214, 233, 254))
async def test_settings_are_not_pump_states(
    unit: MockModbusUnit, firmware: int
) -> None:
    device = _device(unit, firmware, excluded_coils=range(401, 414))
    await device.async_update()
    assert device.rk1.pump_running is True
    assert device.rk1.pump_control_mode is PumpControlMode.AUTO
    assert device.rk4.storage_tank_charging_pump_running is True
    assert device.rk4.parallel_pump_operation_enabled is False
    assert device.rk4.parallel_pump_abort_time == 10
    assert device.rk4.parallel_pump_flow_limit == 40.5
    assert device.rk4.circulation_during_charging is False
    assert device.intermediate_heating_field == "intermediate_heating_operation"
    assert device.intermediate_heating_available
    assert device.rk4.intermediate_heating_operation is True

    unit.coil.update({56: False, 59: False, 1829: True, 1830: False, 1834: True})
    await device.async_update()
    assert device.rk1.pump_running is False
    assert device.rk4.parallel_pump_operation_enabled is True
    assert device.rk4.intermediate_heating_operation is False
    assert device.rk4.circulation_during_charging is True


async def test_verified_charging_writes(
    unit: MockModbusUnit,
) -> None:
    device = _device(unit, excluded_coils={406})
    await device.async_update()
    ww = device.rk4
    assert await ww.async_write_datapoint("parallel_pump_abort_time", 0)
    assert await ww.async_write_datapoint("parallel_pump_flow_limit", 42.5)
    assert await ww.async_write_datapoint("circulation_during_charging", True)
    assert await ww.async_write_datapoint(device.intermediate_heating_field, False)
    assert unit.holding[1833] == 0
    assert unit.holding[1834] == 425
    assert unit.coil[1834] is True
    assert unit.coil[1830] is False


@pytest.mark.parametrize(
    ("system", "parallel", "circulation"),
    [(21, True, True), (20, False, True), (41, True, False), (10, False, False)],
)
async def test_systems(
    unit: MockModbusUnit, system: int, parallel: bool, circulation: bool
) -> None:
    device = _device(unit, system=system)
    assert not device.dhw_charging_field_available("parallel_pump_flow_limit")
    await device.async_update()
    for field in (
        "parallel_pump_operation_enabled",
        "parallel_pump_abort_time",
        "parallel_pump_flow_limit",
    ):
        assert device.dhw_charging_field_available(field) is parallel
    assert (
        device.dhw_charging_field_available("circulation_during_charging")
        is circulation
    )
    assert not device.dhw_charging_field_available("setpoint_day")


async def test_exclusions_and_primary_preference(unit: MockModbusUnit) -> None:
    device = _device(unit, 254, excluded_registers={1833}, excluded_coils={1834})
    await device.async_update()
    assert device.intermediate_heating_field == "intermediate_heating_function_enabled"
    assert not device.dhw_charging_field_available("parallel_pump_abort_time")
    assert device.dhw_charging_field_available("parallel_pump_flow_limit")
    assert not device.dhw_charging_field_available("circulation_during_charging")
    device = _device(unit, excluded_coils={406, 1830})
    await device.async_update()
    assert device.intermediate_heating_field is None
    assert not device.intermediate_heating_available


async def test_unknown_profile_keeps_old_layout(unit: MockModbusUnit) -> None:
    device = _device(unit, 300, excluded_coils={406})
    await device.async_update()
    assert not device.rk4.is_field_readable("parallel_pump_operation_enabled")
    assert not device.rk4.is_field_readable("circulation_during_charging")
    assert device.intermediate_heating_field is None


@pytest.mark.parametrize("address,changed", [(0, 5578), (2, 254)])
async def test_profile_change_blocks_new_fields(
    unit: MockModbusUnit, address: int, changed: int
) -> None:
    device = _device(unit, excluded_coils={406})
    await device.async_update()
    assert device.dhw_charging_field_available("circulation_during_charging")
    assert device.intermediate_heating_field == "intermediate_heating_operation"
    unit.holding[address] = changed
    await device.async_update()
    assert not device.dhw_charging_field_available("circulation_during_charging")
    assert device.intermediate_heating_field is None
    before = dict(unit.holding)
    with pytest.raises(TrovisValueValidationError):
        await device.rk4.async_write_datapoint("circulation_during_charging", True)
    with pytest.raises(TrovisValueValidationError):
        await device.rk4.async_write_datapoint("parallel_pump_operation_enabled", True)
    assert unit.holding == before
    assert unit.coil[1834] is False and unit.coil[1829] is False


@pytest.mark.parametrize("firmware", (214, 233))
async def test_legacy_f07_does_not_assume_cl407_is_valid(
    unit: MockModbusUnit, firmware: int
) -> None:
    device = _device(unit, firmware)
    await device.async_update()
    assert device.intermediate_heating_field == "intermediate_heating_operation"
    device = _device(unit, firmware, excluded_coils={1830})
    await device.async_update()
    assert device.intermediate_heating_field is None


@pytest.mark.parametrize("firmware", (214, 233, 254))
async def test_cached_intermediate_heating_field_requires_same_profile(
    unit: MockModbusUnit, firmware: int
) -> None:
    device = _device(unit, firmware)
    await device.async_update()
    field = device.intermediate_heating_field
    assert field is not None
    unit.holding[2] = 300
    await device.async_update()
    assert device.intermediate_heating_field is None
    with pytest.raises(TrovisValueValidationError):
        await device.rk4.async_write_datapoint(field, False)
    assert unit.coil[1830] is True


@pytest.mark.parametrize("minutes", (0.5, 5.7, -1, 11))
async def test_abort_time_never_rounds_to_disabled_or_accepts_invalid_values(
    unit: MockModbusUnit, minutes: float
) -> None:
    device = _device(unit)
    await device.async_update()
    with pytest.raises(TrovisValueValidationError):
        await device.rk4.async_write_datapoint("parallel_pump_abort_time", minutes)
    assert unit.holding[1833] == 10


@pytest.mark.parametrize("firmware", (214, 233, 254))
async def test_parallel_setting_writes_only_cl1830(
    unit: MockModbusUnit, firmware: int
) -> None:
    device = _device(unit, firmware)
    await device.async_update()
    field = "parallel_pump_operation_enabled"
    assert device.rk4.require_metadata_for(field).writable
    before = dict(unit.coil)
    for enabled in (True, False):
        assert await device.rk4.async_write_datapoint(field, enabled)
        assert device.rk4.parallel_pump_operation_enabled is enabled
        assert unit.coil == {**before, 1829: enabled}
        assert device.rk1.pump_running is True


@pytest.mark.parametrize("system,excluded", [(20, set()), (21, {1829})])
async def test_unavailable_parallel_setting_never_requests_write_access(
    unit: MockModbusUnit, system: int, excluded: set[int]
) -> None:
    device = _device(unit, system=system, excluded_coils=excluded)
    await device.async_update()
    before = dict(unit.holding)
    with pytest.raises(TrovisValueValidationError):
        await device.rk4.async_write_datapoint("parallel_pump_operation_enabled", True)
    assert unit.holding == before
    assert unit.coil[1829] is False
