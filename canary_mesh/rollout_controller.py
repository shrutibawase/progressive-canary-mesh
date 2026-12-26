"""Progressive Delivery State Machine & Automatic Zero-Downtime Rollback Controller."""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple
import hashlib
import json

from canary_mesh.statistical_judge import (
    CanaryAnalysisReport,
    MetricComparisonInput,
    StatisticalCanaryJudge,
)


@dataclass(frozen=True)
class RolloutTransitionEvent:
    """Immutable state-transition record stamped with SHA-256 audit digest."""

    step_index: int
    previous_phase: str
    new_phase: str
    canary_weight: int
    stable_weight: int
    canary_score: float
    decision: str
    reason: str
    receipt_sha256: str


@dataclass
class ProgressiveRolloutState:
    """Live progressive delivery rollout state for one service version."""

    service_name: str
    stable_version: str
    canary_version: str
    steps: Tuple[int, ...] = (5, 25, 50, 100)
    current_step_idx: int = 0
    canary_weight: int = 5
    stable_weight: int = 95
    phase: str = "PROGRESSING"  # PROGRESSING, PAUSED_HOLD, PROMOTED, ABORTED_ROLLED_BACK
    consecutive_holds: int = 0
    history: List[RolloutTransitionEvent] = field(default_factory=list)


class ProgressiveRolloutController:
    """Drives progressive traffic steps with automated statistical gating and instant rollback."""

    def __init__(
        self,
        judge: Optional[StatisticalCanaryJudge] = None,
        max_consecutive_holds: int = 2,
    ) -> None:
        self.judge = judge or StatisticalCanaryJudge()
        self.max_consecutive_holds = max_consecutive_holds

    @staticmethod
    def _receipt_hash(payload: Dict[str, object]) -> str:
        raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(raw).hexdigest()

    def advance_step(
        self,
        state: ProgressiveRolloutState,
        metrics: List[MetricComparisonInput],
    ) -> CanaryAnalysisReport:
        """Evaluate current canary step metrics and transition weight/phase deterministically."""
        if state.phase in ("PROMOTED", "ABORTED_ROLLED_BACK"):
            raise ValueError(f"Rollout '{state.service_name}' is already in terminal phase '{state.phase}'")

        report = self.judge.judge_release(metrics)
        prev_phase = state.phase

        if report.decision == "ROLLBACK":
            state.canary_weight = 0
            state.stable_weight = 100
            state.phase = "ABORTED_ROLLED_BACK"
            reason = "; ".join(report.rollback_triggers) or "Canary statistical gate failed"
        elif report.decision == "HOLD":
            state.consecutive_holds += 1
            if state.consecutive_holds > self.max_consecutive_holds:
                state.canary_weight = 0
                state.stable_weight = 100
                state.phase = "ABORTED_ROLLED_BACK"
                reason = f"Aborted after exceeding {self.max_consecutive_holds} consecutive HOLD cycles"
            else:
                state.phase = "PAUSED_HOLD"
                reason = f"Held at {state.canary_weight}% traffic (hold #{state.consecutive_holds})"
        else:
            state.consecutive_holds = 0
            if state.current_step_idx + 1 < len(state.steps):
                state.current_step_idx += 1
                next_weight = state.steps[state.current_step_idx]
                state.canary_weight = next_weight
                state.stable_weight = 100 - next_weight
                if next_weight == 100:
                    state.phase = "PROMOTED"
                    reason = f"Promoted '{state.canary_version}' to 100% production traffic"
                else:
                    state.phase = "PROGRESSING"
                    reason = f"Advanced canary weight to {next_weight}% (score={report.overall_score})"
            else:
                state.canary_weight = 100
                state.stable_weight = 0
                state.phase = "PROMOTED"
                reason = f"Promoted '{state.canary_version}' to 100% production traffic"

        receipt = self._receipt_hash(
            {
                "service": state.service_name,
                "canary_version": state.canary_version,
                "step_idx": state.current_step_idx,
                "phase": state.phase,
                "canary_weight": state.canary_weight,
                "score": report.overall_score,
            }
        )
        state.history.append(
            RolloutTransitionEvent(
                step_index=state.current_step_idx,
                previous_phase=prev_phase,
                new_phase=state.phase,
                canary_weight=state.canary_weight,
                stable_weight=state.stable_weight,
                canary_score=report.overall_score,
                decision=report.decision,
                reason=reason,
                receipt_sha256=receipt,
            )
        )
        return report
