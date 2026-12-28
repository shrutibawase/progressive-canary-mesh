# Dark-Launch Shadow Mirroring, Multi-Region Failover & Freeze Gates

## 1. Dark-Launch Traffic Mirroring (`canary_mesh/shadow_mirror.py`)
- Compiles Istio `VirtualService` manifests routing `100%` of live responses through `subset: stable` while asynchronously copying configurable production traffic percentages (`mirrorPercentage`) to `subset: canary` for zero-risk soak validation.
- Includes `WeightedMultiRegionRouter` to shift traffic (`drain_region`) proportionally away from degraded cloud regions without dropping active connections.

## 2. SRE Error-Budget Freeze & Probe Gate (`canary_mesh/freeze_and_probes.py`)
- Enforces multi-window burn-rate limits (`1h <= 14.4x`, `6h <= 6.0x`), remaining error-budget floors (`>= 10%`), change-freeze windows (unless `break_glass_approved=True`), and pre-flight synthetic probe status/latency SLAs before canary steps begin.

## 3. Signed Release Telemetry (`canary_mesh/webhook_notifier.py`, `canary_mesh/mesh_control_plane.py`)
- Signs rollout state updates with `X-Canary-Signature-256` HMAC-SHA256 digests verified via constant-time comparison (`hmac.compare_digest`).
