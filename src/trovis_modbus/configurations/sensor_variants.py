"""Resolve documented TROVIS sensor variants from controller configuration."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING

from ..enums import ControllerModel
from .trovis_models import ModelDefinition, SensorVariant

if TYPE_CHECKING:
    from .hydronic_systems import ConfigurationDefinition
    from .settings import Functions, Parameters


class SensorVariantStatus(StrEnum):
    """Outcome of resolving one configurable logical sensor variant."""

    RESOLVED = "resolved"
    INACTIVE = "inactive"
    UNRESOLVED = "unresolved"
    INCONSISTENT = "inconsistent"


EvidenceValue = bool | int | None
Evidence = tuple[tuple[str, EvidenceValue], ...]


@dataclass(frozen=True, slots=True)
class ResolvedSensorVariant:
    """Diagnostic resolution result for one model-defined sensor variant."""

    variant_sensor_keys: tuple[str, ...]
    status: SensorVariantStatus
    selected_sensor_key: str | None
    candidate_sensor_keys: tuple[str, ...]
    reason: str
    evidence: Evidence = ()

    def __post_init__(self) -> None:
        variant_keys = set(self.variant_sensor_keys)
        if not self.variant_sensor_keys:
            raise ValueError("variant_sensor_keys must not be empty")
        if self.selected_sensor_key is not None:
            if self.status is not SensorVariantStatus.RESOLVED:
                raise ValueError("only a resolved variant may select a sensor key")
            if self.selected_sensor_key not in variant_keys:
                raise ValueError("selected sensor key must belong to the variant")
        if not set(self.candidate_sensor_keys) <= variant_keys:
            raise ValueError("candidate sensor keys must belong to the variant")

    @property
    def is_resolved(self) -> bool:
        """Return whether one canonical logical sensor was selected."""
        return self.status is SensorVariantStatus.RESOLVED


@dataclass(frozen=True, slots=True)
class UnassignedSensorReading:
    """A detected register whose logical sensor role is not established."""

    field: str
    maker_reference: int
    label: str
    candidate_sensor_keys: tuple[str, ...]
    unit: str | None


@dataclass(frozen=True, slots=True)
class SensorVariantResolution:
    """Configuration-only sensor-variant result for one controller model."""

    model: ControllerModel
    sensor_keys: tuple[str, ...]
    fixed_sensor_keys: tuple[str, ...]
    variants: tuple[ResolvedSensorVariant, ...]

    @property
    def selected_sensor_keys(self) -> tuple[str, ...]:
        """Return canonical sensor keys selected from resolved variants."""
        selected = {
            result.selected_sensor_key
            for result in self.variants
            if result.selected_sensor_key is not None
        }
        return tuple(key for key in self.sensor_keys if key in selected)

    @property
    def configured_sensor_keys(self) -> tuple[str, ...]:
        """Return fixed plus conclusively selected logical sensor keys.

        Ambiguous multi-role variants are deliberately omitted. Their
        measurements may be exposed separately without assigning a role;
        they must not be used in role-specific calculations.
        """
        configured = set(self.fixed_sensor_keys) | set(self.selected_sensor_keys)
        return tuple(key for key in self.sensor_keys if key in configured)

    @property
    def canonical_sensor_keys(self) -> tuple[str, ...]:
        """Return the unambiguous logical sensor keys for normal consumers."""
        return self.configured_sensor_keys

    @property
    def inactive_sensor_keys(self) -> tuple[str, ...]:
        """Return variant keys conclusively configured for non-sensor mode."""
        inactive = {
            key
            for result in self.variants
            if result.status is SensorVariantStatus.INACTIVE
            for key in result.variant_sensor_keys
        }
        return tuple(key for key in self.sensor_keys if key in inactive)

    @property
    def unresolved_sensor_keys(self) -> tuple[str, ...]:
        """Return keys whose canonical logical role is not yet known."""
        unresolved = {
            key
            for result in self.variants
            if result.status
            in (SensorVariantStatus.UNRESOLVED, SensorVariantStatus.INCONSISTENT)
            for key in result.candidate_sensor_keys
        }
        return tuple(key for key in self.sensor_keys if key in unresolved)

    @property
    def has_unresolved_variants(self) -> bool:
        """Return whether at least one variant still needs more evidence."""
        return any(
            result.status
            in (SensorVariantStatus.UNRESOLVED, SensorVariantStatus.INCONSISTENT)
            for result in self.variants
        )

    def result_for(self, sensor_key: str) -> ResolvedSensorVariant | None:
        """Return the variant result containing ``sensor_key``."""
        return next(
            (
                result
                for result in self.variants
                if sensor_key in result.variant_sensor_keys
            ),
            None,
        )


# Common CO8 input assignments. Availability still comes from each model's
# coil ranges; a missing selector simply leaves the variant unresolved.
_COMMON_SENSOR_INPUTS = {
    "sf2": 4,
    "rf2": 6,
    "vf2": 9,
    "vf3": 10,
    "vf4": 11,
    "fg1": 15,
    "fg2": 16,
}

# TROVIS 5573 and 5573-1 share the same logical role selectors.
_TROVIS_5573_MODELS = {
    ControllerModel.TROVIS_5573,
    ControllerModel.TROVIS_5573_1,
}

# The smaller 5573/5573-1/5575 family exposes FG1/FG2 through CL801/CL802.
_SMALL_TWO_CIRCUIT_MODELS = _TROVIS_5573_MODELS | {
    ControllerModel.TROVIS_5575,
}

# Multi-role inputs for which CO8 can at least distinguish sensor from binary
# mode. CO8 alone does not choose one logical role from these groups.
_MULTI_ROLE_INPUTS = {
    frozenset(("sf2", "rf2", "analog_input_voltage", "pulse_rate")): 3,
    frozenset(("sf3", "analog_input_voltage", "pulse_rate")): 17,
    frozenset(("sf3", "fg3", "pulse_rate")): 17,
    frozenset(("ae1", "fg1")): 15,
    frozenset(("ae2", "fg2")): 16,
    frozenset(("ae3", "fg3", "sf3", "pulse_rate")): 17,
    frozenset(
        (
            "sf3",
            "fg3",
            "analog_input_voltage",
            "analog_input_current",
            "pulse_rate",
        )
    ): 17,
}


def _input_number_for(
    model: ControllerModel,
    variant: SensorVariant,
) -> int | None:
    """Return a verified CO8 input number for one variant, when known."""
    if len(variant.sensor_keys) > 1:
        return _MULTI_ROLE_INPUTS.get(frozenset(variant.sensor_keys))

    sensor_key = variant.sensor_keys[0]
    if model in _SMALL_TWO_CIRCUIT_MODELS and sensor_key in {"fg1", "fg2"}:
        return 1 if sensor_key == "fg1" else 2
    return _COMMON_SENSOR_INPUTS.get(sensor_key)


def _input_mode(
    functions: Functions,
    input_number: int,
) -> tuple[bool | None, Evidence]:
    """Return one CO8 input mode and its diagnostic evidence."""
    field_name = f"input_{input_number:02d}_is_binary"
    try:
        value = functions.input_is_binary(input_number)
    except KeyError:
        value = None
    return value, ((field_name, value),)


def _resolved_by_selector(
    variant: SensorVariant,
    selected_sensor_key: str,
    reason: str,
    evidence: Evidence,
) -> ResolvedSensorVariant:
    """Build a resolved result selected by documented function coils."""
    return ResolvedSensorVariant(
        variant_sensor_keys=variant.sensor_keys,
        status=SensorVariantStatus.RESOLVED,
        selected_sensor_key=selected_sensor_key,
        candidate_sensor_keys=(selected_sensor_key,),
        reason=reason,
        evidence=evidence,
    )


# Model-specific roles shown in the hydraulic diagrams of EB 5573/5573-1
# (3.09) and EB 5575 (2.6x). These are positive role hints, NOT a whitelist
# of connected sensors. Systems absent from these sets remain ambiguous.
_VF2_SYSTEMS = {19, 30, 40, 41, 45, 100, 111, 112, 116, 119, 161, 162, 164, 166}
_VF4_SYSTEMS = {11, 12, 16, 22}
_RF2_SYSTEMS = {30, 40, 41, 45, 100, 161}
_SF2_SYSTEMS = {12, 16, 22, 112, 116, 160, 161, 162, 163, 164, 166}
_SF2_SELECTOR_SYSTEMS = {11, 12, 15, 16, 20, 21, 22, 41, 45, 111, 112, 115}
_SF3_SYSTEMS = {
    13,
    14,
    17,
    18,
    23,
    24,
    33,
    34,
    43,
    103,
    113,
    114,
    141,
    142,
    143,
    163,
    164,
    166,
}


def _resolve_small_model_variant(
    model: ControllerModel,
    variant: SensorVariant,
    functions: Functions,
    system: int | None,
) -> ResolvedSensorVariant | None:
    """Use the selected Anlage and only selectors documented for it."""
    if model not in _SMALL_TWO_CIRCUIT_MODELS:
        return None

    keys = set(variant.sensor_keys)
    evidence: Evidence = (("system_code", system),)
    roles: set[str] = set()
    explicit: set[str] = set()
    if {"sf2", "rf2"} <= keys:
        sf2 = getattr(functions, "storage_sensor_2_enabled", None)
        rf2 = getattr(functions, "heating_circuit_2_room_sensor_enabled", None)
        evidence += (
            ("storage_sensor_2_enabled", sf2),
            ("heating_circuit_2_room_sensor_enabled", rf2),
        )
        sf2_systems = _SF2_SYSTEMS
        rf2_systems = _RF2_SYSTEMS
        sf2_selector_systems = _SF2_SELECTOR_SYSTEMS
        if model == ControllerModel.TROVIS_5575:
            sf2_systems = sf2_systems | {13, 23, 31, 32, 45}
            rf2_systems = {30, 31, 32, 40, 41, 45, 100, 101}
            sf2_selector_systems = sf2_selector_systems | {31, 32, 101}
        elif model == ControllerModel.TROVIS_5573_1:
            sf2_systems = sf2_systems | {13, 111}
        if system in sf2_systems:
            roles.add("sf2")
        if system in rf2_systems:
            roles.add("rf2")
            if rf2 is True:
                explicit.add("rf2")
        if system in sf2_selector_systems and sf2 is True:
            explicit.add("sf2")
    elif keys == {"vf2", "vf3", "vf4"}:
        vf2 = getattr(functions, "flow_sensor_2_enabled", None)
        vf4 = getattr(functions, "flow_sensor_4_enabled", None)
        evidence += (("flow_sensor_2_enabled", vf2), ("flow_sensor_4_enabled", vf4))
        vf2_systems = _VF2_SYSTEMS
        vf3_systems = {23}
        vf4_selector_systems = _VF4_SYSTEMS
        if model == ControllerModel.TROVIS_5575:
            vf2_systems = vf2_systems | {31, 32, 101, 105}
            vf3_systems = vf3_systems | {13}
        else:
            vf4_selector_systems = vf4_selector_systems | {19, 111, 112, 116, 119}
        if system in vf2_systems:
            roles.add("vf2")
        if system in vf3_systems:
            roles.add("vf3")
        if system in _VF4_SYSTEMS:
            roles.add("vf4")
        # CL907 applies to Anlage 2.x; a false or unreadable value is
        # not evidence for VF3 on other systems.
        if system is not None and 20 <= system <= 29 and vf2 is True:
            explicit.add("vf2")
        if system in vf4_selector_systems and vf4 is True:
            explicit.add("vf4")
    else:
        return None

    # Explicit, applicable selectors may disambiguate diagram alternatives.
    # Contradictory evidence is not silently resolved by arbitrary priority.
    if len(explicit) == 1 and (not roles or explicit <= roles):
        selected = next(iter(explicit))
    elif not explicit and len(roles) == 1:
        selected = next(iter(roles))
    else:
        return ResolvedSensorVariant(
            variant_sensor_keys=variant.sensor_keys,
            status=SensorVariantStatus.UNRESOLVED,
            selected_sensor_key=None,
            candidate_sensor_keys=tuple(
                key
                for key in variant.sensor_keys
                if key != "pulse_rate"
                or getattr(functions, "pulse_input_enabled", None) is not False
            ),
            reason="Anlage and applicable selectors do not identify a unique role",
            evidence=evidence,
        )
    return _resolved_by_selector(
        variant,
        selected,
        f"Anlage and applicable selectors identify {selected}",
        evidence,
    )


def _resolve_variant(
    model: ControllerModel,
    variant: SensorVariant,
    functions: Functions,
    system: int | None,
) -> ResolvedSensorVariant:
    """Resolve one model-defined sensor variant from documented selectors."""

    pulse_enabled = None
    pulse_evidence: Evidence = ()
    if "pulse_rate" in variant.sensor_keys:
        pulse_enabled = getattr(functions, "pulse_input_enabled", None)
        pulse_evidence = (("pulse_input_enabled", pulse_enabled),)
        if pulse_enabled is True:
            return _resolved_by_selector(
                variant,
                "pulse_rate",
                "FB10 enables flow or power limitation through pulse input",
                pulse_evidence,
            )

    small_variant = _resolve_small_model_variant(model, variant, functions, system)
    if small_variant is not None:
        return small_variant

    input_number = _input_number_for(model, variant)
    if input_number is None:
        return ResolvedSensorVariant(
            variant_sensor_keys=variant.sensor_keys,
            status=SensorVariantStatus.UNRESOLVED,
            selected_sensor_key=None,
            candidate_sensor_keys=variant.sensor_keys,
            reason="No verified selector is implemented for this variant",
        )

    binary_mode, evidence = _input_mode(functions, input_number)
    evidence = pulse_evidence + evidence
    if binary_mode is True:
        return ResolvedSensorVariant(
            variant_sensor_keys=variant.sensor_keys,
            status=SensorVariantStatus.INACTIVE,
            selected_sensor_key=None,
            candidate_sensor_keys=(),
            reason=f"CO8 input {input_number} is configured as a binary input",
            evidence=evidence,
        )
    # F25 selects the optional buffer-bottom SF3, not every use of
    # SF3. The model-specific hydraulic diagrams also show SF3 in solar
    # and storage/buffer systems with F25 inactive or unavailable.
    sf3_systems = _SF3_SYSTEMS
    if model != ControllerModel.TROVIS_5576:
        sf3_systems = sf3_systems | {150, 151, 152, 153, 154, 155, 167}
    if model == ControllerModel.TROVIS_5578_E:
        sf3_systems = sf3_systems | {271, 278}
    if (
        "sf3" in variant.sensor_keys
        and system in sf3_systems
        and getattr(functions, "analog_setpoint_correction_enabled", None) is not True
    ):
        return _resolved_by_selector(
            variant,
            "sf3",
            "Selected Anlage documents SF3",
            evidence + (("system_code", system),),
        )
    if binary_mode is None:
        return ResolvedSensorVariant(
            variant_sensor_keys=variant.sensor_keys,
            status=SensorVariantStatus.UNRESOLVED,
            selected_sensor_key=None,
            candidate_sensor_keys=variant.sensor_keys,
            reason=f"CO8 input {input_number} mode is not available",
            evidence=evidence,
        )
    if len(variant.sensor_keys) == 1:
        sensor_key = variant.sensor_keys[0]
        return ResolvedSensorVariant(
            variant_sensor_keys=variant.sensor_keys,
            status=SensorVariantStatus.RESOLVED,
            selected_sensor_key=sensor_key,
            candidate_sensor_keys=(sensor_key,),
            reason=f"CO8 input {input_number} is configured as a sensor input",
            evidence=evidence,
        )

    candidates = [
        key
        for key in variant.sensor_keys
        if key != "pulse_rate" or pulse_enabled is not False
    ]

    # CO1 -> F25 (CL2125) explicitly selects the buffer-tank bottom
    # sensor SF3. If it is inactive, SF3 is removed from the candidates.
    if "sf3" in candidates:
        sf3_enabled = getattr(functions, "buffer_tank_bottom_sensor_enabled", None)
        evidence += (("buffer_tank_bottom_sensor_enabled", sf3_enabled),)
        if sf3_enabled is True:
            candidates = [key for key in candidates if key in {"sf3", "pulse_rate"}]
        elif sf3_enabled is False:
            candidates.remove("sf3")

    # For the shared FG3/analog input, CL905 distinguishes the analog
    # function from the potentiometer view. It does not distinguish voltage
    # from current, so both analog candidates remain when enabled.
    analog_keys = {"analog_input_voltage", "analog_input_current"}
    if "fg3" in candidates and analog_keys.intersection(candidates):
        analog_enabled = getattr(functions, "analog_setpoint_correction_enabled", None)
        evidence += (("analog_setpoint_correction_enabled", analog_enabled),)
        if analog_enabled is True:
            candidates = [key for key in candidates if key in analog_keys]
        elif analog_enabled is False:
            candidates = [key for key in candidates if key not in analog_keys]

    if len(candidates) == 1:
        selected = candidates[0]
        return ResolvedSensorVariant(
            variant_sensor_keys=variant.sensor_keys,
            status=SensorVariantStatus.RESOLVED,
            selected_sensor_key=selected,
            candidate_sensor_keys=(selected,),
            reason=f"Configuration selectors resolve the input as {selected}",
            evidence=evidence,
        )
    if not candidates:
        return ResolvedSensorVariant(
            variant_sensor_keys=variant.sensor_keys,
            status=SensorVariantStatus.INCONSISTENT,
            selected_sensor_key=None,
            candidate_sensor_keys=(),
            reason="Configuration selectors exclude every documented sensor role",
            evidence=evidence,
        )
    return ResolvedSensorVariant(
        variant_sensor_keys=variant.sensor_keys,
        status=SensorVariantStatus.UNRESOLVED,
        selected_sensor_key=None,
        candidate_sensor_keys=tuple(candidates),
        reason=(
            f"CO8 input {input_number} confirms sensor mode, but the "
            "available selectors leave multiple logical roles"
        ),
        evidence=evidence,
    )


def resolve_sensor_variants(
    model: ModelDefinition,
    functions: Functions,
    parameters: Parameters,
    configuration: ConfigurationDefinition | None = None,
) -> SensorVariantResolution:
    """Resolve documented variants without guessing from values or model quirks.

    ``parameters`` remains part of the stable resolver API. Only explicitly
    documented configuration selectors are evaluated; measurement values are
    never used to guess a logical role.
    """
    del parameters
    system = (
        configuration.code
        if configuration is not None and configuration.supports_model(model.model)
        else None
    )
    results = tuple(
        _resolve_variant(model.model, variant, functions, system)
        for variant in model.sensor_variants
    )
    return SensorVariantResolution(
        model=model.model,
        sensor_keys=model.sensor_keys,
        fixed_sensor_keys=tuple(
            key for key in model.sensor_keys if key in model.fixed_sensor_keys
        ),
        variants=results,
    )
