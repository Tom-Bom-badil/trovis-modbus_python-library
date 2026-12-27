"""Model/firmware-specific weather compensation, independent of measurements."""

from __future__ import annotations

from unittest.mock import patch

import pytest
from modbus_connection import ModbusTimeoutError
from modbus_connection.mock import MockModbusUnit

from tests.conftest import COILS, HOLDING
from trovis_modbus import (
    ControlCircuitRole,
    HeatingCircuitControlMode,
    Trovis557x,
    TrovisValueValidationError,
)
from trovis_modbus.configurations.address_ranges import (
    control_circuit_count,
    is_span_readable,
    ranges_for_model,
)

MODELS = (5573, 55731, 5575, 5576, 5578, 55781, 5579)
LEGACY_AF2_MODELS = (5576, 5578, 5579)


def _field(index: int) -> str:
    return f"heating_circuit_{index}_outdoor_sensor_enabled"


def _prepare(
    unit: MockModbusUnit,
    *,
    model: int = 5573,
    firmware: int = 241,
    system: int | None = None,
    af1: bool = True,
    af2_rk2: bool = False,
    af2_rk3: bool = False,
    weather: tuple[bool, bool, bool] = (False, False, False),
    four_point: tuple[bool, bool, bool] = (True, False, False),
) -> None:
    unit.holding.update(HOLDING)
    if system is None:
        system = 60 if control_circuit_count(model) == 3 else 40
    unit.holding.update({0: model, 1: system, 2: firmware})
    unit.coil.update(COILS)
    unit.coil.update(
        {
            1024: False,  # CO1-F01: room feedback
            1025: af1,  # CL1026: legacy AF1
            1034: four_point[0],  # CO1-F11
            1224: False,  # CO2-F01
            1225: af2_rk2,  # CL1226: legacy AF2 for Rk2
            1226: False,  # CO2-F03: no return sensor
            1228: True,  # CO2-F05: underfloor heating
            1234: four_point[1],  # CO2-F11
            1425: af2_rk3,  # CL1426: legacy AF2 for Rk3
            1434: four_point[2],  # CO3-F11
            2101: weather[0],  # CL2102: modern CO1-F02
            2201: weather[1],  # CL2202: modern CO2-F02
            2301: weather[2],  # CL2302: modern CO3-F02
        }
    )


@pytest.mark.parametrize("model", (5573, 55731))
@pytest.mark.parametrize("firmware", (214, 241, 248, 249))
async def test_legacy_5573_family_shared_af1(
    mock_modbus_unit: MockModbusUnit, model: int, firmware: int
) -> None:
    """Philipp's AKZ 4.0: Rk1 four-point, Rk2 gradient, shared AF1."""
    _prepare(mock_modbus_unit, model=model, firmware=firmware)
    device = Trovis557x(mock_modbus_unit, model=model, firmware_reference=firmware)
    await device.async_update()

    assert device.control_circuit_role(1) is ControlCircuitRole.HEATING
    assert device.control_circuit_role(2) is ControlCircuitRole.HEATING
    assert device.heating_circuit_uses_outdoor_sensor(1) is True
    assert device.heating_circuit_uses_outdoor_sensor(2) is True
    assert (
        device.heating_circuit_operating_mode(1) is HeatingCircuitControlMode.FOUR_POINT
    )
    assert (
        device.heating_circuit_operating_mode(2)
        is HeatingCircuitControlMode.HEATING_CURVE
    )
    assert not device.functions.is_field_readable(_field(2))
    assert device.functions.metadata_for(_field(2)) is None


