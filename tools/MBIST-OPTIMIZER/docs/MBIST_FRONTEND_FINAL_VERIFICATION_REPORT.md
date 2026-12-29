# MBIST Frontend Final Verification

The first pass was verification only. No source, styling, backend, API, dataset, calculation, or configuration files were changed during that pass. The two mobile chart failures found there were fixed afterward; that work is recorded in “Mobile chart fixes.”

The app was checked in the browser at `http://localhost:5188/` against the API on `http://127.0.0.1:8088`. The API health response was `status: ok` and `dataset_loaded: true`.

## Pages inspected

| Page | Route | Result |
|---|---|---|
| Overview | `/` | PASS |
| Power-Aware Scheduling | `/scheduling` | PASS |
| SoC-Level Optimization | `/soc-optimization` | PASS; the 390px chart FAIL is resolved below |
| March Algorithm Selection | `/march` | PASS |
| Fault Analysis | `/fault-risk` | PASS |

All five pages loaded, used the dark charcoal background `#101418` and light text `#e7edf2`, and showed their existing headings, cards, and controls. No Vite error overlay appeared.

## UI consistency findings

**PASS.** The five pages share the dark panels, blue accent, muted labels, and compact cards. Sidebar branding, section headings, and the five navigation labels are consistent. Status colour is used for eligible, pass, and fail states. Teal marks the SoC trade-off points. Text on cards and tables was readable at 1440px.

One layout note, not a failure: the Overview March SS section shows a single card because the page renders one returned time quantity. The other two grid cells stay empty.

## Interaction verification results

**PASS** for the controls that were exercised.

- Sidebar links open the matching existing pages. The active link is marked current. On a 390px width the menu opens from the header button, lists the same five links, and closes after a selection.
- Scheduling algorithm radios respond. Choosing CP-SAT changed the action button to “Optimize Schedule (CP-SAT)” and the helper text. Auto was restored afterward.
- Clicking the Nominal reference row set the power field to `80`. The field was cleared afterward. This does not save a schedule.
- On SoC-Level Optimization, selecting Balanced changed Time Saved from `0.0%` to `+10.9%` against the `18.02240 ms` baseline. Standard was selected again afterward.
- On March Algorithm Selection, “SAF and TF” left SAF and TF checked and cleared RDF. RDF was checked again afterward. Displayed times stayed `0.00005 ms`, `0.0001 ms`, and `0.00022 ms`.
- On Fault Analysis, the fault-class filter changed the table from `73 of 73` to `12 of 73` for SAF, and back to `73 of 73`. Choosing event `MFE-0001` showed that event’s existing trace notes. The empty evidence line before an event is selected is the unselected state, not a dead control.

**NOT VERIFIED**

- “Optimize Schedule” was not clicked. It would run the solver. It does not write stored dataset files, but it was left untested.
- “Create a custom configuration”, custom-card removal, and Refresh were not used.
- The “Engineering evidence” disclosure was not opened.
- Scheduling sub-routes such as comparison, sessions, and models were not opened.
- Keyboard-only use was not tested.

## Desktop, tablet, and mobile findings

Widths were applied with device metrics: 1440×900, 768×1024, and 390×844. No page-level horizontal overflow was measured at any of these widths (`scrollWidth` did not exceed `clientWidth`).

| Check | 1440px | 768px | 390px |
|---|---|---|---|
| Overview loads and stacks safely | PASS | PASS | PASS after the mobile chart fix |
| Power-Aware Scheduling | PASS | PASS | PASS |
| SoC-Level Optimization cards and baselines | PASS | PASS | PASS |
| SoC Testing Time vs. Area chart | PASS | PASS | PASS after the mobile chart fix |
| March Algorithm Selection | PASS | PASS | PASS |
| Fault Analysis | PASS | PASS | PASS |
| Sidebar | PASS, full sidebar | PASS, full sidebar | PASS, collapsed menu |
| Tables | PASS, fit the desktop content | PASS, March and some Fault tables scroll inside their wrappers | PASS, same scroll wrappers |

At 768px and 390px, March’s comparison table is wider than its wrapper and the wrapper uses horizontal scrolling. Several Fault Analysis tables do the same. The page itself does not scroll sideways.

**Resolved — Overview, Controller distribution chart, 390px.** The first pass found the four controller names overlapping on the x-axis. The bars themselves still rendered. The mobile presentation below was rechecked and the labels no longer overlap.

**Resolved — SoC-Level Optimization, Testing Time vs. Area chart, 390px.** The first pass found a plot of about 334×159px, with nearby point labels overlapping. The chart was readable at 1440px and remained distinguishable at 768px. The mobile presentation below was rechecked: the plot is larger and the names are listed under it.

The memory-type donut at 390px is centered and 192px wide, which is the 12rem mobile limit. Its legend remains readable.

## Console and API findings

**PASS.** An in-page listener recorded `window` errors, unhandled rejections, and `console.error` calls after the first Overview load. The list stayed empty on every later page. No error overlay was present.

Captured API responses were all HTTP 200:

- `/api/dashboard/overview`
- `/api/soc-optimization/presets`
- `/api/soc-optimization/compare`
- `/api/fault-risk/pmic-dies`
- `/api/fault-risk/experimental-mbist-events`
- `/api/fault-risk/experimental-mbist-evidence`

Some of these were requested twice. Both responses succeeded. No captured request returned status 400 or higher.

The first Overview request happened before the listener was installed. That load still rendered the dataset values, and a later visit recorded `/api/dashboard/overview` as 200. Scheduling does not call the API until Optimize Schedule is clicked, so it has no network call in this check.

## Data integrity results

**PASS.**

