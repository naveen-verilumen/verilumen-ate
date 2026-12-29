# Scheduling Visualization Lab

Standalone preview at `/scheduling-visualization-preview`. It is not linked from the sidebar and it does not change the Scheduling dashboard, the schedulers, the constraints, or the API.

Times and power on the page are modeled scheduler outputs. They are not measured tester times or measured silicon power.

## What the page reads

`GET /api/scheduling/pmic/scenarios` lists the existing modeled scenarios.

`GET /api/scheduling/pmic/comparison?scenario_id=...` runs the existing comparison. Each algorithm item already includes:

- makespan, session count, peak power, feasibility, solver status, and constraint violations
- sessions, in scheduler order
- for each session: memory ids, controller ids, power domains, per-memory power, per-memory duration, session duration, session power, and global headroom

The five compared algorithms are CP-SAT, FFD, LPT, FF, and Serial. Their codes in the response are `cpsat`, `first_fit_decreasing`, `longest_processing_time`, `first_fit`, and `serial`.

## How the charts use that response

The comparison payload has no per-memory start time and no power waveform. The lab derives both from the session model the scheduler already uses:

- Sessions run one after another. The makespan is the sum of session durations.
- A session starts when the previous session ends.
- Memories in one session start together.
- A memory ends after its own `memory_durations_us` value, converted to milliseconds.
- The session ends at `duration_ms`, which the scheduler sets to the longest memory in that session.
- Controller, domain, duration, and power lists are read by the same index as `memory_ids`. That is how the comparison builder fills them. If those lists ever differ in length, that session’s memories are left off the charts and the page says so.
- Controller power at a moment is the sum of powers of memories on that controller that are still running.
- Total power is the sum across controllers.
- Utilization is a controller’s busy time divided by the schedule length. Idle time is the remainder. Overlapping assignments are reported rather than hidden.
- The global threshold is `scenario.global_power_cap_mw`. Headroom at the peak is that cap minus the highest derived power sample.
- A sample above the cap is marked as a violation window. Constraint strings still come from the scheduler’s own `violations` list.

The comparison table does not recompute makespan, session count, peak power, or feasibility. Those cells are the response fields.

## What an accurate waveform would still need

The current API is enough for this session-level picture. A recorded execution trace would need fields the scheduler does not send today:

- an explicit start time for each memory, if sessions ever overlap or start out of order
- a sampled power series, if power is not constant during a memory’s run
- a separate idle record, if idle has a meaning other than the gap between that controller’s bars

Until those fields exist, the page labels the timeline as derived from ordered sessions.
