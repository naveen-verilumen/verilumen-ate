"""PPO over the pointer policy. A finished run is a simulation result, not production evidence."""

from __future__ import annotations

import hashlib
import json
import random
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np
import torch
from torch.distributions import Categorical

from app.techniques.scheduling.baselines import pack
from app.techniques.scheduling.close_diagnostics import session_close_diagnostics
from app.techniques.scheduling.environment import SchedulingEnv, critic_schedule_features, state_tensors
from app.techniques.scheduling.graph import MemoryGraph, build_memory_graph
from app.techniques.scheduling.inventory import Inventory
from app.techniques.scheduling.metrics import evaluate_schedule, violation_count
from app.techniques.scheduling.models import ModelSpec, SchedulingPolicy, critic_base_width, critic_input_width
from app.techniques.scheduling.scenarios import ActiveRules

IMPLEMENTED_REWARD_VERSION = "A_close_duration"
DEFAULT_EVALUATION_METHODS = (
    "greedy",
    "sampled",
    "best_of_10",
    "best_of_50",
    "best_of_100",
    "first_fit_decreasing",
    "longest_processing_time",
)

PRODUCTION_NOTE = (
    "Training completed on the synthetic inventory used for scheduling. "
    "That does not prove production generalization."
)


@dataclass
class PPOConfig:
    seeds: list[int] = field(default_factory=lambda: [7, 11, 19])
    updates: int = 1
    episodes_per_update: int = 1
    learning_rate: float = 3e-4
    clip_eps: float = 0.2
    gamma: float = 0.99
    gae_lambda: float = 0.95
    entropy_coef: float = 0.01
    value_coef: float = 0.5
    ppo_epochs: int = 2
    max_grad_norm: float = 0.5
    knn_k: int = 8
    hidden_dim: int = 64
    embed_dim: int = 32
    categorical_embed: int = 8
    reward_version: str = IMPLEMENTED_REWARD_VERSION
    evaluation_rollouts: int = 0
    evaluation_rollout_seed_start: int = 40000
    evaluation_methods: list[str] = field(default_factory=lambda: list(DEFAULT_EVALUATION_METHODS))
    checkpoint_output_directory: str | None = None
    evaluate_during_training: bool = False

    def spec(self) -> ModelSpec:
        spec = ModelSpec()
        spec.hidden_dim = self.hidden_dim
        spec.embed_dim = self.embed_dim
        spec.categorical_embed = self.categorical_embed
        return spec


def policy_spec(config: PPOConfig) -> ModelSpec:
    """V1 and saved 68-input checkpoints stay on the original critic. New V2 training uses 71 inputs."""
    spec = config.spec()
    if config.checkpoint_output_directory == "ppo_v2":
        spec.critic_extra_features = 3
        spec.critic_state_version = "augmented_71_input"
    return spec


def load_ppo_config(path: Path) -> PPOConfig:
    if not path.is_file():
        return PPOConfig()
    payload = json.loads(path.read_text(encoding="utf-8"))
    known = {name: payload[name] for name in PPOConfig.__dataclass_fields__ if name in payload}
    return PPOConfig(**known)


def resolve_training_configuration(version: str | None, *, v1_path: Path, v2_path: Path) -> dict:
    """Select V1 or V2. An omitted version is V1. An unknown version does not load V1."""
    if version is None or version == "v1":
        chosen = "v1"
        path = v1_path
    elif version == "v2":
        chosen = "v2"
        path = v2_path
        if not path.is_file():
            raise ValueError(f"V2 configuration file is missing: {path}. V1 was not used.")
    else:
        raise ValueError(f"Unknown configuration version {version!r}. V1 was not used.")
    if not path.is_file():
        raise ValueError(f"Configuration file is missing: {path}. Training was not started.")
    raw = path.read_bytes()
    config = load_ppo_config(path)
    if config.reward_version != IMPLEMENTED_REWARD_VERSION:
        raise ValueError(
            f"Reward version {config.reward_version!r} is not implemented. "
            "Training was not started."
        )
    if chosen == "v1" and config.checkpoint_output_directory:
        raise ValueError(
            "The V1 configuration redirects checkpoint output. "
            "V1 training was not started and V2 was not selected."
        )
    if chosen == "v2" and config.checkpoint_output_directory != "ppo_v2":
        raise ValueError(
            "V2 checkpoints must use the ppo_v2 directory. "
            "Training was not started and V1 was not used."
        )
    return {
        "configuration_version": chosen,
        "configuration_path": str(path),
        "configuration_sha256": hashlib.sha256(raw).hexdigest(),
        "config": config,
    }


