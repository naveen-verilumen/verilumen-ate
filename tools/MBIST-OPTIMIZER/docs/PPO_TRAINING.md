# PPO training

PPO trains the GNN encoder, the pointer decoder, and a value critic on the scheduling environment. The implementation is `backend/app/techniques/scheduling/ppo.py`.

## Environment

Each step shows:

- the open session
- the remaining memory ids
- the features of the memory just selected
- synthetic session power
- controller counts in the open session
- configured zone power when a zone limit exists, otherwise the zone sums in the open session with no limit applied
- the sessions closed so far

The pointer chooses a memory index or the close-session action. Scheduled memories are masked. A memory that would break an enabled power, controller, or zone rule is masked. Close is masked while the session is empty. A rejected action returns reward -1 and does not change the schedule.

Closing a session adds `-duration / serial_sum`. Finishing with every memory scheduled once adds a small completion bonus. A deadlock, which happens when a memory cannot fit even in an empty session, ends the episode as infeasible and leaves that memory unscheduled.

## Policy

- Actor: pointer logits over the 32-dimensional embeddings plus one learned close vector. Illegal logits are set to -1e9.
- Critic: an MLP on the mean embedding of remaining memories, the mean embedding of the open session, and four scalars (power used over the cap, session fill, controller rule on, cap unset).
- Advantage: GAE with gamma 0.99 and lambda 0.95.
- Update: clipped surrogate (epsilon 0.2), value loss weight 0.5, entropy weight 0.01, Adam at 3e-4, gradient clip 0.5, two epochs per update.
- Seeds are applied to Python, NumPy, and PyTorch. CPU thread count is set to 1 during training.

## Smoke budget

`config/technique1_training.json`:

| Setting | Value |
|---|---|
| Seeds | 7, 11, 19 |
| Updates | 1 |
| Episodes per update | 1 |
| k | 8 |

This budget is enough to execute the learning step and record reward, makespan, session count, feasibility, and constraint violations. It is not a claim that the policy has beaten the baselines or that it will transfer to silicon.

Checkpoints are `reports/technique1/ppo_<scenario>_seed<seed>.pt`. The history JSON sits beside them. `POST /api/scheduling/ppo/schedule` returns 422 when the checkpoint for that scenario and seed is absent. It does not invent a schedule.

## Recorded smoke run

The budget above was executed on this machine. Histories are in `reports/technique1/`. Nothing here is a production result.

Shipped configuration, one sampled episode per seed. Power was not validated. The unconstrained baseline makespan is 0.601 ms (one session). The sampled episodes did not reach it:

| Seed | Reward | Makespan | Sessions | Feasible | Violations |
|---:|---:|---:|---:|---|---:|
| 7 | 0.018952 | 2.441 ms | 7 | assignment complete | 0 |
| 11 | -0.012574 | 4.919 ms | 14 | assignment complete | 0 |
| 19 | 0.006055 | 3.454 ms | 14 | assignment complete | 0 |

Experimental 171.179 mW cap with the controller rule enabled. Sampled training episodes stayed feasible. Greedy decode after the same update was feasible and worse than first-fit decreasing (3.175 ms):

| Seed | Sampled makespan | Sampled sessions | Greedy makespan | Greedy sessions | Max greedy power |
|---:|---:|---:|---:|---:|---:|
| 7 | 10.769 ms | 32 | 22.289 ms | 130 | 119.613 mW |
| 11 | 11.457 ms | 37 | 60.424 ms | 780 | 40.967 mW |
| 19 | 11.034 ms | 34 | 22.206 ms | 306 | 171.043 mW |

Controller conflicts were 0 and no memory was omitted. The smoke budget did not beat the deterministic baselines.

Training success on this inventory does not prove production generalization. The policy is scored on the same synthetic memories it trained on. There is no separate product, no measured session power, and no approved power cap in the shipped configuration.
