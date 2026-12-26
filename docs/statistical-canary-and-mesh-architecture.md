# Statistical Canary Analysis & Progressive Mesh Architecture

## 1. Kayenta-Style Statistical Judge (`canary_mesh/statistical_judge.py`)
- Combines parametric **Welch's unequal-variance t-test** with non-parametric **Cliff's delta** dominance (`[-1, 1]`) so heavy-tailed P95 latency spikes trigger rollbacks only when both statistical significance and practical effect size exceed thresholds (`welch_t >= 2.1`, `cliffs_delta >= 0.35`).
- Enforces hard SLA ceilings (`hard_max_ceiling`) immediately for critical reliability signals (`error_rate_pct`, `p95_latency_ms`).

## 2. Progressive State Machine (`canary_mesh/rollout_controller.py`)
- Manages traffic ramps (`5% -> 25% -> 50% -> 100%`), tracks `consecutive_holds`, snaps `canary_weight=0` (`ABORTED_ROLLED_BACK`) on critical failure, and records SHA-256 receipts for every phase transition.

## 3. Declarative Service Mesh Compilation (`canary_mesh/mesh_crd_compiler.py`)
- Generates synchronized `networking.istio.io/v1beta1` `VirtualService` manifests and `argoproj.io/v1alpha1` `Rollout` YAML specifications.