async def test_legacy_5573_curves_without_return_sensor(
    mock_modbus_unit: MockModbusUnit,
) -> None:
    """Both characteristics require parameters, not a live RüF2 measurement."""
    _prepare(mock_modbus_unit)
    mock_modbus_unit.holding.update(
        {
            17: 0x7FFF,  # HR40018: RüF2 unavailable
            1200: 500,  # Rk2 maximum flow temperature
            1201: 200,  # minimum flow temperature
            1202: 210,  # room setpoint day
            1203: 180,  # room setpoint night
            1205: 7,  # flow gradient
            1206: 0,  # flow level
            1208: 5,  # return gradient
            1209: 0,  # return level
            1210: 400,  # maximum return temperature
            1211: 200,  # return base point
        }
    )
    device = Trovis557x(mock_modbus_unit, model=5573, firmware_reference=241)
    await device.async_update()

    assert device.sensors.ruef2 is None
    operating_mode = device.heating_circuit_operating_mode(2)
    assert operating_mode is HeatingCircuitControlMode.HEATING_CURVE
    for curve in ("flow", "return"):
        for mode in ("active", "day", "night"):
            result = device.rk2.heating_curve(
                mode, operating_mode=operating_mode, curve=curve
            )
            assert result is not None
            assert len(result) == 41
            assert result[0] > result[-1]


async def test_legacy_rk2_four_point_and_room_function_gating(
    mock_modbus_unit: MockModbusUnit,
) -> None:
    _prepare(mock_modbus_unit, four_point=(False, True, False))
    mock_modbus_unit.coil[1224] = True
    device = Trovis557x(mock_modbus_unit, model=5573, firmware_reference=241)
    await device.async_update()
    assert (
        device.heating_circuit_operating_mode(1)
        is HeatingCircuitControlMode.HEATING_CURVE
    )
    assert (
        device.heating_circuit_operating_mode(2) is HeatingCircuitControlMode.FOUR_POINT
    )
    assert device.heating_circuit_optimization_available(2) is True
    assert device.heating_circuit_adaptation_available(2) is False

    mock_modbus_unit.coil[1234] = False  # CO2-F11: gradient characteristic
    await device.async_update()
    assert device.heating_circuit_adaptation_available(2) is True


@pytest.mark.parametrize("model", (5573, 55731))
async def test_legacy_single_af1_ignores_dormant_rk2_coil(
    mock_modbus_unit: MockModbusUnit, model: int
) -> None:
    _prepare(
        mock_modbus_unit,
        model=model,
        af1=False,
        af2_rk2=True,
        weather=(True, True, True),
    )
    device = Trovis557x(mock_modbus_unit, model=model, firmware_reference=241)
    await device.async_update()
    for index in (1, 2):
        assert device.heating_circuit_uses_outdoor_sensor(index) is False
        assert (
            device.heating_circuit_operating_mode(index)
            is HeatingCircuitControlMode.FIXED_SETPOINT
        )


@pytest.mark.parametrize("model", LEGACY_AF2_MODELS)
@pytest.mark.parametrize(
    ("af1", "af2"), ((False, False), (False, True), (True, False), (True, True))
)
async def test_legacy_af2_models_use_shared_af1_or_own_af2(
    mock_modbus_unit: MockModbusUnit, model: int, af1: bool, af2: bool
) -> None:
    _prepare(
        mock_modbus_unit,
        model=model,
        af1=af1,
        af2_rk2=af2,
        af2_rk3=not af2,
    )
    device = Trovis557x(mock_modbus_unit, model=model, firmware_reference=241)
    await device.async_update()

    assert device.heating_circuit_uses_outdoor_sensor(1) is af1
    assert device.heating_circuit_uses_outdoor_sensor(2) is (af1 or af2)
    if control_circuit_count(model) == 3:
        # The neighbouring circuit's AF2 flag cannot enable another Rk.
        assert device.heating_circuit_uses_outdoor_sensor(3) is (af1 or not af2)
    for index in range(1, control_circuit_count(model) + 1):
        field = _field(index)
        assert device.functions.resolved_fields[field].address == 1025 + 200 * (
            index - 1
        )


@pytest.mark.parametrize(
    ("af1", "af2", "excluded", "expected"),
    (
        (False, True, (1025,), True),
        (True, False, (1225,), True),
        (False, False, (1025,), None),
        (True, False, (1025,), None),
        (False, True, (1225,), None),
        (True, True, (1025, 1225), None),
    ),
)
async def test_legacy_af2_unknown_selector_is_not_false(
    mock_modbus_unit: MockModbusUnit,
    af1: bool,
    af2: bool,
    excluded: tuple[int, ...],
    expected: bool | None,
) -> None:
    _prepare(mock_modbus_unit, model=5578, af1=af1, af2_rk2=af2)
    device = Trovis557x(
        mock_modbus_unit,
        model=5578,
        firmware_reference=241,
        excluded_coils=excluded,
    )
    await device.async_update()
    assert device.heating_circuit_uses_outdoor_sensor(2) is expected
    if expected is None:
        assert device.heating_circuit_operating_mode(2) is None