def set_seed(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)


@dataclass
class Transition:
    action: int
    logp: float
    value: float
    reward: float
    done: bool
    session: list[int]
    scheduled: np.ndarray


def train_policies(
    inventory: Inventory,
    rules: ActiveRules,
    config: PPOConfig,
    reports_dir: Path,
    on_progress=None,
) -> dict:
    """Train one policy per seed. Sampled training rows and inference evaluations are stored separately."""
    if config.reward_version != IMPLEMENTED_REWARD_VERSION:
        raise RuntimeError(
            f"Reward version {config.reward_version!r} is not implemented. "
            "The proposed potential-based reward was not enabled because its terminal potential is not zero. "
            "Training was not started."
        )
    torch.set_num_threads(1)
    graph = build_memory_graph(inventory, knn_k=config.knn_k)
    if graph.issues:
        raise RuntimeError("Graph validation failed: " + "; ".join(graph.issues))
    output_dir = _checkpoint_dir(reports_dir, config)
    output_dir.mkdir(parents=True, exist_ok=True)
    spec = policy_spec(config)
    history: list[dict] = []
    update_metrics: list[dict] = []
    inference_evaluations: list[dict] = []
    checkpoints: list[str] = []
    for seed in config.seeds:
        history_start = len(history)
        if on_progress is not None:
            on_progress({"seed": seed, "episode": 0, "phase": "seed"})
        set_seed(seed)
        policy = SchedulingPolicy(graph.category_cardinalities, spec)
        optimizer = torch.optim.Adam(policy.parameters(), lr=config.learning_rate)
        tensors = _graph_tensors(graph)
        seed_updates: list[dict] = []
        for update in range(config.updates):
            episodes: list[list[Transition]] = []
            batch_rows: list[dict] = []
            for episode_index in range(config.episodes_per_update):
                if on_progress is not None:
                    on_progress({"seed": seed, "update": update, "episode": episode_index, "phase": "episode"})
                transitions, sessions, omitted, rejected = _rollout(policy, inventory, rules, tensors)
                episodes.append(transitions)
                metrics = evaluate_schedule(
                    sessions, omitted, inventory, rules, "ppo", 0.0, solver_status=None
                )
                episode_reward = round(sum(step.reward for step in transitions), 6)
                row = {
                    "metric_kind": "sampled_training_episode",
                    "seed": seed,
                    "update": update,
                    "episode": episode_index,
                    "reward": episode_reward,
                    "episode_reward": episode_reward,
                    "makespan_us": metrics["inventory_makespan_us"],
                    "makespan_ms": metrics["inventory_makespan_ms"],
                    "sessions": metrics["total_sessions"],
                    "session_count": metrics["total_sessions"],
                    "feasible": metrics["feasible"],
                    "feasibility_status": metrics["feasibility_status"],
                    "constraint_violations": violation_count(metrics),
                    "duplicate_memory_count": metrics["duplicate_memory_count"],
                    "unscheduled_memory_count": metrics["unscheduled_memory_count"],
                    "power_validation": metrics["power_validation"],
                    "rejected_actions": rejected,
                    "close_diagnostics": session_close_diagnostics(sessions, inventory, rules),
                    "production_generalization_claimed": False,
                }
                history.append(row)
                batch_rows.append(row)
                if on_progress is not None:
                    on_progress(
                        {
                            "seed": seed,
                            "update": update,
                            "episode": episode_index,
                            "phase": "episode_recorded",
                            "episode_reward": episode_reward,
                            "makespan_ms": metrics["inventory_makespan_ms"],
                            "sessions": metrics["total_sessions"],
                            "feasible": metrics["feasible"],
                            "constraint_violations": row["constraint_violations"],
                        }
                    )
            update_row = _ppo_update(policy, optimizer, inventory, rules, tensors, episodes, config)
            update_row["seed"] = seed
            update_row["update"] = update
            update_row["source"] = "sampled_training_episodes_in_this_update"
            update_row["training_episode_count"] = len(batch_rows)
            update_row["training_episode_reward_mean"] = _mean(row["episode_reward"] for row in batch_rows)
            update_row["training_episode_makespan_ms_mean"] = _mean(row["makespan_ms"] for row in batch_rows)
            update_row["training_session_count_mean"] = _mean(row["session_count"] for row in batch_rows)
            update_row["training_constraint_violations_sum"] = int(sum(row["constraint_violations"] for row in batch_rows))
            update_metrics.append(update_row)
            seed_updates.append(update_row)
            if on_progress is not None:
                on_progress(
                    {
                        "seed": seed,
                        "update": update,
                        "episode": None,
                        "phase": "update_recorded",
                        "metrics": {
                            "metric_kind": "ppo_update",
                            "policy_loss": update_row["policy_loss"],
                            "value_loss": update_row["value_loss"],
                            "entropy": update_row["entropy"],
                            "approximate_kl": update_row["approximate_kl"],
                            "clip_fraction": update_row["clip_fraction"],
                            "advantage_mean": update_row["advantage_mean"],
                            "advantage_std": update_row["advantage_std"],
                            "gradient_norm": update_row["gradient_norm"],
                            "explained_variance": update_row["explained_variance"],
                        },
                    }
                )
        inference_evaluation = None
        if config.evaluate_during_training:
            from app.techniques.scheduling.v2 import evaluate_inference_methods

            inference_evaluation = evaluate_inference_methods(
                policy,
                inventory,
                rules,
                tensors,
                policy_seed=seed,
                rollout_count=int(config.evaluation_rollouts),
                rollout_seed_start=int(config.evaluation_rollout_seed_start),
                methods=list(config.evaluation_methods),
            )
            inference_evaluations.append(inference_evaluation)
        path = output_dir / f"ppo_{rules.scenario_id}_seed{seed}.pt"
        torch.save(
            {
                "state_dict": policy.state_dict(),
                "category_cardinalities": graph.category_cardinalities,
                "seed": seed,
                "scenario_id": rules.scenario_id,
                "config": asdict(config),
            },
            path,
        )
        checkpoints.append(path.name)
        seed_history = history[history_start:]
        (output_dir / f"ppo_{rules.scenario_id}_seed{seed}_experiment.json").write_text(
            json.dumps(
                {
                    "seed": seed,
                    "scenario_id": rules.scenario_id,
                    "checkpoint": path.name,
                    "reward_version": config.reward_version,
                    "history": seed_history,
                    "update_metrics": seed_updates,
                    "inference_evaluation": inference_evaluation,
                    "evaluation_separated_from_training_episodes": True,
                    "seed_changed_during_run": False,
                    "production_generalization_claimed": False,
                    "convergence_guaranteed": False,
                },
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
    record = {
        "status": "completed",
        "message": PRODUCTION_NOTE,
        "scenario_id": rules.scenario_id,
        "config": asdict(config),
        "history": history,
        "update_metrics": update_metrics,
        "inference_evaluations": inference_evaluations,
        "reward_version": config.reward_version,
        "evaluation_separated_from_training_episodes": True,
        "checkpoint_directory": str(output_dir),
        "checkpoints": checkpoints,
        "seeds": list(config.seeds),
        "seed_changed_during_run": False,
        "convergence_guaranteed": False,
        "generalization_guaranteed": False,
        "production_ready": False,
        "production_generalization_claimed": False,
        "architecture": architecture_dict(spec, graph.category_cardinalities),
    }
    (output_dir / f"ppo_{rules.scenario_id}_history.json").write_text(
        json.dumps(record, indent=2) + "\n", encoding="utf-8"
    )
    return record


def generate_ppo_schedule(
    inventory: Inventory,
    rules: ActiveRules,
    checkpoint: Path,
    greedy: bool = True,
) -> tuple[list[list[int]], list[int], float]:
    import time

    payload = torch.load(checkpoint, map_location="cpu", weights_only=False)
    config = PPOConfig(**payload["config"])
    graph = build_memory_graph(inventory, knn_k=config.knn_k)
    spec = config.spec()
    apply_saved_critic_width(spec, payload["state_dict"])
    policy = SchedulingPolicy(payload["category_cardinalities"], spec)
    policy.load_state_dict(payload["state_dict"])
    set_seed(int(payload["seed"]))
    started = time.perf_counter()
    sessions, omitted = _decode(policy, inventory, rules, _graph_tensors(graph), greedy=greedy, seed=int(payload["seed"]))
    return sessions, omitted, time.perf_counter() - started


def infer_loaded_policy(policy, inventory: Inventory, rules: ActiveRules, graph: MemoryGraph, seed: int):
    """Greedy decode with gradients off. Does not train or write a checkpoint."""
    policy.eval()
    for parameter in policy.parameters():
        parameter.requires_grad_(False)
    started = time.perf_counter()
    sessions, omitted = _decode(policy, inventory, rules, _graph_tensors(graph), greedy=True, seed=seed)
    return sessions, omitted, time.perf_counter() - started


def architecture_dict(spec: ModelSpec, cards: list[int]) -> dict:
    payload = {
        "encoder": "relational message passing, one layer, separate linear map per edge type",
        "decoder": "pointer network over memory embeddings plus a learned close-session vector",
        "critic": "MLP on remaining-memory mean, session mean, and four scalars",
        "numeric_dim": spec.numeric_dim,
        "categorical_cardinalities": cards,
        "categorical_embed": spec.categorical_embed,
        "hidden_dim": spec.hidden_dim,
        "embed_dim": spec.embed_dim,
        "relations": spec.relations,
        "optimizer": "Adam",
        "device": "cpu",
    }
    extra = int(getattr(spec, "critic_extra_features", 0))
    if extra:
        payload["critic"] = (
            "MLP on the original remaining-memory mean, session mean, and four scalars, "
            "followed by open-session max March, remaining memory count, and unplaced March workload"
        )
        payload["critic_input_dim"] = critic_input_width(spec)
        payload["critic_state_version"] = spec.critic_state_version
    return payload


def describe_critic_input(width: int) -> str:
    if width == 68:
        return "original_68_input"
    if width == 71:
        return "augmented_71_input"
    return f"unrecognized_{width}_input"


class CriticCheckpointError(ValueError):
    """Raised when a critic checkpoint does not match the critic being constructed."""


def saved_critic_input_width(state_dict: dict) -> int:
    return int(state_dict["critic.net.0.weight"].shape[1])


def apply_saved_critic_width(spec: ModelSpec, state_dict: dict) -> int:
    """Size the critic from the checkpoint. A 68-input file is not reshaped into 71 inputs."""
    width = saved_critic_input_width(state_dict)
    base = critic_base_width(spec)
    extra = width - base
    if extra not in (0, 3):
        raise CriticCheckpointError(
            f"Checkpoint critic input width is {width}. Expected {base} or {base + 3}. The checkpoint was not loaded."
        )
    requested = int(getattr(spec, "critic_extra_features", 0))
    if requested not in (0, extra):
        raise CriticCheckpointError(
            f"Refusing to load a {width}-input critic into a {base + requested}-input critic. "
            "The original 68-input checkpoint was not modified."
        )
    spec.critic_extra_features = extra
    spec.critic_state_version = describe_critic_input(width)
    return width


def _critic_value(policy, embeddings, context, remaining_mean, scalars, scheduled, session, inventory):
    """The only critic evaluation used by the training rollout and the PPO update."""
    session_mean = context[: embeddings.size(-1)]
    if int(getattr(policy.spec, "critic_extra_features", 0)):
        features = critic_schedule_features(scheduled, session, inventory).to(
            dtype=embeddings.dtype, device=embeddings.device
        )
        return policy.critic(remaining_mean, session_mean, scalars, features)
    return policy.critic(remaining_mean, session_mean, scalars)


def _graph_tensors(graph: MemoryGraph) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor, torch.Tensor]:
    return (
        torch.tensor(graph.numeric, dtype=torch.float32),
        torch.tensor(graph.category_codes, dtype=torch.long),
        torch.tensor(graph.edge_index, dtype=torch.long),
        torch.tensor(graph.edge_type, dtype=torch.long),
    )


def _rollout(policy: SchedulingPolicy, inventory: Inventory, rules: ActiveRules, tensors) -> tuple[list[Transition], list[list[int]], list[int], int]:
    policy.eval()
    env = SchedulingEnv(inventory, rules)
    with torch.no_grad():
        embeddings = policy.encode(*tensors)
    env.reset()
    steps: list[Transition] = []
    guard = 0
    while not env.done and guard <= inventory.n * 3:
        guard += 1
        scheduled = env.scheduled.copy()
        session = list(env.session)
        mask_np = env.mask()
        if not mask_np.any():
            if steps:
                steps[-1].reward -= 1.0
                steps[-1].done = True
            env.done = True
            break
        context, remaining_mean, scalars = state_tensors(embeddings, scheduled, session, inventory, rules)
        logits = policy.pointer.logits(embeddings, context, torch.tensor(mask_np))
        distribution = Categorical(logits=logits)
        action = distribution.sample()
        value = _critic_value(policy, embeddings, context, remaining_mean, scalars, scheduled, session, inventory)
        _observation, reward, done, _info = env.step(int(action))
        steps.append(
            Transition(
                action=int(action),
                logp=float(distribution.log_prob(action).detach()),
                value=float(value.detach()),
                reward=float(reward),
                done=bool(done),
                session=session,
                scheduled=scheduled,
            )
        )
    omitted = [index for index in range(inventory.n) if not env.scheduled[index]]
    return steps, env.sessions, omitted, int(env.rejected_actions)


def _decode(policy, inventory, rules, tensors, greedy: bool, seed: int) -> tuple[list[list[int]], list[int]]:
    set_seed(seed)
    policy.eval()
    env = SchedulingEnv(inventory, rules)
    with torch.no_grad():
        embeddings = policy.encode(*tensors)
        env.reset()
        guard = 0
        while not env.done and guard <= inventory.n * 3:
            guard += 1
            mask_np = env.mask()
            if not mask_np.any():
                env.done = True
                break
            context, _remaining, _scalars = state_tensors(embeddings, env.scheduled, env.session, inventory, rules)
            logits = policy.pointer.logits(embeddings, context, torch.tensor(mask_np))
            if greedy:
                action = int(torch.argmax(logits).item())
            else:
                action = int(Categorical(logits=logits).sample().item())
            env.step(action)
    omitted = [index for index in range(inventory.n) if not env.scheduled[index]]
    return env.sessions, omitted


def _ppo_update(policy, optimizer, inventory, rules, tensors, episodes: list[list[Transition]], config: PPOConfig) -> dict:
    flat = [step for episode in episodes for step in episode]
    if not flat:
        return _empty_update_metrics()
    values = np.asarray([step.value for step in flat], dtype=np.float64)
    rewards = np.asarray([step.reward for step in flat], dtype=np.float64)
    dones = np.asarray([step.done for step in flat], dtype=bool)
    advantages, returns = _gae(rewards, values, dones, config.gamma, config.gae_lambda)
    advantage_mean = float(advantages.mean())
    advantage_std = float(advantages.std())
    return_mean = float(returns.mean())
    return_std = float(returns.std())
    normalized = bool(advantages.std() > 1e-8)
    if normalized:
        advantages = (advantages - advantages.mean()) / (advantages.std() + 1e-8)
    advantage_t = torch.tensor(advantages, dtype=torch.float32)
    return_t = torch.tensor(returns, dtype=torch.float32)
    old_logp = torch.tensor([step.logp for step in flat], dtype=torch.float32)
    policy.train()
    epoch_rows = []
    for epoch_index in range(config.ppo_epochs):
        embeddings = policy.encode(*tensors)
        logps = []
        entropies = []
        new_values = []
        for step in flat:
            context, remaining_mean, scalars = state_tensors(embeddings, step.scheduled, step.session, inventory, rules)
            mask = _mask_from_snapshot(step.scheduled, step.session, inventory, rules)
            logits = policy.pointer.logits(embeddings, context, mask)
            distribution = Categorical(logits=logits)
            action = torch.tensor(step.action)
            logps.append(distribution.log_prob(action))
            entropies.append(distribution.entropy())
            new_values.append(
                _critic_value(
                    policy,
                    embeddings,
                    context,
                    remaining_mean,
                    scalars,
                    step.scheduled,
                    step.session,
                    inventory,
                )
            )
        logp = torch.stack(logps)
        entropy = torch.stack(entropies)
        value = torch.stack(new_values)
        ratio = torch.exp(logp - old_logp)
        clipped = torch.clamp(ratio, 1.0 - config.clip_eps, 1.0 + config.clip_eps)
        policy_loss = -torch.min(ratio * advantage_t, clipped * advantage_t).mean()
        value_loss = torch.mean((value - return_t) ** 2)
        loss = policy_loss + config.value_coef * value_loss - config.entropy_coef * entropy.mean()
        optimizer.zero_grad()
        loss.backward()
        grad_norm = torch.nn.utils.clip_grad_norm_(policy.parameters(), config.max_grad_norm)
        optimizer.step()
        epoch_rows.append(
            {
                "epoch": epoch_index,
                "policy_loss": _metric(policy_loss.detach()),
                "value_loss": _metric(value_loss.detach()),
                "entropy": _metric(entropy.detach().mean()),
                "approximate_kl": _metric((old_logp - logp.detach()).mean()),
                "clip_fraction": _metric((torch.abs(ratio.detach() - 1.0) > config.clip_eps).float().mean()),
                "gradient_norm": _metric(grad_norm),
                "explained_variance": _explained_variance(returns, value.detach().cpu().numpy()),
            }
        )
    last = epoch_rows[-1]
    return {
        "metric_kind": "ppo_update",
        "skipped": False,
        "policy_loss": last["policy_loss"],
        "value_loss": last["value_loss"],
        "entropy": last["entropy"],
        "approximate_kl": last["approximate_kl"],
        "clip_fraction": last["clip_fraction"],
        "advantage_mean": _metric(advantage_mean),
        "advantage_std": _metric(advantage_std),
        "return_mean": _metric(return_mean),
        "return_std": _metric(return_std),
        "gradient_norm": last["gradient_norm"],
        "explained_variance": last["explained_variance"],
        "advantages_normalized_for_policy_loss": normalized,
        "ppo_epochs": config.ppo_epochs,
        "epochs": epoch_rows,
        "definitions": {
            "advantage_std": "population standard deviation (ddof=0) of unnormalized GAE advantages, the value compared with 1e-8 before normalization",
            "return_std": "population standard deviation (ddof=0) of unnormalized returns, advantage plus value",
            "scalar_losses": "last PPO epoch in this update; earlier epochs are listed under epochs",
            "gradient_norm": "global L2 norm before clip_grad_norm_, from the last PPO epoch",
            "approximate_kl": "mean(old_log_prob - new_log_prob) on actions sampled from the old policy",
            "clip_fraction": "fraction of actions with abs(probability_ratio - 1) greater than clip_eps",
            "explained_variance": "1 - variance(return - value) / variance(return) on the last epoch; null when return variance is 0",
        },
        "production_generalization_claimed": False,
    }


def _checkpoint_dir(reports_dir: Path, config: PPOConfig) -> Path:
    if not config.checkpoint_output_directory:
        return reports_dir
    path = Path(config.checkpoint_output_directory)
    if path.is_absolute():
        return path
    return reports_dir / path


def _metric(value) -> float:
    return round(float(value), 6)


def _mean(values) -> float | None:
    rows = list(values)
    if not rows:
        return None
    return round(float(sum(rows) / len(rows)), 6)


def _explained_variance(returns: np.ndarray, values: np.ndarray) -> float | None:
    variance = float(np.var(returns))
    if variance <= 1e-12:
        return None
    residual = float(np.var(np.asarray(returns) - np.asarray(values).reshape(-1)))
    return round(1.0 - residual / variance, 6)


def _empty_update_metrics() -> dict:
    empty = {
        "metric_kind": "ppo_update",
        "skipped": True,
        "reason": "no transitions",
        "policy_loss": None,
        "value_loss": None,
        "entropy": None,
        "approximate_kl": None,
        "clip_fraction": None,
        "advantage_mean": None,
        "advantage_std": None,
        "return_mean": None,
        "return_std": None,
        "gradient_norm": None,
        "explained_variance": None,
        "advantages_normalized_for_policy_loss": False,
        "ppo_epochs": 0,
        "epochs": [],
        "production_generalization_claimed": False,
    }
    return empty


def _gae(rewards, values, dones, gamma, lam):
    advantages = np.zeros_like(rewards)
    gae = 0.0
    for index in range(len(rewards) - 1, -1, -1):
        next_value = 0.0 if index == len(rewards) - 1 or dones[index] else values[index + 1]
        delta = rewards[index] + gamma * next_value - values[index]
        gae = delta + gamma * lam * (0.0 if dones[index] else gae)
        advantages[index] = gae
    return advantages, advantages + values


def _mask_from_snapshot(scheduled: np.ndarray, session: list[int], inventory: Inventory, rules: ActiveRules) -> torch.Tensor:
    env = SchedulingEnv(inventory, rules)
    env.scheduled = scheduled.copy()
    env.session = list(session)
    env.done = False
    return torch.tensor(env.mask())


def reference_pack_order(inventory: Inventory, rules: ActiveRules) -> list[int]:
    """Exposed so tests can confirm PPO uses the same rules object as the packer."""
    sessions, _omitted, _elapsed = pack(inventory, rules, "serial")
    return [index for session in sessions for index in session]
