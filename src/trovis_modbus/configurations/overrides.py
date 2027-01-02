"""Verified firmware/model deviations from standard TROVIS field definitions.

Only put actual override definitions in this file.  Field cloning, metadata,
validation, address-span handling and installation live in ``data_model.py``.
An override ``None`` removes a field without declaring its physical address
unreadable; ``OverrideAction.EXCLUDE_COIL`` removes a coil and excludes its
address from polling unless an active field still needs it. A dictionary adjusts
named properties; a complete descriptor replaces or adds a field. Factory
arguments use SAMSON
one-based HR/CL references, while partial address overrides use zero-based PDU
addresses (the same convention as the framework's field descriptors).

Examples for usage:

    if firmware >= 300:
        overrides["controller.some_old_field"] = None    # for removed items

    if model == 5573 and firmware >= 248:                # for changed items
        overrides["rk*.valve_setpoint"] = {
            "min_value": 10,
            "max_value": 20,
        }

    if model in (5573, 5578) and firmware <= 220:        # for additional items
        overrides["controller.new_feature"] = gauge(
            40199,
            0.1,
            writable=True,
            min_value=0,
            max_value=100,
            digits=1,
        )

Note: Major changes seem to have happened at least in the steps 2.48 -> 2.52 and
2.63 (EOL-Version) -> 3.00.

"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from ..data_model import OverrideAction, coil
from .address_ranges import control_circuit_count
from .settings import LEGACY_SHARED_AF1_MODELS, WEATHER_COMPENSATION_FIRMWARE


def get_overrides(model: int, firmware: int | None) -> Mapping[str, Any]:
    """Return documented overrides keyed by ``component.field`` or ``rk*.field``.

    ``firmware`` is the integer hundredths value read from HR40003, or None
    when unknown. Model-only rules also apply when firmware is unknown.
    """
    overrides: dict[str, Any] = {}

    # === start override definition ====================================

    # 5573 / 5573-1: one common manual-mode flag instead of per-circuit
    # flags. The shared CL5 remains readable via the controller field below;
    # the other nominal manual-mode addresses are excluded by the read planner.
    if model in (5573, 55731):
        overrides["rk*.manual_active"] = OverrideAction.EXCLUDE_COIL
        overrides["rk4.manual_active"] = OverrideAction.EXCLUDE_COIL
        overrides["controller.manual_active"] = coil(
            5,
            maker_key="Status_Hand",
            maker_category="ALG-BTR",
            description="Status Handbetrieb",
        )

    # From the 2.48 -> 2.51 transition, COx-F02 denotes weather
    # compensation, independently of the physical AF1/AF2 selection.
    # SAMSON's layout divides the firmware branches at 250; the 5573 2.54
    # and 5578 2.62 coil lists document CL2102/2202(/2302).
    if firmware is not None:
        if firmware >= WEATHER_COMPENSATION_FIRMWARE:
            for index in range(1, control_circuit_count(model) + 1):
                cl_number = 2002 + 100 * index
                maker_key = "FB02_AF1_Rk1" if index == 1 else f"FB02_AF_Rk{index}"
                overrides[
                    f"functions.heating_circuit_{index}_outdoor_sensor_enabled"
                ] = coil(
                    cl_number,
                    writable=False,
                    false_key="inactive",
                    true_key="active",
                    false_label="Inactive",
                    true_label="Active",
                    maker_key=maker_key,
                    maker_category="CON-AT",
                    description=f"Weather compensation for Rk{index} enabled",
                )
        elif model in LEGACY_SHARED_AF1_MODELS:
            # There is no independent legacy AF2 selector on the 5573 family.
            overrides["functions.heating_circuit_2_outdoor_sensor_enabled"] = None

    # 2.51+: Outdoor temperature adaptation delay (CO5-F05/F06, HR40118)
    # Range 0.2..6.0 K/h, resolution 0.1 K/h.
    # Old / until 2.48:  Range 1..6 K/h, resolution 1 K/h.
    if firmware is not None and firmware >= 251:
        overrides["controller.outdoor_temperature_delay"] = {
            "min_value": 0.2,
            "step": 0.1,
            "digits": 1,
            "raw_min": 2,
        }

    # === end override definitions =====================================

    return overrides
