"""Istio VirtualService & Argo Rollouts Declarative CRD Manifest Compiler."""

from canary_mesh.rollout_controller import ProgressiveRolloutState


class MeshTrafficCRDCompiler:
    """Compiles live rollout state into Istio VirtualService and Argo Rollouts YAML manifests."""

    def compile_istio_virtual_service(
        self,
        state: ProgressiveRolloutState,
        namespace: str = "prod",
        host: str = "",
    ) -> str:
        """Render a networking.istio.io/v1beta1 VirtualService weighted traffic split."""
        svc_host = host or f"{state.service_name}.{namespace}.svc.cluster.local"
        return (
            "apiVersion: networking.istio.io/v1beta1\n"
            "kind: VirtualService\n"
            "metadata:\n"
            f"  name: {state.service_name}-canary-route\n"
            f"  namespace: {namespace}\n"
            "  labels:\n"
            "    app.kubernetes.io/managed-by: progressive-canary-mesh\n"
            f"    rollout.mesh/phase: {state.phase.lower()}\n"
            "spec:\n"
            "  hosts:\n"
            f"    - {svc_host}\n"
            "  http:\n"
            "    - route:\n"
            "        - destination:\n"
            f"            host: {svc_host}\n"
            "            subset: stable\n"
            f"          weight: {state.stable_weight}\n"
            "        - destination:\n"
            f"            host: {svc_host}\n"
            "            subset: canary\n"
            f"          weight: {state.canary_weight}\n"
        )

    def compile_argo_rollout(
        self,
        state: ProgressiveRolloutState,
        image_repo: str = "ghcr.io/shrutibawase/service",
        namespace: str = "prod",
    ) -> str:
        """Render an argoproj.io/v1alpha1 Rollout CRD mirroring progressive steps."""
        step_lines = []
        for weight in state.steps:
            step_lines.append(f"        - setWeight: {weight}")
            if weight < 100:
                step_lines.append("        - pause: {duration: 2m}")
        rendered_steps = "\n".join(step_lines)
        return (
            "apiVersion: argoproj.io/v1alpha1\n"
            "kind: Rollout\n"
            "metadata:\n"
            f"  name: {state.service_name}\n"
            f"  namespace: {namespace}\n"
            "spec:\n"
            "  replicas: 4\n"
            "  strategy:\n"
            "    canary:\n"
            "      steps:\n"
            f"{rendered_steps}\n"
            "  template:\n"
            "    spec:\n"
            "      containers:\n"
            f"        - name: {state.service_name}\n"
            f"          image: {image_repo}:{state.canary_version}\n"
        )
