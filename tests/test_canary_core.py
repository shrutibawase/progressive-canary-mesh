import unittest

from canary_mesh.mesh_crd_compiler import MeshTrafficCRDCompiler
from canary_mesh.rollout_controller import ProgressiveRolloutController, ProgressiveRolloutState
from canary_mesh.statistical_judge import MetricComparisonInput, StatisticalCanaryJudge
from cli import run_progressive_canary_demo


class TestProgressiveCanaryMeshCore(unittest.TestCase):
    def test_statistical_judge_promotes_clean_and_rejects_regression(self) -> None:
        judge = StatisticalCanaryJudge()

        clean = [
            MetricComparisonInput(
                metric_name="p95_latency_ms",
                baseline_samples=[40.0, 42.0, 41.0, 43.0, 40.5],
                canary_samples=[39.5, 41.5, 41.0, 42.0, 40.0],
                weight=2.0,
                hard_max_ceiling=100.0,
                critical=True,
            )
        ]
        ok_rep = judge.judge_release(clean)
        self.assertEqual(ok_rep.decision, "PROMOTE")
        self.assertEqual(ok_rep.overall_score, 100.0)

        # Statistically significant shift (still below hard_max_ceiling=100, caught by Welch t + Cliff's delta!)
        regressed = [
            MetricComparisonInput(
                metric_name="p95_latency_ms",
                baseline_samples=[40.0, 41.0, 39.5, 40.5, 41.5],
                canary_samples=[68.0, 72.0, 70.0, 71.0, 69.0],
                weight=2.0,
                hard_max_ceiling=100.0,
                critical=True,
            )
        ]
        bad_rep = judge.judge_release(regressed)
        self.assertEqual(bad_rep.decision, "ROLLBACK")
        self.assertEqual(bad_rep.metric_judgments[0].verdict, "FAIL")
        self.assertGreater(bad_rep.metric_judgments[0].welch_t, 2.1)
        self.assertEqual(bad_rep.metric_judgments[0].cliffs_delta, 1.0)

    def test_progressive_rollout_holds_and_auto_aborts_after_hold_limit(self) -> None:
        ctrl = ProgressiveRolloutController(max_consecutive_holds=1)
        state = ProgressiveRolloutState("search-api", "v1.0.0", "v1.1.0")

        insufficient = [
            MetricComparisonInput(
                metric_name="p95_latency_ms",
                baseline_samples=[20.0, 21.0],
                canary_samples=[20.0, 21.0],
                critical=True,
            )
        ]
        ctrl.advance_step(state, insufficient)
        self.assertEqual(state.phase, "PAUSED_HOLD")
        self.assertEqual(state.canary_weight, 5)

        ctrl.advance_step(state, insufficient)
        self.assertEqual(state.phase, "ABORTED_ROLLED_BACK")
        self.assertEqual(state.canary_weight, 0)
        self.assertEqual(state.stable_weight, 100)

    def test_mesh_crd_compiler_and_cli_demo(self) -> None:
        compiler = MeshTrafficCRDCompiler()
        state = ProgressiveRolloutState("orders-api", "v1.0.0", "v1.2.0", canary_weight=25, stable_weight=75)
        vs = compiler.compile_istio_virtual_service(state, namespace="prod")
        self.assertIn("apiVersion: networking.istio.io/v1beta1", vs)
        self.assertIn("kind: VirtualService", vs)
        self.assertIn("weight: 75", vs)
        self.assertIn("weight: 25", vs)

        argo = compiler.compile_argo_rollout(state, namespace="prod")
        self.assertIn("apiVersion: argoproj.io/v1alpha1", argo)
        self.assertIn("setWeight: 5", argo)
        self.assertIn("setWeight: 100", argo)

        summary = run_progressive_canary_demo()
        self.assertEqual(summary["healthy_rollout"]["phase"], "PROMOTED")
        self.assertEqual(summary["healthy_rollout"]["canary_weight"], 100)
        self.assertEqual(summary["failing_rollout"]["phase"], "ABORTED_ROLLED_BACK")
        self.assertEqual(summary["failing_rollout"]["canary_weight"], 0)
        self.assertEqual(summary["failing_rollout"]["stable_weight"], 100)


if __name__ == "__main__":
    unittest.main()
