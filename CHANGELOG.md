# Changelog

All notable releases of **Progressive Canary Mesh** are documented in this file.

## [1.0.0] - 2026-12-30

### Added
- **Kayenta-Style Statistical Judge (`canary_mesh/statistical_judge.py`)**: Welch's unequal-variance t-test, non-parametric Cliff's delta effect size, and hard SLA ceiling evaluation emitting weighted confidence scores (`0–100`) and `PROMOTE`/`HOLD`/`ROLLBACK` verdicts.
- **Progressive State Machine & Mesh CRD Compilers (`canary_mesh/rollout_controller.py`, `canary_mesh/mesh_crd_compiler.py`)**: Stepwise canary traffic transitions (`5% -> 25% -> 50% -> 100%`), hold-limit auto-aborts, SHA-256 receipts, and Istio `VirtualService` / Argo `Rollout` YAML generation.
- **Dark-Launch Shadow Mirroring, Multi-Region Failover & Freeze Gates (`canary_mesh/shadow_mirror.py`, `canary_mesh/freeze_and_probes.py`, `canary_mesh/webhook_notifier.py`, `canary_mesh/mesh_control_plane.py`)**: Istio `mirrorPercentage` manifests, zero-downtime `drain_region` redistribution, SRE burn-rate freezes, synthetic smoke probes, and `X-Canary-Signature-256` signed webhook events.
- **Live Canary HTTP Evaluator, Prometheus & Packaging (`canary_mesh/canary_http_server.py`, `Dockerfile`, `deploy/`)**: Exposes `/healthz`, `/status`, `/metrics`, and `POST /evaluate` on `:9116`, accompanied by a Grafana dashboard, non-root `USER 10001:10001` Dockerfile, Kubernetes Helm Chart, and `9/9` unit + live HTTP E2E tests.
