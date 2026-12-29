# AI inference workflow

Train, evaluate, save, then load. Generating a schedule does not start PPO, does not update weights, and does not change the active version.

## Train

Training starts only from the Train / Retrain control or `POST /api/scheduling/train`. Automatic mode uses seeds 7, 11, 19, 42, and 123. Manual mode uses the integers you enter. Each seed is recorded on its own. The worker reports the current seed and episode. A second training request is refused while one is running.

After every seed finishes, the worker evaluates the saved policy and the three baselines on the same scenario. Only then does it publish `mbist_scheduler_vN`. If training or evaluation fails, no new registry entry replaces the active model.

## Infer

`GET /api/scheduling/models/inference-status` reports whether an active checkpoint is ready. It does not load weights or start training.

`POST /api/scheduling/models/infer` with a `scenario_id`:

1. Reads `active_version` from `registry.json`.
2. Checks that the weight files and JSON files exist.
3. Checks the architecture version, preprocessing version, feature order, and dataset fingerprint.
4. Loads the three `state_dict` files with `weights_only=True`.
5. Rebuilds the graph with the saved mean, standard deviation, and category maps. It does not refit normalization.
6. Sets evaluation mode, disables gradients, and decodes greedily.

If there is no active compatible model, the API returns:

`No compatible trained AI model is available. Train and evaluate a model before generating an AI schedule.`

An unknown category, a feature-order mismatch, or a different dataset fingerprint stops inference. The service does not retrain and does not change the preprocessing file to make the request fit.

The response includes `model_inference`: model version, checkpoint id, dataset fingerprint, preprocessing version, scenario, seed, inference timestamp, runtime, and schedule metrics. Optional CP-SAT uses `algorithm: "saved_model"` and adds the solver time limit and status to that record. The checkpoint files are not overwritten.

`POST /api/scheduling/ppo/schedule` still loads the older per-seed files under `reports/technique1/`. The scheduling workspace button **Generate AI schedule** uses the registry, not those files, and does not fall back to an untrained policy.

The full inventory has no active registry model from this implementation. A four-memory training run in the test suite is the save, load, and schedule check.
