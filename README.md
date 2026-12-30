# 🚦 Progressive Canary Mesh

[![Python](https://img.shields.io/badge/Python-3.11%2B-blue?style=for-the-badge&logo=python&logoColor=white)](https://python.org)
[![Istio](https://img.shields.io/badge/Istio-VirtualService-466BB0?style=for-the-badge&logo=istio&logoColor=white)](https://istio.io)
[![Argo Rollouts](https://img.shields.io/badge/Argo-Rollouts-EF6C00?style=for-the-badge&logo=argo&logoColor=white)](https://argoproj.github.io/rollouts/)

> **Architected by:** [Shruti Bawase](https://github.com/shrutibawase)  
> **Production Caliber:** Kayenta-Style Welch t-Test & Cliff's Delta Statistical Canary Judge, Deterministic Progressive Rollout State Machine, and Istio / Argo Rollouts YAML Compiler.

---

## 🏛️ Automated Progressive Delivery Control Plane

Manual post-deploy validation misses subtle latency regressions and delays rollbacks during customer-impacting releases. **Progressive Canary Mesh** automates traffic shifting with mathematical precision:

1. **Statistical Canary Metric Judge (`canary_mesh/statistical_judge.py`)**: Evaluates baseline vs canary sample distributions across **Welch's t-test**, **Cliff's delta** effect size, and hard SLA ceilings, computing weighted scores (`0–100`) to emit `PROMOTE`, `HOLD`, or `ROLLBACK`.
2. **Progressive Rollout State Machine (`canary_mesh/rollout_controller.py`)**: Steps traffic cleanly (`5% -> 25% -> 50% -> 100%`), aborts stalled rollouts after exceeding consecutive `HOLD` gates, instantly drains failed canaries (`100%` stable / `0%` canary), and stamps every transition with a SHA-256 audit receipt.
3. **Istio & Argo Rollouts CRD Compiler (`canary_mesh/mesh_crd_compiler.py`, `cli.py`)**: Renders declarative `networking.istio.io/v1beta1` `VirtualService` weighted routing splits and `argoproj.io/v1alpha1` `Rollout` step specifications.
4. **Dark-Launch Shadow Mirroring & Multi-Region Router (`canary_mesh/shadow_mirror.py`)**: Compiles Istio `mirrorPercentage` shadow traffic manifests and drains unhealthy cloud regions (`drain_region`) proportionally to active zones.
5. **Burn-Rate Freeze Gates & HMAC Notifier (`canary_mesh/freeze_and_probes.py`, `canary_mesh/webhook_notifier.py`, `canary_mesh/mesh_control_plane.py`)**: Blocks rollouts during multi-window SRE burn-rate spikes (`14.4x` 1h / `6.0x` 6h) or unapproved freeze windows, runs synthetic smoke probes, and emits `X-Canary-Signature-256` HMAC-signed webhook envelopes.
6. **Live HTTP Gate, Prometheus & Hardened Packaging (`canary_mesh/canary_http_server.py`, `Dockerfile`, `deploy/`)**: Serves `/healthz`, `/status`, `/metrics`, and `POST /evaluate` on `:9116`, accompanied by a Grafana dashboard, non-root `USER 10001:10001` Docker image, and Kubernetes Helm Chart.

---

## 💻 Quick Start & Verification

```bash
git clone https://github.com/shrutibawase/progressive-canary-mesh.git
cd progressive-canary-mesh
pip install -r requirements.txt

# Run Progressive Rollout, Mesh Control-Plane & Live Canary HTTP Gate
python cli.py
python cli.py --mesh-control
python cli.py --serve --port 9116

# Execute Automated Unit, Control-Plane & Live HTTP E2E Tests (9/9 Passing)
python -m unittest discover tests -v
```

### Container & Kubernetes Helm Deployment
```bash
# Non-root Docker image
docker build -t progressive-canary-mesh:1.0.0 .
docker run -d -p 9116:9116 --read-only progressive-canary-mesh:1.0.0

# Kubernetes Helm Chart
helm upgrade --install canary-mesh ./deploy/helm/canary-mesh --namespace gitops-ops --create-namespace
```

---

## 📖 Architecture Documentation

- [Statistical Canary Analysis & Progressive Mesh Architecture](docs/statistical-canary-and-mesh-architecture.md)
- [Dark-Launch Shadow Mirroring, Multi-Region Failover & Freeze Gates](docs/shadow-mirroring-and-freeze-gates.md)
- [Production Docker, Kubernetes Helm & Canary Observability Guide](docs/production-canary-mesh-deployment.md)
- [Security & Release Safety Policy](SECURITY.md)
- [Release Changelog (v1.0.0)](CHANGELOG.md)

---

**Release Sign-Off:** `v1.0.0` Production Ready — Architected by [Shruti Bawase](https://github.com/shrutibawase)
