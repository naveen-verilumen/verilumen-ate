"""Frozen PPO V2 inference. Does not train, write a checkpoint, or publish a model."""

from __future__ import annotations

import hashlib
import math
import time
from pathlib import Path

import numpy as np
import torch
from torch.distributions import Categorical

from app.core.config import PROJECT_ROOT
from app.core.errors import SchedulingError
from app.techniques.scheduling.environment import SchedulingEnv, state_tensors
from app.techniques.scheduling.graph import build_memory_graph
from app.techniques.scheduling.inventory import NUMERIC_FEATURES, Inventory
from app.techniques.scheduling.models import PointerDecoder, SchedulingPolicy
from app.techniques.scheduling.ppo import PPOConfig, _graph_tensors, load_ppo_config
from app.techniques.scheduling.scenarios import ActiveRules

EXPECTED_CHECKPOINT_SHA256 = "97d55b888d0f93d42bee39e16ae690f50e00526e6fc7e52e2191a1db75db8268"
INFERENCE_MARCH_COEFFICIENT = 0.100238
CHECKPOINT_RELATIVE = Path("reports/technique1/ppo_explicit_march_pointer_experiment/explicit_march_pointer/policy_seed7.pt")
MARCH_INDEX = NUMERIC_FEATURES.index("march_ss_time_us")
DECODER_PLACEMENT_FIRST = "placement_first"
DECODER_SAMPLED = "sampled"


class ExplicitMarchPointer(PointerDecoder):
    """Existing pointer plus an inference-time March term on legal placements only."""

    def __init__(self, spec, march_z: torch.Tensor) -> None:
        super().__init__(spec)
        self.march_logit_weight = torch.nn.Parameter(torch.zeros(1))
        self.register_buffer("march_z", march_z.detach().float().clone())

    def logits(self, embeddings, context, mask):
        query = torch.tanh(self.context(context))
        keys = torch.cat([embeddings, self.close.unsqueeze(0)], dim=0)
        scale = math.sqrt(self.spec.embed_dim)
        scores = keys @ query / scale
        scores = scores.clone()
        bonus = self.march_logit_weight * self.march_z / scale
        scores[:-1] = scores[:-1] + bonus * mask[:-1].to(dtype=scores.dtype)
        return scores.masked_fill(~mask, -1e9)


def checkpoint_path() -> Path:
    return PROJECT_ROOT / CHECKPOINT_RELATIVE


def checkpoint_sha256(path: Path | None = None) -> str:
    target = checkpoint_path() if path is None else path
    return hashlib.sha256(target.read_bytes()).hexdigest()


def verify_checkpoint(path: Path | None = None) -> str:
    target = checkpoint_path() if path is None else path
    if not target.is_file():
        raise SchedulingError(
            f"PPO V2 checkpoint is missing at {target}. No substitute checkpoint was loaded."
        )
    digest = checkpoint_sha256(target)
    if digest != EXPECTED_CHECKPOINT_SHA256:
        raise SchedulingError(
            f"PPO V2 checkpoint hash is {digest}. Expected {EXPECTED_CHECKPOINT_SHA256}. The file was not loaded."
        )
    return digest


def load_frozen_policy(inventory: Inventory, path: Path | None = None):
    """Load the preserved checkpoint and apply the inference coefficient in memory only."""
    target = checkpoint_path() if path is None else path
    digest = verify_checkpoint(target)
    payload = torch.load(target, map_location="cpu", weights_only=False)
    if not isinstance(payload, dict) or "state_dict" not in payload:
        raise SchedulingError("PPO V2 checkpoint has no state_dict. The file was not used.")
    state = payload["state_dict"]
    if "critic.net.0.weight" not in state:
        raise SchedulingError("PPO V2 checkpoint has no critic weights. The file was not used.")
    critic_width = int(state["critic.net.0.weight"].shape[1])
    if critic_width != 71:
        raise SchedulingError(
            f"PPO V2 checkpoint critic input width is {critic_width}. Expected 71. The file was not loaded."
        )
    if "pointer.march_logit_weight" not in state or "pointer.march_z" not in state:
        raise SchedulingError(
            "PPO V2 checkpoint is missing the explicit March pointer. A standard pointer was not substituted."
        )
    config = load_ppo_config(PROJECT_ROOT / "config/technique1_training_v2.json")
    spec = PPOConfig(**{name: getattr(config, name) for name in PPOConfig.__dataclass_fields__}).spec()
    spec.critic_extra_features = 3
    graph = build_memory_graph(inventory, knn_k=config.knn_k)
    if graph.issues:
        raise SchedulingError("PPO V2 graph validation failed: " + "; ".join(graph.issues))
    policy = SchedulingPolicy(graph.category_cardinalities, spec)
    policy.pointer = ExplicitMarchPointer(spec, torch.tensor(graph.numeric[:, MARCH_INDEX], dtype=torch.float32))
    try:
        policy.load_state_dict(state, strict=True)
    except RuntimeError as exc:
        raise SchedulingError(
            "PPO V2 checkpoint does not match the 71-input explicit-pointer architecture. The file was not loaded. "
            + str(exc)
        ) from exc
    if int(policy.critic.net[0].in_features) != 71:
        raise SchedulingError("Loaded critic is not the 71-input PPO V2 critic. Inference was not run.")
    saved_weight = float(policy.pointer.march_logit_weight.detach())
    with torch.no_grad():
        policy.pointer.march_logit_weight.fill_(INFERENCE_MARCH_COEFFICIENT)
    policy.eval()
    for parameter in policy.parameters():
        parameter.requires_grad_(False)
    if checkpoint_sha256(target) != digest:
        raise SchedulingError("PPO V2 checkpoint changed while loading. Inference was stopped.")
    return policy, graph, {
        "model_name": "PPO V2",
        "checkpoint_id": str(CHECKPOINT_RELATIVE).replace("\\", "/"),
        "checkpoint_sha256": digest,
        "saved_march_coefficient": saved_weight,
        "march_coefficient": INFERENCE_MARCH_COEFFICIENT,
        "applied_float32_coefficient": float(policy.pointer.march_logit_weight.detach()),
        "march_coefficient_role": "inference-time setting, not a fully learned PPO weight",
        "decoder": DECODER_PLACEMENT_FIRST,
        "model_status": "Frozen experimental checkpoint",
        "training_status": "No training performed",
        "critic_input_width": 71,
        "published": False,
        "registry_active": False,
    }