async def test_legacy_single_af1_excluded_is_not_fixed_setpoint(
    mock_modbus_unit: MockModbusUnit,
) -> None:
    _prepare(mock_modbus_unit, af2_rk2=True)
    device = Trovis557x(
        mock_modbus_unit,
        model=5573,
        firmware_reference=241,
        excluded_coils=(1025,),
    )
    await device.async_update()
    for index in (1, 2):
        assert device.heating_circuit_uses_outdoor_sensor(index) is None
        assert device.heating_circuit_operating_mode(index) is None


@pytest.mark.parametrize("model", (5573, 55731, *LEGACY_AF2_MODELS))
async def test_legacy_shared_af1_independent_of_rk1_precontrol_role(
    mock_modbus_unit: MockModbusUnit, model: int
) -> None:
    _prepare(mock_modbus_unit, model=model, system=30)
    device = Trovis557x(mock_modbus_unit, model=model, firmware_reference=241)
    await device.async_update()

    assert device.control_circuit_role(1) is ControlCircuitRole.PRECONTROL
    assert device.heating_circuit_uses_outdoor_sensor(1) is False
    assert device.heating_circuit_operating_mode(1) is None
    assert device.control_circuit_role(2) is ControlCircuitRole.HEATING
    assert device.heating_circuit_uses_outdoor_sensor(2) is True


@pytest.mark.parametrize("model", MODELS)
@pytest.mark.parametrize("firmware", (250, 251, 254, 262, 309))
async def test_modern_per_circuit_weather_ignores_legacy_flags(
    mock_modbus_unit: MockModbusUnit, model: int, firmware: int
) -> None:
    """The 2102/2202/2302 flags, not AF1/AF2 presence, determine modern F02."""
    _prepare(
        mock_modbus_unit,
        model=model,
        firmware=firmware,
        af1=False,
        af2_rk2=True,
        af2_rk3=False,
        weather=(True, False, True),
        four_point=(True, True, False),
    )
    device = Trovis557x(mock_modbus_unit, model=model, firmware_reference=firmware)
    await device.async_update()
    expected = (True, False, True)
    modes = (
        HeatingCircuitControlMode.FOUR_POINT,
        HeatingCircuitControlMode.FIXED_SETPOINT,
        HeatingCircuitControlMode.HEATING_CURVE,
    )
    _, base_ranges = ranges_for_model(model)
    for index in range(1, control_circuit_count(model) + 1):
        field = _field(index)
        address = 2001 + 100 * index  # PDU; CL2102, CL2202, CL2302
        assert is_span_readable(address, 1, base_ranges)
        assert device.functions.is_field_readable(field)
        assert device.functions.resolved_fields[field].address == address
        assert not device.functions.require_metadata_for(field).writable
        assert device.heating_circuit_uses_outdoor_sensor(index) is expected[index - 1]
        assert device.heating_circuit_operating_mode(index) is modes[index - 1]
    if control_circuit_count(model) == 2:
        assert not device.functions.is_field_readable(_field(3))


@pytest.mark.parametrize("model", MODELS)
async def test_modern_rk2_own_weather_and_room_function_gating(
    mock_modbus_unit: MockModbusUnit, model: int
) -> None:
    _prepare(
        mock_modbus_unit,
        model=model,
        firmware=262,
        af1=True,
        af2_rk2=False,
        weather=(False, True, False),
    )
    mock_modbus_unit.coil[1224] = True  # Rk2 room feedback
    device = Trovis557x(mock_modbus_unit, model=model, firmware_reference=262)
    await device.async_update()
    assert device.heating_circuit_uses_outdoor_sensor(1) is False
    assert device.heating_circuit_uses_outdoor_sensor(2) is True
    assert device.heating_circuit_optimization_available(2) is True
    assert device.heating_circuit_adaptation_available(2) is True
    assert (
        device.heating_circuit_operating_mode(2)
        is HeatingCircuitControlMode.HEATING_CURVE
    )


