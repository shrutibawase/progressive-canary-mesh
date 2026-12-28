import unittest

from canary_mesh.freeze_and_probes import (
    DeploymentFreezeAndProbeGate,
    ErrorBudgetStatus,
    FreezeWindow,
    SyntheticProbeResult,
)
from canary_mesh.rollout_controller import ProgressiveRolloutState
from canary_mesh.shadow_mirror import (
    RegionEndpointState,
    ShadowTrafficMirrorCompiler,
    WeightedMultiRegionRouter,
)
from canary_mesh.webhook_notifier import SignedRolloutWebhookNotifier
from cli import run_mesh_control_demo


class TestDay2MeshControls(unittest.TestCase):
    def test_shadow_mirror_yaml_and_multi_region_drain(self) -> None:
        vs = ShadowTrafficMirrorCompiler().compile_shadow_mirror_vs(
            service_name="catalog-api",
            namespace="prod",
            mirror_percentage=15.0,
        )
        self.assertIn("subset: canary", vs)
        self.assertIn("mirrorPercentage:", vs)
        self.assertIn("value: 15.0", vs)

        router = WeightedMultiRegionRouter(
            {
                "eastus2": RegionEndpointState("eastus2", 60, healthy=True),
                "centralus": RegionEndpointState("centralus", 40, healthy=True),
            }
        )
        new_weights = router.drain_region("centralus")
        self.assertEqual(new_weights["centralus"], 0)
        self.assertEqual(new_weights["eastus2"], 100)

    def test_freeze_burn_rate_and_probe_gates(self) -> None:
        gate = DeploymentFreezeAndProbeGate(min_budget_pct=10.0)

        ok = gate.evaluate_preflight(
            error_budget=ErrorBudgetStatus(remaining_budget_pct=45.0, burn_rate_1h=1.2, burn_rate_6h=1.0),
            probes=[SyntheticProbeResult("/healthz", 200, 15.0)],
            freeze_windows=[FreezeWindow("HolidayFreeze", active=True, break_glass_approved=True)],
        )
        self.assertTrue(ok.allowed)

        blocked = gate.evaluate_preflight(
            error_budget=ErrorBudgetStatus(remaining_budget_pct=4.0, burn_rate_1h=18.0, burn_rate_6h=2.0),
            probes=[SyntheticProbeResult("/healthz", 503, 400.0)],
            freeze_windows=[FreezeWindow("HolidayFreeze", active=True, break_glass_approved=False)],
        )
        self.assertFalse(blocked.allowed)
        self.assertGreaterEqual(len(blocked.block_reasons), 4)

    def test_hmac_webhook_notifier_and_tamper_rejection(self) -> None:
        notifier = SignedRolloutWebhookNotifier()
        state = ProgressiveRolloutState("auth-api", "v1.0.0", "v1.1.0", phase="PROMOTED", canary_weight=100)
        env = notifier.build_signed_event(state, summary="Promoted smoothly")
        self.assertTrue(notifier.verify_signature(env))

        env["payload"]["canary_weight"] = 0
        self.assertFalse(notifier.verify_signature(env))

    def test_mesh_control_cli_demo_pipeline(self) -> None:
        summary = run_mesh_control_demo()
        self.assertTrue(summary["guarded_promotion"]["preflight_allowed"])
        self.assertEqual(summary["guarded_promotion"]["canary_weight"], 25)
        self.assertTrue(summary["guarded_promotion"]["webhook_hmac_valid"])
        self.assertFalse(summary["freeze_fallback_shadow_mirror"]["preflight_allowed"])
        self.assertGreater(summary["freeze_fallback_shadow_mirror"]["shadow_mirror_lines"], 10)
        self.assertEqual(summary["multi_region_post_drain_weights"]["centralus"], 0)
        self.assertEqual(sum(summary["multi_region_post_drain_weights"].values()), 100)


if __name__ == "__main__":
    unittest.main()
