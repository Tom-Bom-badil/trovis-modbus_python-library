"""The top-level Trovis557x device object."""

from __future__ import annotations

import logging
from collections.abc import Iterable
from dataclasses import dataclass, replace
from math import isfinite
from typing import TYPE_CHECKING

from modbus_connection import ModbusError, ModbusExceptionError
from modbus_connection.model import Component, ComponentGroup

from . import exceptions
from .addresses import (
    normalize_excluded_addresses,
    ranges_excluding_addresses,
    register_address,
)
from .configurations.address_ranges import (
    control_circuit_count,
    is_span_readable,
    ranges_for_model,
)
from .configurations.heat_meters import (
    HeatMeterConfiguration,
    get_heat_meter_configuration,
)
from .configurations.hydronic_systems import (
    ConfigurationDefinition,
    ConfigurationTopology,
    get_configuration_definition,
)
from .configurations.sensor_variants import (
    SensorVariantResolution,
    SensorVariantStatus,
    UnassignedSensorReading,
    resolve_sensor_variants,
)
from .configurations.settings import (
    LEGACY_AF2_MODELS,
    LEGACY_SHARED_AF1_MODELS,
    WEATHER_COMPENSATION_FIRMWARE,
    Functions,
    Parameters,
)
from .configurations.trovis_models import get_model_definition_for_reported_model
from .data_model import (
    DEFAULT_WRITE_ACCESS_CODE,
    WRITE_ACCESS_REGISTER,
    apply_overrides,
    async_disable_writing,
    async_enable_writing,
    async_ensure_writing_enabled,
    async_read_writing_enabled,
)
from .device_info import DeviceInformation
from .enums import (
    ControlCircuitRole,
    HeatingCircuitControlMode,
    RemoteInputRole,
    SystemActivity,
    SystemOverallStatus,
)
from .metadata import NumberMetadata
from .subsystems import (
    BufferTankCircuit,
    Clock,
    Controller,
    DomesticHotWater,
    HeatingCircuit,
    HeatMeter,
    Sensors,
    SolarCircuit,
)
from .utils import TrovisIdentity, async_read_identity
from .weekly_programs import (
    WeeklyProgram,
    async_read_program,
    encode_day,
    weekly_program_addresses,
)

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from modbus_connection import ModbusUnit

    from .data_model import TrovisComponent


_LOGGER = logging.getLogger(__name__)

# Conservative communication defaults; all timing values are in seconds.
DEFAULT_MODBUS_TIMEOUT = 5.0
DEFAULT_MODBUS_CONNECT_DELAY = 0.0
DEFAULT_MODBUS_MESSAGE_SPACING = 0.2


def _configure_modbus_unit(
    unit: ModbusUnit,
    *,
    timeout: float,
    connect_delay: float,
    message_spacing: float,
) -> None:
    """Apply TROVIS-specific Modbus connection requirements when supported."""
    # Validate all values before mutating the unit, including values supplied
    # to backends which do not support the optional timing methods.
    for name, value in (
        ("timeout", timeout),
        ("connect_delay", connect_delay),
        ("message_spacing", message_spacing),
    ):
        if not isfinite(value) or value < 0:
            raise ValueError(f"{name} must be finite and non-negative")

    require_timeout = getattr(unit, "require_timeout", None)
    if callable(require_timeout):
        require_timeout(timeout)

    require_connect_delay = getattr(unit, "require_connect_delay", None)
    if callable(require_connect_delay):
        require_connect_delay(connect_delay)

    set_message_spacing = getattr(unit, "set_message_spacing", None)
    if callable(set_message_spacing):
        set_message_spacing(message_spacing)


def _union_readable_ranges(
    original: tuple[tuple[int, int], ...],
    additional: Iterable[tuple[int, int]],
) -> tuple[tuple[int, int], ...]:
    """Add approved spans WITHOUT joining the model's intentional boundaries.

    A model can declare adjacent but distinct address blocks because crossing
    their boundary in one pooled read is unsafe.  Only add as-yet-uncovered
    pieces of explicit overrides; retain all original range boundaries.
    """
    result = list(original)
    for low, high in additional:
        missing = [(low, high)]
        for existing_low, existing_high in result:
            next_missing: list[tuple[int, int]] = []
            for start, stop in missing:
                if stop < existing_low or existing_high < start:
                    next_missing.append((start, stop))
                else:
                    if start < existing_low:
                        next_missing.append((start, existing_low - 1))
                    if stop > existing_high:
                        next_missing.append((existing_high + 1, stop))
            missing = next_missing
            if not missing:
                break
        result.extend(missing)
    return tuple(sorted(result))


def _coil_addresses(component: TrovisComponent, field_names: Iterable[str]) -> set[int]:
    """Resolve all PDU addresses occupied by the selected coil descriptors."""
    return {
        address
        for name in field_names
        if (descriptor := component._bit_fields.get(name)) is not None
        and descriptor.space == "coil"
        for start in (component._address(descriptor),)
        for address in range(start, start + descriptor.count)
    }


@dataclass(frozen=True)
class TrovisProbe:
    """Result of the safe setup probe."""

    model: int
    detected_sensors: tuple[str, ...]
    firmware: int

    @property
    def model_name(self) -> str:
        """Return the user-facing model name."""
        return f"Trovis {self.model}"