@pytest.mark.parametrize("model", MODELS)
async def test_modern_unreadable_selector_never_falls_back_to_old_flags(
    mock_modbus_unit: MockModbusUnit, model: int
) -> None:
    _prepare(
        mock_modbus_unit,
        model=model,
        firmware=262,
        af1=True,
        af2_rk2=True,
        weather=(True, True, True),
    )
    device = Trovis557x(
        mock_modbus_unit,
        model=model,
        firmware_reference=262,
        excluded_coils=(2201,),
    )
    await device.async_update()
    assert not device.functions.is_field_readable(_field(2))
    assert device.heating_circuit_uses_outdoor_sensor(2) is None
    assert device.heating_circuit_operating_mode(2) is None
    for event in mock_modbus_unit.read_events:
        if event.register_type == "coil":
            assert not event.address <= 2201 < event.address + event.count


@pytest.mark.parametrize("firmware", (241, 262))
async def test_unused_rk2_stays_unused(
    mock_modbus_unit: MockModbusUnit, firmware: int
) -> None:
    _prepare(mock_modbus_unit, firmware=firmware, system=10, weather=(True, True, True))
    device = Trovis557x(mock_modbus_unit, model=5573, firmware_reference=firmware)
    await device.async_update()
    assert device.control_circuit_role(2) is ControlCircuitRole.UNUSED
    assert device.heating_circuit_uses_outdoor_sensor(2) is False
    assert device.heating_circuit_operating_mode(2) is None


async def test_modern_and_legacy_instance_descriptors_are_isolated(
    mock_modbus_unit: MockModbusUnit,
) -> None:
    older = Trovis557x(mock_modbus_unit, model=5573, firmware_reference=241)
    newer = Trovis557x(mock_modbus_unit, model=5573, firmware_reference=254)
    unknown = Trovis557x(mock_modbus_unit, model=5573)
    assert older.functions.resolved_fields[_field(1)].address == 1025
    assert not older.functions.is_field_readable(_field(2))
    assert newer.functions.resolved_fields[_field(1)].address == 2101
    assert newer.functions.resolved_fields[_field(2)].address == 2201
    assert unknown.functions.resolved_fields[_field(1)].address == 1025
    assert unknown.functions.resolved_fields[_field(2)].address == 1225


@pytest.mark.parametrize(
    ("model", "firmware"), ((5575, 241), (5573, None), (5578, None))
)
async def test_unverified_legacy_profile_retains_previous_selector(
    mock_modbus_unit: MockModbusUnit, model: int, firmware: int | None
) -> None:
    # No model-specific legacy 5575 list, or no established firmware identity.
    _prepare(mock_modbus_unit, model=model, af1=True, af2_rk2=False)
    device = Trovis557x(mock_modbus_unit, model=model, firmware_reference=firmware)
    await device.async_update()
    assert device.functions.resolved_fields[_field(2)].address == 1225
    assert device.heating_circuit_uses_outdoor_sensor(2) is False


@pytest.mark.parametrize("firmware", (241, 254))
async def test_async_create_uses_identity_firmware(
    mock_modbus_unit: MockModbusUnit, firmware: int
) -> None:
    _prepare(mock_modbus_unit, firmware=firmware, weather=(True, True, False))
    device = await Trovis557x.async_create(mock_modbus_unit, model=5573)
    await device.async_update()
    assert device.firmware_reference == firmware
    assert (
        device.heating_circuit_operating_mode(2)
        is HeatingCircuitControlMode.HEATING_CURVE
    )


