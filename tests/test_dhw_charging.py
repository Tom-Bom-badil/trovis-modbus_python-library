"""CO4 parameters and independent pump outputs across the TROVIS 557x family."""

from __future__ import annotations

from unittest.mock import patch

import pytest
from modbus_connection import ModbusTimeoutError
from modbus_connection.mock import MockModbusUnit

from trovis_modbus import PumpControlMode, Trovis557x, TrovisValueValidationError
from trovis_modbus.subsystems import DomesticHotWaterWithCharging

from .conftest import COILS, HOLDING

CHARGING_PROFILES = (
    (5573, 180),
    (5573, 233),
    (5573, 234),
    (5573, 251),
    (55731, 233),
    (55731, 240),
    (55731, 306),
    (5575, 130),
    (5575, 263),
    (5576, 130),
    (5576, 261),
    (5578, 233),
    (5578, 262),
    (55781, 250),
    (55781, 309),
    (5579, 130),
    (5579, 226),
)


def _device(
    unit: MockModbusUnit,
    firmware: int = 233,
    system: int = 21,
    *,
    model: int = 5573,
    **kwargs,
) -> Trovis557x:
    unit.holding.update(HOLDING)
    unit.holding.update({0: model, 1: system, 2: firmware, 1833: 10, 1834: 405})
    unit.coil.update(COILS)
    unit.coil.update(
        {56: True, 59: True, 95: True, 1829: False, 1830: True, 1834: False}
    )
    return Trovis557x(unit, model=model, firmware_reference=firmware, **kwargs)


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
    assert not device.intermediate_heating_available
    assert device.dhw_charging_field_available("intermediate_heating_operation")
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
    assert await ww.async_write_datapoint("parallel_pump_flow_limit", 42)
    assert await ww.async_write_datapoint("circulation_during_charging", True)
    assert await ww.async_write_datapoint(device.intermediate_heating_field, False)
    assert unit.holding[1833] == 0
    assert unit.holding[1834] == 420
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
    assert device.intermediate_heating_available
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
    with pytest.raises(TrovisValueValidationError):
        await device.rk4.async_write_datapoint("parallel_pump_flow_limit", 41)
    assert unit.holding == before
    assert unit.coil[1834] is False and unit.coil[1829] is False


@pytest.mark.parametrize("firmware", (214, 233))
async def test_legacy_f07_does_not_assume_cl407_is_valid(
    unit: MockModbusUnit, firmware: int
) -> None:
    device = _device(unit, firmware)
    unit.coil[406] = False
    await device.async_update()
    assert device.intermediate_heating_field == "intermediate_heating_operation"
    # Older clients pair the legacy flag with CL407 exclusively.
    assert device.rk4.intermediate_heating_function_enabled is False
    assert device.rk4.intermediate_heating_operation is True
    assert not device.intermediate_heating_available
    assert device.dhw_charging_field_available("intermediate_heating_operation")
    assert not device.dhw_charging_field_available(
        "intermediate_heating_function_enabled"
    )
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


@pytest.mark.parametrize("model, firmware", CHARGING_PROFILES)
async def test_common_charging_layout(
    unit: MockModbusUnit, model: int, firmware: int
) -> None:
    device = _device(unit, firmware, model=model, excluded_coils={406})
    unit.holding[1834] = 400
    await device.async_update()
    assert device.intermediate_heating_field == "intermediate_heating_operation"
    fields = {
        "parallel_pump_operation_enabled": (unit.coil, 1829, True),
        "parallel_pump_abort_time": (unit.holding, 1833, 8),
        "parallel_pump_flow_limit": (unit.holding, 1834, 46),
        "intermediate_heating_operation": (unit.coil, 1830, False),
        "circulation_during_charging": (unit.coil, 1834, True),
    }
    for field, (store, address, changed) in fields.items():
        assert device.dhw_charging_field_available(field)
        original = getattr(device.rk4, field)
        for value in (changed, original):
            assert await device.rk4.async_write_datapoint(field, value)
            assert getattr(device.rk4, field) == value
            scale = 10 if field == "parallel_pump_flow_limit" else 1
            assert store[address] == value * scale
    assert unit.coil[56] is True and unit.coil[59] is True