| Value | Where seen | Result |
|---|---|---|
| March SS serial sum `46.858 ms` | Overview and Power-Aware Scheduling | PASS |
| Sequential March SS baseline `46.85824 ms` | SoC-Level Optimization | PASS |
| Standard scheduled baseline `18.02240 ms` | SoC-Level Optimization, Time Saved text, and chart reference | PASS |
| Standard `18.0224 ms` | SoC card | PASS |
| Balanced `16.05632 ms` | SoC card | PASS |
| Faster Testing `10.89536 ms` | SoC card | PASS |
| Maximum Speed `2.4576 ms` | SoC card | PASS |
| Power Saving `28.83584 ms` | SoC card | PASS |
| Minimum Area `28.83584 ms` | SoC card | PASS |

These values were read from the rendered page. They were not recalculated.

## Issues identified

1. **Resolved.** Overview → Controller distribution. At 390px the x-axis labels overlapped. See the chart-fix section.
2. **Resolved.** SoC-Level Optimization → Testing Time vs. Area. At 390px the point labels overlapped and the plot was too small to read comfortably. See the chart-fix section.

No other overlap, missing card, or dead control was found in the checks above.

## Mobile chart fixes

Only the two chart presentations changed. The adjustment applies when the viewport is 480px wide or narrower. At 768px and 1440px both charts keep the previous tick spacing, horizontal controller labels, inline SoC names, and in-chart baseline caption.

Files changed:

- `frontend/src/features/dashboard/OverviewCharts.tsx` — `CountBars` only. Below 480px the controller chart is 280px tall, the four x-axis names rotate −40°, and the tooltip still shows the full category name.
- `frontend/src/features/unified_soc/components/SoCParetoBubbleChart.tsx` — below 480px the chart uses a taller 360×460 viewBox, fewer axis ticks (0 / 25 / 50 ms and 10k / 20k / 30k), no overlapping names inside the plot, a six-name list under the plot, and the baseline caption under the plot. The dashed baseline, point colors, tooltips, and click-to-select behavior are unchanged. The area scale remains 4000–33000 µm² and the time scale remains 0–50 ms.

### Recheck at 390px

**PASS — Controller distribution.** The four labels are rotated and their boxes do not overlap: CTRL_ANA_0, CTRL_SEQ_0, CTRL_SRAM_0, and CTRL_SRAM_1. Hovering a bar showed the full tooltip `CTRL_ANA_0` and `Controller assignment : 8 memories`.

**PASS — Testing Time vs. Area.** The rendered plot is 334×427px. Axis text reads 0 ms, 25 ms, 50 ms, 10k, 20k, and 30k, plus Testing Time and Hardware Area (µm²). All six points are in the chart. The list under the plot is Standard, Balanced, Faster Testing, Maximum Speed, Power Saving, and Minimum Area. Hovering Standard showed the tooltip row `Best trade-off configuration: Yes`. The page still showed 18.0224 ms, 16.05632 ms, 10.89536 ms, 2.4576 ms, 28.83584 ms, 46.85824 ms, and 18.02240 ms.

### Recheck at 768px and 1440px

**PASS.** Controller x-axis labels are horizontal again (no rotation). The SoC chart has no name list under the plot. It shows the 0–50 ms ticks in steps of 10, the 5k–30k area ticks, the six names inside the plot, and the in-chart caption `Standard Scheduled Baseline: 18.0224 ms`. Measured plot size was 457×217px at 768px and 1129×536px at 1440px. At 1440px the controller tooltip again showed `CTRL_ANA_0` and `Controller assignment : 8 memories`.

### Build

`npm run build` in `frontend` completed: `tsc --noEmit` and `vite build` both succeeded. Vite reported the existing large-chunk notice. It did not fail the build.

## Checks that could not be performed

These items were open after the first pass. The later check is in “Final Functional and Accessibility Verification.”

- Optimize Schedule and any solver-backed scheduling result.
- Custom SoC configuration creation or deletion.
- Refresh on SoC-Level Optimization.
- Engineering evidence disclosure content.
- Scheduling pages other than `/scheduling`.
- Keyboard-only operation.
- A DevTools console recording from the very first Overview request, before the error listener was attached. The page did render, and later requests were recorded.

## Final Functional and Accessibility Verification

Verification only. No source, styling, backend, API, dataset, calculation, or configuration files were changed. The dashboard was `http://localhost:5188/` and the API health response was `status: ok`, `dataset_loaded: true`.

Scheduling routes were taken from `frontend/src/App.tsx`. Beside `/scheduling`, the configured routes are `/scheduling/analytics`, `/scheduling/analytics/*`, `/scheduling/constraints`, `/scheduling/overview`, and `/scheduling/*`.

