"""SRE Error-Budget Burn-Rate Freeze Gate & Pre-Flight Synthetic Probe Validator."""

from dataclasses import dataclass, field
from typing import List, Optional


@dataclass(frozen=True)
class ErrorBudgetStatus:
    """Multi-window SRE error budget telemetry."""

    remaining_budget_pct: float
    burn_rate_1h: float
    burn_rate_6h: float


@dataclass(frozen=True)
class SyntheticProbeResult:
    """Pre-flight canary smoke probe check."""

    endpoint: str
    status_code: int
    latency_ms: float
    expected_status: int = 200
    max_latency_ms: float = 250.0


@dataclass(frozen=True)
class FreezeWindow:
    """Organizational deployment freeze window (e.g., peak retail holiday freeze)."""

    name: str
    active: bool
    break_glass_approved: bool = False


@dataclass
class PreflightGateReport:
    """Pre-rollout readiness outcome blocking unsafe releases."""

    allowed: bool
    block_reasons: List[str] = field(default_factory=list)
    probe_pass_count: int = 0
    probe_total_count: int = 0


class DeploymentFreezeAndProbeGate:
    """Evaluates error-budget burn rates, freeze windows, and synthetic probes."""

    def __init__(
        self,
        min_budget_pct: float = 10.0,
        max_burn_1h: float = 14.4,
        max_burn_6h: float = 6.0,
    ) -> None:
        self.min_budget_pct = min_budget_pct
        self.max_burn_1h = max_burn_1h
        self.max_burn_6h = max_burn_6h

    def evaluate_preflight(
        self,
        error_budget: ErrorBudgetStatus,
        probes: List[SyntheticProbeResult],
        freeze_windows: Optional[List[FreezeWindow]] = None,
    ) -> PreflightGateReport:
        """Return allowed=True only if budget, freeze windows, and synthetic probes pass."""
        reasons: List[str] = []

        if error_budget.remaining_budget_pct < self.min_budget_pct:
            reasons.append(
                f"Error budget exhausted: {error_budget.remaining_budget_pct:.1f}% < {self.min_budget_pct:.1f}%"
            )
        if error_budget.burn_rate_1h > self.max_burn_1h:
            reasons.append(
                f"1h error budget burn-rate freeze triggered ({error_budget.burn_rate_1h:.1f}x > {self.max_burn_1h:.1f}x)"
            )
        if error_budget.burn_rate_6h > self.max_burn_6h:
            reasons.append(
                f"6h error budget burn-rate freeze triggered ({error_budget.burn_rate_6h:.1f}x > {self.max_burn_6h:.1f}x)"
            )

        for fw in (freeze_windows or []):
            if fw.active and not fw.break_glass_approved:
                reasons.append(f"Active deployment freeze '{fw.name}' without break-glass approval")

        passed_probes = 0
        for probe in probes:
            ok_status = probe.status_code == probe.expected_status
            ok_latency = probe.latency_ms <= probe.max_latency_ms
            if ok_status and ok_latency:
                passed_probes += 1
            else:
                reasons.append(
                    f"Synthetic probe failed on {probe.endpoint} "
                    f"(status={probe.status_code}/{probe.expected_status}, "
                    f"latency={probe.latency_ms:.1f}ms/{probe.max_latency_ms:.1f}ms)"
                )

        if not probes:
            reasons.append("At least one synthetic pre-flight probe is required")

        return PreflightGateReport(
            allowed=len(reasons) == 0,
            block_reasons=reasons,
            probe_pass_count=passed_probes,
            probe_total_count=len(probes),
        )
