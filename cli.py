"""CLI Entrypoint for Progressive Canary Mesh Verification & Rollout Controller."""

import argparse
import json
from typing import Dict, List

from canary_mesh.freeze_and_probes import ErrorBudgetStatus, FreezeWindow, SyntheticProbeResult
from canary_mesh.mesh_control_plane import CanaryMeshControlPlane
from canary_mesh.mesh_crd_compiler import MeshTrafficCRDCompiler
from canary_mesh.rollout_controller import ProgressiveRolloutController, ProgressiveRolloutState
from canary_mesh.shadow_mirror import RegionEndpointState, WeightedMultiRegionRouter
from canary_mesh.statistical_judge import MetricComparisonInput

try:
    from rich.console import Console
    from rich.table import Table
    _HAS_RICH = True
except ImportError:  # pragma: no cover
    _HAS_RICH = False


def run_progressive_canary_demo() -> Dict[str, object]:
    """Simulate full canary promotion for payments-api and instant rollback for checkout-worker."""
    controller = ProgressiveRolloutController()
    compiler = MeshTrafficCRDCompiler()

    # Release A: Healthy progressive promotion (5 -> 25 -> 50 -> 100)
    healthy_state = ProgressiveRolloutState(
        service_name="payments-api",
        stable_version="v2.3.1",
        canary_version="v2.4.0",
    )
    healthy_metrics = [
        MetricComparisonInput(
            metric_name="p95_latency_ms",
            baseline_samples=[42.0, 44.0, 43.0, 45.0, 41.0, 43.5],
            canary_samples=[41.5, 43.0, 42.5, 44.0, 42.0, 43.0],
            weight=2.0,
            hard_max_ceiling=120.0,
            critical=True,
        ),
        MetricComparisonInput(
            metric_name="error_rate_pct",
            baseline_samples=[0.10, 0.12, 0.11, 0.09, 0.10],
            canary_samples=[0.08, 0.11, 0.10, 0.09, 0.10],
            weight=3.0,
            hard_max_ceiling=1.0,
            critical=True,
        ),
    ]
    for _ in range(3):
        controller.advance_step(healthy_state, healthy_metrics)

    # Release B: Degraded canary triggers statistical + hard SLA rollback
    failing_state = ProgressiveRolloutState(
        service_name="checkout-worker",
        stable_version="v3.0.4",
        canary_version="v3.1.0",
    )
    controller.advance_step(failing_state, healthy_metrics)  # Advance 5 -> 25%
    degraded_metrics = [
        MetricComparisonInput(
            metric_name="p95_latency_ms",
            baseline_samples=[45.0, 44.0, 46.0, 45.5, 44.5, 45.0],
            canary_samples=[280.0, 310.0, 295.0, 325.0, 305.0, 315.0],
            weight=2.0,
            hard_max_ceiling=120.0,
            critical=True,
        ),
        MetricComparisonInput(
            metric_name="error_rate_pct",
            baseline_samples=[0.10, 0.11, 0.09, 0.12, 0.10],
            canary_samples=[3.8, 4.2, 4.5, 4.1, 4.4],
            weight=3.0,
            hard_max_ceiling=1.0,
            critical=True,
        ),
    ]
    fail_report = controller.advance_step(failing_state, degraded_metrics)
    vs_yaml = compiler.compile_istio_virtual_service(failing_state)

    return {
        "healthy_rollout": {
            "service": healthy_state.service_name,
            "phase": healthy_state.phase,
            "canary_weight": healthy_state.canary_weight,
            "steps_executed": len(healthy_state.history),
        },
        "failing_rollout": {
            "service": failing_state.service_name,
            "phase": failing_state.phase,
            "canary_weight": failing_state.canary_weight,
            "stable_weight": failing_state.stable_weight,
            "canary_score": fail_report.overall_score,
            "rollback_triggers": fail_report.rollback_triggers,
            "istio_virtual_service_lines": len(vs_yaml.splitlines()),
        },
    }