@pytest.mark.parametrize(
    ("model", "firmware", "minimum"),
    (
        (5573, 180, -20),
        (5575, 130, -20),
        (5576, 130, -20),
        (5579, 130, -20),
        (5573, 214, -20),
        (5573, 233, -50),
        (5573, 234, -50),
        (5573, 248, -50),
        (5573, 251, -20),
        (5573, 254, -30),
        (55731, 233, -20),
        (55731, 251, -50),
        (55781, 250, -50),
        (5575, 251, -20),
        (5576, 233, -20),
        (5578, 233, -20),
        (5578, 262, -50),
        (55781, 261, -50),
        (55781, 309, -50),
        (5579, 251, -20),
    ),
)
async def test_rk1_outdoor_thresholds(
    mock_modbus_unit: MockModbusUnit, model: int, firmware: int, minimum: int
) -> None:
    """PA1 thresholds use signed tenths and firmware-specific lower limits."""
    _prepare(
        mock_modbus_unit,
        model=model,
        firmware=firmware,
        system=21,
        weather=(True, False, False),
    )
    device = Trovis557x(mock_modbus_unit, model=model, firmware_reference=firmware)
    mock_modbus_unit.coil[2127] = False
    mock_modbus_unit.holding.update({1035: 225, 1036: 155, 1037: 0x10000 - 150})
    await device.async_update()
    assert device.has_rk1_outdoor_cutoffs
    assert device.rk1.outdoor_cutoff_day == 22.5
    assert device.rk1.outdoor_cutoff_night == 15.5
    assert device.rk1.outdoor_activation_day == -15

    for field, address, lo, hi in (
        ("outdoor_cutoff_day", 1035, 0, 50),
        ("outdoor_cutoff_night", 1036, minimum, 50),
        ("outdoor_activation_day", 1037, minimum, 5),
    ):
        metadata = device.rk1.require_metadata_for(field)
        assert metadata.writable
        limits = metadata.number
        assert limits is not None
        assert (limits.min_value, limits.max_value, limits.step) == (lo, hi, 1)
        assert limits.digits == 1
        assert (limits.raw_min, limits.raw_max) == (lo * 10, hi * 10)
        assert not device.rk2.is_field_readable(field)
        assert not device.rk3.is_field_readable(field)
        assert await device.rk1.async_write_datapoint(field, lo + 1)
        for value in (lo - 0.1, hi + 0.1):
            with pytest.raises(TrovisValueValidationError):
                await device.rk1.async_write_datapoint(field, value)
        assert mock_modbus_unit.holding[address] == ((lo + 1) * 10) & 0xFFFF


@pytest.mark.parametrize(
    ("model", "firmware"),
    (
        (5573, None),
        (5573, 179),
        (5573, 300),
        (55731, 400),
        (5575, 129),
        (5578, 199),
        (55781, 249),
    ),
)
def test_rk1_outdoor_thresholds_require_verified_profile(
    mock_modbus_unit: MockModbusUnit, model: int, firmware: int | None
) -> None:
    device = Trovis557x(mock_modbus_unit, model=model, firmware_reference=firmware)
    assert not device.has_rk1_outdoor_cutoffs
    for field in (
        "outdoor_cutoff_day",
        "outdoor_cutoff_night",
        "outdoor_activation_day",
    ):
        assert not device.rk1.is_field_readable(field)


async def test_rk1_outdoor_thresholds_follow_weather_and_topology(
    mock_modbus_unit: MockModbusUnit,
) -> None:
    _prepare(mock_modbus_unit, firmware=233, system=21)
    device = Trovis557x(
        mock_modbus_unit, model=5573, firmware_reference=233, excluded_registers=(1036,)
    )
    assert not device.has_rk1_outdoor_cutoffs
    await device.async_update()
    assert device.has_rk1_outdoor_cutoffs
    assert device.rk1.is_field_readable("outdoor_cutoff_day")
    assert not device.rk1.is_field_readable("outdoor_cutoff_night")
    assert device.rk1.is_field_readable("outdoor_activation_day")
    with pytest.raises(TrovisValueValidationError):
        await device.rk1.async_write_datapoint("outdoor_cutoff_night", 10)

    for registers, coils in (((1035, 1036, 1037), ()), ((), (1025,))):
        excluded = Trovis557x(
            mock_modbus_unit,
            model=5573,
            firmware_reference=233,
            excluded_registers=registers,
            excluded_coils=coils,
        )
        await excluded.async_update()
        assert not excluded.has_rk1_outdoor_cutoffs

    for address, value in ((0, 5578), (2, 234), (1, 9999), (1, 15)):
        original = mock_modbus_unit.holding[address]
        mock_modbus_unit.holding[address] = value
        await device.async_update()
        assert not device.has_rk1_outdoor_cutoffs
        mock_modbus_unit.holding[address] = original

    mock_modbus_unit.coil[1025] = False
    await device.async_update()
    assert not device.has_rk1_outdoor_cutoffs
    with pytest.raises(TrovisValueValidationError):
        await device.rk1.async_write_datapoint("outdoor_cutoff_day", 20)
    assert not mock_modbus_unit.holding.get(144)  # no access refresh


