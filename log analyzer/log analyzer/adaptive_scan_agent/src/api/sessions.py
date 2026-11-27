"""In-memory sessions for the review API.

Each session owns one AdaptivePatternAgent. Sessions do not share executed
patterns, observations, rankings, or adaptive scores. The fitted history for a
die may be reused as a read-only prior. This store is for one local process.
It is not a distributed service and it does not use a database.
"""

from __future__ import annotations

import inspect
import threading
import uuid
from datetime import datetime, timezone
from typing import Callable

from recommendation.policies import DEFAULT_DASHBOARD_POLICY
from recommendation.recommender import AdaptiveHistory
from recommendation.rf_live import RandomForestLiveAgent, RandomForestLiveHistory, live_history_from_prior
from simulation.pattern_simulator import PatternSimulator

from api.dashboard import assemble_view

HistoryLoader = Callable[..., tuple[AdaptiveHistory, list[str] | None]]
NewDieHistoryLoader = Callable[[str], tuple[AdaptiveHistory, list[str] | None]]


class SessionNotFound(LookupError):
    """Raised when a request names a session this process does not hold."""


class LiveSession:
    """One die under test. Compare results stay on the simulator."""

    def __init__(
        self,
        lot_id: str,
        die_id: str,
        history: AdaptiveHistory,
        compare: list[str] | None,
        policy: str = DEFAULT_DASHBOARD_POLICY,
    ) -> None:
        self.session_id = uuid.uuid4().hex
        self.lot_id = lot_id
        self.die_id = die_id
        self.policy = policy
        self.history = live_history_from_prior(history)
        self.created_at = datetime.now(timezone.utc).isoformat()
        self._compare = None if compare is None else list(compare)
        self._lock = threading.RLock()
        self.agent = RandomForestLiveAgent(self.history)
        self.simulator: PatternSimulator | None = None
        self.timeline: list[dict[str, object]] = []
        self.open()

    def open(self) -> None:
        self.agent.start_new_die(self.die_id, self.lot_id)
        self.simulator = None if self._compare is None else PatternSimulator(self._compare)

    def reset(self) -> dict[str, object]:
        with self._lock:
            self.agent = RandomForestLiveAgent(self.history)
            self.timeline = []
            self.open()
            return self._view()

    def observe(self, pattern_id: int, result: str) -> dict[str, object]:
        with self._lock:
            self._record(pattern_id, result)
            return self._view()

    def simulate_selected(self) -> dict[str, object]:
        """Reveal only the pattern the agent just selected, then observe it."""
        with self._lock:
            if self.simulator is None:
                raise RuntimeError("This session has no generated compare results to simulate.")
            state = self._require_agent()
            if state.number_remaining == 0:
                raise ValueError("no unexecuted patterns remain")
            chosen = self.agent.recommend_next()
            result = self.simulator.result_for(chosen.pattern_id)
            self._record(chosen.pattern_id, result)
            return self._view()

    def view(self) -> dict[str, object]:
        with self._lock:
            return self._view()

    def _record(self, pattern_id: int, result: str) -> None:
        state = self._require_agent()
        if result not in {"PASS", "FAIL"}:
            raise ValueError("result must be PASS or FAIL")
        if state.number_remaining == 0:
            raise ValueError("no unexecuted patterns remain")
        current = self.agent.recommend_next(top_n=state.number_remaining)
        score_before = next((score for candidate, score, _rank in current.top_patterns if candidate == pattern_id), None)
        self.agent.observe(pattern_id, result)
        recorded = self._require_agent()
        self.timeline.append(
            {
                "step": recorded.number_executed,
                "pattern_id": int(pattern_id),
                "label": f"P{int(pattern_id)}",
                "result": result,
                "score_before": None if score_before is None else float(score_before),
                "score_before_display": "—" if score_before is None else f"{float(score_before):.3f}",
                "new_rank": None,
                "new_rank_display": "—",
            }
        )

    def _view(self) -> dict[str, object]:
        state = self._require_agent()
        return assemble_view(
            session_id=self.session_id,
            lot_id=self.lot_id,
            die_id=self.die_id,
            created_at=self.created_at,
            status="complete" if state.number_remaining == 0 else "active",
            agent=self.agent,
            simulator_available=self.simulator is not None,
            timeline=list(self.timeline),
            policy=self.policy,
        )

    def _require_agent(self):
        if self.agent.state is None:
            raise RuntimeError("Start a die before requesting a recommendation.")
        return self.agent.state


class SessionStore:
    """Process-local map from session id to an isolated agent.

    A lock guards the map. Each session also locks its own agent so one
    request cannot interleave with another request on that same die. Two
    sessions do not share that lock.
    """

    def __init__(
        self,
        history_for_die: HistoryLoader,
        history_for_new_die: NewDieHistoryLoader | None = None,
    ) -> None:
        self._history_for_die = history_for_die
        self._history_for_new_die = history_for_new_die
        self._guard = threading.Lock()
        self._sessions: dict[str, LiveSession] = {}

    def start(self, lot_id: str, die_id: str, policy: str = DEFAULT_DASHBOARD_POLICY) -> dict[str, object]:
        history, compare = _load_history(self._history_for_die, lot_id, die_id, policy)
        session = LiveSession(lot_id, die_id, history, compare, policy)
        with self._guard:
            self._sessions[session.session_id] = session
        return session.view()

    def start_new_die(
        self,
        lot_id: str,
        die_id: str | None = None,
        policy: str = DEFAULT_DASHBOARD_POLICY,
    ) -> dict[str, object]:
        """Open an unseen die. ``die_id`` labels the session and is not a feature."""
        if self._history_for_new_die is None:
            raise LookupError("New-die history is not configured.")
        if policy != DEFAULT_DASHBOARD_POLICY:
            raise ValueError("A new die test uses ml_adaptive.")
        history, compare = self._history_for_new_die(lot_id)
        if compare is not None:
            raise RuntimeError("A new production die must not receive a compare vector.")
        identity = die_id.strip() if isinstance(die_id, str) and die_id.strip() else f"TEST_{uuid.uuid4().hex[:12]}"
        session = LiveSession(lot_id, identity, _copy_history(history), None, policy)
        with self._guard:
            self._sessions[session.session_id] = session
        return session.view()

    def get(self, session_id: str) -> LiveSession:
        with self._guard:
            session = self._sessions.get(session_id)
        if session is None:
            raise SessionNotFound(session_id)
        return session


def _copy_history(history: AdaptiveHistory | RandomForestLiveHistory) -> RandomForestLiveHistory:
    """Copy the RF prior into the session. Naive Bayes tables are not copied."""
    return live_history_from_prior(history)


def _load_history(loader: HistoryLoader, lot_id: str, die_id: str, policy: str):
    """Call a 3-argument loader with the policy, or a Phase 8 2-argument fixture as before."""
    parameters = inspect.signature(loader).parameters
    if len(parameters) >= 3:
        return loader(lot_id, die_id, policy)
    return loader(lot_id, die_id)
