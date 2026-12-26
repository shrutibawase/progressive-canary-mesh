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

---

## 💻 Quick Start & Verification

```bash
git clone https://github.com/shrutibawase/progressive-canary-mesh.git
cd progressive-canary-mesh
pip install -r requirements.txt

# Run Progressive Promotion & Instant Rollback Simulation
python cli.py
python cli.py --json

# Execute Automated Unit & Canary Judge Tests (3/3 Passing)
python -m unittest discover tests -v
```

---

## 📖 Architecture Documentation

- [Statistical Canary Analysis & Progressive Mesh Architecture](docs/statistical-canary-and-mesh-architecture.md)