@pytest.mark.parametrize(
    ("model", "firmware"), ((5578, 262), (55781, 261), (55781, 309))
)
@pytest.mark.parametrize("excluded", (True, False))
async def test_sliding_setback_guards_only_hr41038(
    mock_modbus_unit: MockModbusUnit, model: int, firmware: int, excluded: bool
) -> None:
    """CO1-F28 must be readable and off to offer HR41038 as day activation."""
    _prepare(
        mock_modbus_unit,
        model=model,
        firmware=firmware,
        system=21,
        weather=(True, False, False),
        four_point=(False, False, False),
    )
    device = Trovis557x(
        mock_modbus_unit,
        model=model,
        firmware_reference=firmware,
        excluded_coils=(2127,) if excluded else (),
    )
    field = "outdoor_activation_day"
    mock_modbus_unit.coil[2127] = True
    mock_modbus_unit.holding[1037] = 65536 - 150
    await device.async_update()
    assert device.has_rk1_outdoor_cutoffs
    assert device.outdoor_threshold_field_available("outdoor_cutoff_day")
    assert device.outdoor_threshold_field_available("outdoor_cutoff_night")
    assert not device.outdoor_threshold_field_available("flow_setpoint")
    assert not device.outdoor_threshold_field_available(field)
    with pytest.raises(TrovisValueValidationError):
        await device.rk1.async_write_datapoint(field, -3)
    assert not mock_modbus_unit.holding.get(144)
    assert mock_modbus_unit.holding[1037] == 65536 - 150

    mock_modbus_unit.coil[2127] = False
    await device.async_update()
    assert device.outdoor_threshold_field_available(field) is not excluded
    if not excluded:
        assert await device.rk1.async_write_datapoint(field, -3)
        assert mock_modbus_unit.holding[1037] == 65536 - 30


@pytest.mark.parametrize(
    ("model", "firmware"),
    ((5573, 261), (55731, 306), (55731, 260), (5575, 261), (5576, 262), (5579, 263)),
)
async def test_unmapped_sliding_setback_keeps_cutoffs(
    mock_modbus_unit: MockModbusUnit, model: int, firmware: int
) -> None:
    """Never infer CL2128 on devices without the corresponding mode mapping."""
    _prepare(
        mock_modbus_unit,
        model=model,
        firmware=firmware,
        system=21,
        weather=(True, False, False),
    )
    mock_modbus_unit.coil[2127] = False
    device = Trovis557x(mock_modbus_unit, model=model, firmware_reference=firmware)
    await device.async_update()
    assert device.has_rk1_outdoor_cutoffs
    assert not device.rk1.is_field_readable("outdoor_activation_day")
    assert not device.outdoor_threshold_field_available("outdoor_activation_day")
    with pytest.raises(TrovisValueValidationError):
        await device.rk1.async_write_datapoint("outdoor_cutoff_night", -4.5)
    assert not mock_modbus_unit.holding.get(144)
    assert await device.rk1.async_write_datapoint("outdoor_cutoff_night", -50)
    with pytest.raises(TrovisValueValidationError):
        await device.rk1.async_write_datapoint("outdoor_activation_day", -5)