| Check | Result | Evidence / Findings |
|---|---|---|
| Optimize Schedule | PASS | On `/scheduling`, an empty power limit shows “Please enter a global power limit in mW.” A value of `0` shows “Global power limit must be a positive number.” Serial at 80 mW showed “Optimizing Schedule…”, then Scheduled Makespan `46.85824 ms`, 24 sessions, peak power `4.50 mW`, and headroom `+75.50 mW`. Session 2 opened a resource breakdown for `MEM_ADC_FIFO0`. Serial at 4 mW showed the infeasible result: makespan “—”, algorithm “None”, and 0 sessions. Clicking the Nominal reference row set the power field to `80`. All six methods remain selectable. Auto, CP-SAT, FFD, LPT, and FF were not run through to a result. A forced API failure was not produced. The optimize and recommend calls compute a response and do not write the dataset. |
| Custom SoC configuration creation and deletion | PASS | On `/soc-optimization`, an empty name is blocked (`valueMissing`) and the dialog stays open. “Verify Temp Config” with “One controller at a time” completed and displayed Testing Time `46.85824 ms`, 4 controllers, `4.50 mW`, 80 mW, and `7,363.2 µm²`. Cancel left the card in place. Confirming “Remove this custom configuration?” removed only that card. The list then read “No custom configurations.” The six predefined cards and both baselines were unchanged, and Time Saved returned to `0.0%`. The card lived in page state. It was not written to a saved dataset. |
| SoC Refresh | PASS | Refresh disabled the page controls while loading, then called `GET /api/soc-optimization/presets` and `POST /api/soc-optimization/compare` once each. Both returned 200. The same six cards remained: 18.0224 ms, 16.05632 ms, 10.89536 ms, 2.4576 ms, 28.83584 ms, and 28.83584 ms. No error and no duplicate card appeared. A failed refresh was not forced. |
| Engineering evidence disclosure | PASS | On `/fault-risk`, “Engineering evidence” opened and closed. Open content included Original die-level diagnosis, Lot distribution, Injected-event provenance, Injected events by die, Memory summary, Fault-class summary, Detailed event records, and Existing March simulator evidence. The sampled die rows were readable. The wide event table uses horizontal scrolling (`overflow-x: auto`) rather than clipping the text. Keyboard behavior is recorded in the keyboard row. |
| Other scheduling routes | PASS | `/scheduling/analytics`, `/scheduling/analytics/sample`, `/scheduling/constraints`, `/scheduling/overview`, `/scheduling/comparison`, `/scheduling/sessions`, `/scheduling/models`, `/scheduling/training`, `/scheduling/refinement`, and `/scheduling/advanced` each finished on `/scheduling` with the heading “Power-Aware MBIST Scheduling” and no error overlay. The sidebar item Power-Aware Scheduling also opens `/scheduling`. These addresses do not render separate comparison, session, model, training, refinement, or advanced pages. |
| Keyboard-only accessibility | FAIL | At 1440px, Tab and Shift+Tab move through the sidebar links and the main controls on Overview, Power-Aware Scheduling, March Algorithm Selection, and Fault Analysis. Focus was visible, and focus was not trapped. Space opens and closes Engineering evidence. Enter does not. The Power-Aware Scheduling reference rows (Nominal, Moderate, Strict, Experimental, and the infeasible 4 mW row) are click-only. Fault Analysis event-table rows are click-only. Overview also puts two unnamed chart `g` elements in the tab order. The custom-configuration dialog was not walked with the keyboard. |
| Initial Overview console | PASS | A console hook installed before page scripts recorded `document.readyState` as `loading` on the first Overview load. There were no JavaScript exceptions, unhandled rejections, `console.error` calls, or failed `/api` requests. `/api/dashboard/overview` completed. Informational messages were the Vite connection lines, the React DevTools notice, and two React Router v7 future-flag warnings. `favicon.ico` returned 404. |

### Test configuration

“Verify Temp Config” was created only in the open SoC page and was removed through the confirmation dialog. The six predefined configurations remained.

### Issues requiring attention

These three items were open at the end of the functional pass. The fixes and recheck are in “Accessibility and favicon fixes.”

1. Engineering evidence does not expand or collapse when Enter is pressed on its focused summary. Space does both.
2. The scheduling reference-guide rows and the Fault Analysis event-table rows cannot be operated from the keyboard.
3. `favicon.ico` is missing and produces a 404 during the initial Overview load.

### Checks that could not be performed in this pass

- Auto, CP-SAT, FFD, LPT, and FF were not executed to completion.
- A failed network response was not forced for Optimize Schedule, Refresh, or custom evaluation.
- Keyboard navigation inside the custom-configuration dialog was not tested.
- No screenshot files were saved. The evidence above comes from the rendered page and the accessibility tree.

### Overall assessment

SIGN-OFF WITH KNOWN ISSUES

This was the result before the accessibility and favicon fixes below.

## Accessibility and favicon fixes

Only the Engineering evidence control, the scheduling reference-guide rows, the interactive Fault Analysis event rows, and the favicon were changed.

### Files changed

- `frontend/src/features/fault_risk/ExperimentalMbistSection.tsx`
- `frontend/src/features/scheduling/analytics/PMICAnalytics.tsx`
- `frontend/index.html`
- `frontend/public/favicon.ico`

### Before and after

| Issue | Before | After |
|---|---|---|
| Engineering evidence | Space toggled the summary. Enter did not. | The control is a button with `aria-expanded` and `aria-controls`. Enter and Space each open it and close it again. One click handler serves both keys. At 1440px and 390px, Enter left it expanded with “Original die-level diagnosis” visible, and the second Enter collapsed it. Space did the same. |
| Scheduling reference-guide rows | The five rows responded only to a click. | Each row is one button. The header row is not focusable. Tab reaches Nominal, then Moderate, Strict, Experimental, and the infeasible 4 mW row. Enter set the power field to `80`. Space set it to `11`. A click set it to `8`. The same Enter path set `80` at 390px. The focused button shows a 1px accent ring. |
| Fault Analysis event rows | Event rows responded only to a click. | Both interactive event tables use one button row per event, with Enter, Space, and click selecting that event. A Space selection showed `P72410-W01-072` / `MEM_SRAM_B5`. The following click showed `MEM_SRAM_B6`. The focused row shows the same accent ring. Summary tables such as “Injected events by die” are not focusable. The closed disclosure does not show its inner rows. |
| Favicon | `GET /favicon.ico` returned 404. | `GET http://localhost:5188/favicon.ico` returned HTTP 200, `content-type: image/x-icon`, 1118 bytes. |

### Keyboard verification

