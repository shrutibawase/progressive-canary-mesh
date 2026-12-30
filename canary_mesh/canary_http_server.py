"""Live Progressive Canary Evaluation HTTP Server (/evaluate) & Prometheus Metrics Exporter."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Dict, List, Optional
import json
import threading

from canary_mesh.shadow_mirror import RegionEndpointState, WeightedMultiRegionRouter
from canary_mesh.statistical_judge import MetricComparisonInput, StatisticalCanaryJudge


def render_canary_prometheus_metrics(state: Dict[str, object]) -> str:
    """Render Prometheus OpenMetrics telemetry for canary evaluations, scores, and weights."""
    eval_counts = state.get("evaluations", {"PROMOTE": 0, "HOLD": 0, "ROLLBACK": 0})
    lines = [
        "# HELP canary_mesh_evaluations_total Total statistical canary evaluations by decision.",
        "# TYPE canary_mesh_evaluations_total counter",
        f'canary_mesh_evaluations_total{{decision="promote"}} {int(eval_counts.get("PROMOTE", 0))}',
        f'canary_mesh_evaluations_total{{decision="hold"}} {int(eval_counts.get("HOLD", 0))}',
        f'canary_mesh_evaluations_total{{decision="rollback"}} {int(eval_counts.get("ROLLBACK", 0))}',
    ]

    scores = state.get("service_scores", {})
    if isinstance(scores, dict) and scores:
        lines.append("# HELP canary_mesh_analysis_score Latest weighted canary confidence score (0-100).")
        lines.append("# TYPE canary_mesh_analysis_score gauge")
        for svc, score in sorted(scores.items()):
            lines.append(f'canary_mesh_analysis_score{{service="{svc}"}} {float(score):.2f}')

    weights = state.get("canary_weights", {})
    if isinstance(weights, dict) and weights:
        lines.append("# HELP canary_mesh_traffic_weight_pct Active canary traffic weight percentage (0-100).")
        lines.append("# TYPE canary_mesh_traffic_weight_pct gauge")
        for svc, pct in sorted(weights.items()):
            lines.append(f'canary_mesh_traffic_weight_pct{{service="{svc}"}} {int(pct)}')

    region_weights = state.get("region_weights", {})
    if isinstance(region_weights, dict) and region_weights:
        lines.append("# HELP canary_mesh_region_weight_pct Global active DNS traffic percentage per region.")
        lines.append("# TYPE canary_mesh_region_weight_pct gauge")
        for reg, pct in sorted(region_weights.items()):
            lines.append(f'canary_mesh_region_weight_pct{{region="{reg}"}} {int(pct)}')

    return "\n".join(lines) + "\n"


def create_canary_server(
    host: str = "0.0.0.0",
    port: int = 9116,
    judge: Optional[StatisticalCanaryJudge] = None,
) -> ThreadingHTTPServer:
    """Create a ThreadingHTTPServer exposing /healthz, /status, /metrics, and POST /evaluate."""
    canary_judge = judge or StatisticalCanaryJudge()
    router = WeightedMultiRegionRouter(
        {
            "eastus2": RegionEndpointState("eastus2", 50, healthy=True),
            "centralus": RegionEndpointState("centralus", 30, healthy=True),
            "westeurope": RegionEndpointState("westeurope", 20, healthy=True),
        }
    )

    lock = threading.Lock()
    state: Dict[str, object] = {
        "service": "progressive-canary-mesh",
        "version": "1.0.0",
        "evaluations": {"PROMOTE": 0, "HOLD": 0, "ROLLBACK": 0},
        "service_scores": {"payments-api": 100.0},
        "canary_weights": {"payments-api": 25},
        "region_weights": router.current_weights(),
    }

    class CanaryRequestHandler(BaseHTTPRequestHandler):
        def _send_json(self, code: int, payload: Dict[str, object]) -> None:
            raw = json.dumps(payload, indent=2).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _send_text(self, code: int, text: str, content_type: str) -> None:
            raw = text.encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self) -> None:
            if self.path == "/healthz":
                self._send_json(200, {"status": "ok", "service": "progressive-canary-mesh", "version": "1.0.0"})
            elif self.path == "/status":
                with lock:
                    snapshot = dict(state)
                self._send_json(200, snapshot)
            elif self.path == "/metrics":
                with lock:
                    prom = render_canary_prometheus_metrics(state)
                self._send_text(200, prom, "text/plain; version=0.0.4; charset=utf-8")
            else:
                self._send_json(404, {"error": f"Unknown endpoint: {self.path}"})

        def do_POST(self) -> None:
            if self.path != "/evaluate":
                self._send_json(404, {"error": f"Unknown POST endpoint: {self.path}"})
                return

            try:
                content_length = int(self.headers.get("Content-Length", "0"))
                raw_body = self.rfile.read(content_length).decode("utf-8")
                body = json.loads(raw_body)
                if not isinstance(body, dict):
                    raise ValueError("Payload must be a JSON object")

                svc_name = str(body.get("service_name", "")).strip()
                raw_metrics = body.get("metrics", [])
                if not svc_name or not isinstance(raw_metrics, list) or not raw_metrics:
                    raise ValueError("Payload requires non-empty 'service_name' and 'metrics' list")

                inputs: List[MetricComparisonInput] = [
                    MetricComparisonInput(
                        metric_name=str(item["metric_name"]),
                        baseline_samples=[float(x) for x in item["baseline_samples"]],
                        canary_samples=[float(x) for x in item["canary_samples"]],
                        weight=float(item.get("weight", 1.0)),
                        hard_max_ceiling=(
                            float(item["hard_max_ceiling"]) if item.get("hard_max_ceiling") is not None else None
                        ),
                        critical=bool(item.get("critical", False)),
                    )
                    for item in raw_metrics
                ]
            except (KeyError, TypeError, ValueError, UnicodeDecodeError) as exc:
                self._send_json(400, {"error": f"Invalid canary evaluation payload: {exc}"})
                return

            report = canary_judge.judge_release(inputs)
            with lock:
                evals = dict(state["evaluations"])
                evals[report.decision] = int(evals.get(report.decision, 0)) + 1
                state["evaluations"] = evals

                scores = dict(state["service_scores"])
                scores[svc_name] = report.overall_score
                state["service_scores"] = scores

                weights = dict(state["canary_weights"])
                current = int(weights.get(svc_name, 25))
                weights[svc_name] = 0 if report.decision == "ROLLBACK" else (min(100, current + 25) if report.decision == "PROMOTE" else current)
                state["canary_weights"] = weights

            self._send_json(
                200,
                {
                    "service_name": svc_name,
                    "overall_score": report.overall_score,
                    "decision": report.decision,
                    "rollback_triggers": report.rollback_triggers,
                    "judgments": [
                        {
                            "metric_name": j.metric_name,
                            "verdict": j.verdict,
                            "welch_t": j.welch_t,
                            "cliffs_delta": j.cliffs_delta,
                            "reason": j.reason,
                        }
                        for j in report.metric_judgments
                    ],
                },
            )

        def log_message(self, format: str, *args: object) -> None:
            return

    return ThreadingHTTPServer((host, port), CanaryRequestHandler)


def serve_canary_http(host: str = "0.0.0.0", port: int = 9116) -> None:
    """Start blocking Canary Evaluation & Prometheus Metrics HTTP server."""
    server = create_canary_server(host=host, port=port)
    print(f"Progressive Canary Mesh HTTP server listening on http://{host}:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:  # pragma: no cover
        pass
    finally:
        server.server_close()