@pytest.mark.parametrize(
    ("model", "firmware", "system", "parallel", "circulation"),
    [
        (5573, 233, 41, True, False),
        (5573, 244, 41, True, True),
        (55731, 306, 45, True, True),
        (5575, 260, 116, False, False),
        (5575, 260, 101, False, False),
        (5576, 260, 24, True, True),
        (5576, 260, 81, True, True),
        (5576, 260, 113, False, False),
        (5578, 262, 61, True, True),
        (55781, 309, 61, True, True),
        (5579, 260, 61, False, True),
        (5579, 260, 95, True, True),
        (5578, 262, 120, False, False),
        (55781, 309, 19, False, False),
        (5579, 260, 129, False, False),
        (5573, 251, 95, False, False),
    ],
)
async def test_dhw_capabilities_by_model_and_system(
    unit: MockModbusUnit,
    model: int,
    firmware: int,
    system: int,
    parallel: bool,
    circulation: bool,
) -> None:
    device = _device(unit, firmware, system, model=model)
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
    if not circulation:
        before = dict(unit.holding)
        with pytest.raises(TrovisValueValidationError):
            await device.rk4.async_write_datapoint("circulation_during_charging", True)
        assert not unit.coil[1834] and unit.holding == before


@pytest.mark.parametrize(
    "model, firmware", [(55781, 249), (55731, 400), (5578, 300), (5575, 129)]
)
async def test_unverified_firmware_retains_previous_f07(
    unit: MockModbusUnit, model: int, firmware: int
) -> None:
    device = _device(unit, firmware, model=model)
    await device.async_update()
    assert not device.dhw_charging_field_available("parallel_pump_operation_enabled")
    assert device.intermediate_heating_field == "intermediate_heating_function_enabled"
    assert device.intermediate_heating_available


@pytest.mark.parametrize("model, firmware", CHARGING_PROFILES)
async def test_flow_limit_read_precision_and_write_step(
    unit: MockModbusUnit, model: int, firmware: int
) -> None:
    """Keep tenths on readback even with a whole-degree write step."""
    device = _device(unit, firmware, model=model)
    await device.async_update()
    field = "parallel_pump_flow_limit"
    ww = device.rk4
    limits = ww.require_metadata_for(field).number
    assert limits is not None
    assert (limits.step, limits.digits) == (1, 1)
    assert ww.parallel_pump_flow_limit == 40.5
    for target in (20, 41.0, 90):
        assert await ww.async_write_datapoint(field, target)
        assert unit.holding[1834] == 10 * target
        assert ww.parallel_pump_flow_limit == target


@pytest.mark.parametrize("model, firmware", CHARGING_PROFILES)
async def test_invalid_flow_limit_never_writes_or_requests_access(
    unit: MockModbusUnit, model: int, firmware: int
) -> None:
    device = _device(unit, firmware, model=model)
    await device.async_update()
    field = "parallel_pump_flow_limit"
    with (
        patch.object(unit, "write_register", wraps=unit.write_register) as single,
        patch.object(unit, "write_registers", wraps=unit.write_registers) as multiple,
    ):
        for write in (device.rk4.async_write_datapoint, device.rk4.write):
            for target in (40.1, 40.5, 39.9, float("nan"), 19, 91):
                with pytest.raises(TrovisValueValidationError):
                    await write(field, target)
        single.assert_not_called()
        multiple.assert_not_called()


@pytest.mark.parametrize("system, excluded", [(20, set()), (21, {1834})])
async def test_unavailable_flow_limit_rejects_whole_degrees(
    unit: MockModbusUnit, system: int, excluded: set[int]
) -> None:
    device = _device(unit, system=system, excluded_registers=excluded)
    await device.async_update()
    field = "parallel_pump_flow_limit"
    assert not device.dhw_charging_field_available(field)
    before = dict(unit.holding)
    with pytest.raises(TrovisValueValidationError):
        await device.rk4.async_write_datapoint(field, 41)
    assert unit.holding == before


@pytest.mark.parametrize(
    "firmware, field, address",
    [
        (233, "parallel_pump_operation_enabled", 1829),
        (233, "circulation_during_charging", 1834),
        (233, "intermediate_heating_operation", 1830),
        (254, "intermediate_heating_function_enabled", 406),
        (300, "intermediate_heating_function_enabled", 406),
    ],
)
async def test_charging_switches_do_not_coerce_truthy_strings(
    unit: MockModbusUnit, firmware: int, field: str, address: int
) -> None:
    device = _device(unit, firmware)
    await device.async_update()
    with (
        patch.object(unit, "write_register", wraps=unit.write_register) as access,
        patch.object(unit, "write_coil", wraps=unit.write_coil) as coil,
    ):
        for write in (device.rk4.async_write_datapoint, device.rk4.write):
            for value in ("off", "0", "false", None, 2, -1, 0.1, [], 1.0):
                with pytest.raises(TrovisValueValidationError):
                    await write(field, value)
        access.assert_not_called()
        coil.assert_not_called()
    for value in (True, False, 1, 0):
        assert await device.rk4.async_write_datapoint(field, value)
        assert unit.coil[address] is bool(value)


