"""Static hydronic configurations selected by TROVIS system code numbers.

All supported Anlagenkennziffern are intentionally kept in one module. The
manufacturer-oriented comments above every definition remain the navigation
anchors for this large configuration table.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from types import MappingProxyType

from ..enums import ControlCircuitRole, ControllerModel

FUNCTIONAL_SENSOR_ROLE_KEYS = (
    "af1",
    "af2",
    "vf1",
    "vf2",
    "vf3",
    "vf4",
    "ruef1",
    "ruef2",
    "ruef3",
    "rf1",
    "rf2",
    "rf3",
    "sf1",
    "sf2",
    "sf3",
    "sf4",
)

_FUNCTIONAL_SENSOR_ROLE_KEY_SET = frozenset(FUNCTIONAL_SENSOR_ROLE_KEYS)


# Model support is taken from the Anlage headings in Appendix A of the
# current model-specific manuals. Anlage 19.0 exists in layout_expert.xml,
# but is not documented for any current model and therefore has no model
# assignment here.
_TROVIS_5573_SYSTEM_CODES = frozenset(
    {
        10,
        11,
        12,
        13,
        15,
        16,
        19,
        20,
        21,
        22,
        23,
        30,
        35,
        40,
        41,
        45,
        100,
        110,
        111,
        112,
        115,
        116,
        119,
        160,
        161,
        162,
        163,
        164,
        166,
    }
)

_TROVIS_5575_SYSTEM_CODES = _TROVIS_5573_SYSTEM_CODES | frozenset({31, 32, 101, 105})

_TROVIS_5576_SYSTEM_CODES = frozenset(
    {
        10,
        11,
        12,
        13,
        14,
        15,
        16,
        17,
        18,
        19,
        20,
        21,
        22,
        23,
        24,
        30,
        31,
        32,
        33,
        34,
        35,
        40,
        41,
        42,
        43,
        45,
        71,
        72,
        81,
        82,
        100,
        101,
        102,
        103,
        105,
        110,
        111,
        112,
        113,
        114,
        115,
        116,
        119,
        141,
        142,
        143,
        160,
        161,
        162,
        163,
        164,
        166,
    }
)

_TROVIS_5578_SYSTEM_CODES = frozenset(
    {
        10,
        11,
        12,
        13,
        14,
        15,
        16,
        17,
        18,
        19,
        20,
        21,
        22,
        23,
        24,
        30,
        31,
        32,
        33,
        34,
        35,
        39,
        40,
        41,
        42,
        43,
        45,
        50,
        51,
        52,
        59,
        60,
        61,
        71,
        72,
        81,
        82,
        91,
        92,
        95,
        96,
        100,
        101,
        102,
        103,
        105,
        110,
        111,
        112,
        113,
        114,
        115,
        116,
        119,
        120,
        121,
        122,
        129,
        130,
        131,
        132,
        136,
        139,
        141,
        142,
        143,
        150,
        151,
        152,
        153,
        154,
        155,
        160,
        161,
        162,
        163,
        164,
        165,
        166,
        167,
        168,
        171,
        178,
        181,
        210,
        211,
        212,
        219,
        250,
        255,
    }
)

_TROVIS_5578_E_SYSTEM_CODES = _TROVIS_5578_SYSTEM_CODES | frozenset(
    {37, 38, 200, 271, 278}
)

_TROVIS_5579_SYSTEM_CODES = _TROVIS_5578_SYSTEM_CODES - frozenset(
    {39, 59, 171, 178, 181}
)

SUPPORTED_SYSTEM_CODES_BY_MODEL = MappingProxyType(
    {
        ControllerModel.TROVIS_5573: _TROVIS_5573_SYSTEM_CODES,
        ControllerModel.TROVIS_5573_1: _TROVIS_5573_SYSTEM_CODES,
        ControllerModel.TROVIS_5575: _TROVIS_5575_SYSTEM_CODES,
        ControllerModel.TROVIS_5576: _TROVIS_5576_SYSTEM_CODES,
        ControllerModel.TROVIS_5578: _TROVIS_5578_SYSTEM_CODES,
        ControllerModel.TROVIS_5578_E: _TROVIS_5578_E_SYSTEM_CODES,
        ControllerModel.TROVIS_5579: _TROVIS_5579_SYSTEM_CODES,
    }
)


def _system_codes(
    *ranges: tuple[int, int],
    exact: tuple[int, ...] = (),
) -> frozenset[int]:
    """Return raw system-code numbers covered by manual range notation."""
    codes = set(exact)
    for start, end in ranges:
        codes.update(range(start, end + 1))
    return frozenset(codes)


# CO7-F03/F04/F05 do not exist for every heating circuit in every hydronic
# system. Keep the manufacturer availability lists here, close to the static
# system-code model, so higher layers never infer room-panel support from a
# readable/dormant coil. The sets are intersected with the model's documented
# hydronic systems to avoid manufacturing impossible combinations.
_TROVIS_5570_ROOM_CONTROL_SYSTEM_CODES_BY_MODEL = MappingProxyType(
    {
        ControllerModel.TROVIS_5573: MappingProxyType({}),
        ControllerModel.TROVIS_5573_1: MappingProxyType({}),
        ControllerModel.TROVIS_5575: MappingProxyType(
            {
                1: _TROVIS_5575_SYSTEM_CODES
                & _system_codes(
                    (10, 13),
                    (20, 29),
                    (40, 49),
                    (100, 109),
                    (110, 119),
                ),
                2: _TROVIS_5575_SYSTEM_CODES
                & _system_codes((30, 39), (40, 49), (100, 109)),
            }
        ),
        ControllerModel.TROVIS_5576: MappingProxyType(
            {
                1: _TROVIS_5576_SYSTEM_CODES
                & _system_codes(
                    (10, 14),
                    (20, 29),
                    (40, 49),
                    (100, 109),
                    (110, 119),
                ),
                2: _TROVIS_5576_SYSTEM_CODES
                & _system_codes((30, 34), (40, 49), (100, 109)),
            }
        ),
        ControllerModel.TROVIS_5578: MappingProxyType(
            {
                1: _TROVIS_5578_SYSTEM_CODES
                & _system_codes(
                    (10, 14),
                    (20, 29),
                    (40, 49),
                    (100, 109),
                    (110, 119),
                    (130, 139),
                    (210, 219),
                    (250, 259),
                    exact=(60, 95, 96),
                ),
                2: _TROVIS_5578_SYSTEM_CODES
                & _system_codes(
                    (30, 34),
                    (40, 49),
                    (50, 59),
                    (100, 109),
                    (250, 259),
                    exact=(60, 161, 166, 168),
                ),
                3: _TROVIS_5578_SYSTEM_CODES
                & _system_codes(
                    (50, 59),
                    (90, 99),
                    (120, 129),
                    (130, 139),
                    (150, 159),
                    (210, 219),
                    (250, 259),
                    exact=(60, 165, 167, 168),
                ),
            }
        ),
        ControllerModel.TROVIS_5578_E: MappingProxyType(
            {
                1: _TROVIS_5578_E_SYSTEM_CODES
                & _system_codes(
                    (10, 14),
                    (20, 29),
                    (40, 49),
                    (60, 69),
                    (100, 109),
                    (110, 119),
                    (130, 139),
                    (210, 219),
                    (250, 259),
                    exact=(95, 96),
                ),
                2: _TROVIS_5578_E_SYSTEM_CODES
                & _system_codes(
                    (30, 34),
                    (40, 49),
                    (50, 59),
                    (60, 69),
                    (100, 109),
                    (170, 179),
                    (180, 189),
                    (250, 259),
                    exact=(38, 39, 161, 166, 168, 200),
                ),
                3: _TROVIS_5578_E_SYSTEM_CODES
                & _system_codes(
                    (50, 59),
                    (60, 69),
                    (90, 99),
                    (120, 129),
                    (130, 139),
                    (150, 159),
                    (210, 219),
                    (250, 259),
                    exact=(165, 167, 168, 178),
                ),
            }
        ),
        ControllerModel.TROVIS_5579: MappingProxyType(
            {
                1: _TROVIS_5579_SYSTEM_CODES
                & _system_codes(
                    (10, 14),
                    (20, 29),
                    (40, 49),
                    (100, 109),
                    (110, 119),
                    (130, 139),
                    (210, 219),
                    (250, 259),
                    exact=(60, 95, 96),
                ),
                2: _TROVIS_5579_SYSTEM_CODES
                & _system_codes(
                    (30, 34),
                    (40, 49),
                    (50, 59),
                    (100, 109),
                    (250, 259),
                    exact=(60,),
                ),
                3: _TROVIS_5579_SYSTEM_CODES
                & _system_codes(
                    (50, 59),
                    (90, 99),
                    (120, 129),
                    (130, 139),
                    (210, 219),
                    (250, 259),
                    exact=(60,),
                ),
            }
        ),
    }
)

# CO4-F06 from the model-specific function tables. The 5578 and 5578-E
# also list 6.1 in the description of parallel pump operation.
_PARALLEL_SMALL = frozenset({21, 22, 23, 41, 45})
_PARALLEL_5576 = _system_codes((21, 24), (41, 45), (80, 89))
_PARALLEL_5579 = _PARALLEL_5576 | {95, 96}
_PARALLEL_5578 = _PARALLEL_5579 | {61}
_PARALLEL_PUMP_SYSTEM_CODES = MappingProxyType(
    {
        ControllerModel.TROVIS_5573: _PARALLEL_SMALL,
        ControllerModel.TROVIS_5573_1: _PARALLEL_SMALL,
        ControllerModel.TROVIS_5575: _PARALLEL_SMALL,
        ControllerModel.TROVIS_5576: _PARALLEL_5576,
        ControllerModel.TROVIS_5578: _PARALLEL_5578,
        ControllerModel.TROVIS_5578_E: _PARALLEL_5578,
        ControllerModel.TROVIS_5579: _PARALLEL_5579,
    }
)

# CO4-F11 requires Rk4. The 5573 family lists applicable systems,
# whereas the larger controllers list exceptions. On 5575 system 11.6
# the configurable flag has no effect.
_CIRCULATION_5573 = _system_codes((20, 29), exact=(11, 12, 13, 15, 16, 111, 112))
_CIRCULATION_3_RK = frozenset({19, 110, 113, 119, 120, 129, 130, 139, 210, 219})
_CIRCULATION_EXCLUSIONS = MappingProxyType(
    {
        ControllerModel.TROVIS_5575: frozenset({19, 101, 110, 116, 119}),
        ControllerModel.TROVIS_5576: frozenset({19, 110, 113, 119}),
        ControllerModel.TROVIS_5578: _CIRCULATION_3_RK,
        ControllerModel.TROVIS_5578_E: _CIRCULATION_3_RK,
        ControllerModel.TROVIS_5579: _CIRCULATION_3_RK,
    }
)

# CO4-F07 intermediate heating is only offered for selected hydronic systems.
# Keep this as a model/system capability instead of exposing a readable dormant
# coil. The current manuals document the 2.x and 4.1..4.5 families on all
# models, 8.x on 5576/5578/5578-E/5579, and 9.5/9.6 on the three-Rk models.
# Anlage 6.1 is additionally project-confirmed for 5578 and explicitly
# documented for 5578-E. The 5579 manual does not publish F07 for 6.1.
INTERMEDIATE_HEATING_SYSTEM_CODES_BY_MODEL = MappingProxyType(
    {
        ControllerModel.TROVIS_5573: (
            _TROVIS_5573_SYSTEM_CODES & _system_codes((20, 29), (41, 45))
        ),
        ControllerModel.TROVIS_5573_1: (
            _TROVIS_5573_SYSTEM_CODES & _system_codes((20, 29), (41, 45))
        ),
        ControllerModel.TROVIS_5575: (
            _TROVIS_5575_SYSTEM_CODES & _system_codes((20, 29), (41, 45))
        ),
        ControllerModel.TROVIS_5576: (
            _TROVIS_5576_SYSTEM_CODES & _system_codes((20, 29), (41, 45), (80, 89))
        ),
        ControllerModel.TROVIS_5578: (
            _TROVIS_5578_SYSTEM_CODES
            & _system_codes(
                (20, 29),
                (41, 45),
                (80, 89),
                exact=(61, 95, 96),
            )
        ),
        ControllerModel.TROVIS_5578_E: (
            _TROVIS_5578_E_SYSTEM_CODES
            & _system_codes(
                (20, 29),
                (41, 45),
                (80, 89),
                exact=(61, 95, 96),
            )
        ),
        ControllerModel.TROVIS_5579: (
            _TROVIS_5579_SYSTEM_CODES
            & _system_codes(
                (20, 29),
                (41, 45),
                (80, 89),
                exact=(95, 96),
            )
        ),
    }
)


# COx-F12 control parameters belong to the technical Rk slot. Rk1-Rk3 use
# the regular circuit block whenever that slot is present. Rk4/WW only has
# CO4-F12 in selected hydronic systems, so its availability remains an
# explicit model/system capability. TROVIS 5578-E systems 3.7 and 3.8 are
# intentionally included by project decision despite conflicting manual
# table/text information. CO4-F36 and other 5578-E special parameter blocks
# are deliberately outside this capability.
CONTROL_PARAMETER_RK4_SYSTEM_CODES_BY_MODEL = MappingProxyType(
    {
        ControllerModel.TROVIS_5573: (
            _TROVIS_5573_SYSTEM_CODES & _system_codes((110, 119), exact=(19,))
        ),
        ControllerModel.TROVIS_5573_1: (
            _TROVIS_5573_SYSTEM_CODES & _system_codes((110, 119), exact=(19,))
        ),
        ControllerModel.TROVIS_5575: (
            _TROVIS_5575_SYSTEM_CODES & _system_codes((110, 119), exact=(19,))
        ),
        ControllerModel.TROVIS_5576: (
            _TROVIS_5576_SYSTEM_CODES & _system_codes((70, 89), (110, 119), exact=(19,))
        ),
        ControllerModel.TROVIS_5578: (
            _TROVIS_5578_SYSTEM_CODES
            & _system_codes(
                (70, 99),
                (110, 139),
                (170, 189),
                (210, 219),
                exact=(19, 39, 59),
            )
        ),
        ControllerModel.TROVIS_5578_E: (
            _TROVIS_5578_E_SYSTEM_CODES
            & _system_codes(
                (70, 99),
                (110, 139),
                (170, 189),
                (210, 219),
                exact=(19, 37, 38, 39, 59, 200),
            )
        ),
        ControllerModel.TROVIS_5579: (
            _TROVIS_5579_SYSTEM_CODES
            & _system_codes(
                (70, 99),
                (110, 139),
                (210, 219),
                exact=(19,),
            )
        ),
    }
)

# F12=0 (two-point control) is more restrictive than F12 itself on several
# models/circuits. Keep those restrictions separate so the PI/PID parameter
# group can still be exposed where two-point control is not meaningful.
TWO_POINT_CONTROL_PARAMETER_SYSTEM_CODES_BY_MODEL = MappingProxyType(
    {
        ControllerModel.TROVIS_5573: MappingProxyType(
            {
                1: _TROVIS_5573_SYSTEM_CODES,
                2: _TROVIS_5573_SYSTEM_CODES,
                4: CONTROL_PARAMETER_RK4_SYSTEM_CODES_BY_MODEL[
                    ControllerModel.TROVIS_5573
                ],
            }
        ),
        ControllerModel.TROVIS_5573_1: MappingProxyType(
            {
                1: _TROVIS_5573_SYSTEM_CODES,
                2: _TROVIS_5573_SYSTEM_CODES,
                4: CONTROL_PARAMETER_RK4_SYSTEM_CODES_BY_MODEL[
                    ControllerModel.TROVIS_5573_1
                ],
            }
        ),
        ControllerModel.TROVIS_5575: MappingProxyType(
            {
                1: _TROVIS_5575_SYSTEM_CODES,
                2: _TROVIS_5575_SYSTEM_CODES & frozenset({100}),
                4: _TROVIS_5575_SYSTEM_CODES & frozenset({110, 111}),
            }
        ),
        ControllerModel.TROVIS_5576: MappingProxyType(
            {
                1: _TROVIS_5576_SYSTEM_CODES,
                2: _TROVIS_5576_SYSTEM_CODES & frozenset({100, 101, 103}),
                4: _TROVIS_5576_SYSTEM_CODES & frozenset({110, 111, 113}),
            }
        ),
        ControllerModel.TROVIS_5578: MappingProxyType(
            {
                1: _TROVIS_5578_SYSTEM_CODES,
                2: _TROVIS_5578_SYSTEM_CODES,
                3: _TROVIS_5578_SYSTEM_CODES,
                4: CONTROL_PARAMETER_RK4_SYSTEM_CODES_BY_MODEL[
                    ControllerModel.TROVIS_5578
                ]
                - frozenset({39, 59, 171, 178, 181}),
            }
        ),
        ControllerModel.TROVIS_5578_E: MappingProxyType(
            {
                1: _TROVIS_5578_E_SYSTEM_CODES,
                2: _TROVIS_5578_E_SYSTEM_CODES,
                3: _TROVIS_5578_E_SYSTEM_CODES,
                4: CONTROL_PARAMETER_RK4_SYSTEM_CODES_BY_MODEL[
                    ControllerModel.TROVIS_5578_E
                ]
                - frozenset({38, 39, 59, 171, 178, 181, 200}),
            }
        ),
        ControllerModel.TROVIS_5579: MappingProxyType(
            {
                1: _TROVIS_5579_SYSTEM_CODES,
                2: _TROVIS_5579_SYSTEM_CODES & frozenset({100, 101, 103}),
                3: _TROVIS_5579_SYSTEM_CODES & _system_codes((210, 219), exact=(250,)),
                4: _TROVIS_5579_SYSTEM_CODES
                & frozenset({110, 111, 113, 120, 121, 130, 131, 210, 211}),
            }
        ),
    }
)


# PA1 P16-P19 are not effective in every hydronic system whose Rk1 role is
# BUFFER_TANK. The current model manuals explicitly document them for the
# 16.x family on all models, and additionally for selected 5578/5578-E
# systems. In particular, they are not published for the fixed-loading
# 14.x/15.x families or the 5578-E 27.x systems.
_BUFFER_TANK_CHARGING_16_X_CODES = frozenset(
    {160, 161, 162, 163, 164, 165, 166, 167, 168}
)

BUFFER_TANK_CHARGING_SYSTEM_CODES_BY_MODEL = MappingProxyType(
    {
        ControllerModel.TROVIS_5573: (
            _TROVIS_5573_SYSTEM_CODES & _BUFFER_TANK_CHARGING_16_X_CODES
        ),
        ControllerModel.TROVIS_5573_1: (
            _TROVIS_5573_SYSTEM_CODES & _BUFFER_TANK_CHARGING_16_X_CODES
        ),
        ControllerModel.TROVIS_5575: (
            _TROVIS_5575_SYSTEM_CODES & _BUFFER_TANK_CHARGING_16_X_CODES
        ),
        ControllerModel.TROVIS_5576: (
            _TROVIS_5576_SYSTEM_CODES & _BUFFER_TANK_CHARGING_16_X_CODES
        ),
        ControllerModel.TROVIS_5578: (
            _TROVIS_5578_SYSTEM_CODES
            & (_BUFFER_TANK_CHARGING_16_X_CODES | {39, 59, 171, 178, 181})
        ),
        ControllerModel.TROVIS_5578_E: (
            _TROVIS_5578_E_SYSTEM_CODES
            & (_BUFFER_TANK_CHARGING_16_X_CODES | {38, 39, 59, 171, 178, 181, 200})
        ),
        ControllerModel.TROVIS_5579: (
            _TROVIS_5579_SYSTEM_CODES & _BUFFER_TANK_CHARGING_16_X_CODES
        ),
    }
)

_SUPPORTED_MODELS_BY_SYSTEM_CODE_MUTABLE: dict[int, set[ControllerModel]] = {}
for _model, _system_codes in SUPPORTED_SYSTEM_CODES_BY_MODEL.items():
    for _system_code in _system_codes:
        _SUPPORTED_MODELS_BY_SYSTEM_CODE_MUTABLE.setdefault(_system_code, set()).add(
            _model
        )

SUPPORTED_MODELS_BY_SYSTEM_CODE = MappingProxyType(
    {
        system_code: frozenset(models)
        for system_code, models in _SUPPORTED_MODELS_BY_SYSTEM_CODE_MUTABLE.items()
    }
)

del _SUPPORTED_MODELS_BY_SYSTEM_CODE_MUTABLE
del _model
del _system_code
del _system_codes


@dataclass(frozen=True, slots=True)
class ConfigurationTopology:
    """Static hydronic topology selected by one system code number."""

    rk1_role: ControlCircuitRole = ControlCircuitRole.UNUSED
    rk2_role: ControlCircuitRole = ControlCircuitRole.UNUSED
    rk3_role: ControlCircuitRole = ControlCircuitRole.UNUSED
    rk4_role: ControlCircuitRole = ControlCircuitRole.UNUSED
    circulation: bool = False
    solar: bool = False
    buffer_tank: bool = False
    heat_exchanger: bool = False
    # Some systems assign the Rk4/WW valve to an otherwise unused Rk1-Rk3
    # actuator slot (manufacturer RK labels in Appendix A of the manuals).
    dhw_valve_control_circuit: int | None = None

    def __post_init__(self) -> None:
        allowed_rk1_roles = {
            ControlCircuitRole.UNUSED,
            ControlCircuitRole.HEATING,
            ControlCircuitRole.PRECONTROL,
            ControlCircuitRole.BUFFER_TANK,
        }
        allowed_rk2_rk3_roles = {
            ControlCircuitRole.UNUSED,
            ControlCircuitRole.HEATING,
            ControlCircuitRole.PRECONTROL,
        }
        allowed_rk4_roles = {
            ControlCircuitRole.UNUSED,
            ControlCircuitRole.DOMESTIC_HOT_WATER,
        }

        if self.rk1_role not in allowed_rk1_roles:
            raise ValueError(f"unsupported role for Rk1: {self.rk1_role}")
        if self.rk2_role not in allowed_rk2_rk3_roles:
            raise ValueError(f"unsupported role for Rk2: {self.rk2_role}")
        if self.rk3_role not in allowed_rk2_rk3_roles:
            raise ValueError(f"unsupported role for Rk3: {self.rk3_role}")
        if self.rk4_role not in allowed_rk4_roles:
            raise ValueError(f"unsupported role for Rk4: {self.rk4_role}")

        if self.dhw_valve_control_circuit is not None:
            index = self.dhw_valve_control_circuit
            if type(index) is not int or not 1 <= index <= 3:
                raise ValueError("DHW valve control circuit must be in range 1..3")
            if not self.has_rk4:
                raise ValueError("a DHW valve control circuit requires Rk4")
            if self.control_circuit_role(index) is not ControlCircuitRole.UNUSED:
                raise ValueError("DHW valve control circuit must use an unused Rk slot")

        has_control_circuit = any(
            role is not ControlCircuitRole.UNUSED for role in self.control_circuit_roles
        )
        if not any(
            (
                has_control_circuit,
                self.circulation,
                self.solar,
                self.buffer_tank,
                self.heat_exchanger,
            )
        ):
            raise ValueError(
                "a configuration topology must contain at least one feature"
            )

    @property
    def control_circuit_roles(self) -> tuple[ControlCircuitRole, ...]:
        """Return the roles of the stable technical slots Rk1 through Rk4."""
        return (
            self.rk1_role,
            self.rk2_role,
            self.rk3_role,
            self.rk4_role,
        )

    def control_circuit_role(self, index: int) -> ControlCircuitRole:
        """Return the role assigned to technical slot ``index``."""
        if not 1 <= index <= 4:
            raise ValueError("control circuit index must be in range 1..4")
        return self.control_circuit_roles[index - 1]

    @property
    def control_circuit_indices(self) -> tuple[int, ...]:
        """Return every technical Rk slot used by this hydronic system."""
        return tuple(
            index
            for index, role in enumerate(self.control_circuit_roles, start=1)
            if role is not ControlCircuitRole.UNUSED
        )

    @property
    def valve_control_circuit_indices(self) -> tuple[int, ...]:
        """Return the Rk1-Rk3 valve slots, including a separate DHW actuator."""
        return tuple(
            index
            for index, role in enumerate(self.control_circuit_roles[:3], start=1)
            if role is not ControlCircuitRole.UNUSED
            or index == self.dhw_valve_control_circuit
        )

    @property
    def room_heating_circuit_indices(self) -> tuple[int, ...]:
        """Return Rk1-Rk3 slots whose hydronic role is room heating."""
        return tuple(
            index
            for index, role in enumerate(
                self.control_circuit_roles[:3],
                start=1,
            )
            if role is ControlCircuitRole.HEATING
        )

    @property
    def has_rk4(self) -> bool:
        """Return whether the hydronic system contains Rk4/WW."""
        return self.rk4_role is ControlCircuitRole.DOMESTIC_HOT_WATER


@dataclass(frozen=True, slots=True)
class ConfigurationDefinition:
    """Static meaning of one TROVIS system code number.

    ``functional_sensor_roles`` lists sensor roles that may be used by the
    selected hydronic configuration. It does not describe which physical
    sensors are connected and must not hide additional free measurements.
    """

    code: int
    display_code: str
    topology: ConfigurationTopology
    functional_sensor_roles: tuple[str, ...] = ()
    supported_models: frozenset[ControllerModel] = field(init=False)

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "supported_models",
            SUPPORTED_MODELS_BY_SYSTEM_CODE.get(self.code, frozenset()),
        )
        if self.code <= 0:
            raise ValueError("code must be positive")

        expected_display_code = f"{self.code // 10}.{self.code % 10}"
        if self.display_code != expected_display_code:
            raise ValueError(
                f"display_code {self.display_code!r} does not match code "
                f"{self.code}: expected {expected_display_code!r}"
            )

        if len(set(self.functional_sensor_roles)) != len(self.functional_sensor_roles):
            raise ValueError(
                f"duplicate functional sensor roles for Anlage {self.display_code}"
            )

        unsupported_roles = (
            set(self.functional_sensor_roles) - _FUNCTIONAL_SENSOR_ROLE_KEY_SET
        )
        if unsupported_roles:
            raise ValueError(
                f"unsupported functional sensor roles for Anlage "
                f"{self.display_code}: {sorted(unsupported_roles)}"
            )

    def supports_model(self, model: ControllerModel) -> bool:
        """Return whether this system code is documented for ``model``."""
        return model in self.supported_models

    def supports_buffer_tank_charging_parameters(
        self,
        model: ControllerModel,
    ) -> bool:
        """Return whether PA1 P16-P19 are documented for this combination."""
        return self.code in BUFFER_TANK_CHARGING_SYSTEM_CODES_BY_MODEL.get(
            model,
            frozenset(),
        )

    def supports_parallel_pumps(self, model: ControllerModel) -> bool:
        """Return whether the system has CO4-F06 and its two parameters."""
        return (
            self.supports_model(model)
            and self.code in _PARALLEL_PUMP_SYSTEM_CODES[model]
        )

    def supports_circulation_during_charging(
        self, model: ControllerModel, firmware: int | None
    ) -> bool:
        """Check CO4-F11 applicability for an existing DHW circuit."""
        if not self.supports_model(model) or firmware is None:
            return False
        if model in (ControllerModel.TROVIS_5573, ControllerModel.TROVIS_5573_1):
            # EB 5573 2.3x p. 125 omits 4.1 and 4.5, 2.4x p. 150 lists them.
            return self.code in _CIRCULATION_5573 or (
                self.code in (41, 45) and (firmware < 200 or firmware >= 240)
            )
        return self.code not in _CIRCULATION_EXCLUSIONS[model]

    def supports_intermediate_heating(
        self,
        model: ControllerModel,
    ) -> bool:
        """Return whether CO4-F07 is documented for this model/system."""
        return self.code in INTERMEDIATE_HEATING_SYSTEM_CODES_BY_MODEL.get(
            model,
            frozenset(),
        )

    def supports_control_parameters(
        self,
        model: ControllerModel,
        index: int,
    ) -> bool:
        """Return whether COx-F12 parameters apply to this model/system/Rk."""
        if not 1 <= index <= 4:
            raise ValueError("control circuit index must be in range 1..4")
        if not self.supports_model(model):
            return False
        if self.topology.control_circuit_role(index) is ControlCircuitRole.UNUSED:
            return False
        if index <= 3:
            return True
        return self.code in CONTROL_PARAMETER_RK4_SYSTEM_CODES_BY_MODEL.get(
            model,
            frozenset(),
        )

    def supports_two_point_control_parameters(
        self,
        model: ControllerModel,
        index: int,
    ) -> bool:
        """Return whether the F12=0 parameter set applies to this Rk."""
        if not self.supports_control_parameters(model, index):
            return False
        by_circuit = TWO_POINT_CONTROL_PARAMETER_SYSTEM_CODES_BY_MODEL.get(model)
        if by_circuit is None:
            return False
        return self.code in by_circuit.get(index, frozenset())

    def supports_trovis_5570_room_control_unit(
        self,
        model: ControllerModel,
        index: int,
    ) -> bool:
        """Return whether CO7-F03/F04/F05 exists for this model/system/Rk."""
        if index not in (1, 2, 3):
            raise ValueError("control circuit index must be in range 1..3")
        by_circuit = _TROVIS_5570_ROOM_CONTROL_SYSTEM_CODES_BY_MODEL.get(model)
        if by_circuit is None:
            return False
        return self.code in by_circuit.get(index, frozenset())


# ---------------------------------------------------------------------------
# Anlagenkennziffern
# ---------------------------------------------------------------------------

# ########### Anlage 1.0 #############
ANLAGE_1_0 = ConfigurationDefinition(
    code=10,
    display_code="1.0",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.HEATING,
    ),
    functional_sensor_roles=(
        "af1",
        "vf1",
        "ruef1",
        "rf1",
    ),
)


# ########### Anlage 1.1 #############
ANLAGE_1_1 = ConfigurationDefinition(
    code=11,
    display_code="1.1",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.HEATING,
        rk4_role=ControlCircuitRole.DOMESTIC_HOT_WATER,
        circulation=True,
    ),
    functional_sensor_roles=(
        "af1",
        "vf1",
        "vf4",
        "ruef1",
        "rf1",
        "sf1",
        "sf2",
    ),
)


# ########### Anlage 1.2 #############
ANLAGE_1_2 = ConfigurationDefinition(
    code=12,
    display_code="1.2",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.HEATING,
        rk4_role=ControlCircuitRole.DOMESTIC_HOT_WATER,
        circulation=True,
        heat_exchanger=True,
    ),
    functional_sensor_roles=(
        "af1",
        "vf1",
        "vf4",
        "ruef1",
        "rf1",
        "sf1",
        "sf2",
    ),
)


# ########### Anlage 1.3 #############
ANLAGE_1_3 = ConfigurationDefinition(
    code=13,
    display_code="1.3",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.HEATING,
        rk4_role=ControlCircuitRole.DOMESTIC_HOT_WATER,
        circulation=True,
        solar=True,
    ),
    functional_sensor_roles=(
        "af1",
        "vf1",
        "vf3",
        "vf4",
        "ruef1",
        "rf1",
        "sf1",
        "sf2",
        "sf3",
    ),
)


# ########### Anlage 1.4 #############
ANLAGE_1_4 = ConfigurationDefinition(
    code=14,
    display_code="1.4",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.HEATING,
        rk4_role=ControlCircuitRole.DOMESTIC_HOT_WATER,
        circulation=True,
        solar=True,
        heat_exchanger=True,
    ),
    functional_sensor_roles=(
        "af1",
        "vf1",
        "vf3",
        "vf4",
        "ruef1",
        "rf1",
        "sf1",
        "sf2",
        "sf3",
    ),
)


# ########### Anlage 1.5 #############
ANLAGE_1_5 = ConfigurationDefinition(
    code=15,
    display_code="1.5",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.PRECONTROL,
        rk4_role=ControlCircuitRole.DOMESTIC_HOT_WATER,
        circulation=True,
    ),
    functional_sensor_roles=(
        "af1",
        "vf1",
        "vf4",
        "ruef1",
        "sf1",
        "sf2",
    ),
)


# ########### Anlage 1.6 #############
ANLAGE_1_6 = ConfigurationDefinition(
    code=16,
    display_code="1.6",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.PRECONTROL,
        rk4_role=ControlCircuitRole.DOMESTIC_HOT_WATER,
        circulation=True,
        heat_exchanger=True,
    ),
    functional_sensor_roles=(
        "af1",
        "vf1",
        "vf4",
        "ruef1",
        "sf1",
        "sf2",
    ),
)


# ########### Anlage 1.7 #############
ANLAGE_1_7 = ConfigurationDefinition(
    code=17,
    display_code="1.7",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.PRECONTROL,
        rk4_role=ControlCircuitRole.DOMESTIC_HOT_WATER,
        circulation=True,
        solar=True,
    ),
    functional_sensor_roles=(
        "af1",
        "vf1",
        "vf3",
        "vf4",
        "ruef1",
        "sf1",
        "sf2",
        "sf3",
    ),
)


# ########### Anlage 1.8 #############
ANLAGE_1_8 = ConfigurationDefinition(
    code=18,
    display_code="1.8",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.PRECONTROL,
        rk4_role=ControlCircuitRole.DOMESTIC_HOT_WATER,
        circulation=True,
        solar=True,
        heat_exchanger=True,
    ),
    functional_sensor_roles=(
        "af1",
        "vf1",
        "vf3",
        "vf4",
        "ruef1",
        "sf1",
        "sf2",
        "sf3",
    ),
)


# ########### Anlage 1.9 #############
ANLAGE_1_9 = ConfigurationDefinition(
    code=19,
    display_code="1.9",
    topology=ConfigurationTopology(
        rk4_role=ControlCircuitRole.DOMESTIC_HOT_WATER,
        circulation=True,
        heat_exchanger=True,
        dhw_valve_control_circuit=2,
    ),
    functional_sensor_roles=(
        "af1",
        "vf2",
        "vf4",
        "ruef2",
        "sf1",
        "sf2",
    ),
)


ANLAGEN_1 = (
    ANLAGE_1_0,
    ANLAGE_1_1,
    ANLAGE_1_2,
    ANLAGE_1_3,
    ANLAGE_1_4,
    ANLAGE_1_5,
    ANLAGE_1_6,
    ANLAGE_1_7,
    ANLAGE_1_8,
    ANLAGE_1_9,
)

# ########### Anlage 2.0 #############
ANLAGE_2_0 = ConfigurationDefinition(
    code=20,
    display_code="2.0",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.HEATING,
        rk4_role=ControlCircuitRole.DOMESTIC_HOT_WATER,
        circulation=True,
    ),
    functional_sensor_roles=(
        "af1",
        "vf1",
        "vf4",
        "ruef1",
        "rf1",
        "sf1",
        "sf2",
    ),
)


# ########### Anlage 2.1 #############
ANLAGE_2_1 = ConfigurationDefinition(
    code=21,
    display_code="2.1",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.HEATING,
        rk4_role=ControlCircuitRole.DOMESTIC_HOT_WATER,
        circulation=True,
    ),
    functional_sensor_roles=(
        "af1",
        "vf1",
        "vf4",
        "ruef1",
        "rf1",
        "sf1",
        "sf2",
    ),
)


# ########### Anlage 2.2 #############
ANLAGE_2_2 = ConfigurationDefinition(
    code=22,
    display_code="2.2",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.HEATING,
        rk4_role=ControlCircuitRole.DOMESTIC_HOT_WATER,
        circulation=True,
        heat_exchanger=True,
    ),
    functional_sensor_roles=(
        "af1",
        "vf1",
        "vf4",
        "ruef1",
        "rf1",
        "sf1",
        "sf2",
    ),
)


# ########### Anlage 2.3 #############
ANLAGE_2_3 = ConfigurationDefinition(
    code=23,
    display_code="2.3",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.HEATING,
        rk4_role=ControlCircuitRole.DOMESTIC_HOT_WATER,
        circulation=True,
        solar=True,
    ),
    functional_sensor_roles=(
        "af1",
        "vf1",
        "vf3",
        "vf4",
        "ruef1",
        "rf1",
        "sf1",
        "sf2",
        "sf3",
    ),
)


# ########### Anlage 2.4 #############
ANLAGE_2_4 = ConfigurationDefinition(
    code=24,
    display_code="2.4",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.HEATING,
        rk4_role=ControlCircuitRole.DOMESTIC_HOT_WATER,
        circulation=True,
        solar=True,
        heat_exchanger=True,
    ),
    functional_sensor_roles=(
        "af1",
        "vf1",
        "vf3",
        "vf4",
        "ruef1",
        "rf1",
        "sf1",
        "sf2",
        "sf3",
    ),
)


ANLAGEN_2 = (
    ANLAGE_2_0,
    ANLAGE_2_1,
    ANLAGE_2_2,
    ANLAGE_2_3,
    ANLAGE_2_4,
)

# ########### Anlage 3.0 #############
ANLAGE_3_0 = ConfigurationDefinition(
    code=30,
    display_code="3.0",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.PRECONTROL,
        rk2_role=ControlCircuitRole.HEATING,
    ),
    functional_sensor_roles=(
        "af1",
        "af2",
        "vf1",
        "vf2",
        "ruef1",
        "ruef2",
        "rf2",
    ),
)


# ########### Anlage 3.1 #############
ANLAGE_3_1 = ConfigurationDefinition(
    code=31,
    display_code="3.1",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.PRECONTROL,
        rk2_role=ControlCircuitRole.HEATING,
        rk4_role=ControlCircuitRole.DOMESTIC_HOT_WATER,
        circulation=True,
    ),
    functional_sensor_roles=(
        "af1",
        "af2",
        "vf1",
        "vf2",
        "vf4",
        "ruef1",
        "ruef2",
        "rf2",
        "sf1",
        "sf2",
    ),
)


# ########### Anlage 3.2 #############
ANLAGE_3_2 = ConfigurationDefinition(
    code=32,
    display_code="3.2",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.PRECONTROL,
        rk2_role=ControlCircuitRole.HEATING,
        rk4_role=ControlCircuitRole.DOMESTIC_HOT_WATER,
        circulation=True,
        heat_exchanger=True,
    ),
    functional_sensor_roles=(
        "af1",
        "af2",
        "vf1",
        "vf2",
        "vf4",
        "ruef1",
        "ruef2",
        "rf2",
        "sf1",
        "sf2",
    ),
)


# ########### Anlage 3.3 #############
ANLAGE_3_3 = ConfigurationDefinition(
    code=33,
    display_code="3.3",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.PRECONTROL,
        rk2_role=ControlCircuitRole.HEATING,
        rk4_role=ControlCircuitRole.DOMESTIC_HOT_WATER,
        circulation=True,
        solar=True,
    ),
    functional_sensor_roles=(
        "af1",
        "af2",
        "vf1",
        "vf2",
        "vf3",
        "vf4",
        "ruef1",
        "ruef2",
        "rf2",
        "sf1",
        "sf2",
        "sf3",
    ),
)


# ########### Anlage 3.4 #############
ANLAGE_3_4 = ConfigurationDefinition(
    code=34,
    display_code="3.4",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.PRECONTROL,
        rk2_role=ControlCircuitRole.HEATING,
        rk4_role=ControlCircuitRole.DOMESTIC_HOT_WATER,
        circulation=True,
        solar=True,
        heat_exchanger=True,
    ),
    functional_sensor_roles=(
        "af1",
        "af2",
        "vf1",
        "vf2",
        "vf3",
        "vf4",
        "ruef1",
        "ruef2",
        "rf2",
        "sf1",
        "sf2",
        "sf3",
    ),
)


# ########### Anlage 3.5 #############
ANLAGE_3_5 = ConfigurationDefinition(
    code=35,
    display_code="3.5",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.PRECONTROL,
    ),
    functional_sensor_roles=(
        "af1",
        "vf1",
        "ruef1",
    ),
)


# ########### Anlage 3.7 #############
ANLAGE_3_7 = ConfigurationDefinition(
    code=37,
    display_code="3.7",
    topology=ConfigurationTopology(
        rk4_role=ControlCircuitRole.DOMESTIC_HOT_WATER,
        circulation=True,
    ),
    functional_sensor_roles=(
        "af1",
        "vf4",
        "sf1",
        "sf2",
    ),
)


# ########### Anlage 3.8 #############
ANLAGE_3_8 = ConfigurationDefinition(
    code=38,
    display_code="3.8",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.BUFFER_TANK,
        rk2_role=ControlCircuitRole.HEATING,
        rk4_role=ControlCircuitRole.DOMESTIC_HOT_WATER,
        circulation=True,
        buffer_tank=True,
    ),
    functional_sensor_roles=(
        "af1",
        "af2",
        "vf1",
        "vf2",
        "vf4",
        "ruef1",
        "ruef2",
        "rf2",
        "sf1",
        "sf2",
    ),
)


# ########### Anlage 3.9 #############
ANLAGE_3_9 = ConfigurationDefinition(
    code=39,
    display_code="3.9",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.BUFFER_TANK,
        rk2_role=ControlCircuitRole.HEATING,
        rk4_role=ControlCircuitRole.DOMESTIC_HOT_WATER,
        circulation=True,
        buffer_tank=True,
    ),
    functional_sensor_roles=(
        "af1",
        "af2",
        "vf1",
        "vf2",
        "vf4",
        "ruef1",
        "ruef2",
        "rf2",
        "sf1",
        "sf2",
    ),
)


ANLAGEN_3 = (
    ANLAGE_3_0,
    ANLAGE_3_1,
    ANLAGE_3_2,
    ANLAGE_3_3,
    ANLAGE_3_4,
    ANLAGE_3_5,
    ANLAGE_3_7,
    ANLAGE_3_8,
    ANLAGE_3_9,
)

# ########### Anlage 4.0 #############
ANLAGE_4_0 = ConfigurationDefinition(
    code=40,
    display_code="4.0",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.HEATING,
        rk2_role=ControlCircuitRole.HEATING,
    ),
    functional_sensor_roles=(
        "af1",
        "af2",
        "vf1",
        "vf2",
        "ruef1",
        "ruef2",
        "rf1",
        "rf2",
    ),
)


# ########### Anlage 4.1 #############
ANLAGE_4_1 = ConfigurationDefinition(
    code=41,
    display_code="4.1",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.HEATING,
        rk2_role=ControlCircuitRole.HEATING,
        rk4_role=ControlCircuitRole.DOMESTIC_HOT_WATER,
        circulation=True,
    ),
    functional_sensor_roles=(
        "af1",
        "af2",
        "vf1",
        "vf2",
        "vf4",
        "ruef1",
        "ruef2",
        "rf1",
        "rf2",
        "sf1",
        "sf2",
    ),
)


# ########### Anlage 4.2 #############
ANLAGE_4_2 = ConfigurationDefinition(
    code=42,
    display_code="4.2",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.HEATING,
        rk2_role=ControlCircuitRole.HEATING,
        rk4_role=ControlCircuitRole.DOMESTIC_HOT_WATER,
        circulation=True,
        heat_exchanger=True,
    ),
    functional_sensor_roles=(
        "af1",
        "af2",
        "vf1",
        "vf2",
        "vf4",
        "ruef1",
        "ruef2",
        "rf1",
        "rf2",
        "sf1",
        "sf2",
    ),
)


# ########### Anlage 4.3 #############
ANLAGE_4_3 = ConfigurationDefinition(
    code=43,
    display_code="4.3",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.HEATING,
        rk2_role=ControlCircuitRole.HEATING,
        rk4_role=ControlCircuitRole.DOMESTIC_HOT_WATER,
        circulation=True,
        solar=True,
    ),
    functional_sensor_roles=(
        "af1",
        "af2",
        "vf1",
        "vf2",
        "vf3",
        "vf4",
        "ruef1",
        "ruef2",
        "rf1",
        "rf2",
        "sf1",
        "sf2",
        "sf3",
    ),
)


# ########### Anlage 4.5 #############
ANLAGE_4_5 = ConfigurationDefinition(
    code=45,
    display_code="4.5",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.HEATING,
        rk2_role=ControlCircuitRole.HEATING,
        rk4_role=ControlCircuitRole.DOMESTIC_HOT_WATER,
        circulation=True,
    ),
    functional_sensor_roles=(
        "af1",
        "af2",
        "vf1",
        "vf2",
        "vf4",
        "ruef1",
        "ruef2",
        "rf1",
        "rf2",
        "sf1",
        "sf2",
    ),
)


ANLAGEN_4 = (
    ANLAGE_4_0,
    ANLAGE_4_1,
    ANLAGE_4_2,
    ANLAGE_4_3,
    ANLAGE_4_5,
)

# ########### Anlage 5.0 #############
ANLAGE_5_0 = ConfigurationDefinition(
    code=50,
    display_code="5.0",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.PRECONTROL,
        rk2_role=ControlCircuitRole.HEATING,
        rk3_role=ControlCircuitRole.HEATING,
    ),
    functional_sensor_roles=(
        "af1",
        "af2",
        "vf1",
        "vf2",
        "vf3",
        "ruef1",
        "ruef2",
        "ruef3",
        "rf2",
        "rf3",
    ),
)


# ########### Anlage 5.1 #############
ANLAGE_5_1 = ConfigurationDefinition(
    code=51,
    display_code="5.1",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.PRECONTROL,
        rk2_role=ControlCircuitRole.HEATING,
        rk3_role=ControlCircuitRole.HEATING,
        rk4_role=ControlCircuitRole.DOMESTIC_HOT_WATER,
        circulation=True,
    ),
    functional_sensor_roles=(
        "af1",
        "af2",
        "vf1",
        "vf2",
        "vf3",
        "vf4",
        "ruef1",
        "ruef2",
        "ruef3",
        "rf2",
        "rf3",
        "sf1",
        "sf2",
    ),
)


# ########### Anlage 5.2 #############
ANLAGE_5_2 = ConfigurationDefinition(
    code=52,
    display_code="5.2",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.PRECONTROL,
        rk2_role=ControlCircuitRole.HEATING,
        rk3_role=ControlCircuitRole.HEATING,
        rk4_role=ControlCircuitRole.DOMESTIC_HOT_WATER,
        circulation=True,
        heat_exchanger=True,
    ),
    functional_sensor_roles=(
        "af1",
        "af2",
        "vf1",
        "vf2",
        "vf3",
        "vf4",
        "ruef1",
        "ruef2",
        "ruef3",
        "rf2",
        "rf3",
        "sf1",
        "sf2",
    ),
)


# ########### Anlage 5.9 #############
ANLAGE_5_9 = ConfigurationDefinition(
    code=59,
    display_code="5.9",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.BUFFER_TANK,
        rk2_role=ControlCircuitRole.HEATING,
        rk3_role=ControlCircuitRole.HEATING,
        rk4_role=ControlCircuitRole.DOMESTIC_HOT_WATER,
        circulation=True,
        buffer_tank=True,
    ),
    functional_sensor_roles=(
        "af1",
        "af2",
        "vf1",
        "vf2",
        "vf3",
        "vf4",
        "ruef1",
        "ruef2",
        "ruef3",
        "rf2",
        "rf3",
        "sf1",
        "sf2",
    ),
)


ANLAGEN_5 = (
    ANLAGE_5_0,
    ANLAGE_5_1,
    ANLAGE_5_2,
    ANLAGE_5_9,
)

# ########### Anlage 6.0 #############
ANLAGE_6_0 = ConfigurationDefinition(
    code=60,
    display_code="6.0",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.HEATING,
        rk2_role=ControlCircuitRole.HEATING,
        rk3_role=ControlCircuitRole.HEATING,
    ),
    functional_sensor_roles=(
        "af1",
        "af2",
        "vf1",
        "vf2",
        "vf3",
        "ruef1",
        "ruef2",
        "ruef3",
        "rf1",
        "rf2",
        "rf3",
    ),
)


# ########### Anlage 6.1 #############
ANLAGE_6_1 = ConfigurationDefinition(
    code=61,
    display_code="6.1",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.HEATING,
        rk2_role=ControlCircuitRole.HEATING,
        rk3_role=ControlCircuitRole.HEATING,
        rk4_role=ControlCircuitRole.DOMESTIC_HOT_WATER,
        circulation=True,
    ),
    functional_sensor_roles=(
        "af1",
        "af2",
        "vf1",
        "vf2",
        "vf3",
        "vf4",
        "ruef1",
        "ruef2",
        "ruef3",
        "rf1",
        "rf2",
        "rf3",
        "sf1",
        "sf2",
    ),
)


ANLAGEN_6 = (
    ANLAGE_6_0,
    ANLAGE_6_1,
)

# ########### Anlage 7.1 #############
ANLAGE_7_1 = ConfigurationDefinition(
    code=71,
    display_code="7.1",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.PRECONTROL,
        rk4_role=ControlCircuitRole.DOMESTIC_HOT_WATER,
        circulation=True,
        dhw_valve_control_circuit=2,
    ),
    functional_sensor_roles=(
        "af1",
        "vf1",
        "vf2",
        "vf4",
        "ruef1",
        "ruef2",
        "sf1",
        "sf2",
    ),
)


# ########### Anlage 7.2 #############
ANLAGE_7_2 = ConfigurationDefinition(
    code=72,
    display_code="7.2",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.PRECONTROL,
        rk4_role=ControlCircuitRole.DOMESTIC_HOT_WATER,
        circulation=True,
        heat_exchanger=True,
        dhw_valve_control_circuit=2,
    ),
    functional_sensor_roles=(
        "af1",
        "vf1",
        "vf2",
        "vf4",
        "ruef1",
        "ruef2",
        "sf1",
        "sf2",
    ),
)


ANLAGEN_7 = (
    ANLAGE_7_1,
    ANLAGE_7_2,
)

# ########### Anlage 8.1 #############
ANLAGE_8_1 = ConfigurationDefinition(
    code=81,
    display_code="8.1",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.HEATING,
        rk4_role=ControlCircuitRole.DOMESTIC_HOT_WATER,
        circulation=True,
        dhw_valve_control_circuit=2,
    ),
    functional_sensor_roles=(
        "af1",
        "vf1",
        "vf2",
        "vf4",
        "ruef1",
        "ruef2",
        "rf1",
        "sf1",
        "sf2",
    ),
)


# ########### Anlage 8.2 #############
ANLAGE_8_2 = ConfigurationDefinition(
    code=82,
    display_code="8.2",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.HEATING,
        rk4_role=ControlCircuitRole.DOMESTIC_HOT_WATER,
        circulation=True,
        heat_exchanger=True,
        dhw_valve_control_circuit=2,
    ),
    functional_sensor_roles=(
        "af1",
        "vf1",
        "vf2",
        "vf4",
        "ruef1",
        "ruef2",
        "rf1",
        "sf1",
        "sf2",
    ),
)


ANLAGEN_8 = (
    ANLAGE_8_1,
    ANLAGE_8_2,
)

# ########### Anlage 9.1 #############
ANLAGE_9_1 = ConfigurationDefinition(
    code=91,
    display_code="9.1",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.PRECONTROL,
        rk3_role=ControlCircuitRole.HEATING,
        rk4_role=ControlCircuitRole.DOMESTIC_HOT_WATER,
        circulation=True,
        dhw_valve_control_circuit=2,
    ),
    functional_sensor_roles=(
        "af1",
        "af2",
        "vf1",
        "vf2",
        "vf3",
        "vf4",
        "ruef1",
        "ruef2",
        "ruef3",
        "rf3",
        "sf1",
        "sf2",
    ),
)


# ########### Anlage 9.2 #############
ANLAGE_9_2 = ConfigurationDefinition(
    code=92,
    display_code="9.2",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.PRECONTROL,
        rk3_role=ControlCircuitRole.HEATING,
        rk4_role=ControlCircuitRole.DOMESTIC_HOT_WATER,
        circulation=True,
        heat_exchanger=True,
        dhw_valve_control_circuit=2,
    ),
    functional_sensor_roles=(
        "af1",
        "af2",
        "vf1",
        "vf2",
        "vf3",
        "vf4",
        "ruef1",
        "ruef2",
        "ruef3",
        "rf3",
        "sf1",
        "sf2",
    ),
)


# ########### Anlage 9.5 #############
ANLAGE_9_5 = ConfigurationDefinition(
    code=95,
    display_code="9.5",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.HEATING,
        rk3_role=ControlCircuitRole.HEATING,
        rk4_role=ControlCircuitRole.DOMESTIC_HOT_WATER,
        circulation=True,
        dhw_valve_control_circuit=2,
    ),
    functional_sensor_roles=(
        "af1",
        "af2",
        "vf1",
        "vf2",
        "vf3",
        "vf4",
        "ruef1",
        "ruef2",
        "ruef3",
        "rf1",
        "rf3",
        "sf1",
        "sf2",
    ),
)


# ########### Anlage 9.6 #############
ANLAGE_9_6 = ConfigurationDefinition(
    code=96,
    display_code="9.6",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.HEATING,
        rk3_role=ControlCircuitRole.HEATING,
        rk4_role=ControlCircuitRole.DOMESTIC_HOT_WATER,
        circulation=True,
        heat_exchanger=True,
        dhw_valve_control_circuit=2,
    ),
    functional_sensor_roles=(
        "af1",
        "af2",
        "vf1",
        "vf2",
        "vf3",
        "vf4",
        "ruef1",
        "ruef2",
        "ruef3",
        "rf1",
        "rf3",
        "sf1",
        "sf2",
    ),
)


ANLAGEN_9 = (
    ANLAGE_9_1,
    ANLAGE_9_2,
    ANLAGE_9_5,
    ANLAGE_9_6,
)

# ########### Anlage 10.0 #############
ANLAGE_10_0 = ConfigurationDefinition(
    code=100,
    display_code="10.0",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.HEATING,
        rk2_role=ControlCircuitRole.HEATING,
    ),
    functional_sensor_roles=(
        "af1",
        "af2",
        "vf1",
        "vf2",
        "ruef1",
        "ruef2",
        "rf1",
        "rf2",
    ),
)


# ########### Anlage 10.1 #############
ANLAGE_10_1 = ConfigurationDefinition(
    code=101,
    display_code="10.1",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.HEATING,
        rk2_role=ControlCircuitRole.HEATING,
        rk4_role=ControlCircuitRole.DOMESTIC_HOT_WATER,
        circulation=True,
    ),
    functional_sensor_roles=(
        "af1",
        "af2",
        "vf1",
        "vf2",
        "vf4",
        "ruef1",
        "ruef2",
        "rf1",
        "rf2",
        "sf1",
        "sf2",
    ),
)


# ########### Anlage 10.2 #############
ANLAGE_10_2 = ConfigurationDefinition(
    code=102,
    display_code="10.2",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.HEATING,
        rk2_role=ControlCircuitRole.HEATING,
        rk4_role=ControlCircuitRole.DOMESTIC_HOT_WATER,
        circulation=True,
        heat_exchanger=True,
    ),
    functional_sensor_roles=(
        "af1",
        "af2",
        "vf1",
        "vf2",
        "vf4",
        "ruef1",
        "ruef2",
        "rf1",
        "rf2",
        "sf1",
        "sf2",
    ),
)


# ########### Anlage 10.3 #############
ANLAGE_10_3 = ConfigurationDefinition(
    code=103,
    display_code="10.3",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.HEATING,
        rk2_role=ControlCircuitRole.HEATING,
        rk4_role=ControlCircuitRole.DOMESTIC_HOT_WATER,
        circulation=True,
        solar=True,
    ),
    functional_sensor_roles=(
        "af1",
        "af2",
        "vf1",
        "vf2",
        "vf3",
        "vf4",
        "ruef1",
        "ruef2",
        "rf1",
        "rf2",
        "sf1",
        "sf2",
        "sf3",
    ),
)


# ########### Anlage 10.5 #############
ANLAGE_10_5 = ConfigurationDefinition(
    code=105,
    display_code="10.5",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.PRECONTROL,
        rk2_role=ControlCircuitRole.PRECONTROL,
    ),
    functional_sensor_roles=(
        "af1",
        "af2",
        "vf1",
        "vf2",
        "ruef1",
        "ruef2",
    ),
)


ANLAGEN_10 = (
    ANLAGE_10_0,
    ANLAGE_10_1,
    ANLAGE_10_2,
    ANLAGE_10_3,
    ANLAGE_10_5,
)

# ########### Anlage 11.0 #############
ANLAGE_11_0 = ConfigurationDefinition(
    code=110,
    display_code="11.0",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.HEATING,
        rk4_role=ControlCircuitRole.DOMESTIC_HOT_WATER,
        circulation=True,
        dhw_valve_control_circuit=2,
    ),
    functional_sensor_roles=(
        "af1",
        "vf1",
        "vf4",
        "ruef1",
        "ruef2",
        "rf1",
        "sf1",
    ),
)


# ########### Anlage 11.1 #############
ANLAGE_11_1 = ConfigurationDefinition(
    code=111,
    display_code="11.1",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.HEATING,
        rk4_role=ControlCircuitRole.DOMESTIC_HOT_WATER,
        circulation=True,
        dhw_valve_control_circuit=2,
    ),
    functional_sensor_roles=(
        "af1",
        "vf1",
        "vf2",
        "vf4",
        "ruef1",
        "ruef2",
        "rf1",
        "sf1",
        "sf2",
    ),
)


# ########### Anlage 11.2 #############
ANLAGE_11_2 = ConfigurationDefinition(
    code=112,
    display_code="11.2",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.HEATING,
        rk4_role=ControlCircuitRole.DOMESTIC_HOT_WATER,
        circulation=True,
        heat_exchanger=True,
        dhw_valve_control_circuit=2,
    ),
    functional_sensor_roles=(
        "af1",
        "vf1",
        "vf2",
        "vf4",
        "ruef1",
        "ruef2",
        "rf1",
        "sf1",
        "sf2",
    ),
)


# ########### Anlage 11.3 #############
ANLAGE_11_3 = ConfigurationDefinition(
    code=113,
    display_code="11.3",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.HEATING,
        rk4_role=ControlCircuitRole.DOMESTIC_HOT_WATER,
        circulation=True,
        solar=True,
        dhw_valve_control_circuit=2,
    ),
    functional_sensor_roles=(
        "af1",
        "vf1",
        "vf3",
        "vf4",
        "ruef1",
        "ruef2",
        "rf1",
        "sf1",
        "sf3",
    ),
)


# ########### Anlage 11.4 #############
ANLAGE_11_4 = ConfigurationDefinition(
    code=114,
    display_code="11.4",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.HEATING,
        rk4_role=ControlCircuitRole.DOMESTIC_HOT_WATER,
        circulation=True,
        solar=True,
        dhw_valve_control_circuit=2,
    ),
    functional_sensor_roles=(
        "af1",
        "vf1",
        "vf2",
        "vf3",
        "vf4",
        "ruef1",
        "ruef2",
        "rf1",
        "sf1",
        "sf2",
        "sf3",
    ),
)


# ########### Anlage 11.5 #############
ANLAGE_11_5 = ConfigurationDefinition(
    code=115,
    display_code="11.5",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.HEATING,
        rk4_role=ControlCircuitRole.DOMESTIC_HOT_WATER,
        circulation=True,
        dhw_valve_control_circuit=2,
    ),
    functional_sensor_roles=(
        "af1",
        "vf1",
        "vf2",
        "vf4",
        "ruef1",
        "ruef2",
        "rf1",
        "sf1",
        "sf2",
    ),
)


# ########### Anlage 11.6 #############
ANLAGE_11_6 = ConfigurationDefinition(
    code=116,
    display_code="11.6",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.HEATING,
        rk4_role=ControlCircuitRole.DOMESTIC_HOT_WATER,
        heat_exchanger=True,
        dhw_valve_control_circuit=2,
    ),
    functional_sensor_roles=(
        "af1",
        "vf1",
        "vf2",
        "vf4",
        "ruef1",
        "ruef2",
        "rf1",
        "sf1",
        "sf2",
    ),
)


# ########### Anlage 11.9 #############
ANLAGE_11_9 = ConfigurationDefinition(
    code=119,
    display_code="11.9",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.HEATING,
        rk4_role=ControlCircuitRole.DOMESTIC_HOT_WATER,
        circulation=True,
        heat_exchanger=True,
        dhw_valve_control_circuit=2,
    ),
    functional_sensor_roles=(
        "af1",
        "vf1",
        "vf2",
        "vf4",
        "ruef1",
        "ruef2",
        "rf1",
        "sf1",
        "sf2",
    ),
)


ANLAGEN_11 = (
    ANLAGE_11_0,
    ANLAGE_11_1,
    ANLAGE_11_2,
    ANLAGE_11_3,
    ANLAGE_11_4,
    ANLAGE_11_5,
    ANLAGE_11_6,
    ANLAGE_11_9,
)

# ########### Anlage 12.0 #############
ANLAGE_12_0 = ConfigurationDefinition(
    code=120,
    display_code="12.0",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.PRECONTROL,
        rk3_role=ControlCircuitRole.HEATING,
        rk4_role=ControlCircuitRole.DOMESTIC_HOT_WATER,
        circulation=True,
        dhw_valve_control_circuit=2,
    ),
    functional_sensor_roles=(
        "af1",
        "af2",
        "vf1",
        "vf3",
        "vf4",
        "ruef1",
        "ruef2",
        "ruef3",
        "rf3",
        "sf1",
    ),
)


# ########### Anlage 12.1 #############
ANLAGE_12_1 = ConfigurationDefinition(
    code=121,
    display_code="12.1",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.PRECONTROL,
        rk3_role=ControlCircuitRole.HEATING,
        rk4_role=ControlCircuitRole.DOMESTIC_HOT_WATER,
        circulation=True,
        dhw_valve_control_circuit=2,
    ),
    functional_sensor_roles=(
        "af1",
        "af2",
        "vf1",
        "vf2",
        "vf3",
        "vf4",
        "ruef1",
        "ruef2",
        "ruef3",
        "rf3",
        "sf1",
        "sf2",
    ),
)


# ########### Anlage 12.2 #############
ANLAGE_12_2 = ConfigurationDefinition(
    code=122,
    display_code="12.2",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.PRECONTROL,
        rk3_role=ControlCircuitRole.HEATING,
        rk4_role=ControlCircuitRole.DOMESTIC_HOT_WATER,
        circulation=True,
        heat_exchanger=True,
        dhw_valve_control_circuit=2,
    ),
    functional_sensor_roles=(
        "af1",
        "af2",
        "vf1",
        "vf2",
        "vf3",
        "vf4",
        "ruef1",
        "ruef2",
        "ruef3",
        "rf3",
        "sf1",
        "sf2",
    ),
)


# ########### Anlage 12.9 #############
ANLAGE_12_9 = ConfigurationDefinition(
    code=129,
    display_code="12.9",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.PRECONTROL,
        rk3_role=ControlCircuitRole.HEATING,
        rk4_role=ControlCircuitRole.DOMESTIC_HOT_WATER,
        circulation=True,
        heat_exchanger=True,
        dhw_valve_control_circuit=2,
    ),
    functional_sensor_roles=(
        "af1",
        "af2",
        "vf1",
        "vf2",
        "vf3",
        "vf4",
        "ruef1",
        "ruef2",
        "ruef3",
        "rf3",
        "sf1",
        "sf2",
    ),
)


ANLAGEN_12 = (
    ANLAGE_12_0,
    ANLAGE_12_1,
    ANLAGE_12_2,
    ANLAGE_12_9,
)

# ########### Anlage 13.0 #############
ANLAGE_13_0 = ConfigurationDefinition(
    code=130,
    display_code="13.0",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.HEATING,
        rk3_role=ControlCircuitRole.HEATING,
        rk4_role=ControlCircuitRole.DOMESTIC_HOT_WATER,
        circulation=True,
        dhw_valve_control_circuit=2,
    ),
    functional_sensor_roles=(
        "af1",
        "af2",
        "vf1",
        "vf3",
        "vf4",
        "ruef1",
        "ruef2",
        "ruef3",
        "rf1",
        "rf3",
        "sf1",
    ),
)


# ########### Anlage 13.1 #############
ANLAGE_13_1 = ConfigurationDefinition(
    code=131,
    display_code="13.1",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.HEATING,
        rk3_role=ControlCircuitRole.HEATING,
        rk4_role=ControlCircuitRole.DOMESTIC_HOT_WATER,
        circulation=True,
        dhw_valve_control_circuit=2,
    ),
    functional_sensor_roles=(
        "af1",
        "af2",
        "vf1",
        "vf2",
        "vf3",
        "vf4",
        "ruef1",
        "ruef2",
        "ruef3",
        "rf1",
        "rf3",
        "sf1",
        "sf2",
    ),
)


# ########### Anlage 13.2 #############
ANLAGE_13_2 = ConfigurationDefinition(
    code=132,
    display_code="13.2",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.HEATING,
        rk3_role=ControlCircuitRole.HEATING,
        rk4_role=ControlCircuitRole.DOMESTIC_HOT_WATER,
        circulation=True,
        heat_exchanger=True,
        dhw_valve_control_circuit=2,
    ),
    functional_sensor_roles=(
        "af1",
        "af2",
        "vf1",
        "vf2",
        "vf3",
        "vf4",
        "ruef1",
        "ruef2",
        "ruef3",
        "rf1",
        "rf3",
        "sf1",
        "sf2",
    ),
)


# ########### Anlage 13.6 #############
ANLAGE_13_6 = ConfigurationDefinition(
    code=136,
    display_code="13.6",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.HEATING,
        rk3_role=ControlCircuitRole.HEATING,
        rk4_role=ControlCircuitRole.DOMESTIC_HOT_WATER,
        heat_exchanger=True,
        dhw_valve_control_circuit=2,
    ),
    functional_sensor_roles=(
        "af1",
        "af2",
        "vf1",
        "vf2",
        "vf3",
        "vf4",
        "ruef1",
        "ruef2",
        "ruef3",
        "rf1",
        "rf3",
        "sf1",
        "sf2",
    ),
)


# ########### Anlage 13.9 #############
ANLAGE_13_9 = ConfigurationDefinition(
    code=139,
    display_code="13.9",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.HEATING,
        rk3_role=ControlCircuitRole.HEATING,
        rk4_role=ControlCircuitRole.DOMESTIC_HOT_WATER,
        circulation=True,
        heat_exchanger=True,
        dhw_valve_control_circuit=2,
    ),
    functional_sensor_roles=(
        "af1",
        "af2",
        "vf1",
        "vf2",
        "vf3",
        "vf4",
        "ruef1",
        "ruef2",
        "ruef3",
        "rf1",
        "rf3",
        "sf1",
        "sf2",
    ),
)


ANLAGEN_13 = (
    ANLAGE_13_0,
    ANLAGE_13_1,
    ANLAGE_13_2,
    ANLAGE_13_6,
    ANLAGE_13_9,
)

# ########### Anlage 14.1 #############
ANLAGE_14_1 = ConfigurationDefinition(
    code=141,
    display_code="14.1",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.BUFFER_TANK,
        rk4_role=ControlCircuitRole.DOMESTIC_HOT_WATER,
        circulation=True,
        buffer_tank=True,
    ),
    functional_sensor_roles=(
        "af1",
        "vf1",
        "vf4",
        "ruef1",
        "sf1",
        "sf2",
        "sf3",
    ),
)


# ########### Anlage 14.2 #############
ANLAGE_14_2 = ConfigurationDefinition(
    code=142,
    display_code="14.2",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.BUFFER_TANK,
        rk4_role=ControlCircuitRole.DOMESTIC_HOT_WATER,
        circulation=True,
        buffer_tank=True,
        heat_exchanger=True,
    ),
    functional_sensor_roles=(
        "af1",
        "vf1",
        "vf4",
        "ruef1",
        "sf1",
        "sf2",
        "sf3",
    ),
)


# ########### Anlage 14.3 #############
ANLAGE_14_3 = ConfigurationDefinition(
    code=143,
    display_code="14.3",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.BUFFER_TANK,
        rk4_role=ControlCircuitRole.DOMESTIC_HOT_WATER,
        circulation=True,
        solar=True,
        buffer_tank=True,
    ),
    functional_sensor_roles=(
        "af1",
        "vf1",
        "vf4",
        "ruef1",
        "ruef2",
        "sf1",
        "sf2",
        "sf3",
        "sf4",
    ),
)


ANLAGEN_14 = (
    ANLAGE_14_1,
    ANLAGE_14_2,
    ANLAGE_14_3,
)

# ########### Anlage 15.0 #############
ANLAGE_15_0 = ConfigurationDefinition(
    code=150,
    display_code="15.0",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.BUFFER_TANK,
        rk3_role=ControlCircuitRole.HEATING,
        rk4_role=ControlCircuitRole.DOMESTIC_HOT_WATER,
        circulation=True,
        buffer_tank=True,
        heat_exchanger=True,
    ),
    functional_sensor_roles=(
        "af1",
        "af2",
        "vf1",
        "vf3",
        "vf4",
        "ruef1",
        "ruef3",
        "rf3",
        "sf1",
        "sf2",
        "sf3",
    ),
)


# ########### Anlage 15.1 #############
ANLAGE_15_1 = ConfigurationDefinition(
    code=151,
    display_code="15.1",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.BUFFER_TANK,
        rk3_role=ControlCircuitRole.HEATING,
        rk4_role=ControlCircuitRole.DOMESTIC_HOT_WATER,
        circulation=True,
        buffer_tank=True,
    ),
    functional_sensor_roles=(
        "af1",
        "af2",
        "vf1",
        "vf3",
        "vf4",
        "ruef1",
        "ruef3",
        "rf3",
        "sf1",
        "sf2",
        "sf3",
    ),
)


# ########### Anlage 15.2 #############
ANLAGE_15_2 = ConfigurationDefinition(
    code=152,
    display_code="15.2",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.BUFFER_TANK,
        rk3_role=ControlCircuitRole.HEATING,
        rk4_role=ControlCircuitRole.DOMESTIC_HOT_WATER,
        circulation=True,
        buffer_tank=True,
        heat_exchanger=True,
    ),
    functional_sensor_roles=(
        "af1",
        "af2",
        "vf1",
        "vf3",
        "vf4",
        "ruef1",
        "ruef3",
        "rf3",
        "sf1",
        "sf2",
        "sf3",
    ),
)


# ########### Anlage 15.3 #############
ANLAGE_15_3 = ConfigurationDefinition(
    code=153,
    display_code="15.3",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.BUFFER_TANK,
        rk3_role=ControlCircuitRole.HEATING,
        rk4_role=ControlCircuitRole.DOMESTIC_HOT_WATER,
        circulation=True,
        solar=True,
        buffer_tank=True,
    ),
    functional_sensor_roles=(
        "af1",
        "af2",
        "vf1",
        "vf3",
        "vf4",
        "ruef1",
        "ruef2",
        "ruef3",
        "rf3",
        "sf1",
        "sf2",
        "sf3",
        "sf4",
    ),
)


# ########### Anlage 15.4 #############
ANLAGE_15_4 = ConfigurationDefinition(
    code=154,
    display_code="15.4",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.BUFFER_TANK,
        rk3_role=ControlCircuitRole.HEATING,
        rk4_role=ControlCircuitRole.DOMESTIC_HOT_WATER,
        circulation=True,
        buffer_tank=True,
    ),
    functional_sensor_roles=(
        "af1",
        "af2",
        "vf1",
        "vf3",
        "vf4",
        "ruef1",
        "ruef3",
        "rf3",
        "sf1",
        "sf2",
        "sf3",
    ),
)


# ########### Anlage 15.5 #############
ANLAGE_15_5 = ConfigurationDefinition(
    code=155,
    display_code="15.5",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.BUFFER_TANK,
        rk3_role=ControlCircuitRole.HEATING,
        rk4_role=ControlCircuitRole.DOMESTIC_HOT_WATER,
        circulation=True,
        buffer_tank=True,
        heat_exchanger=True,
    ),
    functional_sensor_roles=(
        "af1",
        "af2",
        "vf1",
        "vf3",
        "vf4",
        "ruef1",
        "ruef3",
        "rf3",
        "sf1",
        "sf2",
        "sf3",
    ),
)


ANLAGEN_15 = (
    ANLAGE_15_0,
    ANLAGE_15_1,
    ANLAGE_15_2,
    ANLAGE_15_3,
    ANLAGE_15_4,
    ANLAGE_15_5,
)

# ########### Anlage 16.0 #############
ANLAGE_16_0 = ConfigurationDefinition(
    code=160,
    display_code="16.0",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.BUFFER_TANK,
        buffer_tank=True,
    ),
    functional_sensor_roles=(
        "af1",
        "vf1",
        "ruef1",
        "sf1",
        "sf2",
    ),
)


# ########### Anlage 16.1 #############
ANLAGE_16_1 = ConfigurationDefinition(
    code=161,
    display_code="16.1",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.BUFFER_TANK,
        rk2_role=ControlCircuitRole.HEATING,
        buffer_tank=True,
    ),
    functional_sensor_roles=(
        "af1",
        "af2",
        "vf1",
        "vf2",
        "ruef1",
        "ruef2",
        "rf2",
        "sf1",
        "sf2",
    ),
)


# ########### Anlage 16.2 #############
ANLAGE_16_2 = ConfigurationDefinition(
    code=162,
    display_code="16.2",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.BUFFER_TANK,
        buffer_tank=True,
    ),
    functional_sensor_roles=(
        "af1",
        "vf1",
        "ruef1",
        "sf1",
        "sf2",
    ),
)


# ########### Anlage 16.3 #############
ANLAGE_16_3 = ConfigurationDefinition(
    code=163,
    display_code="16.3",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.BUFFER_TANK,
        solar=True,
        buffer_tank=True,
    ),
    functional_sensor_roles=(
        "af1",
        "vf1",
        "vf3",
        "ruef1",
        "sf1",
        "sf2",
        "sf3",
    ),
)


# ########### Anlage 16.4 #############
ANLAGE_16_4 = ConfigurationDefinition(
    code=164,
    display_code="16.4",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.BUFFER_TANK,
        solar=True,
        buffer_tank=True,
    ),
    functional_sensor_roles=(
        "af1",
        "vf1",
        "vf3",
        "ruef1",
        "sf1",
        "sf2",
        "sf3",
    ),
)


# ########### Anlage 16.5 #############
ANLAGE_16_5 = ConfigurationDefinition(
    code=165,
    display_code="16.5",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.BUFFER_TANK,
        rk3_role=ControlCircuitRole.HEATING,
        buffer_tank=True,
    ),
    functional_sensor_roles=(
        "af1",
        "af2",
        "vf1",
        "vf3",
        "ruef1",
        "ruef3",
        "rf3",
        "sf1",
        "sf2",
    ),
)


# ########### Anlage 16.6 #############
ANLAGE_16_6 = ConfigurationDefinition(
    code=166,
    display_code="16.6",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.BUFFER_TANK,
        rk2_role=ControlCircuitRole.HEATING,
        solar=True,
        buffer_tank=True,
    ),
    functional_sensor_roles=(
        "af1",
        "af2",
        "vf1",
        "vf2",
        "vf3",
        "ruef1",
        "ruef2",
        "rf2",
        "sf1",
        "sf2",
        "sf3",
    ),
)


# ########### Anlage 16.7 #############
ANLAGE_16_7 = ConfigurationDefinition(
    code=167,
    display_code="16.7",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.BUFFER_TANK,
        rk3_role=ControlCircuitRole.HEATING,
        solar=True,
        buffer_tank=True,
    ),
    functional_sensor_roles=(
        "af1",
        "af2",
        "vf1",
        "vf3",
        "ruef1",
        "ruef3",
        "rf3",
        "sf1",
        "sf2",
        "sf3",
    ),
)


# ########### Anlage 16.8 #############
ANLAGE_16_8 = ConfigurationDefinition(
    code=168,
    display_code="16.8",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.BUFFER_TANK,
        rk2_role=ControlCircuitRole.HEATING,
        rk3_role=ControlCircuitRole.HEATING,
        buffer_tank=True,
    ),
    functional_sensor_roles=(
        "af1",
        "af2",
        "vf1",
        "vf2",
        "vf3",
        "ruef1",
        "ruef2",
        "ruef3",
        "rf2",
        "rf3",
        "sf1",
        "sf2",
    ),
)


ANLAGEN_16 = (
    ANLAGE_16_0,
    ANLAGE_16_1,
    ANLAGE_16_2,
    ANLAGE_16_3,
    ANLAGE_16_4,
    ANLAGE_16_5,
    ANLAGE_16_6,
    ANLAGE_16_7,
    ANLAGE_16_8,
)

# ########### Anlage 17.1 #############
ANLAGE_17_1 = ConfigurationDefinition(
    code=171,
    display_code="17.1",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.BUFFER_TANK,
        rk2_role=ControlCircuitRole.HEATING,
        rk4_role=ControlCircuitRole.DOMESTIC_HOT_WATER,
        circulation=True,
        buffer_tank=True,
    ),
    functional_sensor_roles=(
        "af1",
        "af2",
        "vf1",
        "vf2",
        "vf4",
        "ruef1",
        "ruef2",
        "rf2",
        "sf1",
        "sf2",
    ),
)


# ########### Anlage 17.8 #############
ANLAGE_17_8 = ConfigurationDefinition(
    code=178,
    display_code="17.8",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.BUFFER_TANK,
        rk2_role=ControlCircuitRole.HEATING,
        rk3_role=ControlCircuitRole.HEATING,
        rk4_role=ControlCircuitRole.DOMESTIC_HOT_WATER,
        circulation=True,
        buffer_tank=True,
    ),
    functional_sensor_roles=(
        "af1",
        "af2",
        "vf1",
        "vf2",
        "vf3",
        "vf4",
        "ruef1",
        "ruef2",
        "ruef3",
        "rf2",
        "rf3",
        "sf1",
        "sf2",
    ),
)


ANLAGEN_17 = (
    ANLAGE_17_1,
    ANLAGE_17_8,
)

# ########### Anlage 18.1 #############
ANLAGE_18_1 = ConfigurationDefinition(
    code=181,
    display_code="18.1",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.BUFFER_TANK,
        rk2_role=ControlCircuitRole.HEATING,
        rk4_role=ControlCircuitRole.DOMESTIC_HOT_WATER,
        circulation=True,
        buffer_tank=True,
    ),
    functional_sensor_roles=(
        "af1",
        "af2",
        "vf1",
        "vf2",
        "vf4",
        "ruef1",
        "ruef2",
        "rf2",
        "sf1",
        "sf2",
    ),
)


ANLAGEN_18 = (ANLAGE_18_1,)

# Static hydronic configurations for TROVIS Anlage 19.x.
#
# Anlage 19.0 is sourced from ``layout_expert.xml``. The current EB 5578-E
# 3.10.xx appendix sequence jumps from Anlage 18.1 to Anlage 20.0.

# ########### Anlage 19.0 #############
ANLAGE_19_0 = ConfigurationDefinition(
    code=190,
    display_code="19.0",
    topology=ConfigurationTopology(
        # Anlage 19.0 role semantics remain unresolved; preserve
        # the legacy occupied Rk1/Rk2 behavior until reviewed.
        rk1_role=ControlCircuitRole.HEATING,
        rk2_role=ControlCircuitRole.HEATING,
        buffer_tank=True,
    ),
    functional_sensor_roles=(
        "af1",
        "af2",
        "vf1",
        "vf2",
        "ruef1",
        "ruef2",
        "rf1",
        "rf2",
        "sf3",
    ),
)


ANLAGEN_19 = (ANLAGE_19_0,)

# ########### Anlage 20.0 #############
ANLAGE_20_0 = ConfigurationDefinition(
    code=200,
    display_code="20.0",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.BUFFER_TANK,
        rk3_role=ControlCircuitRole.HEATING,
        rk4_role=ControlCircuitRole.DOMESTIC_HOT_WATER,
        circulation=True,
        buffer_tank=True,
        dhw_valve_control_circuit=2,
    ),
    functional_sensor_roles=(
        "af1",
        "af2",
        "vf2",
        "vf3",
        "vf4",
        "ruef1",
        "ruef2",
        "ruef3",
        "rf3",
        "sf1",
        "sf2",
    ),
)


ANLAGEN_20 = (ANLAGE_20_0,)

# ########### Anlage 21.0 #############
ANLAGE_21_0 = ConfigurationDefinition(
    code=210,
    display_code="21.0",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.HEATING,
        rk3_role=ControlCircuitRole.HEATING,
        rk4_role=ControlCircuitRole.DOMESTIC_HOT_WATER,
        circulation=True,
        dhw_valve_control_circuit=2,
    ),
    functional_sensor_roles=(
        "af1",
        "af2",
        "vf1",
        "vf3",
        "vf4",
        "ruef1",
        "ruef2",
        "ruef3",
        "rf1",
        "rf3",
        "sf1",
    ),
)


# ########### Anlage 21.1 #############
ANLAGE_21_1 = ConfigurationDefinition(
    code=211,
    display_code="21.1",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.HEATING,
        rk3_role=ControlCircuitRole.HEATING,
        rk4_role=ControlCircuitRole.DOMESTIC_HOT_WATER,
        circulation=True,
        dhw_valve_control_circuit=2,
    ),
    functional_sensor_roles=(
        "af1",
        "af2",
        "vf1",
        "vf2",
        "vf3",
        "vf4",
        "ruef1",
        "ruef2",
        "ruef3",
        "rf1",
        "rf3",
        "sf1",
        "sf2",
    ),
)


# ########### Anlage 21.2 #############
ANLAGE_21_2 = ConfigurationDefinition(
    code=212,
    display_code="21.2",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.HEATING,
        rk3_role=ControlCircuitRole.HEATING,
        rk4_role=ControlCircuitRole.DOMESTIC_HOT_WATER,
        circulation=True,
        heat_exchanger=True,
        dhw_valve_control_circuit=2,
    ),
    functional_sensor_roles=(
        "af1",
        "af2",
        "vf1",
        "vf2",
        "vf3",
        "vf4",
        "ruef1",
        "ruef2",
        "ruef3",
        "rf1",
        "rf3",
        "sf1",
        "sf2",
    ),
)


# ########### Anlage 21.9 #############
ANLAGE_21_9 = ConfigurationDefinition(
    code=219,
    display_code="21.9",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.HEATING,
        rk3_role=ControlCircuitRole.HEATING,
        rk4_role=ControlCircuitRole.DOMESTIC_HOT_WATER,
        circulation=True,
        heat_exchanger=True,
        dhw_valve_control_circuit=2,
    ),
    functional_sensor_roles=(
        "af1",
        "af2",
        "vf1",
        "vf2",
        "vf3",
        "vf4",
        "ruef1",
        "ruef2",
        "ruef3",
        "rf1",
        "rf3",
        "sf1",
        "sf2",
    ),
)


ANLAGEN_21 = (
    ANLAGE_21_0,
    ANLAGE_21_1,
    ANLAGE_21_2,
    ANLAGE_21_9,
)

# ########### Anlage 25.0 #############
ANLAGE_25_0 = ConfigurationDefinition(
    code=250,
    display_code="25.0",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.HEATING,
        rk2_role=ControlCircuitRole.HEATING,
        rk3_role=ControlCircuitRole.HEATING,
    ),
    functional_sensor_roles=(
        "af1",
        "af2",
        "vf1",
        "vf2",
        "vf3",
        "ruef1",
        "ruef2",
        "ruef3",
        "rf1",
        "rf2",
        "rf3",
    ),
)


# ########### Anlage 25.5 #############
ANLAGE_25_5 = ConfigurationDefinition(
    code=255,
    display_code="25.5",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.PRECONTROL,
        rk2_role=ControlCircuitRole.PRECONTROL,
        rk3_role=ControlCircuitRole.PRECONTROL,
    ),
    functional_sensor_roles=(
        "af1",
        "af2",
        "vf1",
        "vf2",
        "vf3",
        "ruef1",
        "ruef2",
        "ruef3",
    ),
)


ANLAGEN_25 = (
    ANLAGE_25_0,
    ANLAGE_25_5,
)

# ########### Anlage 27.1 #############
ANLAGE_27_1 = ConfigurationDefinition(
    code=271,
    display_code="27.1",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.BUFFER_TANK,
        rk2_role=ControlCircuitRole.HEATING,
        rk4_role=ControlCircuitRole.DOMESTIC_HOT_WATER,
        circulation=True,
        buffer_tank=True,
    ),
    functional_sensor_roles=(
        "af1",
        "af2",
        "vf1",
        "vf2",
        "ruef1",
        "ruef2",
        "rf2",
        "sf1",
        "sf2",
        "sf3",
    ),
)


# ########### Anlage 27.8 #############
ANLAGE_27_8 = ConfigurationDefinition(
    code=278,
    display_code="27.8",
    topology=ConfigurationTopology(
        rk1_role=ControlCircuitRole.BUFFER_TANK,
        rk2_role=ControlCircuitRole.HEATING,
        rk3_role=ControlCircuitRole.HEATING,
        rk4_role=ControlCircuitRole.DOMESTIC_HOT_WATER,
        circulation=True,
        buffer_tank=True,
    ),
    functional_sensor_roles=(
        "af1",
        "af2",
        "vf1",
        "vf2",
        "vf3",
        "ruef1",
        "ruef2",
        "ruef3",
        "rf2",
        "rf3",
        "sf1",
        "sf2",
        "sf3",
    ),
)


ANLAGEN_27 = (
    ANLAGE_27_1,
    ANLAGE_27_8,
)

# ---------------------------------------------------------------------------
# Registry
# ---------------------------------------------------------------------------

_ALL_CONFIGURATIONS = (
    *ANLAGEN_1,
    *ANLAGEN_2,
    *ANLAGEN_3,
    *ANLAGEN_4,
    *ANLAGEN_5,
    *ANLAGEN_6,
    *ANLAGEN_7,
    *ANLAGEN_8,
    *ANLAGEN_9,
    *ANLAGEN_10,
    *ANLAGEN_11,
    *ANLAGEN_12,
    *ANLAGEN_13,
    *ANLAGEN_14,
    *ANLAGEN_15,
    *ANLAGEN_16,
    *ANLAGEN_17,
    *ANLAGEN_18,
    *ANLAGEN_19,
    *ANLAGEN_20,
    *ANLAGEN_21,
    *ANLAGEN_25,
    *ANLAGEN_27,
)

HYDRONIC_CONFIGURATIONS = MappingProxyType(
    {definition.code: definition for definition in _ALL_CONFIGURATIONS}
)

if len(HYDRONIC_CONFIGURATIONS) != len(_ALL_CONFIGURATIONS):
    raise RuntimeError("duplicate TROVIS system code numbers in hydronic registry")

_DOCUMENTED_SYSTEM_CODES = frozenset(SUPPORTED_MODELS_BY_SYSTEM_CODE)
_UNKNOWN_DOCUMENTED_SYSTEM_CODES = (
    _DOCUMENTED_SYSTEM_CODES - HYDRONIC_CONFIGURATIONS.keys()
)
if _UNKNOWN_DOCUMENTED_SYSTEM_CODES:
    raise RuntimeError(
        "documented TROVIS system code numbers are missing from the hydronic "
        f"registry: {sorted(_UNKNOWN_DOCUMENTED_SYSTEM_CODES)}"
    )

UNDOCUMENTED_SYSTEM_CODES = frozenset(
    HYDRONIC_CONFIGURATIONS.keys() - _DOCUMENTED_SYSTEM_CODES
)


def get_configuration_definition(system_code: int) -> ConfigurationDefinition:
    """Return the static hydronic definition for a raw system code number."""
    try:
        return HYDRONIC_CONFIGURATIONS[system_code]
    except KeyError as err:
        raise KeyError(
            f"unsupported TROVIS system code number: {system_code!r}"
        ) from err


__all__ = [
    "CONTROL_PARAMETER_RK4_SYSTEM_CODES_BY_MODEL",
    "FUNCTIONAL_SENSOR_ROLE_KEYS",
    "HYDRONIC_CONFIGURATIONS",
    "INTERMEDIATE_HEATING_SYSTEM_CODES_BY_MODEL",
    "SUPPORTED_MODELS_BY_SYSTEM_CODE",
    "SUPPORTED_SYSTEM_CODES_BY_MODEL",
    "TWO_POINT_CONTROL_PARAMETER_SYSTEM_CODES_BY_MODEL",
    "UNDOCUMENTED_SYSTEM_CODES",
    "ConfigurationDefinition",
    "ConfigurationTopology",
    "get_configuration_definition",
]