Checked in Chrome at 1440×900 and 390×844. Tab order through the reference buttons follows the row order, ahead of the algorithm choices. Event rows follow the table order. Focus rings were visible on the reference buttons, the evidence button, and the event rows. Non-interactive header and summary rows stayed out of the tab order. No new JavaScript exception or failed API response was recorded during these checks. The existing React Router future-flag warnings were still present.

### Build

`npm run build` in `frontend` completed. `tsc --noEmit` and `vite build` both succeeded. Vite printed the existing large-chunk notice.

### Remaining limitations

- Overview still places two unnamed chart graphics in the tab order. That was outside this fix.
- Auto, CP-SAT, FFD, LPT, and FF were still not executed to completion.
- With the evidence section open, both event tables are in the tab order, so keyboard users pass each event row. The summary tables inside that section are not.

### Overall assessment

SIGN-OFF WITH KNOWN ISSUES

The three accessibility failures and the favicon 404 from the functional pass are fixed. The remaining known item at that point was the unnamed Overview chart tab stops. The chart fix is recorded below.

## Overview chart accessibility

Only `frontend/src/features/dashboard/OverviewCharts.tsx` was changed for this fix. Chart data, colors, sizes, mouse tooltips, and the visible legends and March summary were left as they were.

### Charts inspected

| Chart | Graphical elements | Classification |
|---|---|---|
| Memory type | Donut sectors and the pie group | Decorative. Hover shows a tooltip. The pie group was a tab stop with no accessible name, and moving between sectors did not show the tooltip. Category names stay in the visible legend. |
| Controller distribution | Vertical bars | Decorative. They were not tab stops. Hover shows the controller name and memory count. |
| March SS time per memory | 24 horizontal bars | Decorative. They were not tab stops. Hover shows the duration, including the Slowest or Fastest tag. The visible summary already states the slowest, fastest, serial sum, mean, and median. |
| MBIST die outcome | Donut sectors and the pie group | Decorative, same as Memory type. The pie group was the second unnamed tab stop. |

None of these charts has a control that performs an action. Making a whole chart, or every bar and sector, focusable would add tab stops without a separate action.

### What changed

- Each chart plot is `aria-hidden`, so its SVG is not announced as its own control.
- Both donuts set `rootTabIndex={-1}` on `Pie`. Both bar charts and both donut charts set `accessibilityLayer={false}`.
- Each chart has a screen-reader-only list of its point values. Memory type and die outcome include the same count and share as the tooltip. Controller bars include the memory count. March bars include each memory duration.

### Keyboard-accessible items that remain

The chart graphics are no longer tab stops. Pointer tooltips still open. The value lists, the visible legends, the existing insight text, and the March slowest/fastest summary carry the chart information without a mouse. Sidebar links at 1440px, and the existing “Open navigation” button at 390px, stay in the tab order with a visible focus indicator.

### Verification

Checked in Chrome at 1440×900 and 390×844 on `http://localhost:5188/`.

| Check | 1440px | 390px |
|---|---|---|
| Tab skips decorative chart graphics | PASS. After the five sidebar links, focus returns to the page. No `svg` element has `tabIndex` of 0 or greater. | PASS. Tab reaches “Open navigation” and then the page. No chart graphic is a tab stop. The closed menu is the existing mobile navigation. |
| Interactive chart controls stay keyboard-accessible | PASS. These charts have no action controls. Pointer tooltips still open. | PASS, same finding. |
| Focus indicators remain visible | PASS. Each focused sidebar link had a visible outline. | PASS. The focused menu button had a visible outline. |
| Chart information is available without a mouse | PASS. The four text lists read: SRAM_SP 12 (50.0%), SRAM_DP 8 (33.3%), RF_2P 4 (16.7%); CTRL_ANA_0, CTRL_SEQ_0, CTRL_SRAM_0, and CTRL_SRAM_1 with their memory counts; all 24 March durations, starting with MEM_SRAM_B0 at 3.60448 ms; Pass 2,979 (99.3%) and MBIST Fail 21 (0.7%). | PASS. The same four lists were present. |
| Existing chart interactions | PASS. Pointer hover showed “CTRL_ANA_0 … 8 memories”, “SRAM_SP : 12 (50.0%)”, “Pass : 2,979 (99.3%)”, and “MEM_SRAM_B0 … 3.60448 ms (Slowest)”. Controller chart height stayed 256px. | PASS for the preserved narrow layout. Controller chart height stayed 280px. |
| Unrelated components | PASS. The edit is limited to the Overview chart component. Overview tab order is the existing navigation. | PASS. The collapsed menu behavior is unchanged. |
| Frontend build | PASS. `npm run build` in `frontend` completed with exit code 0. `tsc --noEmit` and `vite build` both succeeded. Vite printed the existing large-chunk notice. | Same build. |
| Console and API | PASS. No JavaScript exception, `console.error`, or failed `/api` response was recorded on the Overview load. | PASS. The 390px reload had the same empty error list and no failed `/api` response. |

### Files changed

- `frontend/src/features/dashboard/OverviewCharts.tsx`
- `docs/MBIST_FRONTEND_FINAL_VERIFICATION_REPORT.md`

### Remaining limitations

- Bars and sectors are not individual tab stops. The text lists provide the values that the tooltips show on hover.
- Auto, CP-SAT, FFD, LPT, and FF were still not executed to completion.
- A failed network response was not forced.
- Keyboard navigation inside the custom-configuration dialog was not tested.
- No screenshot files were saved.

### Overall assessment

The unnamed Overview chart tab stops are fixed. The earlier unexecuted solver methods, forced network failures, and custom-dialog keyboard walk stay **NOT VERIFIED**.

## March algorithm comparison cards

Only the comparison-card presentation in `frontend/src/features/march_selection/MarchSelectionGuide.tsx` was changed. Algorithm definitions, eligibility rules, timing, cycle counts, and the existing sequence list were not changed. The sequences stay in that component and render only after **View operation sequence** is opened.