async def test_unknown_profile_rejects_new_charging_fields_before_access(
    unit: MockModbusUnit,
) -> None:
    device = _device(unit, 300)
    await device.async_update()
    with pytest.raises(TrovisValueValidationError):
        await device.rk4.async_write_datapoint("circulation_during_charging", True)
    assert not unit.holding.get(144)


async def test_legacy_f07_fallback_only_writes_verified_primary(
    unit: MockModbusUnit,
) -> None:
    device = _device(unit, 300)
    await device.async_update()
    field = "intermediate_heating_function_enabled"
    assert device.intermediate_heating_field == field
    with pytest.raises(TrovisValueValidationError):
        await device.rk4.async_write_datapoint("intermediate_heating_operation", False)
    assert not unit.holding.get(144)
    unit.holding[2] = 233
    with pytest.raises(TrovisValueValidationError):
        await device.rk4.async_write_datapoint(field, True)
    assert not unit.holding.get(144)
    await device.async_update()
    assert device.intermediate_heating_field is None
    assert not device.intermediate_heating_available
    unit.holding[2] = 300
    await device.async_update()
    assert await device.rk4.async_write_datapoint(field, True)
    assert unit.coil[406] is True


@pytest.mark.parametrize("address, changed", [(0, 5578), (1, 23), (2, 234)])
async def test_charging_detects_profile_change_between_polls(
    unit: MockModbusUnit, address: int, changed: int
) -> None:
    device = _device(unit)
    await device.async_update()
    unit.holding[address] = changed
    before = dict(unit.holding), dict(unit.coil)
    for field, value in (
        ("parallel_pump_operation_enabled", True),
        ("parallel_pump_abort_time", 9),
        ("parallel_pump_flow_limit", 41),
        ("intermediate_heating_operation", False),
        ("circulation_during_charging", True),
    ):
        for write in (device.rk4.async_write_datapoint, device.rk4.write):
            with pytest.raises(TrovisValueValidationError):
                await write(field, value)
    assert (unit.holding, unit.coil) == before


@pytest.mark.parametrize("excluded", [0, 1, 2, 144])
async def test_charging_excluded_profile_or_access_register(
    unit: MockModbusUnit, excluded: int
) -> None:
    device = _device(unit, excluded_registers={excluded})
    await device.async_update()
    with patch.object(unit, "write_register", wraps=unit.write_register) as write:
        with pytest.raises(TrovisValueValidationError):
            await device.rk4.async_write_datapoint("parallel_pump_flow_limit", 41)
        write.assert_not_called()


@pytest.mark.parametrize("reply", [[], [5573, 21], [5573, 21, 233.0], None])
async def test_charging_rejects_incomplete_identity(
    unit: MockModbusUnit, reply: list[int] | None
) -> None:
    device = _device(unit)
    await device.async_update()
    with (
        patch.object(unit, "read_holding_registers", return_value=reply),
        patch.object(unit, "write_register", wraps=unit.write_register) as write,
    ):
        with pytest.raises(TrovisValueValidationError):
            await device.rk4.async_write_datapoint("parallel_pump_flow_limit", 41)
        write.assert_not_called()


async def test_charging_preflight_timeout_is_not_a_payload_timeout(
    unit: MockModbusUnit,
) -> None:
    device = _device(unit)
    await device.async_update()
    read = unit.read_holding_registers

    async def timeout_after_access(address: int, count: int):
        if address == 0 and unit.holding.get(144):
            raise ModbusTimeoutError("profile unavailable")
        return await read(address, count)

    with (
        patch.object(unit, "read_holding_registers", side_effect=timeout_after_access),
        patch.object(unit, "write_coil", wraps=unit.write_coil) as coil,
    ):
        # A normal verification read would match this already active setting.
        with pytest.raises(TrovisValueValidationError):
            await device.rk4.async_write_datapoint(
                "intermediate_heating_operation", True
            )
        assert unit.holding.get(144)
        coil.assert_not_called()


async def test_invalid_co4_access_code_never_requests_a_reset(
    unit: MockModbusUnit,
) -> None:
    device = _device(unit)
    await device.async_update()
    with patch.object(unit, "write_register", wraps=unit.write_register) as write:
        for code in (0, -1, 65536, True, None):
            with pytest.raises(TrovisValueValidationError):
                await device.rk4.async_write_datapoint(
                    "parallel_pump_flow_limit", 42, access_code=code
                )
        write.assert_not_called()


async def test_extended_charging_component_needs_a_device_profile(
    unit: MockModbusUnit,
) -> None:
    standalone = DomesticHotWaterWithCharging(unit)
    with pytest.raises(TrovisValueValidationError):
        await standalone.async_write_datapoint("parallel_pump_operation_enabled", True)
    assert not unit.holding.get(144) and not unit.coil.get(1829)
