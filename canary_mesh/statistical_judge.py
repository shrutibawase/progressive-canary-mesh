"""Kayenta-Style Statistical Canary Metric Judge (Welch's t-Test, Cliff's Delta & SLA Gates)."""

from dataclasses import dataclass, field
from typing import Dict, List, Optional
import math


@dataclass(frozen=True)
class MetricComparisonInput:
    """Paired baseline vs canary sample series for a single telemetry signal."""

    metric_name: str
    baseline_samples: List[float]
    canary_samples: List[float]
    weight: float = 1.0
    hard_max_ceiling: Optional[float] = None
    critical: bool = False


@dataclass(frozen=True)
class MetricJudgment:
    """Statistical evaluation verdict for one canary metric."""

    metric_name: str
    baseline_mean: float
    canary_mean: float
    welch_t: float
    cliffs_delta: float
    verdict: str  # PASS, WARN, FAIL
    reason: str


@dataclass
class CanaryAnalysisReport:
    """Weighted canary confidence score and promotion/rollback decision."""

    overall_score: float
    decision: str  # PROMOTE, HOLD, ROLLBACK
    metric_judgments: List[MetricJudgment] = field(default_factory=list)
    rollback_triggers: List[str] = field(default_factory=list)


class StatisticalCanaryJudge:
    """Evaluates canary metrics against baseline using Welch's t-test, Cliff's delta & SLA caps."""

    def __init__(
        self,
        pass_score_threshold: float = 80.0,
        welch_t_critical: float = 2.1,
        min_cliffs_delta: float = 0.35,
        min_sample_size: int = 5,
    ) -> None:
        self.pass_score_threshold = pass_score_threshold
        self.welch_t_critical = welch_t_critical
        self.min_cliffs_delta = min_cliffs_delta
        self.min_sample_size = min_sample_size

    @staticmethod
    def _mean_and_var(values: List[float]) -> tuple:
        n = len(values)
        mean = sum(values) / n
        if n < 2:
            return mean, 0.0
        var = sum((x - mean) ** 2 for x in values) / (n - 1)
        return mean, var

    @staticmethod
    def _cliffs_delta(baseline: List[float], canary: List[float]) -> float:
        """Non-parametric effect size in [-1, 1]; positive means canary > baseline (worse for latency/errors)."""
        wins = 0
        losses = 0
        for c in canary:
            for b in baseline:
                if c > b:
                    wins += 1
                elif c < b:
                    losses += 1
        denom = len(baseline) * len(canary)
        return round((wins - losses) / denom, 4) if denom else 0.0

    def evaluate_metric(self, item: MetricComparisonInput) -> MetricJudgment:
        """Compare canary vs baseline samples for an individual upper-bounded metric."""
        if len(item.baseline_samples) < self.min_sample_size or len(item.canary_samples) < self.min_sample_size:
            b_mean = sum(item.baseline_samples) / len(item.baseline_samples) if item.baseline_samples else 0.0
            c_mean = sum(item.canary_samples) / len(item.canary_samples) if item.canary_samples else 0.0
            return MetricJudgment(
                metric_name=item.metric_name,
                baseline_mean=round(b_mean, 4),
                canary_mean=round(c_mean, 4),
                welch_t=0.0,
                cliffs_delta=0.0,
                verdict="WARN",
                reason=f"Insufficient telemetry samples (<{self.min_sample_size})",
            )

        b_mean, b_var = self._mean_and_var(item.baseline_samples)
        c_mean, c_var = self._mean_and_var(item.canary_samples)
        se = math.sqrt((b_var / len(item.baseline_samples)) + (c_var / len(item.canary_samples)))
        welch_t = ((c_mean - b_mean) / se) if se > 1e-9 else (10.0 if c_mean > b_mean else 0.0)
        delta = self._cliffs_delta(item.baseline_samples, item.canary_samples)

        if item.hard_max_ceiling is not None and c_mean > item.hard_max_ceiling:
            return MetricJudgment(
                metric_name=item.metric_name,
                baseline_mean=round(b_mean, 4),
                canary_mean=round(c_mean, 4),
                welch_t=round(welch_t, 3),
                cliffs_delta=delta,
                verdict="FAIL",
                reason=f"Hard SLA ceiling breached ({round(c_mean, 4)} > {item.hard_max_ceiling})",
            )

        if welch_t >= self.welch_t_critical and delta >= self.min_cliffs_delta:
            return MetricJudgment(
                metric_name=item.metric_name,
                baseline_mean=round(b_mean, 4),
                canary_mean=round(c_mean, 4),
                welch_t=round(welch_t, 3),
                cliffs_delta=delta,
                verdict="FAIL",
                reason=(
                    f"Statistically significant regression (t={welch_t:.2f} >= {self.welch_t_critical}, "
                    f"delta={delta:.2f} >= {self.min_cliffs_delta})"
                ),
            )

        if delta > 0.20 and welch_t > 1.3:
            return MetricJudgment(
                metric_name=item.metric_name,
                baseline_mean=round(b_mean, 4),
                canary_mean=round(c_mean, 4),
                welch_t=round(welch_t, 3),
                cliffs_delta=delta,
                verdict="WARN",
                reason=f"Minor upward drift observed (t={welch_t:.2f}, delta={delta:.2f})",
            )

        return MetricJudgment(
            metric_name=item.metric_name,
            baseline_mean=round(b_mean, 4),
            canary_mean=round(c_mean, 4),
            welch_t=round(welch_t, 3),
            cliffs_delta=delta,
            verdict="PASS",
            reason="Within baseline distribution and SLA bounds",
        )

    def judge_release(self, metrics: List[MetricComparisonInput]) -> CanaryAnalysisReport:
        """Compute weighted Canary Score (0-100) and emit PROMOTE / HOLD / ROLLBACK."""
        if not metrics:
            return CanaryAnalysisReport(
                overall_score=0.0,
                decision="HOLD",
                rollback_triggers=["No canary metrics provided"],
            )

        judgments: List[MetricJudgment] = []
        rollback_triggers: List[str] = []
        total_weight = sum(m.weight for m in metrics) or 1.0
        weighted_points = 0.0
        has_warn = False

        for m in metrics:
            j = self.evaluate_metric(m)
            judgments.append(j)
            if j.verdict == "PASS":
                weighted_points += m.weight * 100.0
            elif j.verdict == "WARN":
                has_warn = True
                weighted_points += m.weight * 50.0
            else:
                if m.critical:
                    rollback_triggers.append(f"Critical metric '{m.metric_name}' failed: {j.reason}")
                else:
                    rollback_triggers.append(f"Metric '{m.metric_name}' degraded: {j.reason}")

        score = round(weighted_points / total_weight, 2)
        critical_failed = any(
            m.critical and j.verdict == "FAIL" for m, j in zip(metrics, judgments)
        )

        if critical_failed or score < self.pass_score_threshold:
            decision = "ROLLBACK" if rollback_triggers else "HOLD"
        elif has_warn:
            decision = "HOLD"
        else:
            decision = "PROMOTE"

        return CanaryAnalysisReport(
            overall_score=score,
            decision=decision,
            metric_judgments=judgments,
            rollback_triggers=rollback_triggers,
        )
