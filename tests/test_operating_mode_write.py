"""Tests for TROVIS operating-mode command, effective state and ownership."""

from __future__ import annotations

import logging

import pytest
from modbus_connection import ModbusTimeoutError
from modbus_connection.mock import MockModbusUnit

from trovis_modbus import (
    OperatingMode,
    Trovis557x,
    TrovisValueValidationError,
    TrovisWriteVerificationError,
)
from trovis_modbus.enums import (
    DHW_OPERATING_MODE_OPTIONS,
    HEATING_OPERATING_MODE_OPTIONS,
)


def test_circuits_expose_separate_remote_operating_mode_options(
    trovis: Trovis557x,
) -> None:
    """Heating and DHW keep full decoding with the verified remote write subset."""
    heating_metadata = trovis.rk1.require_metadata_for("mode")
    ww_metadata = trovis.rk4.require_metadata_for("mode")

    assert heating_metadata.enum is not None
    assert ww_metadata.enum is not None
    assert heating_metadata.enum.options == HEATING_OPERATING_MODE_OPTIONS
    assert ww_metadata.enum.options == DHW_OPERATING_MODE_OPTIONS

    assert tuple(option.value for option in HEATING_OPERATING_MODE_OPTIONS) == (
        1,
        2,
        4,
        5,
    )
    assert tuple(option.value for option in DHW_OPERATING_MODE_OPTIONS) == (
        1,
        2,
        4,
        5,
    )


def test_effective_operating_mode_addresses_are_separate_from_command_registers(
    trovis: Trovis557x,
) -> None:
    """Command and effective operating modes use the verified separate HRs."""
    assert trovis.rk1._address(trovis.rk1.declared_fields["active_mode"]) == 73
    assert trovis.rk2._address(trovis.rk2.declared_fields["active_mode"]) == 74
    assert trovis.rk3._address(trovis.rk3.declared_fields["active_mode"]) == 75
    assert trovis.rk4._address(trovis.rk4.declared_fields["active_mode"]) == 76

    assert trovis.rk1._address(trovis.rk1.declared_fields["mode"]) == 105
    assert trovis.rk2._address(trovis.rk2.declared_fields["mode"]) == 107
    assert trovis.rk3._address(trovis.rk3.declared_fields["mode"]) == 109
    assert trovis.rk4._address(trovis.rk4.declared_fields["mode"]) == 111


