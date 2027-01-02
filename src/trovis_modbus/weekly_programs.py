"""Controller-local weekly time programs outside the polling plan."""

from __future__ import annotations

from itertools import batched
from typing import TYPE_CHECKING, NamedTuple

from .addresses import register_address
from .exceptions import TrovisValueValidationError

if TYPE_CHECKING:
    from modbus_connection import ModbusUnit

    from .trovis import Trovis557x

_DAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
_DAY_WORDS = 6
_WEEK_WORDS = len(_DAYS) * _DAY_WORDS
_BLOCK_WORDS = 14  # Three equal FC03 requests, each under 16 words.


class WeeklyProgram(NamedTuple):
    """Scheduled weekly hours and controller-local HH:MM-HH:MM windows by day."""

    hours: float
    days: dict[str, list[str]]


def supports_weekly_programs(firmware: object) -> bool:
    """Standard FC03 access requires a firmware version newer than 1.85."""
    return isinstance(firmware, int) and firmware > 185


def weekly_program_addresses(device: Trovis557x) -> dict[str, int]:
    """Resolve complete, non-excluded programs on a known controller topology."""
    firmware = device.firmware_reference
    if firmware is None or not supports_weekly_programs(firmware):
        return {}
    # A standalone system-code read leaves these fields unset. Once observed,
    # the reported model and firmware must agree with the startup identity.
    if device.info.model_code not in (None, device.model) or (
        device.info.firmware_version not in (None, f"{firmware / 100:.2f}")
    ):
        return {}
    topology = device.configuration_topology
    if topology is None or device.configuration_supported_by_model is not True:
        return {}

    # Preserve the physical slot when another circuit handles pre-control or DHW.
    starts = {
        f"rk{index}": register_address(43000 + (index - 1) * _WEEK_WORDS)
        for index in device.room_heating_circuit_indices
    }
    if device.has_rk4:
        starts["dhw"] = register_address(43126)
    if topology.circulation:
        starts["zp"] = register_address(43168)
    return {
        key: start
        for key, start in starts.items()
        if device.excluded_registers.isdisjoint(range(start, start + _WEEK_WORDS))
    }


def _clock(slot: int) -> str:
    return f"{slot // 4:02}:{slot % 4 * 15:02}"


_SLOTS = {_clock(slot): slot for slot in range(97)}


def encode_day(day: str, windows: list[str]) -> tuple[int, list[int]]:
    """Validate a canonical day and return its word offset and six FC16 words."""
    if not isinstance(day, str) or day not in _DAYS:
        raise TrovisValueValidationError("Expected a lowercase weekday name")
    if not isinstance(windows, list) or len(windows) > 3:
        raise TrovisValueValidationError("Expected a list of up to three windows")
    bits = 0
    previous_end = -1
    for window in windows:
        if not isinstance(window, str):
            raise TrovisValueValidationError("Expected HH:MM-HH:MM windows")
        left, _, right = window.partition("-")
        start, end = _SLOTS.get(left, -1), _SLOTS.get(right, -1)
        if not previous_end < start < end:
            raise TrovisValueValidationError(
                "Use ordered HH:MM-HH:MM windows on quarter hours with gaps"
            )
        bits |= (1 << end) - (1 << start)
        previous_end = end
    return _DAYS.index(day) * _DAY_WORDS, [
        (bits >> (16 * i)) & 0xFFFF for i in range(_DAY_WORDS)
    ]


def _windows(block: tuple[int, ...]) -> list[str]:
    """Decode six words, with the earliest quarter-hour in the least significant bit."""
    bits = sum(word << (16 * i) for i, word in enumerate(block))
    windows = []
    start = None
    for slot in range(97):  # An extra zero closes the last window at 24:00.
        if bits & (1 << slot):
            if start is None:
                start = slot
        elif start is not None:
            windows.append(f"{_clock(start)}-{_clock(slot)}")
            start = None
    return windows


async def async_read_program(unit: ModbusUnit, start: int) -> WeeklyProgram:
    """Read one week. Reject bad blocks before issuing the next request."""
    words: list[int] = []
    for offset in range(0, _WEEK_WORDS, _BLOCK_WORDS):
        block = await unit.read_holding_registers(start + offset, _BLOCK_WORDS)
        if (
            not isinstance(block, (list, tuple))
            or len(block) != _BLOCK_WORDS
            or any(type(word) is not int or not 0 <= word <= 0xFFFF for word in block)
        ):
            raise ValueError("Invalid weekly program register block")
        words.extend(block)
    days = {
        day: _windows(group)
        for day, group in zip(_DAYS, batched(words, _DAY_WORDS), strict=True)
    }
    return WeeklyProgram(sum(word.bit_count() for word in words) / 4, days)
