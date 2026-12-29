"""Named scheduling scenarios. Overlays are not written back to scheduling_constraints.json."""

from __future__ import annotations

from dataclasses import dataclass

from app.core.errors import SchedulingError
from app.techniques.scheduling.constraints import (
    EXPERIMENTAL_POWER_CAP_MW,
    StoredConstraints,
    apply_power_cap,
    default_constraints,
)

SCENARIO_IDS = (
    "shipped_default",
    "configured",
    "experimental_power_cap",
    "experimental_power_and_controller",
)


@dataclass(frozen=True)
class ActiveRules:
    scenario_id: str
    scenario_label: str
    description: str
    power_cap_mw: float | None
    power_cap_status: str
    power_cap_origin: str | None
    controller_enabled: bool
    controller_hardware_confirmed: bool
    zone_limits_mw: dict[str, float]
    file_modified: bool

    @property
    def power_enforced(self) -> bool:
        return self.power_cap_mw is not None

    @property
    def unconstrained_diagnostic(self) -> bool:
        return not self.power_enforced

    def public_dict(self) -> dict:
        return {
            "scenario_id": self.scenario_id,
            "scenario_label": self.scenario_label,
            "description": self.description,
            "power_cap_mw": self.power_cap_mw,
            "power_cap_status": self.power_cap_status,
            "power_cap_origin": self.power_cap_origin,
            "controller_enabled": self.controller_enabled,
            "controller_hardware_confirmed": self.controller_hardware_confirmed,
            "zone_limits_mw": dict(self.zone_limits_mw),
            "zone_limits_status": "configured" if self.zone_limits_mw else "unvalidated",
            "file_modified": self.file_modified,
            "unconstrained_diagnostic": self.unconstrained_diagnostic,
            "power_constrained_feasibility_claimed": False,
            "silicon_power_limit": False,
            "experimental_power_cap_mw": EXPERIMENTAL_POWER_CAP_MW,
        }


def resolve_scenario(stored: StoredConstraints, scenario_id: str) -> ActiveRules:
    if scenario_id not in SCENARIO_IDS:
        raise SchedulingError(
            "Unknown scenario. Choose shipped_default, configured, experimental_power_cap, or "
            "experimental_power_and_controller. The constraint file was not modified."
        )
    if scenario_id == "shipped_default":
        working = default_constraints()
        label = "Shipped default configuration"
        description = (
            "Unset power cap, controller rule off, and no zone limits. "
            "This does not read or write scheduling_constraints.json. "
            "An unset cap is an unconstrained diagnostic, not a power-feasible result."
        )
    elif scenario_id == "configured":
        working = stored
        label = "User-configured constraint file"
        description = (
            "Uses config/scheduling_constraints.json as stored. This run does not write that file. "
            "While that file is still the shipped default, this scenario matches shipped_default. "
            "An unset power cap is an unconstrained diagnostic, not a power-feasible result."
        )
    elif scenario_id == "experimental_power_cap":
        working = apply_power_cap(stored, None, True)
        label = "Experimental power cap"
        description = (
            f"Overlays the experimental {EXPERIMENTAL_POWER_CAP_MW} mW cap for this run only. "
            "The value is not a measured silicon limit. scheduling_constraints.json is not overwritten."
        )
    else:
        working = apply_power_cap(stored, None, True)
        working.controller_constraint_enabled = True
        label = "Experimental power cap and controller rule"
        description = (
            f"Overlays {EXPERIMENTAL_POWER_CAP_MW} mW and enables at most one memory per controller "
            "for this run only. Hardware has not confirmed the controller rule. The constraint file is not overwritten."
        )
    return ActiveRules(
        scenario_id=scenario_id,
        scenario_label=label,
        description=description,
        power_cap_mw=working.global_power_cap_mw,
        power_cap_status=working.global_power_cap_status,
        power_cap_origin=working.global_power_cap_origin,
        controller_enabled=bool(working.controller_constraint_enabled),
        controller_hardware_confirmed=False,
        zone_limits_mw=dict(working.zone_limits_mw),
        file_modified=False,
    )