### What changed

- The ascending and descending sequences are collapsed on each of the three cards.
- The control is a button. It is collapsed by default, and Enter, Space, and click open and close it.
- Estimated time, cycles, and fault evaluation sit on one row from 768px upward and stack at 390px.
- Card padding and the gap between cards are tighter. Names, badges, descriptions, and limitation text stay visible.

### Verification

The default configuration was SRAM_SP, 4 words, 1 bit, 1 port, 800 MHz, with SAF, TF, and RDF selected. Checked in the browser at `http://localhost:5188/march`.

| Check | 1440px | 768px | 390px |
|---|---|---|---|
| All three cards display | PASS. MATS+, March C-, and March SS each show a name, badge, description, metrics, limitation text, and the sequence button. | PASS. The same three cards are present. | PASS. The cards are 325px wide inside the 390px page. |
| Sequences hidden by default | PASS. All three lists were hidden. | PASS. All three lists were hidden. | PASS. All three lists were hidden. |
| Expandable sequences | PASS. A click opened only MATS+ and showed `Ascending: w0`, `Ascending: r0, w1`, and `Descending: r1, w0`. Tab reached the button. Enter opened it and Space closed it. The focus ring was the 1px accent color. March C- and March SS stayed collapsed. | NOT VERIFIED. The control was exercised at 1440px. | NOT VERIFIED. The control was exercised at 1440px. |
| Badges and numerical values | PASS. MATS+ is Partially supported, `0.00005 ms`, 40 cycles. March C- is Eligible, `0.0001 ms`, 80 cycles. March SS is Eligible, `0.00022 ms`, 176 cycles. | PASS. The same values were visible. | PASS. The same values were visible. |
| Overflow and clipping | PASS. Page `scrollWidth` matched the viewport. No card overflowed. The three metrics shared one row. | PASS. No page or card overflow. MATS+ wraps “Fault evaluation Partially supported” onto a second line because the sidebar narrows the card. March C- and March SS stay on one row. | PASS. The three metrics stack. No page overflow. |
| Existing functionality | PASS. Memory fields stayed at the entered defaults. The fault checkboxes and the separate execution-time comparison still showed `0.00005 ms`, `0.0001 ms`, and `0.00022 ms`. | PASS. The same page content was present. | PASS. The collapsed navigation remains available. |
| Frontend build | PASS. `npm run build` in `frontend` completed with exit code 0. Vite printed the existing large-chunk notice. | Same build. | Same build. |

### Files changed

- `frontend/src/features/march_selection/MarchSelectionGuide.tsx`
- `docs/MBIST_FRONTEND_FINAL_VERIFICATION_REPORT.md`

### Remaining limitations

- The sequence buttons were opened with the keyboard at 1440px. That key check was not repeated at 768px or 390px.
- Auto, CP-SAT, FFD, LPT, and FF were still not executed to completion.
- No screenshot files were saved.

## March selection explanatory text

Two visible paragraphs were removed from `frontend/src/features/march_selection/MarchSelectionGuide.tsx`. No replacement text was added. Fault results, card eligibility text, timing values, and the calculation logic were left in place.

The removed paragraphs were the fault-matrix glossary beginning “Detected means the validated one-bit evidence…” and the execution-time explanation beginning “Time is calculated separately from fault detection…”.

### Verification

Checked at `http://localhost:5188/march` with the default configuration: SRAM_SP, 4 words, 1 bit, 1 port, 800 MHz, and SAF, TF, and RDF selected.

| Check | Result |
|---|---|
| Both paragraphs are gone | PASS. Neither sentence remains in the page text at 1440px or 390px. |
| Fault detection results | PASS. SAF is Detected for all three algorithms. TF is Partial for MATS+ and Detected for March C- and March SS. RDF is Detected for all three. The evidence column still says “Validated one-bit simulation”. |
| Times and eligibility | PASS. MATS+ remains Partially supported at `0.00005 ms` and 40 cycles. March C- remains Eligible at `0.0001 ms` and 80 cycles. March SS remains Eligible at `0.00022 ms` and 176 cycles. The card limitation text is still present. |
| Desktop layout | PASS at 1440px. No page overflow. The three execution-time values stay in one row. |
| Mobile layout | PASS at 390px. No page overflow. The execution-time values stack, and the fault table still scrolls inside its wrapper. |
| Frontend build | PASS. `npm run build` in `frontend` completed with exit code 0. Vite printed the existing large-chunk notice. |

### Files changed

- `frontend/src/features/march_selection/MarchSelectionGuide.tsx`
- `docs/MBIST_FRONTEND_FINAL_VERIFICATION_REPORT.md`

## Per-memory execution-time heading

The section heading on the March Algorithm Selection page was renamed from “Execution-time comparison” to “Per-Memory Execution-Time Comparison”. Only that heading text changed. The three timing cards, their values, and the qualification labels were not changed.

### Verification

Checked at `http://localhost:5188/march` with the default configuration.

| Check | 1440px | 390px |
|---|---|---|
| New heading | PASS. The heading reads “Per-Memory Execution-Time Comparison”. The old heading is gone. It stays on one line. | PASS. The same heading is fully visible and stays on one line. |
| Execution-time values | PASS. MATS+ is `0.00005 ms`, Proposed Model A Estimate. March C- is `0.0001 ms`, Proposed Model A Estimate. March SS is `0.00022 ms`, Verified Against Stored Inventory. The three cards share one row. | PASS. The same three values and labels are shown, stacked. |
| Layout | PASS. No page overflow. | PASS. No page overflow. Each card is 325px wide inside the 390px page. |
| Frontend build | PASS. `npm run build` in `frontend` completed with exit code 0. Vite printed the existing large-chunk notice. | Same build. |

