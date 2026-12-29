# Implementation status

Foundation, constraint sheet, and a Technique 1 simulation engine. Techniques 2, 3, and 4 are unchanged.

## Done

- Project layout, copied source CSVs, and backend loader with a single in-process cache.
- Validation of schema, keys, foreign keys, duplicates, formulas, and the known limitations.
- Dataset summaries, overview dashboard, and four technique profiles.
- Scheduling constraint sheet. The shipped file keeps the power cap unset, the controller rule off, and zone limits empty.
- Technique 1 simulation on `memories.csv`: memory graph, relational GNN, pointer decoder, PPO, four baselines, and CP-SAT window refinement.
- Named scenarios that overlay the experimental 171.179 mW cap without writing `scheduling_constraints.json`.
- Schedule metrics against the inventory serial March SS sum only.
- Session-power model left unavailable. There are no measured session-power labels.
- Memory test scheduling is the **Test scheduling** sidebar item. The page is a two-step workflow: select a condition, then select FFD, LPT, and PPO and run them through the existing schedule endpoint. Former section URLs redirect to `/scheduling`. Constraints stay at `/scheduling/constraints`.
- Saved model versions under `backend/models/`. Training publishes a checkpoint only after evaluation. Inference loads the active version and does not train. A worse model is not activated unless promotion explicitly confirms it. See `docs/MODEL_PERSISTENCE.md`, `docs/MODEL_VERSIONING.md`, and `docs/AI_INFERENCE_WORKFLOW.md`. The 1,200-memory inventory has no active model until that workflow is run.
- Automatic experiment settings on Advanced analysis: fixed seeds 7, 11, 19, 42, and 123, and a solver time budget from the memory count. Manual override remains available. The backend validates and stores the settings. Five seeds and the time budget do not guarantee a better schedule. See `docs/TECHNIQUE_1_SCHEDULING_ENGINE.md`.
- Pytest, plus the frontend typecheck and production build.

## Not done, on purpose

- A claim that inventory makespan is production test-time reduction.
- Treating 171.179 mW, the controller rule, or any zone limit as an approved silicon specification.
- A trained session-power predictor.
- March pruning, a risk model, or BIRA/BISR.
- Production generalization from the PPO smoke budget, the five automatic seeds, or a saved checkpoint. No 1,200-memory registry model is active.

## Next work

1. Replace the experimental cap, controller rule, and zone limits only when hardware supplies them. Until then, keep the shipped file unset and label experimental runs as assumptions.
2. Keep March work at the detection table until element logs and a required fault list exist.
3. Freeze the risk-model target and the feature-time list before any fit. Leave `repaired_rows` and `repaired_cols` out until a prior insertion is identified.
4. Leave repair optimization blocked until bitmaps and repair solutions exist.