def run_inference(inventory: Inventory, rules: ActiveRules, decoder: str = DECODER_PLACEMENT_FIRST, seed: int = 40000) -> dict:
    if decoder not in {DECODER_PLACEMENT_FIRST, DECODER_SAMPLED}:
        raise SchedulingError(f"Unknown PPO V2 decoder: {decoder}. No schedule was fabricated.")
    before = verify_checkpoint()
    policy, graph, model = load_frozen_policy(inventory)
    if decoder == DECODER_SAMPLED:
        from app.techniques.scheduling.ppo import set_seed

        set_seed(seed)
    tensors = _graph_tensors(graph)
    started = time.perf_counter()
    sessions, audit = _decode(policy, inventory, rules, tensors, decoder)
    elapsed = time.perf_counter() - started
    after = verify_checkpoint()
    if before != after:
        raise SchedulingError("PPO V2 checkpoint hash changed during inference. The result was discarded.")
    model = dict(model)
    model["decoder"] = decoder
    model["inference_configuration"] = (
        "Frozen GNN, actor, critic, and pointer. "
        f"March coefficient {INFERENCE_MARCH_COEFFICIENT} applied only in memory. "
        + (
            "Placement-first: highest legal placement score; close only when no legal placement remains."
            if decoder == DECODER_PLACEMENT_FIRST
            else "Optional sampled decoder. This is not the dashboard PPO result."
        )
    )
    model["placement_first_audit"] = audit
    model["checkpoint_unchanged"] = True
    return {"sessions": sessions, "omitted": [], "elapsed_s": elapsed, "model": model}


def placement_first_action(scores: torch.Tensor, mask: np.ndarray, close_index: int) -> int:
    """Choose the highest-scoring legal placement. Close only when none remains."""
    legal = np.flatnonzero(np.asarray(mask[:-1], dtype=bool))
    if legal.size == 0:
        return close_index
    chosen = legal[int(torch.argmax(scores[:-1][torch.as_tensor(legal)]).item())]
    if int(chosen) == close_index:
        raise SchedulingError("Placement-first selected close while a legal placement existed.")
    return int(chosen)


def _decode(policy, inventory: Inventory, rules: ActiveRules, tensors, decoder: str):
    env = SchedulingEnv(inventory, rules)
    with torch.no_grad():
        embeddings = policy.encode(*tensors)
    env.reset()
    premature_closes = 0
    placements_while_legal = 0
    guard = 0
    while not env.done and guard <= inventory.n * 3:
        guard += 1
        mask_np = env.mask()
        legal = np.flatnonzero(mask_np[:-1])
        if not mask_np.any():
            env.done = True
            break
        context, _remaining, _scalars = state_tensors(embeddings, env.scheduled, env.session, inventory, rules)
        scores = policy.pointer.logits(embeddings, context, torch.tensor(mask_np))
        illegal = ~torch.as_tensor(mask_np)
        if bool(illegal.any()) and float(scores.detach()[illegal].max()) > -1e8:
            raise SchedulingError("An illegal action was left unmasked. No schedule was returned.")
        if decoder == DECODER_PLACEMENT_FIRST:
            action = placement_first_action(scores, mask_np, inventory.n)
            if legal.size:
                placements_while_legal += 1
        else:
            action = int(Categorical(logits=scores).sample().item())
        if decoder == DECODER_PLACEMENT_FIRST and legal.size and action == inventory.n:
            premature_closes += 1
        env.step(int(action))
        if env.rejected_actions:
            raise SchedulingError("PPO V2 selected an illegal action. No schedule was returned.")
    if decoder == DECODER_PLACEMENT_FIRST and premature_closes:
        raise SchedulingError("Placement-first closed a session while a legal placement existed.")
    assigned = [index for session in env.sessions for index in session]
    if len(assigned) != inventory.n or len(set(assigned)) != inventory.n:
        raise SchedulingError("PPO V2 did not schedule every memory exactly once. No schedule was returned.")
    return env.sessions, {
        "placement_actions_while_legal": placements_while_legal,
        "premature_session_closures": premature_closes,
        "scheduled_exactly_once": True,
    }
