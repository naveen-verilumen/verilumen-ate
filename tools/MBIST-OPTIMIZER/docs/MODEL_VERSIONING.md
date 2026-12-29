# Model versioning

`backend/models/registry.json` lists every published version and the single `active_version`. Opening the API when the file is absent returns an empty list and does not create a model.

## Status

| Status | Meaning |
|---|---|
| `evaluated` | Training and the baseline comparison finished, and the model was not worse than the best feasible baseline by the recorded rule. It is not used for inference until it is promoted. |
| `experimental` | The saved evaluation was worse than Memory-ID first-fit, first-fit decreasing, and longest processing time. It is kept and is not activated unless promotion sends `confirm_inferior: true`. |
| `active` | The one version used by normal inference. |
| `deprecated` | `POST /api/scheduling/models/deprecate` sets this status and clears it from active inference. Promotion refuses it. Rollback can make it active again. |

Publishing a run never sets it active. Promoting another version returns the previous active version to `evaluated`. Rollback sets the named version active. Old checkpoint directories are not deleted.

The comparison rule, on the same scenario and dataset fingerprint, is: better when the inference seed's makespan is shorter than the best feasible baseline by more than `1e-6`; similar when the absolute gap is at most `max(0.001 ms, 1% of that baseline)`; otherwise worse. An infeasible AI schedule is worse. Similar and better models still wait for an explicit promote.

## How to activate a model

1. Train from the AI model tab, or `POST /api/scheduling/train`.
2. Wait until training status is `completed`. The response names the saved version and says it was not activated.
3. Open the version and read `evaluation.json` for the scenario, makespan, feasibility, and the three baselines.
4. `POST /api/scheduling/models/promote` with `{ "version": "mbist_scheduler_v1" }`. Add `"confirm_inferior": true` only when you intend to activate a worse model.
5. `POST /api/scheduling/models/rollback` with a version name to return to an earlier checkpoint.
