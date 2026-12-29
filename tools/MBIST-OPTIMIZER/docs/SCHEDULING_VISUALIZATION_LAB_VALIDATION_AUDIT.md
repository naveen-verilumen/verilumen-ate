# Scheduling Visualization Lab — validation audit

Inspection only. No scheduler, API, dataset, preview route, or dashboard code was changed.

**Verdict: PASS WITH LIMITATIONS**

The four charts agree with the comparison payload they are given. Session order, memory timing, controller exclusivity, merged busy time, and constant-power sums match that payload. Two limitations remain: while a new scenario is loading, the previous scenario’s charts stay on screen, and CP-SAT can return a different valid packing on a later request without changing makespan or peak power.

These times and powers are modeled scheduler fields. They are not measured tester times or silicon power.

## 1. Executive summary

The lab reads `GET /api/scheduling/pmic/comparison` and derives a timeline from the returned sessions. Sessions are sequential. Memories in a session start together. Each memory ends after `memory_durations_us / 1000` milliseconds. The scheduler’s session duration is the longest memory in that session.

Across five scenarios and five algorithms, that reconstruction matched the response:

- Every memory in a feasible schedule appears once, on the controller stored with it.
- No two memories on the same controller overlap in time.
- Summing session durations reproduces the reported makespan, apart from binary addition residue smaller than `1e-13` ms.
- Instantaneous power, using half-open intervals `[start, end)`, reproduces the reported peak power, apart from residue smaller than `1e-14` mW.
- Busy time plus idle time equals the schedule length for every controller.
- The comparison table shows the response’s makespan, session count, peak power, feasibility, and violation strings. It does not recompute them.

The live page’s memory bars matched the comparison body that page had just received, label for label.

## 2. Test environment and scenarios

- Preview: `http://localhost:5188/scheduling-visualization-preview`
- API: `http://127.0.0.1:8088/api/scheduling/pmic/comparison`
- Checked in the browser by switching algorithms and scenarios, and by an independent recalculation of each returned payload.

The API exposes one 24-memory catalog. Every feasible scenario uses that same population and the same four memory durations: 0.45056 ms, 0.90112 ms, 2.2528 ms, and 3.60448 ms. There is no second memory population to select. The scenarios differ by power caps.

| Scenario | Global cap | Domain caps | What was checked |
| --- | --- | --- | --- |
| `sensitivity_moderate` | 11.0 mW | VDD_CORE 50, VDD_AON 25, VDD_IO_ANA 35 | Default. All five algorithms. Live switching. |
| `sensitivity_strict` | 8.0 mW | same domain caps | Lower global cap. |
| `nominal_unconstrained` | 80.0 mW | same domain caps | Higher global cap. Stale-frame check. |
| `core_throttled_5mw` | 80.0 mW | VDD_CORE 5.0, VDD_AON 2.5, VDD_IO_ANA 3.0 | Tighter domain caps, same memories. |
| `core_throttled_4mw` | 80.0 mW | VDD_CORE 4.0, VDD_AON 2.5, VDD_IO_ANA 3.0 | Infeasible. No sessions. |

Algorithms in each feasible scenario: CP-SAT, FFD, LPT, FF, and Serial.

## 3. Gantt chart validation

Rules checked against every feasible algorithm in all five scenarios:

- The first session starts at 0 ms.
- Each later session starts at the previous session’s end. No extra gap was inserted.
- For every session, the latest memory completion is not after the session end.
- The session end is not after the longest memory by more than `1e-9` ms. No slack gap was found.
- The sum of session durations equals the reported makespan within `1.5e-14` ms.
- Feasible schedules contain 24 memories, each once.
- Controller ids on the bars are the controller ids in the same list position as the memory.
- Array lengths for memory, controller, domain, duration, and power matched in every returned session.

Single-memory and multi-memory sessions both occur. Serial is 24 single-memory sessions. The other algorithms mix concurrent memories. The four durations above all appear. No returned duration is zero or negative.

Empty sessions, unequal list lengths, and missing duration or power arrays do not occur in these responses. The code drops memories from an unaligned session and still advances time by `duration_ms`. That branch was not exercised by the API.

Controller exclusivity in the scheduler is one memory per controller inside a session. Because sessions do not overlap and no memory runs past its session, the same controller also has no overlap across sessions. The overlap check, after sorting each controller’s intervals, found none.

CP-SAT packing is not unique. Two requests for `sensitivity_moderate` both reported makespan 24.33024 ms and peak power 10.5 mW, with an empty violation list. One returned 9 sessions and the other returned 10. The page bars matched the 10-session body exactly, including `MEM_SRAM_B2` on `CTRL_SRAM_0` in session 2 and `MEM_COMM_BUF3` on `CTRL_ANA_0` in session 9. FFD, LPT, FF, and Serial did not change between those requests.

## 4. Controller utilization validation

Busy time is the merged length of that controller’s intervals, so an overlap would not be counted twice. Idle time is schedule length minus busy time. Utilization is busy time divided by schedule length.

