import numpy as np

from app.data.checks import json_number
from app.data.loader import DatasetBundle
from app.schemas import ChartPoint, ChartSpec, DisplayFlag, EvidenceItem, TechniqueProfile
from app.techniques import missing_fields, support_fields

FIELDS = [
    ("memories.csv", "march_ss_time_us", "derived duration", "Per-memory March SS time in microseconds."),
    ("memories.csv", "march_ss_cycles", "derived duration", "Cycle count behind march_ss_time_us."),
    ("memories.csv", "test_power_mw", "modeled demand", "Per-memory power demand. Not a measured session power."),
    ("memories.csv", "controller_id", "assignment", "Fixed controller map."),
    ("memories.csv", "power_domain", "grouping", "Domain label. No domain power limit is stored."),
    ("memories.csv", "irdrop_zone", "grouping", "Zone label. No zone power limit is stored."),
    ("memories.csv", "test_clock_mhz", "design attribute", "Clock used in the time formula."),
    ("die_results.csv", "t_march_ms", "die baseline", "A different time quantity from march_ss_time_us."),
    ("die_results.csv", "t_total_baseline_ms", "die baseline", "Die-level total. Not a session makespan."),
]


def build_scheduling_profile(bundle: DatasetBundle) -> TechniqueProfile:
    memories, dies = bundle.memories, bundle.dies
    fields = support_fields(bundle, FIELDS)
    loads = memories.groupby("controller_id").size()
    serial_ms = float(memories["march_ss_time_us"].sum()) / 1000.0
    power_sum = float(memories["test_power_mw"].sum())
    evidence = [
        EvidenceItem(label="Memories", value=str(len(memories)), kind="calculated"),
        EvidenceItem(label="Controllers", value=str(int(memories["controller_id"].nunique())), kind="calculated"),
        EvidenceItem(
            label="Controller load",
            value=f"{int(loads.min())} to {int(loads.max())} memories",
            kind="calculated",
        ),
        EvidenceItem(label="Serial March SS sum", value=f"{json_number(serial_ms, 3)} ms", kind="calculated"),
        EvidenceItem(
            label="Longest memory",
            value=f"{json_number(float(memories['march_ss_time_us'].max()) / 1000, 4)} ms",
            kind="calculated",
        ),
        EvidenceItem(label="Sum of test_power_mw", value=f"{json_number(power_sum, 3)} mW", kind="calculated"),
        EvidenceItem(
            label="Maximum memory power",
            value=f"{json_number(float(memories['test_power_mw'].max()), 3)} mW",
            kind="calculated",
        ),
        EvidenceItem(label="Power cap", value="Not in the dataset", kind="unavailable"),
        EvidenceItem(label="IR-drop zone limits", value="Not in the dataset", kind="unavailable"),
        EvidenceItem(
            label="Mean die t_march_ms",
            value=f"{json_number(float(dies['t_march_ms'].mean()), 3)} ms",
            kind="calculated",
        ),
    ]
    controller_points = [
        ChartPoint(name=str(name), value=float(count))
        for name, count in loads.sort_index().items()
    ]
    power_counts, edges = np.histogram(memories["test_power_mw"], bins=8)
    power_points = [
        ChartPoint(name=f"{left:.1f}–{right:.1f}", value=float(count))
        for count, left, right in zip(power_counts, edges[:-1], edges[1:])
    ]
    absent = missing_fields(fields)
    return TechniqueProfile(
        id="scheduling",
        title="Power-aware MBIST test scheduling",
        status="descriptive_only",
        status_label="Descriptive only — no schedule produced",
        objective=(
            "Minimize inventory March SS session time by deciding which memories share a session, "
            "without dropping any memory's test."
        ),
        why=(
            "Concurrent memories can shorten the wall-clock March session when power and controller "
            "limits allow it. Coverage is unchanged only if every memory still runs its full test."
        ),
        rule_applied=(
            "The scheduling workspace can build sessions from the constraint sheet. "
            "This profile does not run that engine and does not apply a power cap. "
            "An unset cap stays an unconstrained diagnostic, not a silicon limit."
        ),
        result_summary=(
            f"Calculated inventory facts only: serial March SS sum {json_number(serial_ms, 3)} ms, "
            f"controller load {int(loads.min())}–{int(loads.max())}, "
            f"power sum {json_number(power_sum, 3)} mW. No session list was produced."
        ),
        baseline_comparison=(
            f"The serial inventory sum is {json_number(serial_ms, 3)} ms. "
            f"The mean die-level t_march_ms is {json_number(float(dies['t_march_ms'].mean()), 3)} ms "
            f"and the mean die total is {json_number(float(dies['t_total_baseline_ms'].mean()), 3)} ms. "
            "These are different quantities. No optimized schedule exists to compare."
        ),
        constraint_status=(
            "Controller identifiers, power demands, and IR-drop zone labels are present on the inventory. "
            "Numeric caps are not dataset columns. Session checks are not run on this page."
        ),
        recommendation="No schedule is recommended.",
        schedule_produced=False,
        power_cap_mw=None,
        claimed_time_reduction_percent=None,
        flags=[
            DisplayFlag(label="Schedule produced", value="No"),
            DisplayFlag(label="Power cap in data", value="No"),
            DisplayFlag(label="Claimed time reduction", value="None"),
        ],
        evidence=evidence,
        fields=fields,
        charts=[
            ChartSpec(
                id="controller-load",
                title="Memories per controller",
                unit="memories",
                note="Stored controller_id assignment. The busiest controller is a lower bound if only one of its memories can run at a time. That concurrency rule is not stored as a column.",
                points=controller_points,
            ),
            ChartSpec(
                id="power-hist",
                title="Per-memory test power",
                unit="memories",
                note="Histogram of test_power_mw. Bin edges come from this file. This is demand, not a cap.",
                points=power_points,
            ),
        ],
        assumptions=[
            "The constraint sheet may store an experimental power cap. It is not a silicon limit and is not applied here.",
            "IR-drop zone limits stay unset unless a person enters one. No default limit is invented.",
            "The one-memory-per-controller rule is an experimental toggle, not a column, and is not applied here.",
        ],
        limitations=[
            "The data is synthetic.",
            "march_ss_time_us is derived from words, ports, and clock. It is not a measured ATE shmoo.",
            "Die-level t_march_ms does not vary with the memory inventory and must not be used as session makespan.",
            "There is no history of executed sessions to train a scheduler.",
            *([f"Missing fields: {', '.join(absent)}"] if absent else []),
        ],
    )