def _print_human_summary(result: Dict[str, object]) -> None:
    if _HAS_RICH:
        console = Console()
        table = Table(title="Progressive Canary Mesh — Automated Rollout & Rollback Report")
        table.add_column("Service", style="cyan")
        table.add_column("Final Phase", style="yellow")
        table.add_column("Traffic Split (Stable / Canary)", style="green")
        table.add_column("Notes", style="white")

        h = result["healthy_rollout"]
        f = result["failing_rollout"]
        table.add_row(
            h["service"],
            h["phase"],
            f"{100 - h['canary_weight']}% / {h['canary_weight']}%",
            f"Completed {h['steps_executed']} progressive steps",
        )
        table.add_row(
            f["service"],
            f["phase"],
            f"{f['stable_weight']}% / {f['canary_weight']}%",
            f"Score={f['canary_score']}; {f['rollback_triggers'][0]}",
        )
        console.print(table)
    else:
        print(json.dumps(result, indent=2))


def run_mesh_control_demo() -> Dict[str, object]:
    """Run Day 2 mesh control-plane checks: preflight freeze, shadow mirror, regional drain & HMAC."""
    plane = CanaryMeshControlPlane()
    metrics = [
        MetricComparisonInput(
            metric_name="p95_latency_ms",
            baseline_samples=[40.0, 42.0, 41.0, 43.0, 41.5],
            canary_samples=[40.5, 41.0, 42.0, 41.5, 40.0],
            weight=2.0,
            hard_max_ceiling=120.0,
            critical=True,
        )
    ]

    # Scenario 1: Healthy budget + passing probes advances canary 5 -> 25%
    state_ok = ProgressiveRolloutState("billing-api", "v1.4.0", "v1.5.0")
    ok_res = plane.execute_guarded_step(
        state=state_ok,
        error_budget=ErrorBudgetStatus(remaining_budget_pct=78.0, burn_rate_1h=0.9, burn_rate_6h=0.8),
        probes=[SyntheticProbeResult("/healthz", 200, 18.5)],
        metrics=metrics,
    )

    # Scenario 2: Active Black Friday freeze blocks rollout -> emits shadow mirror VirtualService
    state_frozen = ProgressiveRolloutState("checkout-api", "v2.0.0", "v2.1.0")
    frozen_res = plane.execute_guarded_step(
        state=state_frozen,
        error_budget=ErrorBudgetStatus(remaining_budget_pct=85.0, burn_rate_1h=0.5, burn_rate_6h=0.6),
        probes=[SyntheticProbeResult("/healthz", 200, 22.0)],
        metrics=metrics,
        freeze_windows=[FreezeWindow("Peak-Traffic-Freeze", active=True, break_glass_approved=False)],
    )

    # Multi-region active/active failover drain
    router = WeightedMultiRegionRouter(
        {
            "eastus2": RegionEndpointState("eastus2", 50, healthy=True),
            "centralus": RegionEndpointState("centralus", 30, healthy=True),
            "westeurope": RegionEndpointState("westeurope", 20, healthy=True),
        }
    )
    post_drain_weights = router.drain_region("centralus")

    return {
        "guarded_promotion": {
            "preflight_allowed": ok_res["preflight_allowed"],
            "phase": ok_res["phase"],
            "canary_weight": ok_res["canary_weight"],
            "webhook_hmac_valid": plane.notifier.verify_signature(ok_res["webhook_envelope"]),
        },
        "freeze_fallback_shadow_mirror": {
            "preflight_allowed": frozen_res["preflight_allowed"],
            "block_reasons": frozen_res["block_reasons"],
            "shadow_mirror_lines": len(frozen_res["shadow_mirror_yaml"].splitlines()),
        },
        "multi_region_post_drain_weights": post_drain_weights,
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Progressive Canary Mesh Statistical Metric Judge & Rollout CLI"
    )
    parser.add_argument(
        "--mesh-control",
        action="store_true",
        help="Run freeze gate, shadow mirroring, multi-region drain & HMAC webhook pipeline",
    )
    parser.add_argument(
        "--serve",
        action="store_true",
        help="Start HTTP /evaluate canary gate & Prometheus /metrics exporter",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=9116,
        help="Port for Canary HTTP & Prometheus metrics server (default: 9116)",
    )
    parser.add_argument("--json", action="store_true", help="Emit JSON rollout report")
    args = parser.parse_args()

    if args.serve:
        from canary_mesh.canary_http_server import serve_canary_http
        serve_canary_http(port=args.port)
        return

    if args.mesh_control:
        print(json.dumps(run_mesh_control_demo(), indent=2))
        return

    result = run_progressive_canary_demo()
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        _print_human_summary(result)


if __name__ == "__main__":
    main()