### Files changed

- `frontend/src/features/march_selection/MarchSelectionGuide.tsx`
- `docs/MBIST_FRONTEND_FINAL_VERIFICATION_REPORT.md`

## Fault evidence category labels

The four legend chips above the fault table were removed from `frontend/src/features/march_selection/MarchSelectionGuide.tsx`: Validated simulation, Theoretical coverage, Unverified synthetic, and Unsupported, including their descriptions. The table, its status words, and the evaluation logic were not changed.

### Verification

Checked at `http://localhost:5188/march` with SAF, TF, and RDF selected.

| Check | Result |
|---|---|
| Four categories removed | PASS. “Theoretical coverage”, “Unverified synthetic”, “One-bit, one-port evidence”, and “Outside the validated simulator” are absent at 1440px and 390px. |
| Fault table still works | PASS. Selecting WDF added the row Write Disturb Fault: Partial, Partial, Detected. Clearing WDF restored the original three rows. |
| Detection statuses unchanged | PASS. SAF is Detected, Detected, Detected. TF is Partial, Detected, Detected. RDF is Detected, Detected, Detected. The evidence column still says “Validated one-bit simulation”. |
| Desktop layout | PASS at 1440px. No page overflow. The table fits its wrapper. |
| Mobile layout | PASS at 390px. No page overflow. The table is 576px wide inside a 325px wrapper that scrolls horizontally. |
| Frontend build | PASS. `npm run build` in `frontend` completed with exit code 0. Vite printed the existing large-chunk notice. |

### Files changed

- `frontend/src/features/march_selection/MarchSelectionGuide.tsx`
- `docs/MBIST_FRONTEND_FINAL_VERIFICATION_REPORT.md`

## Failure Analysis page header

The page eyebrow, main heading, and introductory paragraph were removed from `frontend/src/features/fault_risk/FaultRiskDashboard.tsx`. The removed text was “Technique 2 — Fault Occurrence”, “MBIST Failure Analysis”, and the source notice beginning “Synthetic modeled ATE estimates…”. The overview, filters, table, and the later “Synthetic injected events” note were left in place. The shared page padding was not changed.

### Verification

Checked at `http://localhost:5188/fault-risk`.

| Check | 1440px | 390px |
|---|---|---|
| Header text removed | PASS. The eyebrow, “MBIST Failure Analysis”, and the synthetic ATE paragraph are absent. | PASS. The same three texts are absent. |
| Overview cards | PASS. MBIST-failing dies 21, synthetic injected events 73, affected lots 5, and affected memories 12. The four cards share one row. | PASS. The same four values are shown in a two-by-two grid. |
| Filters, count, and table | PASS. Die, Lot, Wafer, Memory, and Fault class remain. The count reads “73 of 73 injected events”. The first table has 73 rows. | PASS. The same filters, count, and 73-row table are present. |
| Top spacing | PASS. Failure overview begins 12px below the main content area. No page overflow. | PASS. The heading is 12px below the main area and 57px from the top of the viewport, under the existing mobile header. No page overflow. |
| Frontend build | PASS. `npm run build` in `frontend` completed with exit code 0. Vite printed the existing large-chunk notice. | Same build. |

### Files changed

- `frontend/src/features/fault_risk/FaultRiskDashboard.tsx`
- `docs/MBIST_FRONTEND_FINAL_VERIFICATION_REPORT.md`

## Synthetic injected events by memory

The Failure Analysis page now shows a donut of the synthetic injected events, grouped by the memory identifier on those event records. The chart uses the same filtered event list as the table. Choosing a segment or legend item sets the existing Memory filter. Clear selection removes only that memory filter. The page eyebrow, “MBIST Failure Analysis” heading, and synthetic ATE paragraph stay removed.

### Verification

Checked at `http://localhost:5188/fault-risk`. The overview cards stayed at 21 MBIST-failing dies, 73 synthetic injected events, 5 affected lots, and 12 affected memories.

| Check | Result |
|---|---|
| Initial reconciliation | PASS. The center reads 73. The 12 legend counts are 10, 8, 8, 8, 8, 8, 5, 4, 4, 4, 4, and 2. Their sum is 73, matching “73 of 73 injected events”. |
| Segment click and tooltip | PASS. Hovering the largest segment showed “MEM_SRAM_B3 : 10 (13.7%)”. Clicking it set the Memory filter to MEM_SRAM_B3 and the count to “10 of 73 injected events”. |
| Legend selection and reset | PASS. With Fault class SAF, the donut and table both showed 12 events. Choosing MEM_SRAM_B5 reduced both to 1 event at 100%. Clear selection restored the SAF result of 12 events and left Fault class on SAF. |
| All five filters | PASS. Die P72410-W01-019 showed 2 events. Lot P72411 showed 11. Wafer 1 showed 24. Fault class SAF showed 12. Memory selection followed the chart. Each donut total matched the filtered event count. |
| Empty result | PASS. Die P72410-W01-019 combined with lot P72411 showed “0 of 73 injected events” and “No injected events match the current filters.” |
| Table interaction | PASS. Selecting the first row of the die filter opened event MFE-0001. |
| Desktop layout | PASS at 1440px. The 176px chart and legend sit on one row. No page overflow. The chart graphics are not tab stops. |
| Tablet layout | PASS at 768px. The chart stacks above the legend. No page overflow. |
| Mobile layout | PASS at 390px. The chart stacks above the legend. The card stays inside the page. No page overflow. |
| Frontend build | PASS. `npm run build` in `frontend` completed with exit code 0. Vite printed the existing large-chunk notice. |

