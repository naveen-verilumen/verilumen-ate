# Technique 1 PPO V2 integration

The training API now takes an explicit configuration version. Omitting it stays on V1. Selecting `v2` loads `config/technique1_training_v2.json` and writes only under `reports/technique1/ppo_v2/`. This document describes that path. No training run was started.

## Selection

`POST /api/scheduling/train` accepts `configuration_version`.

| Request | Configuration file | Checkpoint directory | Registry |
|---|---|---|---|
| field omitted, or `v1` | `config/technique1_training.json` | `reports/technique1/` | publishes a new inactive version, same as before |
| `v2` | `config/technique1_training_v2.json` | `reports/technique1/ppo_v2/` | not published and not activated |
| any other value | none | none | training does not start |

`v2` is not used when the field is missing. If the V2 file is missing, or its reward version is not `A_close_duration`, or its checkpoint directory is not `ppo_v2`, the request fails and V1 is not loaded in its place. If the V1 file itself redirects checkpoint output, V1 training fails instead of writing somewhere else.

The dashboard Train button still omits `configuration_version`, so it remains V1.

## What is recorded

Training status includes `configuration_version` and `configuration_sha256`. The experiment record, which is written under `reports/technique1/experiments/`, includes:

- configuration version
- configuration path
- SHA-256 of the configuration file bytes
- scenario id
- seeds actually used
- reward version
- the hyperparameters of the run, including any seed, update, or episode override from the request

The same identity is copied onto the history JSON when a run finishes. A V2 history file is `reports/technique1/ppo_v2/ppo_<scenario>_history.json`. The worker refuses to write that file into the V1 directory.

## Reward guard

Reward A (`A_close_duration`) is the only implemented reward. Any other `reward_version` fails before a training thread starts. Reward B and potential shaping are not implemented. Gamma remains `0.99` and GAE lambda remains `0.95` in both configuration files.

## What a later V2 run must not do

It must not overwrite `ppo_<scenario>_seed<seed>.pt` files in `reports/technique1/`. It must not change `backend/models/registry.json`, `mbist_scheduler_v1`, `config/technique1_training.json`, or `config/scheduling_constraints.json`. The V2 worker does not call model publication. Activation remains a separate explicit action and was not performed.
