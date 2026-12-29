# Scheduling constraint sheet

This sheet defines Technique 1 before any scheduler is built. It does not produce sessions, and it does not claim a test-time reduction.

Configuration file: `config/scheduling_constraints.json`. The original CSVs are not modified. The API reads and writes only that JSON file.

## Objective

Minimize inventory scheduling makespan.

```
session duration  =  max march_ss_time_us of the memories in the session
T_sched           =  sum of session durations
```

`T_sched` is an inventory quantity in microseconds, reported in milliseconds when compared with other inventory totals. It is the wall-clock time of March SS sessions if memories that share a session run together and sessions run one after another.

`T_sched` is not:

- the serial sum of `march_ss_time_us` (that sum has no concurrency)
- mean `t_march_ms`
- mean `t_total_baseline_ms`

A shorter makespan is not a measured production-test reduction. Die-level time also includes retention, repair, and setup, and those columns are a different model.

No schedule is calculated by this sheet. `T_sched` is defined here and produced only when the scheduling workspace runs an algorithm.

## Dataset fields used

| Field | Table | Use |
|---|---|---|
| `mem_id` | memories.csv | Each memory is scheduled once |
| `march_ss_time_us` | memories.csv | Session duration is the maximum in the session |
| `test_power_mw` | memories.csv | Demand compared with a cap, when a cap is set |
| `controller_id` | memories.csv | Controller rule, when that rule is enabled |
| `irdrop_zone` | memories.csv | Zone membership. Not a power limit |
| `t_march_ms`, `t_total_baseline_ms` | die_results.csv | Separate baseline metrics only |

## Current baselines on this file

Calculated by the API from the CSVs:

| Metric | Value | Role |
|---|---:|---|
| Serial inventory March SS time | 78.604 ms | Dataset fact. No concurrency |
| Mean die-level March time | 309.991 ms | Dataset fact. Different quantity |
| Mean die-level total baseline | 634.174 ms | Dataset fact. Different quantity |
| Inventory scheduling makespan | not calculated | Objective only |

## Constraints

### Global power cap

Optional. Stored as milliwatts.

- Unset: power-constrained feasibility is not claimed.
- Experimental scenario: **171.179 mW**. Origin: `validate_mbist_methods.py` used 8% of summed `test_power_mw`. Status: `experimental_assumption`. This is not a measured or approved silicon limit.
- User entry: status `user_entered`, same disclaimer. The sheet does not offer an "approved silicon" status.
- A non-finite value, zero, or a negative value is rejected and not saved.
- If a saved cap is below any memory's `test_power_mw`, the configuration is **invalid**. The cap is not raised to hide that.

A cap that every memory can meet alone still does not prove a concurrent session is feasible. The scheduling engine checks session sums only when a cap is set. An unset cap does not receive that check.

### Controller rule

`At most one memory per serial controller in a session.`

Status: `experimental_assumption`. Hardware has not confirmed it. The toggle may be off. Enabling it does not confirm the architecture. Memories with a blank `controller_id` would make an enabled rule invalid; this inventory has a controller on every row.

### IR-drop zones

`irdrop_zone` is present. Approved per-zone limits are not.

- No default limit is created.
- Each zone lists its memories, power sum, and maximum memory power.
- An unset limit is **unvalidated**.
- A user may set or clear a limit per zone.
- An unknown zone id is rejected.
- A memory whose power exceeds its zone limit makes the configuration invalid. The limit is not rewritten.

## Scheduling rules

These rules bind a future schedule. They are not executed here.

1. Every memory is scheduled exactly once.
2. No memory id is duplicated.
3. No memory is omitted.
4. Every session respects the global power cap when that cap is set.
5. Every session respects the controller rule when that rule is enabled.
6. Every session respects a zone limit when that zone has a limit.
7. Invalid or missing inputs are reported.
8. An infeasible configuration is reported and is not silently corrected.

## Validation status

| Status | Meaning |
|---|---|
| `power_feasibility_not_claimed` | The global cap is unset. No power-feasibility claim is made. |
| `experimental` | A cap is stored and no single memory exceeds it or a configured zone limit. The cap is still not a silicon limit, and sessions were not packed. |
| `invalid` | Duplicate ids, omitted ids, bad power or time values, an unknown zone, or a memory that exceeds a configured cap or zone limit. |

`power_constrained_feasibility_claimed` stays false. `production_ready` stays false. `optimizer_ran` stays false.

## API

| Method | Path | Effect |
|---|---|---|
| GET | `/api/scheduling/constraints` | Sheet, baselines, zones, validation |
| PUT | `/api/scheduling/constraints/power-cap` | Set a user cap, apply 171.179 mW, or clear the cap |
| PUT | `/api/scheduling/constraints/controller` | Enable or disable the controller rule |
| PUT | `/api/scheduling/constraints/zones/{zone_id}` | Set one zone limit |
| DELETE | `/api/scheduling/constraints/zones/{zone_id}` | Clear one zone limit |
| POST | `/api/scheduling/constraints/validate` | Check a proposal, including a memory-id list, without saving it |

## Known limitations

- The data is synthetic.
- 171.179 mW is an experimental scenario, not a product power budget.
- Zone power limits do not exist in the dataset.
- The controller rule is not confirmed by a hardware description in this repository.
- Makespan cannot be compared with the 634.174 ms die baseline.
- The scheduling engine can pack sessions. This sheet still does not run it, and it still does not invent zone limits or a silicon cap.