class Trovis557x:
    """A Samson TROVIS 557x heating controller."""

    def __init__(
        self,
        unit: ModbusUnit,
        *,
        model: int = 5578,
        detected_sensors: Iterable[str] = (),
        excluded_registers: Iterable[int] = (),
        excluded_coils: Iterable[int] = (),
        heat_meter_indices: Iterable[int] | None = None,
        firmware_reference: int | None = None,
        timeout: float = DEFAULT_MODBUS_TIMEOUT,
        connect_delay: float = DEFAULT_MODBUS_CONNECT_DELAY,
        message_spacing: float = DEFAULT_MODBUS_MESSAGE_SPACING,
    ) -> None:
        """Initialize a device with optional Modbus timing values in seconds."""
        if unit is not None:
            _configure_modbus_unit(
                unit,
                timeout=timeout,
                connect_delay=connect_delay,
                message_spacing=message_spacing,
            )
        self._unit = unit
        self.model = model
        self.firmware_reference = firmware_reference
        self.added_override_fields: dict[str, frozenset[str]] = {}
        self.override_address_fields: dict[str, frozenset[str]] = {}
        self.model_definition = get_model_definition_for_reported_model(model)
        # The model declares which WMZ slots exist; callers explicitly enable
        # the subset to poll. By default, no heat meters are polled.
        heat_meter_configuration = get_heat_meter_configuration(
            self.model_definition.model
        ).with_heat_meter_indices(
            () if heat_meter_indices is None else heat_meter_indices
        )
        self.heat_meter_configuration: HeatMeterConfiguration = heat_meter_configuration
        self.excluded_registers = normalize_excluded_addresses(excluded_registers)
        self.excluded_coils = normalize_excluded_addresses(excluded_coils)
        # Probe results may contain several descriptor views of the same raw
        # register. Keep only logical sensor keys supported by this model. This
        # also sanitizes existing config entries created before ModelDefinition
        # became the authoritative model filter.
        self.probed_sensors = frozenset(detected_sensors)
        self.detected_sensors = frozenset(
            sensor_key
            for sensor_key in self.probed_sensors
            if self.model_definition.supports_sensor(sensor_key)
        )
        self.unsupported_detected_sensors = self.probed_sensors - self.detected_sensors
        self.info = DeviceInformation(unit)
        self.controller = Controller(unit)
        self.clock = Clock(unit)
        self.functions = Functions(unit)
        self.parameters = Parameters(unit)
        self.sensors = Sensors(unit)

        self.rk1 = HeatingCircuit(unit, index=1)
        self.rk2 = HeatingCircuit(unit, index=2)
        self.rk3 = HeatingCircuit(unit, index=3)
        self.rk4 = DomesticHotWater(unit)
        self.buffer_tank = BufferTankCircuit(unit)
        self.solar = SolarCircuit(unit)
        self.wmz1 = HeatMeter(unit, index=1)
        self.wmz2 = HeatMeter(unit, index=2)
        self.wmz3 = HeatMeter(unit, index=3)
        self._writing_enabled = False

        components = (
            ("info", self.info),
            ("controller", self.controller),
            ("clock", self.clock),
            ("functions", self.functions),
            ("parameters", self.parameters),
            ("sensors", self.sensors),
            ("rk1", self.rk1),
            ("rk2", self.rk2),
            ("rk3", self.rk3),
            ("rk4", self.rk4),
            ("buffer_tank", self.buffer_tank),
            ("solar", self.solar),
            ("wmz1", self.wmz1),
            ("wmz2", self.wmz2),
            ("wmz3", self.wmz3),
        )
        circuit_count = control_circuit_count(model)
        absent_circuits = {f"rk{index}" for index in range(circuit_count + 1, 4)}
        absent_function_prefixes = tuple(
            f"heating_circuit_{index}_" for index in range(circuit_count + 1, 4)
        )

        def absent_function_fields() -> frozenset[str]:
            return frozenset(
                field
                for field in self.functions._bit_fields
                if field.startswith(absent_function_prefixes)
            )

        def absent_circuit_coils() -> set[int]:
            addresses = _coil_addresses(self.functions, absent_function_fields())
            for name, component in components:
                if name in absent_circuits:
                    addresses.update(_coil_addresses(component, component._bit_fields))
            return addresses

        # Capture the nominal addresses before overrides as well as relocated
        # addresses afterwards. An inactive circuit must not be read even as
        # padding within a block of otherwise valid coils.
        unavailable_coils = absent_circuit_coils()

        # Apply instance-local model and firmware field declarations BEFORE
        # calculating readable ranges and caching the pooled plan, even when
        # the firmware identity is unknown.
        added_ranges, override_coils = apply_overrides(self, firmware_reference)
        unavailable_coils.update(override_coils)
        unavailable_coils.update(absent_circuit_coils())
        unavailable_function_fields = absent_function_fields()
        default_register_ranges, default_coil_ranges = ranges_for_model(model)
        active_names = {
            "info",
            "controller",
            "clock",
            "functions",
            "parameters",
            "sensors",
            *(f"rk{index}" for index in range(1, circuit_count + 1)),
            "rk4",
            "buffer_tank",
            "solar",
            *(f"wmz{index}" for index in self.heat_meter_indices),
        }
        # An address can be shared or reassigned by the model/firmware. Keep
        # any complete span used by a supported, effective active descriptor.
        active_coils: set[int] = set()
        if unavailable_coils:
            for name, component in components:
                if name not in active_names:
                    continue
                explicit = self.override_address_fields.get(name, frozenset())
                fields = (
                    field
                    for field, descriptor in component._bit_fields.items()
                    if not (
                        name == "functions" and field in unavailable_function_fields
                    )
                    and (
                        field in explicit
                        or is_span_readable(
                            component._address(descriptor),
                            descriptor.count,
                            default_coil_ranges,
                        )
                    )
                )
                active_coils.update(_coil_addresses(component, fields))

        # Model exclusions are internal read boundaries, not persisted user or
        # automatic exclusions. Apply them after widening ranges for overrides.
        excluded_coils = self.excluded_coils | (unavailable_coils - active_coils)

        # All members of one ComponentGroup must declare matching readable
        # ranges; conflicting per-component declarations would be rejected by
        # modbus-connection.model.  Expand that common map by *only* the exact
        # spans whose explicit override proves firmware availability, then
        # filter each component back to its standard fields + explicit changes.
        added_spans = (
            span
            for name, spans in added_ranges.items()
            if name in active_names
            for span in spans
        )
        active_spans = tuple(added_spans)
        registers = ranges_excluding_addresses(
            _union_readable_ranges(
                default_register_ranges,
                (
                    (low, high)
                    for space, low, high in active_spans
                    if space == "holding"
                ),
            ),
            self.excluded_registers,
        )
        coils = ranges_excluding_addresses(
            _union_readable_ranges(
                default_coil_ranges,
                ((low, high) for space, low, high in active_spans if space == "coil"),
            ),
            excluded_coils,
        )
        base_registers = ranges_excluding_addresses(
            default_register_ranges, self.excluded_registers
        )
        base_coils = ranges_excluding_addresses(default_coil_ranges, excluded_coils)
        for name, component in components:
            if name not in active_names:
                # Keep inactive Rk and WMZ objects as API-compatible placeholders.
                # A readable model address does not establish that the subsystem
                # exists. Do not expose any fields or include it in the group.
                component.configure_readable_ranges((), ())
                continue

            explicit = self.override_address_fields.get(name, frozenset())
            base_fields = {
                field
                for field, descriptor in component._register_fields.items()
                if component._register_field_is_readable(descriptor, base_registers)
            }
            base_fields.update(
                field
                for field, descriptor in component._bit_fields.items()
                if is_span_readable(
                    component._address(descriptor),
                    getattr(descriptor, "count", 1),
                    base_coils,
                )
            )
            component.configure_readable_ranges(registers, coils)
            fields = base_fields | explicit
            if name == "functions":
                fields -= unavailable_function_fields
            component.configure_readable_fields(fields)

        # Ranges describe address availability. ModelDefinition additionally
        # limits logical sensor views that may share one readable register.
        self.sensors.configure_readable_fields(self.model_definition.sensor_keys)
        self._control_circuits = (
            self.rk1,
            self.rk2,
            self.rk3,
        )[:circuit_count]

        self._group = ComponentGroup(unit, self.components)

    @classmethod
    async def async_probe(
        cls,
        unit: ModbusUnit,
        *,
        excluded_registers: Iterable[int] = (),
        excluded_coils: Iterable[int] = (),
        identity: TrovisIdentity | None = None,
        timeout: float = DEFAULT_MODBUS_TIMEOUT,
        connect_delay: float = DEFAULT_MODBUS_CONNECT_DELAY,
        message_spacing: float = DEFAULT_MODBUS_MESSAGE_SPACING,
    ) -> TrovisProbe:
        """Read safe identity and sensor data using the normal device profile.

        Exclusions are zero-based. A supplied identity must have been read
        from this same unit immediately before the probe, e.g. to resolve
        firmware-bound exclusions during HA reconfiguration. Pass the same
        timing values (in seconds) used for that identity read.
        """
        if identity is None:
            identity = await cls.async_identify(
                unit,
                timeout=timeout,
                connect_delay=connect_delay,
                message_spacing=message_spacing,
            )

        device = cls(
            unit,
            model=identity.model,
            firmware_reference=identity.firmware,
            excluded_registers=excluded_registers,
            excluded_coils=excluded_coils,
            timeout=timeout,
            connect_delay=connect_delay,
            message_spacing=message_spacing,
        )
        sensors = device.sensors

        try:
            await sensors.async_update(notify=False)
        except ModbusError as err:
            if isinstance(err, ModbusExceptionError) and err.exception_code == 2:
                _LOGGER.info(
                    "TROVIS sensor discovery block rejected with 0x02; "
                    "probing configured sensor fields independently: %s",
                    err,
                )
                for field in sensors.resolved_fields:
                    try:
                        await sensors._read_datapoint_now(field)
                    except ModbusExceptionError as field_error:
                        if field_error.exception_code == 2:
                            _LOGGER.debug(
                                "Optional TROVIS sensor field %s rejected: %s",
                                field,
                                field_error,
                            )
                            continue
                        _LOGGER.warning(
                            "TROVIS sensor discovery interrupted at %s; "
                            "retaining detected sensors: %s",
                            field,
                            field_error,
                        )
                        break
                    except ModbusError as field_error:
                        _LOGGER.warning(
                            "TROVIS sensor discovery interrupted at %s; "
                            "retaining detected sensors: %s",
                            field,
                            field_error,
                        )
                        break
            else:
                _LOGGER.warning(
                    "Optional TROVIS sensor discovery failed: %s",
                    err,
                )

        detected_sensors = tuple(
            sensor_key
            for sensor_key in sensors.detected_sensor_names
            if device.model_definition.supports_sensor(sensor_key)
        )
        return TrovisProbe(
            model=identity.model,
            detected_sensors=detected_sensors,
            firmware=identity.firmware,
        )

    @staticmethod
    async def async_identify(
        unit: ModbusUnit,
        *,
        timeout: float = DEFAULT_MODBUS_TIMEOUT,
        connect_delay: float = DEFAULT_MODBUS_CONNECT_DELAY,
        message_spacing: float = DEFAULT_MODBUS_MESSAGE_SPACING,
    ) -> TrovisIdentity:
        """Read mandatory identity after applying Modbus timing in seconds."""
        _configure_modbus_unit(
            unit,
            timeout=timeout,
            connect_delay=connect_delay,
            message_spacing=message_spacing,
        )
        return await async_read_identity(unit)

    @classmethod
    async def async_create(
        cls,
        unit: ModbusUnit,
        *,
        model: int | None = None,
        detected_sensors: Iterable[str] = (),
        excluded_registers: Iterable[int] = (),
        excluded_coils: Iterable[int] = (),
        heat_meter_indices: Iterable[int] | None = None,
        timeout: float = DEFAULT_MODBUS_TIMEOUT,
        connect_delay: float = DEFAULT_MODBUS_CONNECT_DELAY,
        message_spacing: float = DEFAULT_MODBUS_MESSAGE_SPACING,
    ) -> Trovis557x:
        """Identify firmware with the requested Modbus timing in seconds."""
        identity = await cls.async_identify(
            unit,
            timeout=timeout,
            connect_delay=connect_delay,
            message_spacing=message_spacing,
        )
        if model is not None and model != identity.model:
            raise ValueError(
                f"Configured TROVIS {model}, but device reported {identity.model}; "
                "reconfigure the integration before reading"
            )
        return cls(
            unit,
            model=identity.model,
            firmware_reference=identity.firmware,
            detected_sensors=detected_sensors,
            excluded_registers=excluded_registers,
            excluded_coils=excluded_coils,
            heat_meter_indices=heat_meter_indices,
            timeout=timeout,
            connect_delay=connect_delay,
            message_spacing=message_spacing,
        )

    @property
    def control_circuits(self) -> tuple[HeatingCircuit, ...]:
        """Return the built-in Rk1-Rk3 control circuits for this model."""
        return self._control_circuits

    @property
    def heat_meter_indices(self) -> tuple[int, ...]:
        """Return the WMZ slots exposed and polled for this controller."""
        return self.heat_meter_configuration.heat_meter_indices

    @property
    def heat_meters(self) -> tuple[HeatMeter, ...]:
        """Return the exposed M-Bus meter slots."""
        all_meters = (self.wmz1, self.wmz2, self.wmz3)
        return tuple(all_meters[index - 1] for index in self.heat_meter_indices)

    async def async_read_system_code(self) -> float:
        """Read HR40002 alone and cache the result for topology resolution.

        Applications can use this when the initial pooled refresh failed on
        an unrelated optional Modbus block.
        """
        if not self.info.is_field_readable("system_code"):
            raise ValueError("TROVIS system code HR40002 is excluded or unavailable")
        value, _ = await self.info._read_datapoint_now("system_code")
        if value is None:
            raise ValueError("TROVIS system code HR40002 returned no value")
        return float(value)

    @property
    def weekly_program_keys(self) -> tuple[str, ...]:
        """Program keys eligible for explicit reads after topology discovery."""
        return tuple(weekly_program_addresses(self))

    def _weekly_program_address(self, key: str) -> int:
        addresses = weekly_program_addresses(self)
        if not isinstance(key, str) or key not in addresses:
            raise exceptions.TrovisValueValidationError(
                f"Unknown or unavailable weekly program: {key!r}"
            )
        return addresses[key]

    async def async_read_weekly_program(self, key: str) -> WeeklyProgram:
        """Read one eligible program on demand, without enabling write access."""
        return await async_read_program(self._unit, self._weekly_program_address(key))

    async def _async_verify_program_identity(self) -> None:
        """Check HR40001..40003 before refreshing access for a changed day."""
        definition = self.configuration_definition
        start = register_address(40001)
        if (
            definition is None
            or not self.excluded_registers.isdisjoint(range(start, start + 3))
            or register_address(WRITE_ACCESS_REGISTER) in self.excluded_registers
        ):
            raise exceptions.TrovisValueValidationError(
                "Weekly program write checks unavailable"
            )
        identity = await self._unit.read_holding_registers(start, 3)
        if (
            not isinstance(identity, (list, tuple))
            or any(type(word) is not int for word in identity)
            or tuple(identity) != (self.model, definition.code, self.firmware_reference)
        ):
            raise exceptions.TrovisValueValidationError(
                "TROVIS model, system code or firmware changed or unavailable"
            )

    async def async_write_weekly_program_day(
        self,
        key: str,
        day: str,
        windows: list[str],
        expected: WeeklyProgram,
        access_code: int,
        *,
        check_ready: Callable[[], None] | None = None,
        write_once: Callable[[int, list[int]], Awaitable[None]] | None = None,
    ) -> WeeklyProgram:
        """Replace one day if the whole program is unchanged and return readback.

        check_ready may raise to revoke this edit while a preflight read runs.
        Provide write_once for the same unit if write_registers retries writes.
        Serialize this operation with other device access. Modbus cannot make
        the comparison, write and verification atomic against an external edit.
        """

        def require_access() -> None:
            if not self.writing_enabled:
                raise exceptions.TrovisWriteAccessDisabledError(
                    "TROVIS writing is disabled"
                )
            if check_ready is not None:
                check_ready()

        start = self._weekly_program_address(key)
        offset, words = encode_day(day, windows)
        if not isinstance(expected, WeeklyProgram):
            raise exceptions.TrovisValueValidationError(
                "Expected a weekly program snapshot"
            )
        if type(access_code) is not int or not 1 <= access_code <= 0xFFFF:
            raise exceptions.TrovisValueValidationError(
                "Invalid TROVIS write access code"
            )
        require_access()

        requested = windows.copy()
        current = await async_read_program(self._unit, start)
        if current != expected:
            raise exceptions.TrovisValueValidationError(
                "Weekly program changed. Refresh before editing"
            )
        if current.days[day] == requested:
            return current

        require_access()
        await self._async_verify_program_identity()
        require_access()
        await async_ensure_writing_enabled(
            self._unit, access_code, check_current=require_access
        )
        require_access()
        write_error = None
        try:
            if write_once is None:
                write_once = self._unit.write_registers
            await write_once(start + offset, words)
        except (ModbusError, OSError) as err:
            # Acknowledged but pending (05) and a missing gateway response
            # (0B) leave the outcome as uncertain as a transport timeout.
            if isinstance(err, ModbusExceptionError) and err.exception_code not in (
                5,
                11,
            ):
                raise
            write_error = err

        try:
            result = await async_read_program(self._unit, start)
        except (ModbusError, OSError, ValueError) as err:
            raise exceptions.TrovisWriteVerificationError(
                "Weekly program readback failed. The write outcome is unknown"
            ) from err
        if result.days != {**current.days, day: requested}:
            raise exceptions.TrovisWriteVerificationError(
                "Weekly program readback differs from the requested week"
            ) from write_error
        return result

    @property
    def configuration_definition(self) -> ConfigurationDefinition | None:
        """Return the known hydronic definition reported by the controller."""
        system_code = self.info.system_code
        if system_code is None:
            return None

        try:
            return get_configuration_definition(round(system_code * 10))
        except KeyError:
            return None

    @property
    def configuration_topology(self) -> ConfigurationTopology | None:
        """Return the known hydronic topology reported by the controller."""
        definition = self.configuration_definition
        return definition.topology if definition is not None else None

    @property
    def configuration_supported_by_model(self) -> bool | None:
        """Return whether the reported system code is documented for this model."""
        definition = self.configuration_definition
        if definition is None:
            return None
        return definition.supports_model(self.model_definition.model)

    def control_circuit_role(self, index: int) -> ControlCircuitRole:
        """Return the role of technical slot Rk1 through Rk4."""
        if not 1 <= index <= 4:
            raise ValueError("control circuit index must be in range 1..4")

        if index <= 3 and index > len(self._control_circuits):
            return ControlCircuitRole.UNUSED

        topology = self.configuration_topology
        if topology is not None:
            return topology.control_circuit_role(index)

        if index <= len(self._control_circuits):
            return ControlCircuitRole.HEATING
        if index == 4:
            return ControlCircuitRole.DOMESTIC_HOT_WATER
        return ControlCircuitRole.UNUSED

    @property
    def control_circuit_indices(self) -> tuple[int, ...]:
        """Return technical Rk slots enabled by model and hydronic topology."""
        return tuple(
            index
            for index in range(1, 5)
            if self.control_circuit_role(index) is not ControlCircuitRole.UNUSED
        )

    @property
    def valve_control_circuit_indices(self) -> tuple[int, ...]:
        """Return physical valve slots enabled by model and hydronic topology."""
        topology = self.configuration_topology
        if topology is None:
            return tuple(index for index in self.control_circuit_indices if index <= 3)

        return tuple(
            index
            for index in topology.valve_control_circuit_indices
            if index <= len(self._control_circuits)
        )

    @property
    def room_heating_circuit_indices(self) -> tuple[int, ...]:
        """Return Rk1-Rk3 slots whose hydronic role is room heating."""
        return tuple(
            index
            for index in range(1, len(self._control_circuits) + 1)
            if self.control_circuit_role(index) is ControlCircuitRole.HEATING
        )

    def heating_circuit_uses_outdoor_sensor(self, index: int) -> bool | None:
        """Return whether one room-heating Rk uses weather compensation.

        Newer firmware has an independent COx -> F02 selector per Rk.
        On legacy firmware the outdoor sensor selection is used instead:
        AF1 is shared and the larger controllers can select AF2 for Rk2/Rk3.
        Unreadable selectors remain unknown unless another applicable
        selector conclusively establishes weather compensation.
        Non-heating circuit roles return ``False``.
        """
        if not 1 <= index <= len(self._control_circuits):
            raise ValueError(f"Rk{index} is not available on this controller")
        if self.control_circuit_role(index) is not ControlCircuitRole.HEATING:
            return False
        if (
            index > 1
            and self.firmware_reference is not None
            and self.firmware_reference < WEATHER_COMPENSATION_FIRMWARE
        ):
            if self.model in LEGACY_SHARED_AF1_MODELS:
                # Read the raw flag even if Rk1 is a precontrol circuit.
                return self.functions.heating_circuit_uses_outdoor_sensor(1)
            if self.model in LEGACY_AF2_MODELS:
                af1 = self.functions.heating_circuit_uses_outdoor_sensor(1)
                af2 = self.functions.heating_circuit_uses_outdoor_sensor(index)
                if af1 is True or af2 is True:
                    return True
                if af1 is False and af2 is False:
                    return False
                return None
        return self.functions.heating_circuit_uses_outdoor_sensor(index)

    def heating_circuit_uses_room_feedback(self, index: int) -> bool | None:
        """Return whether one room-heating Rk uses room feedback.

        COx -> F01 configures room-temperature feedback. The result never
        depends on the current RFx measurement, so a later sensor failure does
        not change the configured capability. Non-heating circuit roles return
        ``False`` because room feedback is not an effective circuit function.
        """
        if not 1 <= index <= len(self._control_circuits):
            raise ValueError(f"Rk{index} is not available on this controller")
        if self.control_circuit_role(index) is not ControlCircuitRole.HEATING:
            return False
        return self.functions.heating_circuit_uses_room_feedback(index)

    def trovis_5570_room_control_unit_available(self, index: int) -> bool:
        """Return whether this model/system offers CO7-F03/F04/F05 for Rk."""
        if not 1 <= index <= len(self._control_circuits):
            raise ValueError(f"Rk{index} is not available on this controller")
        if self.control_circuit_role(index) is not ControlCircuitRole.HEATING:
            return False

        definition = self.configuration_definition
        if definition is None or not definition.supports_model(
            self.model_definition.model
        ):
            return False
        if not definition.supports_trovis_5570_room_control_unit(
            self.model_definition.model,
            index,
        ):
            return False

        circuit = self._control_circuits[index - 1]
        return circuit.is_field_readable("trovis_5570_room_control_unit")

    def heating_circuit_uses_trovis_5570(self, index: int) -> bool | None:
        """Return whether a supported room-heating Rk uses TROVIS 5570."""
        if not 1 <= index <= len(self._control_circuits):
            raise ValueError(f"Rk{index} is not available on this controller")
        if not self.trovis_5570_room_control_unit_available(index):
            # Ignore dormant CO7-F03/F04/F05 values in hydronic systems where
            # the manufacturer does not offer the corresponding function.
            return False

        circuit = self._control_circuits[index - 1]
        return circuit.trovis_5570_room_control_unit

    def remote_input_role(self, index: int) -> RemoteInputRole | None:
        """Return the configured physical meaning of FG1, FG2 or FG3.

        A local 5244/5257 room unit uses FGx for the room-setpoint correction
        when COx -> F01 is active. If a TROVIS 5570 is used over the device
        bus, or room feedback is disabled, the local FGx input remains a free
        0..2000-ohm resistance remote input. Signal validity is deliberately
        not part of this configuration-only role decision.
        """
        if not 1 <= index <= 3:
            raise ValueError(f"FG{index} is not available")
        if index > len(self._control_circuits):
            return None

        if self.control_circuit_role(index) is not ControlCircuitRole.HEATING:
            return RemoteInputRole.RESISTANCE_REMOTE

        uses_bus_panel = self.heating_circuit_uses_trovis_5570(index)
        if uses_bus_panel is True:
            return RemoteInputRole.RESISTANCE_REMOTE
        if uses_bus_panel is None:
            return None

        room_feedback = self.heating_circuit_uses_room_feedback(index)
        if room_feedback is True:
            return RemoteInputRole.ROOM_UNIT_OFFSET
        if room_feedback is False:
            return RemoteInputRole.RESISTANCE_REMOTE
        return None

    def sensor_number_metadata(self, sensor_key: str) -> NumberMetadata:
        """Return role-aware numeric metadata for one global sensor key."""
        metadata = self.sensors.require_metadata_for(sensor_key)
        if metadata.number is None:
            raise TypeError(f"sensor {sensor_key!r} is not numeric")

        number = metadata.number
        if sensor_key not in {"fg1", "fg2", "fg3"}:
            return number

        role = self.remote_input_role(int(sensor_key[-1]))
        if role is RemoteInputRole.ROOM_UNIT_OFFSET:
            return replace(
                number,
                min_value=-5,
                max_value=5,
                step=0.1,
                digits=1,
                raw_min=-50,
                raw_max=50,
                unit="K",
            )
        if role is RemoteInputRole.RESISTANCE_REMOTE:
            return replace(
                number,
                min_value=0,
                max_value=2000,
                step=1,
                digits=0,
                raw_min=0,
                raw_max=2000,
                unit="Ω",
            )
        return number

    def sensor_value(self, sensor_key: str) -> float | int | None:
        """Return one global sensor value using its resolved semantic role."""
        value = getattr(self.sensors, sensor_key)
        if value is None or sensor_key not in {"fg1", "fg2", "fg3"}:
            return value

        role = self.remote_input_role(int(sensor_key[-1]))
        if role is RemoteInputRole.ROOM_UNIT_OFFSET:
            # The canonical register field already applies the documented
            # 0.1 scale, which is the correct representation for the local
            # room-panel correction in kelvin.
            return value
        if role is RemoteInputRole.RESISTANCE_REMOTE:
            # The same physical register is documented as a 0..2000-ohm
            # resistance input. Hardware testing shows that the register's
            # canonical 0.1-scaled value must therefore be converted back to
            # whole ohms for this semantic role.
            return value * 10
        return None

    def heating_circuit_uses_four_point_characteristic(
        self,
        index: int,
    ) -> bool | None:
        """Return whether one room-heating Rk uses a four-point curve."""
        if not 1 <= index <= len(self._control_circuits):
            raise ValueError(f"Rk{index} is not available on this controller")
        if self.control_circuit_role(index) is not ControlCircuitRole.HEATING:
            return False
        return self.functions.heating_circuit_uses_four_point_characteristic(index)

    def heating_circuit_operating_mode(
        self,
        index: int,
    ) -> HeatingCircuitControlMode | None:
        """Return the active setpoint-generation mode for one heating circuit.

        Disabled weather compensation selects fixed set point control.
        With weather compensation active, COx -> F11 selects the
        four-point characteristic; an unavailable F11 selector retains the
        established gradient-characteristic fallback.
        """
        if self.control_circuit_role(index) is not ControlCircuitRole.HEATING:
            return None

        uses_outdoor_sensor = self.heating_circuit_uses_outdoor_sensor(index)
        if uses_outdoor_sensor is None:
            return None
        if not uses_outdoor_sensor:
            return HeatingCircuitControlMode.FIXED_SETPOINT
        if self.heating_circuit_uses_four_point_characteristic(index) is True:
            return HeatingCircuitControlMode.FOUR_POINT
        return HeatingCircuitControlMode.HEATING_CURVE

    def heating_circuit_optimization_available(self, index: int) -> bool:
        """Return whether optimization is available for one heating circuit.

        The documented base requirements are room-temperature feedback
        (COx -> F01) and weather-compensated control. Optional fast-heat-up
        blockers are intentionally not modeled yet because their Modbus
        addresses are not sufficiently verified.
        """
        if not 1 <= index <= len(self._control_circuits):
            raise ValueError(f"Rk{index} is not available on this controller")

        if self.control_circuit_role(index) is not ControlCircuitRole.HEATING:
            return False

        return self.heating_circuit_uses_room_feedback(
            index
        ) is True and self._heating_circuit_room_function_uses_weather(index)

    def heating_circuit_adaptation_available(self, index: int) -> bool:
        """Return whether adaptation is available for one heating circuit.

        Adaptation requires room-temperature feedback and weather-compensated
        control and is only available with the gradient characteristic, i.e.
        when COx -> F11 is disabled.
        """
        if not 1 <= index <= len(self._control_circuits):
            raise ValueError(f"Rk{index} is not available on this controller")

        if self.control_circuit_role(index) is not ControlCircuitRole.HEATING:
            return False

        return (
            self.heating_circuit_uses_room_feedback(index) is True
            and self._heating_circuit_room_function_uses_weather(index)
            and self.heating_circuit_uses_four_point_characteristic(index) is False
        )

    def _heating_circuit_room_function_uses_weather(self, index: int) -> bool:
        """Return the effective weather prerequisite for F07/F08 of this Rk."""
        return self.heating_circuit_uses_outdoor_sensor(index) is True

    @property
    def has_rk4(self) -> bool:
        """Return whether Rk4/WW is present or retained as safe fallback."""
        return self.control_circuit_role(4) is ControlCircuitRole.DOMESTIC_HOT_WATER

    def control_parameters_available(self, index: int) -> bool:
        """Return whether the COx-F12 control-parameter block applies to Rk."""
        if not 1 <= index <= 4:
            raise ValueError("control circuit index must be in range 1..4")
        definition = self.configuration_definition
        if definition is None or not definition.supports_model(
            self.model_definition.model
        ):
            return False
        if not definition.supports_control_parameters(
            self.model_definition.model,
            index,
        ):
            return False

        if index <= 3:
            if index > len(self._control_circuits):
                return False
            component = self._control_circuits[index - 1]
        else:
            if not self.has_rk4:
                return False
            component = self.rk4

        return component.is_field_readable(
            "three_point_control_enabled"
        ) and component.is_field_readable("control_parameter_kp")

    def two_point_control_parameters_available(self, index: int) -> bool:
        """Return whether the F12=0 parameter set applies to technical Rk."""
        if not self.control_parameters_available(index):
            return False
        definition = self.configuration_definition
        assert definition is not None
        return definition.supports_two_point_control_parameters(
            self.model_definition.model,
            index,
        )

    @property
    def intermediate_heating_available(self) -> bool:
        """Return whether CO4-F07 is available for this model/system pair."""
        definition = self.configuration_definition
        if (
            definition is None
            or not definition.supports_model(self.model_definition.model)
            or not self.has_rk4
        ):
            return False
        if not definition.supports_intermediate_heating(self.model_definition.model):
            return False
        return self.rk4.is_field_readable("intermediate_heating_function_enabled")

    @property
    def has_buffer_tank_circuit(self) -> bool:
        """Return whether Rk1 is assigned the buffer-tank circuit role."""
        return self.control_circuit_role(1) is ControlCircuitRole.BUFFER_TANK

    @property
    def has_buffer_tank_charging_parameters(self) -> bool:
        """Return whether PA1 P16-P19 apply to this model/system pair."""
        definition = self.configuration_definition
        if definition is None or not self.has_buffer_tank_circuit:
            return False
        return definition.supports_buffer_tank_charging_parameters(
            self.model_definition.model
        )

    @property
    def has_solar(self) -> bool:
        """Return whether the selected hydronic system contains a solar circuit."""
        topology = self.configuration_topology
        return topology.solar if topology is not None else False

    @property
    def components(self) -> tuple[Component, ...]:
        """Return every actively polled subsystem."""
        return (
            self.info,
            self.controller,
            self.clock,
            self.functions,
            self.parameters,
            self.sensors,
            *self.control_circuits,
            self.rk4,
            self.buffer_tank,
            self.solar,
            *self.heat_meters,
        )

    @property
    def sensor_variant_resolution(self) -> SensorVariantResolution:
        """Return the current configuration-only sensor-variant diagnosis."""
        return resolve_sensor_variants(
            self.model_definition,
            self.functions,
            self.parameters,
            self.configuration_definition,
        )

    @property
    def canonical_sensor_keys(self) -> frozenset[str]:
        """Return model-supported sensor keys with an unambiguous role.

        Fixed sensors and conclusively resolved variants are included.
        Inactive and unresolved variants are excluded without guessing from
        their values.
        """
        return frozenset(self.sensor_variant_resolution.canonical_sensor_keys)

    @property
    def available_sensor_keys(self) -> frozenset[str]:
        """Return detected sensors that are safe to expose as normal entities."""
        resolution = self.sensor_variant_resolution

        unresolved_single_role_keys = frozenset(
            result.variant_sensor_keys[0]
            for result in resolution.variants
            if result.status is SensorVariantStatus.UNRESOLVED
            and len(result.variant_sensor_keys) == 1
        )

        return self.detected_sensors & (
            frozenset(resolution.canonical_sensor_keys) | unresolved_single_role_keys
        )

    @property
    def unassigned_sensor_readings(self) -> tuple[UnassignedSensorReading, ...]:
        """Expose detected measurements without assigning an unverified role."""
        readings = []
        for result in self.sensor_variant_resolution.variants:
            keys = result.variant_sensor_keys
            if len(keys) == 1 or result.status is SensorVariantStatus.INACTIVE:
                continue
            if result.selected_sensor_key in self.detected_sensors:
                continue
            by_register: dict[int, list[str]] = {}
            candidates = (
                result.candidate_sensor_keys
                if result.status is SensorVariantStatus.UNRESOLVED
                else keys
            )
            detected = tuple(
                key
                for key in keys
                if key in self.detected_sensors and self.sensors.is_field_readable(key)
            )
            # If none of the remaining candidates was detected, the actual
            # measurements contradict the selectors; retain them neutrally.
            fields_to_show = (
                tuple(key for key in candidates if key in detected) or detected
            )
            for key in fields_to_show:
                metadata = self.sensors.require_metadata_for(key)
                if metadata.maker_reference is not None:
                    by_register.setdefault(metadata.maker_reference, []).append(key)
            if set(keys) == {"vf2", "vf3", "vf4"}:
                label = "VF?"
            elif {"sf2", "rf2"} <= set(keys):
                label = "SF/RF?"
            else:
                labels = {
                    "analog_input_voltage": "AE",
                    "analog_input_current": "AE",
                    "pulse_rate": "IMP",
                }
                label = (
                    "/".join(
                        dict.fromkeys(labels.get(key, key.upper()) for key in keys)
                    )
                    + "?"
                )
            for register, fields in by_register.items():
                # AE/FG and voltage/current may be aliases of the same word.
                # Only a temperature-only register has an unambiguous unit.
                unit = (
                    "°C"
                    if all(
                        self.sensors.require_metadata_for(key).number is not None
                        and self.sensors.require_metadata_for(key).number.unit == "°C"
                        for key in fields
                    )
                    else None
                )
                readings.append(
                    UnassignedSensorReading(
                        fields[0], register, label, candidates, unit
                    )
                )
        return tuple(readings)

    def unassigned_sensor_value(
        self, reading: UnassignedSensorReading
    ) -> float | int | None:
        """Return a cached temperature or the uninterpreted register word."""
        if not self.sensors.is_field_readable(reading.field):
            return None
        value = getattr(self.sensors, reading.field)
        if value is None or reading.unit is not None:
            return value
        descriptor = type(self.sensors).declared_fields[reading.field]
        if descriptor.count != 1 or descriptor.scale_register is not None:
            return None
        # The existing one-word numeric sensor codecs are reversible. Do
        # not perform another Modbus read, or assign a speculative unit.
        words = descriptor.encode(value)
        if len(words) == 1 and descriptor.decode(words) == value:
            return words[0]
        return None

    @property
    def unresolved_detected_sensor_keys(self) -> frozenset[str]:
        """Return detected views without a confirmed logical role."""
        return self.detected_sensors & frozenset(
            self.sensor_variant_resolution.unresolved_sensor_keys
        )

    @property
    def inactive_detected_sensor_keys(self) -> frozenset[str]:
        """Return detected views whose input is configured for non-sensor use."""
        return self.detected_sensors & frozenset(
            self.sensor_variant_resolution.inactive_sensor_keys
        )

    @property
    def system_activity(self) -> SystemActivity | None:
        """Return combined heating and WW system activity from pump states."""
        heating_states = tuple(
            circuit.pump_running for circuit in self.control_circuits
        )
        ww_state = self.rk4.storage_tank_charging_pump_running

        if all(state is None for state in (*heating_states, ww_state)):
            return None

        heating = any(state is True for state in heating_states)
        ww_active = ww_state is True
        if heating and ww_active:
            return SystemActivity.HEATING_AND_DOMESTIC_HOT_WATER
        if heating:
            return SystemActivity.HEATING
        if ww_active:
            return SystemActivity.DOMESTIC_HOT_WATER
        return SystemActivity.IDLE

    @property
    def any_operating_mode_glt_active(self) -> bool | None:
        """Return whether any present circuit is under GLT mode control.

        ``False`` means every known operating-mode ownership bit is AUTARK. If
        no circuit is known to be under GLT control but at least one present
        ownership bit is unavailable, return ``None`` rather than reporting a
        false all-AUTARK state.
        """
        states: list[bool | None] = []
        for index in self.control_circuit_indices:
            if index <= 3:
                state = self._control_circuits[index - 1].mode_control_autonomous
            else:
                state = self.rk4.mode_control_autonomous
            states.append(state)

        if any(state is False for state in states):
            return True
        if states and all(state is True for state in states):
            return False
        return None

    @property
    def system_overall_status(self) -> SystemOverallStatus | None:
        """Return the actuator-state bit mask for the configured hydronic system."""
        status = SystemOverallStatus.NONE
        known_state = False

        valve_flags = (
            SystemOverallStatus.RK1_VALVE_OPEN,
            SystemOverallStatus.RK2_VALVE_OPEN,
            SystemOverallStatus.RK3_VALVE_OPEN,
        )
        pump_flags = (
            SystemOverallStatus.UP1_RUNNING,
            SystemOverallStatus.UP2_RUNNING,
            SystemOverallStatus.UP3_RUNNING,
        )

        for index in self.valve_control_circuit_indices:
            valve_setpoint = self._control_circuits[index - 1].valve_setpoint
            if valve_setpoint is not None:
                known_state = True
                if valve_setpoint != 0:
                    status |= valve_flags[index - 1]

        for index in self.control_circuit_indices:
            if index > 3:
                continue

            pump_running = self._control_circuits[index - 1].pump_running
            if pump_running is not None:
                known_state = True
                if pump_running is True:
                    status |= pump_flags[index - 1]

        if self.has_rk4:
            slp_running = self.rk4.storage_tank_charging_pump_running
            zp_running = self.rk4.circulation_pump_running

            if slp_running is not None:
                known_state = True
                if slp_running is True:
                    status |= SystemOverallStatus.SLP_RUNNING

            if zp_running is not None:
                known_state = True
                if zp_running is True:
                    status |= SystemOverallStatus.ZP_RUNNING

        return status if known_state else None

    @property
    def writing_enabled(self) -> bool:
        """Whether writing is enabled by the integration safety switch."""
        return self._writing_enabled

    def _operating_mode_state_snapshot(self) -> dict[int, tuple[object, object]]:
        """Return cached effective-mode and ownership state for present Rk slots."""
        snapshot: dict[int, tuple[object, object]] = {}
        for index in self.control_circuit_indices:
            component = self._control_circuits[index - 1] if index <= 3 else self.rk4
            snapshot[index] = (
                component.active_mode,
                component.mode_control_autonomous,
            )
        return snapshot

    @staticmethod
    def _operating_mode_ownership_label(value: object) -> str:
        """Return one readable ownership label for diagnostic logging."""
        if value is True:
            return "AUTARK"
        if value is False:
            return "GLT"
        return "unknown"

    async def async_update(self) -> None:
        """Refresh all active subsystems in pooled Modbus reads."""
        before = self._operating_mode_state_snapshot()
        await self._group.async_update()
        after = self._operating_mode_state_snapshot()

        # Keep operating-mode transitions visible at INFO while the settling
        # behaviour is being characterized. This also catches changes made at
        # the controller or by another Modbus client, not only HA-originated
        # writes. Once the behaviour is fully understood, these can move to
        # DEBUG together with the targeted write logs in data_model.py.
        for index, (active_after, ownership_after) in after.items():
            active_before, ownership_before = before.get(index, (None, None))
            if (active_before, ownership_before) == (None, None):
                continue
            if (active_before, ownership_before) == (
                active_after,
                ownership_after,
            ):
                continue

            _LOGGER.info(
                "Rk%d operating-mode state changed during full read: "
                "active=%s -> %s; ownership=%s -> %s",
                index,
                getattr(active_before, "name", active_before),
                getattr(active_after, "name", active_after),
                self._operating_mode_ownership_label(ownership_before),
                self._operating_mode_ownership_label(ownership_after),
            )

    async def async_read_writing_enabled(self) -> bool:
        """Read the current write-enabled state directly from the controller."""
        return await async_read_writing_enabled(self._unit)

    async def async_enable_writing(
        self,
        access_code: int = DEFAULT_WRITE_ACCESS_CODE,
    ) -> None:
        """Enable TROVIS writing globally."""
        await async_enable_writing(self._unit, access_code)
        self._writing_enabled = True

    async def async_disable_writing(self) -> None:
        """Disable TROVIS writing globally."""
        try:
            await async_disable_writing(self._unit)
        finally:
            self._writing_enabled = False