async def test_heating_mode_write_has_no_glt_prewrite_and_uses_active_mode(
    trovis: Trovis557x,
    unit: MockModbusUnit,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A direct mode command lets the controller switch itself to GLT."""
    original_write_register = unit.write_register
    original_write_coil = unit.write_coil
    mode_coil_writes: list[tuple[int, bool]] = []

    async def emulate_controller_mode_write(address: int, value: int) -> None:
        await original_write_register(address, value)
        if address == 105:  # HR40106 / Rk1 command
            unit.holding[73] = value  # HR40074 / effective mode
            unit.coil[88] = False  # CL89 / controller switches ownership to GLT

    async def track_coil_writes(address: int, value: bool) -> None:
        mode_coil_writes.append((address, value))
        await original_write_coil(address, value)

    monkeypatch.setattr(unit, "write_register", emulate_controller_mode_write)
    monkeypatch.setattr(unit, "write_coil", track_coil_writes)

    await trovis.rk1.set_mode(OperatingMode.NIGHT)

    assert mode_coil_writes == []
    assert (await unit.read_holding_registers(105, 1))[0] == int(OperatingMode.NIGHT)
    assert (await unit.read_holding_registers(73, 1))[0] == int(OperatingMode.NIGHT)
    assert (await unit.read_coils(88, 1))[0] is False
    assert trovis.rk1.active_mode is OperatingMode.NIGHT
    assert trovis.rk1.mode_control_autonomous is False


async def test_external_automatic_is_distinct_from_autark(
    trovis: Trovis557x,
    unit: MockModbusUnit,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Technical AUTOMATIC=1 is an external GLT command, not ownership release."""
    original_write_register = unit.write_register

    unit.holding[105] = int(OperatingMode.DAY)
    unit.holding[73] = int(OperatingMode.DAY)
    unit.coil[88] = True

    async def emulate_controller_mode_write(address: int, value: int) -> None:
        await original_write_register(address, value)
        if address == 105:
            unit.holding[73] = value
            unit.coil[88] = False

    monkeypatch.setattr(unit, "write_register", emulate_controller_mode_write)

    await trovis.rk1.set_mode(OperatingMode.AUTOMATIC)

    assert (await unit.read_holding_registers(105, 1))[0] == 1
    assert (await unit.read_holding_registers(73, 1))[0] == 1
    assert (await unit.read_coils(88, 1))[0] is False
    assert trovis.rk1.active_mode is OperatingMode.AUTOMATIC


async def test_rk2_normalized_command_readback_does_not_break_verification(
    trovis: Trovis557x,
    unit: MockModbusUnit,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Rk2 NIGHT succeeds even when HR40108 normalizes back to value 2."""
    original_write_register = unit.write_register

    async def emulate_rk2_normalized_readback(address: int, value: int) -> None:
        await original_write_register(address, value)
        if address == 107:  # HR40108
            unit.holding[107] = int(OperatingMode.STANDBY)
            unit.holding[74] = int(OperatingMode.NIGHT)  # HR40075 is authoritative
            unit.coil[90] = False

    monkeypatch.setattr(unit, "write_register", emulate_rk2_normalized_readback)

    verified = await trovis.rk2.async_write_datapoint("mode", OperatingMode.NIGHT)

    assert verified is True
    assert (await unit.read_holding_registers(107, 1))[0] == 2
    assert trovis.rk2.active_mode is OperatingMode.NIGHT
    assert trovis.rk2.mode_control_autonomous is False


async def test_mode_write_waits_for_active_mode_without_rewriting(
    trovis: Trovis557x,
    unit: MockModbusUnit,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A delayed active_mode update is polled without repeating an ack write."""
    import trovis_modbus.data_model as data_model

    original_write_register = unit.write_register
    original_read_holding_registers = unit.read_holding_registers
    mode_writes = 0
    active_reads = 0

    async def emulate_delayed_mode_write(address: int, value: int) -> None:
        nonlocal mode_writes
        await original_write_register(address, value)
        if address == 105:
            mode_writes += 1
            unit.coil[88] = False

    async def delayed_active_read(address: int, count: int) -> list[int]:
        nonlocal active_reads
        if address == 73 and count == 1:
            active_reads += 1
            if active_reads == 3:
                unit.holding[73] = int(OperatingMode.DAY)
        return await original_read_holding_registers(address, count)

    async def no_wait(_delay: float) -> None:
        return None

    monkeypatch.setattr(unit, "write_register", emulate_delayed_mode_write)
    monkeypatch.setattr(unit, "read_holding_registers", delayed_active_read)
    monkeypatch.setattr(data_model.asyncio, "sleep", no_wait)
    caplog.set_level(logging.INFO, logger="trovis_modbus.data_model")

    await trovis.rk1.set_mode(OperatingMode.DAY)

    assert mode_writes == 1
    assert active_reads == 3
    assert trovis.rk1.active_mode is OperatingMode.DAY
    messages = [record.getMessage() for record in caplog.records]
    assert any(
        "Rk1 operating-mode change requested: target=DAY" in msg for msg in messages
    )
    assert any("Rk1 operating-mode settling: requested=DAY" in msg for msg in messages)
    assert any("Rk1 operating-mode verified: requested=DAY" in msg for msg in messages)
    assert any(
        "Rk1 operating-mode change complete: active=DAY" in msg for msg in messages
    )


async def test_mode_write_timeout_checks_active_mode_before_retry(
    trovis: Trovis557x,
    unit: MockModbusUnit,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A lost mode-write response is not duplicated once active_mode matches."""
    original_write_register = unit.write_register
    mode_writes = 0

    async def write_with_lost_response(address: int, value: int) -> None:
        nonlocal mode_writes
        await original_write_register(address, value)
        if address == 105:
            mode_writes += 1
            unit.holding[73] = value
            unit.coil[88] = False
            if mode_writes == 1:
                raise ModbusTimeoutError("simulated lost operating-mode response")

    monkeypatch.setattr(unit, "write_register", write_with_lost_response)

    await trovis.rk1.set_mode(OperatingMode.DAY)

    assert mode_writes == 1
    assert trovis.rk1.active_mode is OperatingMode.DAY


async def test_autark_release_only_writes_ownership_coil(
    trovis: Trovis557x,
    unit: MockModbusUnit,
) -> None:
    """AUTARK release leaves the external command register untouched."""
    unit.holding[105] = int(OperatingMode.NIGHT)
    unit.holding[73] = int(OperatingMode.NIGHT)
    unit.coil[88] = False

    await trovis.rk1.release_mode_control()

    assert (await unit.read_coils(88, 1))[0] is True
    assert (await unit.read_holding_registers(105, 1))[0] == int(OperatingMode.NIGHT)
    assert trovis.rk1.mode_control_autonomous is True
    assert trovis.rk1.active_mode is OperatingMode.NIGHT


async def test_rk4_accepts_night_but_rejects_manual_remote_mode(
    trovis: Trovis557x,
    unit: MockModbusUnit,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """DHW accepts NIGHT=5 at HR40112 while MANUAL remains read-only state."""
    original_write_register = unit.write_register

    async def emulate_rk4_mode_write(address: int, value: int) -> None:
        await original_write_register(address, value)
        if address == 111:  # HR40112 / Rk4 command
            unit.holding[76] = value  # HR40077 / effective mode
            unit.coil[94] = False  # CL95 / GLT ownership

    monkeypatch.setattr(unit, "write_register", emulate_rk4_mode_write)

    await trovis.rk4.set_mode(OperatingMode.NIGHT)

    assert (await unit.read_holding_registers(111, 1))[0] == int(OperatingMode.NIGHT)
    assert trovis.rk4.active_mode is OperatingMode.NIGHT
    assert trovis.rk4.mode_control_autonomous is False

    with pytest.raises(TrovisValueValidationError):
        await trovis.rk4.set_mode(OperatingMode.MANUAL)


def test_rk4_setpoint_absolute_ranges_are_5_to_90_celsius(
    trovis: Trovis557x,
) -> None:
    """DHW day/night and adjustable bounds share the documented 5..90 °C domain."""
    for field in ("setpoint_day", "setpoint_night", "setpoint_min", "setpoint_max"):
        metadata = trovis.rk4.require_metadata_for(field)
        assert metadata.number is not None
        assert metadata.number.min_value == 5
        assert metadata.number.max_value == 90


async def test_global_glt_status_is_derived_from_present_circuits(
    trovis: Trovis557x,
    unit: MockModbusUnit,
) -> None:
    """The device-wide GLT flag is on when any present Rk has ownership=GLT."""
    await trovis.async_update()
    assert trovis.any_operating_mode_glt_active is False

    # Rk1 is present in the fixture's system; one GLT ownership bit is enough.
    unit.coil[88] = False
    await trovis.async_update()
    assert trovis.any_operating_mode_glt_active is True

    # Unknown ownership must not be reported as an all-AUTARK state.
    unit.coil[88] = True
    await trovis.async_update()
    trovis.rk1._bits["mode_control_autonomous"] = None
    assert trovis.any_operating_mode_glt_active is None


@pytest.mark.parametrize(
    ("model", "circuit_name", "active_pdu", "command_pdu", "ownership_pdu"),
    [
        (5573, "rk1", 73, 105, 88),
        (5578, "rk1", 73, 105, 88),
        (5578, "rk2", 74, 107, 90),
        (5578, "rk3", 75, 109, 92),
        (5578, "rk4", 76, 111, 94),
    ],
)
async def test_autark_release_without_active_mode(
    trovis: Trovis557x,
    unit: MockModbusUnit,
    monkeypatch: pytest.MonkeyPatch,
    model: int,
    circuit_name: str,
    active_pdu: int,
    command_pdu: int,
    ownership_pdu: int,
) -> None:
    """Excluded effective-mode HRs do not prevent ownership release."""
    device = Trovis557x(
        unit,
        model=model,
        firmware_reference=212 if model == 5573 else 263,
        excluded_registers={73, 74, 75, 76},
    )
    circuit = getattr(device, circuit_name)
    assert not circuit.is_field_readable("active_mode")
    assert circuit.is_field_readable("mode")
    assert circuit.is_field_readable("mode_control_autonomous")
    unit.holding[command_pdu] = int(OperatingMode.NIGHT)
    unit.coil[ownership_pdu] = False
    unit.fail_read(active_pdu, ModbusTimeoutError("excluded effective mode"))

    coil_writes: list[tuple[int, bool]] = []
    register_writes: list[int] = []
    original_write_coil = unit.write_coil
    original_write_register = unit.write_register

    async def track_coil_write(address: int, value: bool) -> None:
        coil_writes.append((address, value))
        await original_write_coil(address, value)

    async def track_register_write(address: int, value: int) -> None:
        register_writes.append(address)
        await original_write_register(address, value)

    monkeypatch.setattr(unit, "write_coil", track_coil_write)
    monkeypatch.setattr(unit, "write_register", track_register_write)
    unit.read_events.clear()

    await circuit.release_mode_control()

    assert coil_writes == [(ownership_pdu, True)]
    assert command_pdu not in register_writes
    assert unit.holding[command_pdu] == int(OperatingMode.NIGHT)
    assert unit.coil[ownership_pdu] is True
    assert circuit.mode_control_autonomous is True
    assert all(
        not event.address <= active_pdu < event.address + event.count
        for event in unit.read_events
    )


async def test_autark_release_without_either_mode_register(
    trovis: Trovis557x,
    unit: MockModbusUnit,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The library needs neither command nor effective HR to release ownership."""
    device = Trovis557x(
        unit,
        model=5573,
        firmware_reference=212,
        excluded_registers={73, 105},
    )
    assert not device.rk1.is_field_readable("mode")
    assert not device.rk1.is_field_readable("active_mode")
    unit.coil[88] = False
    unit.holding[105] = int(OperatingMode.NIGHT)
    caplog.set_level(logging.INFO, logger="trovis_modbus.data_model")

    await device.rk1.release_mode_control()

    assert device.rk1.mode_control_autonomous is True
    assert unit.holding[105] == int(OperatingMode.NIGHT)
    assert "Rk1 operating-mode AUTARK release complete" in caplog.text


async def test_autark_release_with_unreadable_optional_active_mode(
    trovis: Trovis557x,
    unit: MockModbusUnit,
) -> None:
    """A Modbus error in the optional final read cannot undo verified AUTARK."""
    unit.coil[88] = False
    unit.holding[105] = int(OperatingMode.DAY)
    unit.fail_read(73, ModbusTimeoutError("optional refresh timed out"))

    await trovis.rk1.release_mode_control()

    assert trovis.rk1.mode_control_autonomous is True
    assert unit.holding[105] == int(OperatingMode.DAY)


async def test_autark_release_without_ownership_fails_before_writes(
    trovis: Trovis557x,
    unit: MockModbusUnit,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Missing ownership cannot be replaced by an assumed address or state."""
    device = Trovis557x(unit, model=5573, excluded_coils={88})
    assert not device.rk1.is_field_readable("mode_control_autonomous")

    async def unexpected_write(*args: object) -> None:
        pytest.fail(f"Unexpected write: {args!r}")

    monkeypatch.setattr(unit, "write_register", unexpected_write)
    monkeypatch.setattr(unit, "write_coil", unexpected_write)

    with pytest.raises(AttributeError, match="mode_control_autonomous"):
        await device.rk1.release_mode_control()


# Spook4711, Discussion #95: 5573 firmware 2.12, HR40074 absent,
# status coils available. All addresses below are zero-based.
_LEGACY_STATUS = (999, 1000, 1001, 1007, 88)


def _legacy_circuit(unit: MockModbusUnit, **kwargs):
    device = Trovis557x(
        unit,
        model=5573,
        firmware_reference=212,
        excluded_registers={73, 74, 75, 76},
        **kwargs,
    )
    return device.rk1


def _set_status(
    unit: MockModbusUnit,
    addresses: tuple[int, int, int, int, int],
    *,
    automatic: bool = False,
    day: bool = False,
    night: bool = False,
    standby: bool = False,
    autark: bool = False,
) -> None:
    unit.coil.update(
        zip(addresses, (automatic, day, night, standby, autark), strict=True)
    )


@pytest.mark.parametrize(
    ("model", "circuit_name", "active_pdu", "command_pdu", "addresses"),
    [
        (5573, "rk1", 73, 105, _LEGACY_STATUS),
        (5578, "rk2", 74, 107, (1199, 1200, 1201, 1207, 90)),
        (5578, "rk3", 75, 109, (1399, 1400, 1401, 1407, 92)),
    ],
)
@pytest.mark.parametrize(
    "requested", [OperatingMode.STANDBY, OperatingMode.DAY, OperatingMode.NIGHT]
)
async def test_external_mode_uses_resolved_status_coils_without_active_mode(
    trovis: Trovis557x,
    unit: MockModbusUnit,
    monkeypatch: pytest.MonkeyPatch,
    model: int,
    circuit_name: str,
    active_pdu: int,
    command_pdu: int,
    addresses: tuple[int, int, int, int, int],
    requested: OperatingMode,
) -> None:
    """Verify legacy writes, including the circuit-specific address strides."""
    device = Trovis557x(
        unit,
        model=model,
        firmware_reference=212 if model == 5573 else 263,
        excluded_registers={active_pdu},
    )
    circuit = getattr(device, circuit_name)
    assert not circuit.is_field_readable("active_mode")
    _set_status(unit, addresses, automatic=True, day=True, autark=True)
    unit.fail_read(active_pdu, ModbusTimeoutError("excluded effective mode"))

    original_write = unit.write_register
    mode_writes: list[tuple[int, int]] = []
    coil_reads: list[tuple[int, int]] = []
    original_read = unit.read_coils

    async def write(address: int, value: int) -> None:
        await original_write(address, value)
        if address == command_pdu:
            mode_writes.append((address, value))
            # The command register may normalize after an acknowledged write.
            unit.holding[address] = int(OperatingMode.STANDBY)
            _set_status(
                unit,
                addresses,
                day=requested is OperatingMode.DAY,
                night=requested is OperatingMode.NIGHT,
                standby=requested is OperatingMode.STANDBY,
            )

    async def read(address: int, count: int) -> list[bool]:
        coil_reads.append((address, count))
        return await original_read(address, count)

    async def unexpected_coil_write(*args: object) -> None:
        pytest.fail(f"Unexpected GLT prewrite: {args!r}")

    monkeypatch.setattr(unit, "write_register", write)
    monkeypatch.setattr(unit, "read_coils", read)
    monkeypatch.setattr(unit, "write_coil", unexpected_coil_write)
    unit.read_events.clear()

    await circuit.set_mode(requested)

    assert mode_writes == [(command_pdu, int(requested))]
    assert coil_reads == [(address, 1) for address in addresses] * 2
    assert circuit.effective_operating_mode is requested
    assert circuit.active_mode is None
    assert circuit.mode_control_autonomous is False
    assert all(
        not event.address <= active_pdu < event.address + event.count
        for event in unit.read_events
    )


@pytest.mark.parametrize(
    ("automatic", "day", "night", "standby", "autark"),
    [
        (True, True, False, False, True),  # ordinary local time-program phase
        (False, True, False, False, True),  # still AUTARK
        (True, True, False, False, False),  # external automatic, not fixed DAY
        (False, True, True, False, False),  # ambiguous day/night
        (False, True, False, True, False),  # ambiguous day/standby
        (False, False, False, False, False),  # no mode indicated
    ],
)
async def test_legacy_mode_does_not_confirm_ambiguous_status(
    trovis: Trovis557x,
    unit: MockModbusUnit,
    monkeypatch: pytest.MonkeyPatch,
    automatic: bool,
    day: bool,
    night: bool,
    standby: bool,
    autark: bool,
) -> None:
    """A matching day phase alone must not confirm an external DAY command."""
    import trovis_modbus.data_model as data_model

    circuit = _legacy_circuit(unit)
    _set_status(unit, _LEGACY_STATUS, automatic=True, day=True, autark=True)
    original_write = unit.write_register
    mode_writes = 0

    async def write(address: int, value: int) -> None:
        nonlocal mode_writes
        await original_write(address, value)
        if address == 105:
            mode_writes += 1
            _set_status(
                unit,
                _LEGACY_STATUS,
                automatic=automatic,
                day=day,
                night=night,
                standby=standby,
                autark=autark,
            )

    monkeypatch.setattr(unit, "write_register", write)
    monkeypatch.setattr(data_model, "OPERATING_MODE_VERIFY_TIMEOUT", 0.0)

    with pytest.raises(TrovisWriteVerificationError, match="status coils"):
        await circuit.set_mode(OperatingMode.DAY)

    assert mode_writes == 1
    assert circuit.effective_operating_mode is None


async def test_legacy_mode_settles_without_repeating_acknowledged_write(
    trovis: Trovis557x,
    unit: MockModbusUnit,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A delayed GLT transition is allowed, but an ACK is never repeated."""
    import trovis_modbus.data_model as data_model

    circuit = _legacy_circuit(unit)
    _set_status(unit, _LEGACY_STATUS, automatic=True, day=True, autark=True)
    original_write = unit.write_register
    original_read = unit.read_coils
    mode_writes = 0
    status_polls = 0

    async def write(address: int, value: int) -> None:
        nonlocal mode_writes
        await original_write(address, value)
        if address == 105:
            mode_writes += 1

    async def read(address: int, count: int) -> list[bool]:
        nonlocal status_polls
        if mode_writes and address == 999:
            status_polls += 1
            if status_polls == 3:
                _set_status(unit, _LEGACY_STATUS, night=True)
        return await original_read(address, count)

    monkeypatch.setattr(unit, "write_register", write)
    monkeypatch.setattr(unit, "read_coils", read)
    monkeypatch.setattr(data_model, "OPERATING_MODE_VERIFY_INTERVAL", 0.0)

    await circuit.set_mode(OperatingMode.NIGHT)
    assert mode_writes == 1
    assert status_polls == 3
    assert circuit.effective_operating_mode is OperatingMode.NIGHT


async def test_legacy_mode_lost_write_response_uses_status_before_retry(
    trovis: Trovis557x,
    unit: MockModbusUnit,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A lost response must not trigger a repeat when GLT/status confirm success."""
    circuit = _legacy_circuit(unit)
    _set_status(unit, _LEGACY_STATUS, automatic=True, day=True, autark=True)
    original_write = unit.write_register
    mode_writes = 0

    async def write(address: int, value: int) -> None:
        nonlocal mode_writes
        await original_write(address, value)
        if address == 105:
            mode_writes += 1
            _set_status(unit, _LEGACY_STATUS, night=True)
            raise ModbusTimeoutError("lost write response")

    monkeypatch.setattr(unit, "write_register", write)
    await circuit.set_mode(OperatingMode.NIGHT)
    assert mode_writes == 1
    assert circuit.effective_operating_mode is OperatingMode.NIGHT


@pytest.mark.parametrize("excluded_coil", _LEGACY_STATUS)
async def test_external_mode_requires_complete_fallback_before_writes(
    trovis: Trovis557x,
    unit: MockModbusUnit,
    monkeypatch: pytest.MonkeyPatch,
    excluded_coil: int,
) -> None:
    """No command or access-code write without every required status coil."""
    circuit = _legacy_circuit(unit, excluded_coils={excluded_coil})
    assert not circuit.is_field_readable("active_mode")

    async def unexpected_write(*args: object) -> None:
        pytest.fail(f"Unexpected write: {args!r}")

    monkeypatch.setattr(unit, "write_register", unexpected_write)
    monkeypatch.setattr(unit, "write_coil", unexpected_write)

    with pytest.raises(TrovisValueValidationError, match="required status coils"):
        await circuit.set_mode(OperatingMode.DAY)


async def test_legacy_mode_preflight_read_failure_never_writes(
    trovis: Trovis557x,
    unit: MockModbusUnit,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A resolved but unreadable coil fails before even the access-code write."""
    circuit = _legacy_circuit(unit)
    unit.fail_read(
        1007, ModbusTimeoutError("status coil unavailable"), register_type="coil"
    )

    async def unexpected_write(*args: object) -> None:
        pytest.fail(f"Unexpected write: {args!r}")

    monkeypatch.setattr(unit, "write_register", unexpected_write)
    monkeypatch.setattr(unit, "write_coil", unexpected_write)
    with pytest.raises(TrovisWriteVerificationError, match="before write"):
        await circuit.set_mode(OperatingMode.DAY)
    assert circuit.effective_operating_mode is None


async def test_legacy_mode_verification_read_failure_invalidates_status(
    trovis: Trovis557x,
    unit: MockModbusUnit,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An incomplete readback snapshot must never confirm stale status bits."""
    import trovis_modbus.data_model as data_model

    circuit = _legacy_circuit(unit)
    _set_status(unit, _LEGACY_STATUS, day=True)
    original_write = unit.write_register
    mode_writes = 0

    async def write(address: int, value: int) -> None:
        nonlocal mode_writes
        await original_write(address, value)
        if address == 105:
            mode_writes += 1
            _set_status(unit, _LEGACY_STATUS, night=True)
            unit.fail_read(
                1007, ModbusTimeoutError("status readback failed"), register_type="coil"
            )

    monkeypatch.setattr(unit, "write_register", write)
    monkeypatch.setattr(data_model, "OPERATING_MODE_VERIFY_TIMEOUT", 0.0)

    with pytest.raises(TrovisWriteVerificationError, match="status coils"):
        await circuit.set_mode(OperatingMode.NIGHT)
    assert mode_writes == 1
    assert circuit.effective_operating_mode is None


async def test_legacy_mode_external_automatic_and_rk4_do_not_write(
    trovis: Trovis557x,
    unit: MockModbusUnit,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Do not assume that unavailable DHW or technical AUTO modes can be verified."""
    circuit = _legacy_circuit(unit)
    device = Trovis557x(unit, model=5578, excluded_registers={76})

    async def unexpected_write(*args: object) -> None:
        pytest.fail(f"Unexpected write: {args!r}")

    monkeypatch.setattr(unit, "write_register", unexpected_write)
    monkeypatch.setattr(unit, "write_coil", unexpected_write)

    with pytest.raises(TrovisValueValidationError, match="only Standby, Day and Night"):
        await circuit.set_mode(OperatingMode.AUTOMATIC)
    with pytest.raises(TrovisValueValidationError, match="required status coils"):
        await device.rk4.set_mode(OperatingMode.DAY)


async def test_legacy_select_state_follows_polls_and_autark(
    trovis: Trovis557x,
    unit: MockModbusUnit,
) -> None:
    """The derived control state is not a fabricated active_mode register value."""
    circuit = _legacy_circuit(unit)
    assert circuit.effective_operating_mode is None
    _set_status(unit, _LEGACY_STATUS, night=True)
    await circuit.async_update()
    assert circuit.effective_operating_mode is OperatingMode.NIGHT
    assert circuit.active_mode is None
    circuit._bits["day_active"] = None
    assert circuit.effective_operating_mode is None
    await circuit.release_mode_control()
    assert circuit.mode_control_autonomous is True
    assert circuit.effective_operating_mode is None


async def test_effective_mode_prefers_register_even_if_coils_disagree(
    trovis: Trovis557x,
    unit: MockModbusUnit,
) -> None:
    """Modern firmware never falls back to status merely due to a state mismatch."""
    unit.holding[73] = int(OperatingMode.NIGHT)
    _set_status(unit, _LEGACY_STATUS, day=True)
    await trovis.rk1.async_update()

    assert trovis.rk1.effective_operating_mode is OperatingMode.NIGHT
    trovis.rk1._values["active_mode"] = None
    assert trovis.rk1.effective_operating_mode is None
