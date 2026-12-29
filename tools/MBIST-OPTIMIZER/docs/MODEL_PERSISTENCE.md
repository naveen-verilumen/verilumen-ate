# Model persistence

The scheduler keeps the existing graph encoder, pointer decoder, and PPO policy. A training run writes PyTorch `state_dict` files. Schedule generation loads those files and does not train.

## Directory

Checkpoints live under `backend/models/` unless `MBIST_MODELS_DIR` points somewhere else.

```text
backend/models/
  registry.json
  checkpoints/
    mbist_scheduler_v1/
      gnn_weights.pt
      pointer_weights.pt
      ppo_policy.pt
      preprocessing.json
      metadata.json
      evaluation.json
      seeds/seed_<id>/
```

`gnn_weights.pt` is the encoder `state_dict`. `pointer_weights.pt` is the pointer decoder `state_dict`. `ppo_policy.pt` is the critic `state_dict`. The files are not pickled module objects. Each trained seed is also stored under `seeds/seed_<id>/`. The top-level weight files are the inference seed: the evaluated seed with the shortest feasible makespan, or the shortest makespan if none are feasible.

`preprocessing.json` stores the training numeric mean and standard deviation, categorical value-to-index maps, feature order, `knn_k`, and edge types. `metadata.json` stores the architecture version `gnn-pointer-ppo-v1`, the preprocessing version `technique1-preprocessing-v1`, seeds, hyperparameters, the dataset SHA-256 fingerprint, training duration, and the training history. `evaluation.json` stores the three baselines and every seed.

Versions are written to a staging directory and renamed into place. An existing version directory is not replaced. `registry.json` is written through a temporary file. A failed training run does not call publish, so an older checkpoint stays as it was.

## What is not claimed

Synthetic `test_power_mw` is not measured silicon power. A saved checkpoint is not evidence of production generalization. The full 1,200-memory inventory does not have an active model until someone trains, evaluates, and promotes one. The automated test trains four memories in a temporary directory.