For the 9-session CP-SAT response on `sensitivity_moderate`, schedule length 24.33024 ms:

| Controller | Busy (ms) | Idle (ms) | Busy + idle (ms) | Utilization |
| --- | ---: | ---: | ---: | ---: |
| CTRL_SRAM_0 | 14.41792 | 9.91232 | 24.33024 | 0.5925925925925927 |
| CTRL_SRAM_1 | 14.41792 | 9.91232 | 24.33024 | 0.5925925925925926 |
| CTRL_SEQ_0 | 5.40672 | 18.92352 | 24.33024 | 0.22222222222222215 |
| CTRL_ANA_0 | 12.61568 | 11.71456 | 24.33024 | 0.5185185185185184 |

The same identity holds for the other feasible algorithm and scenario rows: no overlap, and busy plus idle equals the axis. The on-screen percentage is that ratio rounded to one decimal place (59.3%, 22.2%, 51.9% for the rows above). The stored ratio is the unrounded value.

All four controllers appear whenever the schedule has memories. The infeasible scenario has no controller rows.

## 5. Power timeline validation

Power at time `t` is the sum of `memory_powers_mw` for memories whose interval contains `t`, using `[start, end)`. Samples are taken between event times: memory starts, memory ends, and the schedule end. Session boundaries are included because they are those start and end times.

For every feasible row, that peak equals the response field `peak_power_mw`. The largest absolute difference was about `1.8e-15` mW on nominal LPT, where the derived sum prints as `12.399999999999999` and the response field is `12.4`.

Headroom shown on the chart is the global cap minus that derived peak. On moderate CP-SAT that is `11.0 - 10.5 = 0.5` mW, which also equals the smallest session `global_headroom_mw` in that response. The live labels followed the selected algorithm: 0.5 mW, 0.2 mW, 0.5 mW, 2.5 mW, and 6.5 mW for CP-SAT, FFD, LPT, FF, and Serial at the 11.0 mW cap.

No feasible sample exceeded its global cap. The response `violations` lists were empty, and `global_power_satisfied` was true. The chart’s “no sample above the cap” state matches those lists.

No sample landed exactly on the cap, so the equality boundary was not observed in data. The chart marks a sample only when power is more than 0.0005 mW over the cap. The scheduler marks a session when `total_power_mw` is more than `1e-6` mW over the cap. Those thresholds were not separated by any returned number.

The chart does not draw domain power. On `core_throttled_4mw` every algorithm returns no sessions, makespan 0, and peak 0. The violation string is `Memory MEM_SRAM_B0 requires 4.50 mW, exceeding domain 'VDD_CORE' cap of 4.00 mW.` The page shows that string in the comparison table, shows INFEASIBLE, and draws no memory bars. There is no timeline marker because there is no interval.

This timeline is the constant per-memory power already stored on the session. It is not a measured waveform.

## 6. Algorithm comparison validation

The table and makespan bars bind the response fields `makespan_ms`, `session_count`, `peak_power_mw`, `feasibility_status`, `solver_status`, and `violations`. They do not replace those fields with the derived timeline.

`sensitivity_moderate`, one returned payload:

| Algorithm | Makespan (ms) | Sessions | Peak (mW) | Feasibility | Violations |
| --- | ---: | ---: | ---: | --- | --- |
| CP-SAT | 24.33024 | 9 in one call, 10 in a later call | 10.5 | OPTIMAL, constraints satisfied | none |
| FFD | 27.0336 | 12 | 10.8 | FEASIBLE, constraints satisfied | none |
| LPT | 25.23136 | 12 | 10.5 | FEASIBLE, constraints satisfied | none |
| FF | 28.83584 | 8 | 8.5 | FEASIBLE, constraints satisfied | none |
| Serial | 46.85824 | 24 | 4.5 | FEASIBLE, constraints satisfied | none |

The same check on strict, nominal, and `core_throttled_5mw` found derived makespan and derived peak equal to those response fields, with the float residue above. Heuristic session membership stayed the same across repeated calls. CP-SAT membership did not.

## 7. State synchronization

Sequence exercised on the loaded moderate payload: CP-SAT, FFD, LPT, FF, Serial, then CP-SAT again, then a rapid pass ending on CP-SAT.

At each settled click:

- Memory bars were replaced. Each view had 24 bars and 24 distinct labels.
- Session numbers on the bars were exactly the session indexes in that algorithm’s sessions.
- Peak power and headroom changed to that algorithm’s values.
- A selected memory’s detail card was present before the switch and absent after it.
- The final rapid click remained on the CP-SAT bars. No second set of bars was left behind.

## 8. Scenario switching

Selecting `nominal_unconstrained` while moderate was on screen produced, 40 ms later, the nominal scenario in the selector, the loading line, and the previous peak text `Peak 10.5 mW`. After the request finished, the peak read `Peak 13 mW`, which is the nominal CP-SAT peak in that response.

