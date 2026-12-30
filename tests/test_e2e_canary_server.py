import json
from pathlib import Path
import threading
import unittest
from urllib import error, request

from canary_mesh.canary_http_server import create_canary_server


REPO_ROOT = Path(__file__).resolve().parent.parent


class TestE2ECanaryServerAndPackaging(unittest.TestCase):
    def test_live_http_evaluate_status_and_prometheus_metrics(self) -> None:
        server = create_canary_server(host="127.0.0.1", port=0)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()

        try:
            with request.urlopen(f"http://127.0.0.1:{port}/healthz", timeout=3) as resp:
                self.assertEqual(resp.status, 200)
                health = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(health["status"], "ok")
                self.assertEqual(health["service"], "progressive-canary-mesh")

            # Clean canary evaluation -> PROMOTE
            promote_body = json.dumps(
                {
                    "service_name": "orders-api",
                    "metrics": [
                        {
                            "metric_name": "p95_latency_ms",
                            "baseline_samples": [40.0, 42.0, 41.0, 43.0, 41.5],
                            "canary_samples": [39.5, 41.0, 42.0, 40.5, 41.0],
                            "weight": 2.0,
                            "hard_max_ceiling": 120.0,
                            "critical": True,
                        }
                    ],
                }
            ).encode("utf-8")
            req_promote = request.Request(
                f"http://127.0.0.1:{port}/evaluate",
                data=promote_body,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with request.urlopen(req_promote, timeout=3) as resp:
                self.assertEqual(resp.status, 200)
                body = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(body["decision"], "PROMOTE")
                self.assertEqual(body["overall_score"], 100.0)

            # Degraded canary evaluation -> ROLLBACK
            rollback_body = json.dumps(
                {
                    "service_name": "billing-api",
                    "metrics": [
                        {
                            "metric_name": "error_rate_pct",
                            "baseline_samples": [0.10, 0.11, 0.09, 0.12, 0.10],
                            "canary_samples": [3.5, 4.1, 3.8, 4.0, 3.9],
                            "weight": 3.0,
                            "hard_max_ceiling": 1.0,
                            "critical": True,
                        }
                    ],
                }
            ).encode("utf-8")
            req_rollback = request.Request(
                f"http://127.0.0.1:{port}/evaluate",
                data=rollback_body,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with request.urlopen(req_rollback, timeout=3) as resp:
                self.assertEqual(resp.status, 200)
                body = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(body["decision"], "ROLLBACK")
                self.assertEqual(body["overall_score"], 0.0)

            with request.urlopen(f"http://127.0.0.1:{port}/status", timeout=3) as resp:
                self.assertEqual(resp.status, 200)
                status = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(status["canary_weights"]["orders-api"], 50)
                self.assertEqual(status["canary_weights"]["billing-api"], 0)

            with request.urlopen(f"http://127.0.0.1:{port}/metrics", timeout=3) as resp:
                self.assertEqual(resp.status, 200)
                metrics = resp.read().decode("utf-8")
                self.assertIn('canary_mesh_evaluations_total{decision="promote"} 1', metrics)
                self.assertIn('canary_mesh_evaluations_total{decision="rollback"} 1', metrics)
                self.assertIn('canary_mesh_traffic_weight_pct{service="billing-api"} 0', metrics)
                self.assertIn('canary_mesh_region_weight_pct{region="eastus2"} 50', metrics)

            bad_req = request.Request(
                f"http://127.0.0.1:{port}/evaluate",
                data=b"{bad-json",
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with self.assertRaises(error.HTTPError) as ctx:
                request.urlopen(bad_req, timeout=3)
            self.assertEqual(ctx.exception.code, 400)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)

    def test_dockerfile_helm_and_grafana_invariants(self) -> None:
        dockerfile_text = (REPO_ROOT / "Dockerfile").read_text(encoding="utf-8")
        self.assertIn("USER 10001:10001", dockerfile_text)
        self.assertIn("EXPOSE 9116", dockerfile_text)
        self.assertIn("/healthz", dockerfile_text)

        chart_yaml = (REPO_ROOT / "deploy" / "helm" / "canary-mesh" / "Chart.yaml").read_text(encoding="utf-8")
        self.assertIn("name: canary-mesh", chart_yaml)

        dashboard = json.loads(
            (REPO_ROOT / "deploy" / "grafana_canary_dashboard.json").read_text(encoding="utf-8")
        )
        self.assertEqual(dashboard["uid"], "progressive-canary-mesh-v1")
        self.assertEqual(len(dashboard["panels"]), 4)


if __name__ == "__main__":
    unittest.main()