### Files changed

- `frontend/src/features/fault_risk/MemoryEventDonut.tsx`
- `frontend/src/features/fault_risk/ExperimentalMbistSection.tsx`
- `docs/MBIST_FRONTEND_FINAL_VERIFICATION_REPORT.md`

## Cascading lot, wafer, and die filters

The Failure Analysis filters are now Lot, Wafer, Die, Memory, and Fault class. Lot, wafer, and die options come from the synthetic injected-event records. A wafer list follows the selected lot. A die list follows the selected lot and wafer. Each die option keeps the physical identity `(lot_id, wafer_id, die_id)`, so the filter does not treat `die_id` as unique by itself. Changing the lot returns wafer and die to All. Changing the wafer returns die to All. Memory and fault class leave lot, wafer, and die as they are. The event count, donut, legend, and table still share one filtered event list.

### Verification

Checked at `http://localhost:5188/fault-risk`. The unfiltered page still reads “73 of 73 injected events”, with donut center 73 and the same 12 memory counts.

| Check | Result |
|---|---|
| Lot limits wafers and dies | PASS. Lot P72410 leaves wafer 1 only and dies P72410-W01-019 and P72410-W01-072. The count, donut center, and table are 5 events. Legend counts 2, 2, and 1 sum to 5. |
| Wafer limits dies | PASS. Lot P72411 and wafer 4 leave only die P72411-W04-081. Count, donut center, legend, and table are 2 events, all for that die. With Lot All, wafer 1 lists the six wafer-1 dies and shows 24 events. Legend counts sum to 24. |
| Lot change resets children | PASS. After lot P72410, wafer 1, die P72410-W01-019, and memory MEM_SRAM_B0, changing the lot to P72411 set wafer and die back to All and kept memory MEM_SRAM_B0. Wafers became 2, 4, and 5. |
| Wafer change resets die | PASS. Lot P72411, wafer 2, and die P72411-W02-097, then wafer 4, returned die to All and listed only P72411-W04-081. |
| Die selection | PASS. Die P72410-W01-019 showed 2 events, both for that die, and the donut center was 2. The stored die value is the lot, wafer, and die identity. |
| Memory and fault class | PASS. Choosing memory MEM_SRAM_B0 left lot P72410, wafer 1, and the selected die in place. Choosing fault class SAF left lot P72411, wafer 4, and die P72411-W04-081 in place. |
| All selections | PASS. Returning every filter to All restored “73 of 73 injected events”, donut center 73, all five wafers, and all 21 dies. |
| Empty result | PASS. Lot P72410 with fault class CFid showed “0 of 73 injected events” and “No injected events match the current filters.” |
| Table interaction | PASS. Selecting the first unfiltered row still opened event MFE-0001. |
| Desktop layout | PASS at 1440px. The five filters share one row. No page overflow. |
| Tablet layout | PASS at 768px. The filters form a two-column grid. No page overflow. |
| Mobile layout | PASS at 390px. The filters stack vertically and stay inside the page. No page overflow. |
| Frontend build | PASS. `npm run build` in `frontend` completed with exit code 0. Vite printed the existing large-chunk notice. |

### Files changed

- `frontend/src/features/fault_risk/ExperimentalMbistSection.tsx`
- `docs/MBIST_FRONTEND_FINAL_VERIFICATION_REPORT.md`

## March Algorithm Selection engineering-evidence check

March Algorithm Selection does not render an Engineering evidence disclosure. The page was checked at `http://localhost:5188/march` and the text “Engineering evidence” is absent. No March selection component was removed. The Engineering evidence button on Fault Analysis was left in place.

### Verification

| Check | Result |
|---|---|
| Engineering evidence on March Selection | PASS. The heading, disclosure, and expandable content are not on `/march` at 1440px or 390px. |
| Remaining sections | PASS. Memory configuration, March algorithm comparison, Fault evaluation, and Per-Memory Execution-Time Comparison are present. Displayed times remain `0.00005 ms`, `0.0001 ms`, and `0.00022 ms`. |
| Desktop layout | PASS at 1440px. No page overflow. |
| Mobile layout | PASS at 390px. No page overflow. |
| Frontend build | PASS. `npm run build` in `frontend` completed with exit code 0. The built script hash matches the previous build. Vite printed the existing large-chunk notice. |

### Files changed

- `docs/MBIST_FRONTEND_FINAL_VERIFICATION_REPORT.md`

## Donut legend spacing

Each Synthetic Injected Events by Memory legend item now keeps its color swatch, memory name, and event count together. The count is shown in parentheses immediately after the name, with a 6px gap. The count is no longer pushed to the far edge of the legend cell. Chart size, colors, segment values, tooltips, and click-to-filter behavior were not changed.

### Verification

Checked at `http://localhost:5188/fault-risk`. The unfiltered legend still lists the same 12 memories and counts.

| Check | Result |
|---|---|
| Count placement | PASS. Every visible count sits 6px after its memory name, in the form `MEM_SRAM_B3 (10)`. |
| Desktop layout | PASS at 1440px. The chart remains 176 by 176. The legend stays in two columns. No page overflow. |
| Tablet layout | PASS at 768px. The same 6px gap is used. Counts remain beside the names, with unused space left after the count. No page overflow. |
| Mobile layout | PASS at 390px. All 12 items remain readable in the two-column legend. The gap stays 6px. No page overflow. |
| Click to filter | PASS. Choosing MEM_SRAM_B3 set the chart center to 10 and the event count to “10 of 73 injected events”. Clear selection restored “73 of 73 injected events”. |
| Frontend build | PASS. `npm run build` in `frontend` completed with exit code 0. Vite printed the existing large-chunk notice. |

### Files changed