@pytest.mark.parametrize(
    ("field", "address", "raw", "value"),
    (
        ("outdoor_cutoff_day", 1035, 161, 16.1),
        ("outdoor_cutoff_day", 1035, 161, 16.5),
        ("outdoor_cutoff_night", 1036, -61, -6.1),
        ("outdoor_cutoff_night", 1036, -61, -6.5),
        ("outdoor_cutoff_night", 1036, -61, 0.5),
        ("outdoor_activation_day", 1037, -151, -15.1),
        ("outdoor_activation_day", 1037, -151, -15.5),
        ("outdoor_cutoff_day", 1035, 161, True),
        ("outdoor_cutoff_day", 1035, 161, float("nan")),
        ("outdoor_cutoff_day", 1035, 161, float("inf")),
        ("outdoor_cutoff_day", 1035, 161, -1),
        ("outdoor_cutoff_day", 1035, 161, 51),
    ),
)
async def test_rk1_write_step_before_access(
    mock_modbus_unit: MockModbusUnit, field: str, address: int, raw: int, value: float
) -> None:
    """The 5573 2.33 reads tenths independently of its coarser write grid."""
    _prepare(mock_modbus_unit, firmware=233, system=21)
    mock_modbus_unit.holding[address] = raw & 0xFFFF
    device = Trovis557x(mock_modbus_unit, model=5573, firmware_reference=233)
    await device.async_update()
    assert getattr(device.rk1, field) == raw / 10
    for write in (device.rk1.async_write_datapoint, device.rk1.write):
        with pytest.raises(TrovisValueValidationError):
            await write(field, value)
        assert not mock_modbus_unit.holding.get(144)
        assert mock_modbus_unit.holding[address] == raw & 0xFFFF


@pytest.mark.parametrize("model", MODELS)
async def test_rk1_fractional_reads_and_whole_degree_writes(
    mock_modbus_unit: MockModbusUnit, model: int
) -> None:
    """Check all three thresholds on a common weather-controlled layout."""
    _prepare(
        mock_modbus_unit,
        model=model,
        firmware=251,
        system=21,
        weather=(True, False, False),
    )
    device = Trovis557x(mock_modbus_unit, model=model, firmware_reference=251)
    mock_modbus_unit.holding.update({1035: 225, 1036: 155, 1037: 65536 - 151})
    await device.async_update()
    assert device.rk1.outdoor_cutoff_day == 22.5
    assert device.rk1.outdoor_cutoff_night == 15.5
    assert device.rk1.outdoor_activation_day == -15.1

    for field, address, fractions in (
        ("outdoor_cutoff_day", 1035, (16.1, 16.5)),
        ("outdoor_cutoff_night", 1036, (6.1, -6.5)),
        ("outdoor_activation_day", 1037, (-15.5, 0.1)),
    ):
        before = mock_modbus_unit.holding[address]
        for write in (device.rk1.async_write_datapoint, device.rk1.write):
            for value in fractions:
                with pytest.raises(TrovisValueValidationError):
                    await write(field, value)
                assert not mock_modbus_unit.holding.get(144)
                assert mock_modbus_unit.holding[address] == before

    assert await device.rk1.async_write_datapoint("outdoor_activation_day", -16.0)
    assert device.rk1.outdoor_activation_day == -16.0
    assert mock_modbus_unit.holding[1037] == 65536 - 160


@pytest.mark.parametrize("address, changed", [(0, 5578), (1, 23), (2, 234)])
async def test_pa1_rechecks_identity_between_polls(
    mock_modbus_unit: MockModbusUnit, address: int, changed: int
) -> None:
    unit = mock_modbus_unit
    _prepare(unit, firmware=233, system=21)
    device = Trovis557x(unit, model=5573, firmware_reference=233)
    await device.async_update()
    unit.holding[address] = changed
    before = dict(unit.holding)
    for write in (device.rk1.async_write_datapoint, device.rk1.write):
        with pytest.raises(TrovisValueValidationError):
            await write("outdoor_cutoff_day", 16)
    assert unit.holding == before


