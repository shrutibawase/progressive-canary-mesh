"""Unified Progressive Delivery, Freeze-Gate, Shadow-Mirroring & Mesh Control Plane."""

from typing import Dict, List, Optional

from canary_mesh.freeze_and_probes import (
    DeploymentFreezeAndProbeGate,
    ErrorBudgetStatus,
    FreezeWindow,
    SyntheticProbeResult,
)
from canary_mesh.mesh_crd_compiler import MeshTrafficCRDCompiler
from canary_mesh.rollout_controller import ProgressiveRolloutController, ProgressiveRolloutState
from canary_mesh.shadow_mirror import ShadowTrafficMirrorCompiler
from canary_mesh.statistical_judge import MetricComparisonInput
from canary_mesh.webhook_notifier import SignedRolloutWebhookNotifier


class CanaryMeshControlPlane:
    """Coordinates pre-flight freeze/probes, shadow mirroring, rollout promotion, and notifications."""

    def __init__(
        self,
        preflight_gate: Optional[DeploymentFreezeAndProbeGate] = None,
        rollout_controller: Optional[ProgressiveRolloutController] = None,
        notifier: Optional[SignedRolloutWebhookNotifier] = None,
    ) -> None:
        self.preflight_gate = preflight_gate or DeploymentFreezeAndProbeGate()
        self.rollout_controller = rollout_controller or ProgressiveRolloutController()
        self.crd_compiler = MeshTrafficCRDCompiler()
        self.shadow_compiler = ShadowTrafficMirrorCompiler()
        self.notifier = notifier or SignedRolloutWebhookNotifier()

    def execute_guarded_step(
        self,
        state: ProgressiveRolloutState,
        error_budget: ErrorBudgetStatus,
        probes: List[SyntheticProbeResult],
        metrics: List[MetricComparisonInput],
        freeze_windows: Optional[List[FreezeWindow]] = None,
        namespace: str = "prod",
    ) -> Dict[str, object]:
        """Verify preflight gates first; if blocked emit shadow mirror YAML, else advance rollout step."""
        preflight = self.preflight_gate.evaluate_preflight(
            error_budget=error_budget,
            probes=probes,
            freeze_windows=freeze_windows,
        )
        if not preflight.allowed:
            shadow_yaml = self.shadow_compiler.compile_shadow_mirror_vs(
                service_name=state.service_name,
                namespace=namespace,
                mirror_percentage=5.0,
            )
            webhook = self.notifier.build_signed_event(
                state,
                summary=f"Pre-flight blocked ({'; '.join(preflight.block_reasons)}); shadow mirror only",
            )
            return {
                "preflight_allowed": False,
                "block_reasons": preflight.block_reasons,
                "phase": state.phase,
                "canary_weight": state.canary_weight,
                "shadow_mirror_yaml": shadow_yaml,
                "webhook_envelope": webhook,
            }

        report = self.rollout_controller.advance_step(state, metrics)
        vs_yaml = self.crd_compiler.compile_istio_virtual_service(state, namespace=namespace)
        webhook = self.notifier.build_signed_event(state)

        return {
            "preflight_allowed": True,
            "decision": report.decision,
            "canary_score": report.overall_score,
            "phase": state.phase,
            "canary_weight": state.canary_weight,
            "stable_weight": state.stable_weight,
            "virtual_service_yaml": vs_yaml,
            "webhook_envelope": webhook,
        }