- `frontend/src/features/fault_risk/MemoryEventDonut.tsx`
- `docs/MBIST_FRONTEND_FINAL_VERIFICATION_REPORT.md`

## Fault Analysis engineering evidence removal

The Engineering evidence disclosure was removed from Fault Analysis. That includes the heading, the expand arrow, and the expandable die, provenance, and simulator-evidence content. The event records, donut, filters, and overview cards stay. The evidence API, datasets, and calculations were not changed. March Algorithm Selection was not edited.

### Verification

Checked at `http://localhost:5188/fault-risk`.

| Check | Result |
|---|---|
| Section removed | PASS. “Engineering evidence” is absent at 1440px, 768px, and 390px. No disclosure button remains. |
| Donut and filters | PASS. The chart stays 176 by 176. Choosing MEM_SRAM_B7 filters to “2 of 73 injected events” and two table rows. Clear selection restores 73. Lot P72410 still limits wafers to 1 and shows 5 events. |
| Event counts and table | PASS. The unfiltered count is “73 of 73 injected events” and the table has 73 rows. Selecting the first row still opens MFE-0001. |
| Desktop layout | PASS at 1440px. The five filters share one row. No page overflow. |
| Tablet layout | PASS at 768px. The filters stay in a two-column grid. No page overflow. |
| Mobile layout | PASS at 390px. The filters stack. No page overflow. The space after the table is the selected event detail. |
| Frontend build | PASS. `npm run build` in `frontend` completed with exit code 0. Vite printed the existing large-chunk notice. |

### Files changed

- `frontend/src/features/fault_risk/ExperimentalMbistSection.tsx`
- `frontend/src/features/fault_risk/FaultRiskDashboard.tsx`
- `docs/MBIST_FRONTEND_FINAL_VERIFICATION_REPORT.md`

## Overview technique cards

The Repair Optimization card was removed from the overview slide of `MBIST_Optimizer_Five_Page_Techniques.pptx`. The slide now shows three equal cards in one row: Power-Aware Scheduling (01), March Algorithm Selection (02), and Fault Analysis (03). Their headings, descriptions, icons, and numbers are unchanged. There is no empty fourth-card space.

The app Overview page does not list techniques. It still shows the existing memory, die, and MBIST-failing-die cards. The sidebar still lists Power-Aware Scheduling, SoC-Level Optimization, March Algorithm Selection, and Fault Analysis. Repair Optimization is not in that menu. The separate blocked repair page and its route were left in place. No backend, API, dataset, or technique logic was changed.

The fifth slide still explains repair as planned. It does not present a finished repair plan.

### Verification

| Check | Result |
|---|---|
| Overview slide | PASS. Slide 1 contains only the three technique cards. “Repair Optimization”, “Looks for a suitable way to repair a faulty memory.”, and “Spare parts are listed. A finished repair plan is not created yet.” are absent from that slide. |
| App overview | PASS. At 1440px the three metric cards share one row, each 378px wide. At 390px they stack at 358px wide. Neither viewport overflows. The page text does not include Repair Optimization. |
| Navigation | PASS. The links are Overview, Power-Aware Scheduling, SoC-Level Optimization, March Algorithm Selection, and Fault Analysis. |
| Frontend build | PASS. `npm run build` in `frontend` completed with exit code 0. Vite printed the existing large-chunk notice. The built files are `index-F4P9ftCS.css` and `index-bG7LPV7m.js`. |

### Files changed

- `tools/build_five_slide_deck.py`
- `MBIST_Optimizer_Five_Page_Techniques.pptx`
- `docs/MBIST_FRONTEND_FINAL_VERIFICATION_REPORT.md`

## Overview MBIST die outcome removal

The MBIST die outcome card was removed from the Overview page. That includes the heading, the Pass/MBIST Fail donut, its legend, the “What this tells you” heading, and the pass and failure explanation. The metric cards, March SS time card, memory-type chart, controller chart, and per-memory March SS chart stay. The overview response still includes the die-outcome counts and the `fault-type` distribution. They are no longer drawn on this page. The footer disclaimer is unchanged. No other page, API, or dataset was edited.

### Verification

Checked at `http://localhost:5188/`.

| Check | Result |
|---|---|
| Section removed | PASS. “MBIST die outcome” is absent at 1440px, 768px, and 390px. The page has one donut, with three memory-type slices. The Pass/MBIST Fail legend is absent. |
| Remaining charts and cards | PASS. Memory instances, dies, and MBIST failing dies remain. The March SS serial sum is 46.858 ms. Memory type still lists SRAM_SP 12 (50.0%), SRAM_DP 8 (33.3%), and RF_2P 4 (16.7%). Controller distribution still has four bars. The per-memory chart still has 24 bars. `/api/dashboard/overview` still returns `fault-type` with Pass 2,979 and MBIST Fail 21. |
| Desktop layout | PASS at 1440px. The three metric cards share one row at 378px each. Memory type and controller distribution sit side by side at 572px. The March chart uses the content width, 1,153px. The gap under the last card is 17px. No page overflow. |
| Tablet layout | PASS at 768px. The metric cards stay in one row. Memory type and controller distribution stack. The March chart uses the content width, 481px. No page overflow. |
| Mobile layout | PASS at 390px. Cards and charts stack at 358px. The navigation menu button is present. The footer disclaimer remains. No page overflow. |
| Frontend build | PASS. `npm run build` in `frontend` completed with exit code 0. Vite printed the existing large-chunk notice. The built files are `index-F4P9ftCS.css` and `index-B0mSDwLG.js`. |

### Files changed

- `frontend/src/features/dashboard/OverviewDashboard.tsx`
- `docs/MBIST_FRONTEND_FINAL_VERIFICATION_REPORT.md`
