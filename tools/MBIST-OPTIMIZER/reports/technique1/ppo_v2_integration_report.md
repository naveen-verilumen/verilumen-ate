# PPO V2 integration report

No training run was started. Gamma and GAE lambda were not changed. Reward B was not implemented. `mbist_scheduler_v1` was not activated or promoted. `config/technique1_training.json`, the V1 checkpoints, the constraint file, and the existing experiment reports were not overwritten.

## API

`POST /api/scheduling/train` takes `configuration_version`.

- Omitted or `v1` loads `config/technique1_training.json`, writes to `reports/technique1/`, and can publish a new inactive registry version. That is the previous path, and it is still the dashboard path because the Train button does not send the field.
- `v2` loads `config/technique1_training_v2.json` only. Checkpoints and the history JSON go to `reports/technique1/ppo_v2/`. The worker checks that this directory is `ppo_v2` inside the technique1 reports directory. It does not publish to the registry and does not activate a model.
- Any other version returns HTTP 422 with the text that V1 was not used. A missing V2 file, a reward other than `A_close_duration`, or a V2 checkpoint directory other than `ppo_v2` also fails before a thread starts.

Training status now includes `configuration_version` and `configuration_sha256`. The experiment record stores the version, the file path, the file hash, the scenario, the seeds, the reward version, and the hyperparameters used for that request.

## Tests

`tests/test_ppo_v2_preflight.py` covers an unknown version, a rejected reward, an omitted version resolving to V1, and a mocked V1-then-V2 start on a four-memory inventory. The mock does not optimize weights. The V1 sentinel file stayed `v1-sentinel`. The V2 history was written only under `ppo_v2` and recorded `published_to_registry: false`. The real registry bytes, the V1 configuration bytes, and the constraint bytes were unchanged.

`test_graph_view_is_a_sample_and_saved_training_is_labeled` no longer expects the three smoke makespans. It checks that saved rows are sampled training episodes, that the required fields are present, that reading them does not change the history files, that the graph view is a 40-node sample, and that shipped-default baseline rows are baseline algorithms rather than training episodes.

`POST /api/scheduling/train` with `configuration_version` `v3` returns 422 and leaves status idle. That request does not start training.

The training-status sentence in the dashboard shows the configuration version from the API. The button still starts V1. No browser pass was available, so that sentence was not clicked through.

## Discount

At `gamma = 0.99`, a reward 1,200 steps later keeps weight `5.784e-6`. At `0.995` the weight is `0.002442`, at `0.999` it is `0.301013`, and at `1.0` it is `1`. The GAE trace uses `gamma * lambda`. With lambda `0.95` that product stays between `0.9405` and `0.95`, and the advantage weight is below one percent by about 75 to 90 steps for every candidate gamma. `gamma = 1` matches the finite undiscounted makespan sum because the episode terminates and the bootstrap is 0. It does not guarantee a better PPO run. Details are in `reports/technique1/discount_factor_analysis.md`.

## Runtime estimates

From 636.2 seconds for 40 V1 episodes, at 15.905 seconds per episode if that time scales evenly:

| Budget | Episodes | Linear estimate | Uncertainty |
|---|---:|---:|---|
| Diagnostic: 1 seed, 1 update, 1 episode | 1 | 16 seconds | about 0.5 to 3 minutes |
| Learning pilot: 5 seeds, 20 updates, 4 episodes | 400 | 1 hour 46 minutes | about 1.2 to 2.5 hours |
| Extended: 5 seeds, 40 updates, 8 episodes | 1,600 | 7 hours 4 minutes | about 5 to 10 hours |

A later best-of-100 evaluation is about one extra hour at 7 seconds per rollout and is not inside those training estimates. None of the three budgets was written into `technique1_training_v2.json` and none was started. The extended budget waits on a stable improvement in the learning pilot.

## Unresolved

- Gamma and lambda are unchanged, so early close penalties still dominate advantages at the current settings.
- Reward B and a zero-terminal-potential shaping term are still not implemented.
- The prepared V2 file is still the 4-update, 2-episode pilot budget. The three proposals are documents only.
- The dashboard cannot select V2. A V2 run has to send `configuration_version: "v2"` itself.
- V2 completion does not create a registry entry. Publishing that checkpoint later is a separate step and was not added to this request.
- `gamma = 1` was not trained, so there is no measured makespan for it.
