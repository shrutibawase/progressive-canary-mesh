"""Dark-Launch Shadow Traffic Mirror Compiler & Weighted Multi-Region Blue-Green Router."""

from dataclasses import dataclass, field
from typing import Dict


@dataclass
class RegionEndpointState:
    """Health and traffic weight configuration for one cloud region."""

    region: str
    weight: int
    healthy: bool = True
    p95_latency_ms: float = 35.0


class ShadowTrafficMirrorCompiler:
    """Compiles Istio VirtualService dark-launch traffic mirroring manifests."""

    def compile_shadow_mirror_vs(
        self,
        service_name: str,
        namespace: str = "prod",
        mirror_percentage: float = 10.0,
        host: str = "",
    ) -> str:
        """Render Istio VirtualService sending 100% live responses from stable & async copy to canary."""
        if not (0.0 <= mirror_percentage <= 100.0):
            raise ValueError("mirror_percentage must be between 0.0 and 100.0")
        svc_host = host or f"{service_name}.{namespace}.svc.cluster.local"
        return (
            "apiVersion: networking.istio.io/v1beta1\n"
            "kind: VirtualService\n"
            "metadata:\n"
            f"  name: {service_name}-shadow-mirror\n"
            f"  namespace: {namespace}\n"
            "  labels:\n"
            "    app.kubernetes.io/managed-by: progressive-canary-mesh\n"
            "    traffic.mesh/mode: shadow-mirror\n"
            "spec:\n"
            "  hosts:\n"
            f"    - {svc_host}\n"
            "  http:\n"
            "    - route:\n"
            "        - destination:\n"
            f"            host: {svc_host}\n"
            "            subset: stable\n"
            "          weight: 100\n"
            "      mirror:\n"
            f"        host: {svc_host}\n"
            "        subset: canary\n"
            "      mirrorPercentage:\n"
            f"        value: {mirror_percentage:.1f}\n"
        )


class WeightedMultiRegionRouter:
    """Manages active/active global DNS traffic weights and zero-downtime regional drains."""

    def __init__(self, regions: Dict[str, RegionEndpointState]) -> None:
        if not regions:
            raise ValueError("WeightedMultiRegionRouter requires at least one region")
        self.regions: Dict[str, RegionEndpointState] = dict(regions)

    def current_weights(self) -> Dict[str, int]:
        return {name: state.weight for name, state in sorted(self.regions.items())}

    def drain_region(self, unhealthy_region: str) -> Dict[str, int]:
        """Set unhealthy_region weight=0 and redistribute its traffic proportionally to healthy regions."""
        if unhealthy_region not in self.regions:
            raise KeyError(f"Unknown region: {unhealthy_region}")

        drained_weight = self.regions[unhealthy_region].weight
        self.regions[unhealthy_region].weight = 0
        self.regions[unhealthy_region].healthy = False

        healthy = [r for name, r in self.regions.items() if name != unhealthy_region and r.healthy]
        if not healthy:
            raise RuntimeError("Cannot drain last healthy region: zero healthy endpoints remain")

        existing_sum = sum(r.weight for r in healthy)
        if existing_sum == 0:
            per_region = 100 // len(healthy)
            remainder = 100 % len(healthy)
            for idx, reg in enumerate(healthy):
                reg.weight = per_region + (1 if idx < remainder else 0)
        else:
            allocated = 0
            for idx, reg in enumerate(healthy):
                if idx == len(healthy) - 1:
                    reg.weight += drained_weight - allocated
                else:
                    share = int((reg.weight / existing_sum) * drained_weight)
                    reg.weight += share
                    allocated += share

        return self.current_weights()