Switching to strict settled at `Peak 7.9 mW`, matching that scenario’s CP-SAT, FFD, and LPT peak. Switching back to moderate settled at `Peak 10.5 mW`, and the bars matched that new response exactly.

`core_throttled_4mw` settled with zero memory bars, INFEASIBLE, and the domain-cap violation string.

## 9. Cross-validation

Primary row: `sensitivity_moderate`, CP-SAT, 9-session response. Displayed chart math is the same derivation the page runs. The later 10-session response was the one matched to the live DOM.

| Metric | Original scheduler | Visualization | Match |
| --- | ---: | ---: | --- |
| Makespan | 24.33024 ms | 24.330239999999996 ms | Pass. Difference about `4e-15` ms. |
| Session count | 9 | 9 spans | Pass for this payload. A later payload contained 10 and the page showed 10. |
| Peak power | 10.5 mW | 10.5 mW | Pass |
| CTRL_SRAM_0 busy | 14.41792 ms recalculated | 14.41792 ms | Pass |
| CTRL_SRAM_0 idle | 9.91232 ms recalculated | 9.91232 ms | Pass |
| CTRL_SRAM_1 busy | 14.41792 ms recalculated | 14.41792 ms | Pass |
| CTRL_SRAM_1 idle | 9.91232 ms recalculated | 9.91232 ms | Pass |
| CTRL_SEQ_0 busy | 5.40672 ms recalculated | 5.40672 ms | Pass |
| CTRL_SEQ_0 idle | 18.92352 ms recalculated | 18.92352 ms | Pass |
| CTRL_ANA_0 busy | 12.61568 ms recalculated | 12.61568 ms | Pass |
| CTRL_ANA_0 idle | 11.71456 ms recalculated | 11.71456 ms | Pass |
| Utilization | busy / 24.33024 ms | same ratio | Pass. The label rounds to one decimal place. |
| Power headroom | 0.5 mW from cap minus peak, and from the smallest session headroom | 0.5 mW | Pass |
| Power violations | empty list, global power satisfied | no sample above 11.0 mW | Pass |

The other feasible rows in the five scenarios produced the same classes of result: no duplicate memories, no controller overlap, makespan residue below `1e-13` ms, and peak residue below `1e-14` mW.

## 10. Identified defects

**MEDIUM.** While a scenario request is in flight, the selector shows the new scenario and the charts still show the previous scenario. Observed: nominal selected, loading visible, peak still 10.5 mW from moderate. The settled view then matched the new payload.

**LOW.** Utilization text is rounded to one decimal percentage point. The value used to draw the row is the full ratio.

**LOW.** Session colors repeat every eight sessions. Serial has 24 sessions, so the color is reused. The session number is still in the bar label and tooltip.

**INFORMATIONAL.** Summing session durations in binary floating point leaves a residue of at most about `1.5e-14` ms. The page’s 0.001 ms warning does not fire.

**INFORMATIONAL.** CP-SAT returned two different feasible packings for moderate, 9 sessions and 10 sessions, with the same makespan and peak. The lab rendered the packing in the payload it had. It does not merge two responses.

**INFORMATIONAL.** Timeline markers mean “derived global power is more than 0.0005 mW over the cap.” Domain-cap and preflight strings stay in the comparison table. The 4.0 mW core scenario has a domain violation and no intervals, so it has no marker.

**INFORMATIONAL.** The power series assumes each memory holds a constant power for its whole interval. That is the session model. It is not a measured power trace.

**INFORMATIONAL.** The chart’s cap test uses 0.0005 mW and the scheduler’s session test uses `1e-6` mW. No returned sample fell between them.

**INFORMATIONAL.** Bars have a minimum painted width of 0.6% of the axis. On these schedules every true duration is wider than that, so no painted bar crossed the next memory.

**INFORMATIONAL.** Unaligned lists, empty sessions inside a non-empty schedule, and zero durations were not present to execute.

## 11. Missing backend data

The current session lists are sufficient for this picture. A recorded trace would still need:

- a stored start time for each memory, if a future scheduler stops using sequential sessions
- a power sample stream, if power is not constant during a memory
- domain power on the timeline, if domain-cap crossings should be marked as time ranges rather than table text

## 12. Overall verdict

**PASS WITH LIMITATIONS**

The Gantt, utilization, power sums, and comparison fields are consistent with the scheduler model and with the specific comparison payload on screen. The limitations are the previous scenario remaining visible during loading, one-decimal utilization labels, repeating session colors, and CP-SAT packings that can differ across requests while makespan and peak stay the same.

## 13. Integration recommendation

Do not add the lab to the Scheduling dashboard yet.

The calculations are consistent enough to review. Before integration, decide whether the in-flight scenario frame must show a cleared chart instead of the previous scenario, and treat each CP-SAT picture as the packing returned by that request rather than as the only optimal packing. Integration still waits for an explicit approval.