@pytest.mark.parametrize(
    "firmware, index, excluded",
    [(300, 1, ()), (233, 2, ()), (233, 3, ()), (233, 1, (144,))],
)
async def test_pa1_unavailable_profile_never_requests_access(
    mock_modbus_unit: MockModbusUnit,
    firmware: int,
    index: int,
    excluded: tuple[int, ...],
) -> None:
    unit = mock_modbus_unit
    _prepare(unit, firmware=firmware, system=21)
    device = Trovis557x(
        unit, model=5573, firmware_reference=firmware, excluded_registers=excluded
    )
    await device.async_update()
    circuit = getattr(device, f"rk{index}")
    with pytest.raises(TrovisValueValidationError):
        await circuit.async_write_datapoint("outdoor_cutoff_day", 16)
    assert not unit.holding.get(144)


@pytest.mark.parametrize(
    "model, firmware, selector",
    [(5573, 233, 1025), (5578, 262, 2101), (5578, 262, 2127), (55781, 309, 2127)],
)
async def test_pa1_rechecks_selectors_between_polls(
    mock_modbus_unit: MockModbusUnit, model: int, firmware: int, selector: int
) -> None:
    unit = mock_modbus_unit
    _prepare(
        unit, model=model, firmware=firmware, system=21, weather=(True, False, False)
    )
    unit.coil[2127] = False
    device = Trovis557x(unit, model=model, firmware_reference=firmware)
    await device.async_update()
    unit.coil[selector] = not unit.coil[selector]
    before = dict(unit.holding)
    for write in (device.rk1.async_write_datapoint, device.rk1.write):
        with pytest.raises(TrovisValueValidationError):
            await write("outdoor_activation_day", -5)
    assert unit.holding == before
    if selector == 2127:
        assert await device.rk1.async_write_datapoint("outdoor_cutoff_day", 16)


@pytest.mark.parametrize("reply", [[], [0], [None], [False, True], None, [True]])
async def test_pa1_requires_unambiguous_setback_selector(
    mock_modbus_unit: MockModbusUnit, reply: list[object] | None
) -> None:
    unit = mock_modbus_unit
    _prepare(unit, model=5578, firmware=262, system=21, weather=(True, False, False))
    unit.coil[2127] = False
    device = Trovis557x(unit, model=5578, firmware_reference=262)
    await device.async_update()
    read = unit.read_coils

    async def read_selector(address: int, count: int):
        if address == 2127:
            return reply
        return await read(address, count)

    with patch.object(unit, "read_coils", side_effect=read_selector):
        with pytest.raises(TrovisValueValidationError):
            await device.rk1.async_write_datapoint("outdoor_activation_day", -5)
    assert not unit.holding.get(144)


@pytest.mark.parametrize("timeout", [True, False])
async def test_pa1_rechecks_setback_after_access(
    mock_modbus_unit: MockModbusUnit, timeout: bool
) -> None:
    unit = mock_modbus_unit
    _prepare(unit, model=5578, firmware=262, system=21, weather=(True, False, False))
    unit.coil[2127] = False
    unit.holding[1037] = 65536 - 50
    device = Trovis557x(unit, model=5578, firmware_reference=262)
    await device.async_update()
    read = unit.read_coils

    async def changed_after_access(address: int, count: int):
        if address == 2127 and unit.holding.get(144):
            if timeout:
                raise ModbusTimeoutError("setback selector unavailable")
            return [True]
        return await read(address, count)

    with (
        patch.object(unit, "read_coils", side_effect=changed_after_access),
        patch.object(unit, "write_register", wraps=unit.write_register) as write,
    ):
        with pytest.raises(TrovisValueValidationError):
            await device.rk1.async_write_datapoint("outdoor_activation_day", -5)
        assert [call.args[0] for call in write.await_args_list] == [144]


async def test_invalid_pa1_access_code_never_requests_a_reset(
    mock_modbus_unit: MockModbusUnit,
) -> None:
    unit = mock_modbus_unit
    _prepare(unit, firmware=233, system=21)
    device = Trovis557x(unit, model=5573, firmware_reference=233)
    await device.async_update()
    with patch.object(unit, "write_register", wraps=unit.write_register) as write:
        for code in (0, -1, 65536, True, None):
            with pytest.raises(TrovisValueValidationError):
                await device.rk1.async_write_datapoint(
                    "outdoor_cutoff_day", 17, access_code=code
                )
        write.assert_not_called()
