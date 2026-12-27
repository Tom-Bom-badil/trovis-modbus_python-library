"""Device identity: the controller's model, versions and serial number.

Exposes the fields Home Assistant's ``DeviceInfo`` wants (manufacturer, model,
sw_version, hw_version, serial_number) directly on the component.
"""

from __future__ import annotations

from modbus_connection import ModbusError

from .addresses import register_address
from .data_model import WRITE_ACCESS_REGISTER, TrovisComponent, gauge, integer
from .exceptions import TrovisValueValidationError


class DeviceInformation(TrovisComponent):
    """Controller identity and firmware/hardware versions."""

    _model_raw = integer(40001, signed=False)
    system_code = gauge(40002, 0.1, signed=False)
    _firmware_raw = gauge(40003, 0.01, signed=False)
    _hardware_raw = integer(40004, signed=False)
    _serial_raw = integer(40006, signed=False)

    @property
    def manufacturer(self) -> str:
        """Controller manufacturer."""
        return "SAMSON"

    @property
    def model_code(self) -> int | None:
        """Reported controller model code from HR40001."""
        return self._model_raw

    @property
    def model(self) -> str:
        """Model name, e.g. 'TROVIS 5579'."""
        value = self.model_code
        return f"TROVIS {value}" if value else "TROVIS 557x"

    @property
    def firmware_version(self) -> str | None:
        """Firmware version, e.g. '3.05'."""
        value = self._firmware_raw
        return f"{value:.2f}" if value is not None else None

    @property
    def hardware_version(self) -> str | None:
        """Hardware version."""
        value = self._hardware_raw
        return f"{value:.2f}" if value is not None else None

    @property
    def serial_number(self) -> str | None:
        """Internal controller ID / serial number."""
        value = self._serial_raw
        return str(value) if value is not None else None

    async def async_verify_parameter_profile(
        self, excluded_registers: frozenset[int]
    ) -> None:
        """Check HR40001..40003 against the last poll without changing its cache."""
        start = register_address(40001)
        if (
            self.model_code is None
            or self.system_code is None
            or self._firmware_raw is None
            or not excluded_registers.isdisjoint(range(start, start + 3))
            or register_address(WRITE_ACCESS_REGISTER) in excluded_registers
        ):
            raise TrovisValueValidationError("TROVIS parameter checks unavailable")
        expected = (
            self.model_code,
            round(self.system_code * 10),
            round(self._firmware_raw * 100),
        )
        try:
            words = await self._unit.read_holding_registers(start, 3)
        except (ModbusError, OSError) as err:
            # A precondition timeout must never trigger payload verification/retry.
            raise TrovisValueValidationError("Cannot confirm TROVIS profile") from err
        if (
            not isinstance(words, (list, tuple))
            or any(type(word) is not int for word in words)
            or tuple(words) != expected
        ):
            raise TrovisValueValidationError(
                "TROVIS model, system code or firmware changed or unavailable"
            )
