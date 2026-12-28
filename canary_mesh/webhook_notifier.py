"""HMAC-SHA256 Signed GitOps/ChatOps Rollout Webhook Notifier."""

from typing import Dict
import hashlib
import hmac
import json
import time

from canary_mesh.rollout_controller import ProgressiveRolloutState


class SignedRolloutWebhookNotifier:
    """Signs and verifies progressive delivery state transitions for downstream Alertmanager/Slack."""

    def __init__(self, signing_secret: bytes = b"canary-webhook-hmac-secret-v1") -> None:
        self._secret = signing_secret

    @staticmethod
    def _canonical_json(payload: Dict[str, object]) -> bytes:
        return json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")

    def build_signed_event(self, state: ProgressiveRolloutState, summary: str = "") -> Dict[str, object]:
        """Create an HMAC-SHA256 signed notification envelope for the latest rollout state."""
        latest_receipt = state.history[-1].receipt_sha256 if state.history else "none"
        payload: Dict[str, object] = {
            "service_name": state.service_name,
            "stable_version": state.stable_version,
            "canary_version": state.canary_version,
            "phase": state.phase,
            "canary_weight": state.canary_weight,
            "stable_weight": state.stable_weight,
            "latest_receipt_sha256": latest_receipt,
            "summary": summary or (state.history[-1].reason if state.history else "rollout initialized"),
            "timestamp": int(time.time()),
        }
        sig = hmac.new(self._secret, self._canonical_json(payload), hashlib.sha256).hexdigest()
        return {
            "headers": {"X-Canary-Signature-256": f"sha256={sig}"},
            "payload": payload,
        }

    def verify_signature(self, envelope: Dict[str, object]) -> bool:
        """Constant-time verification of X-Canary-Signature-256 against payload body."""
        headers = envelope.get("headers", {})
        payload = envelope.get("payload")
        if not isinstance(headers, dict) or not isinstance(payload, dict):
            return False

        provided = str(headers.get("X-Canary-Signature-256", ""))
        expected_hex = hmac.new(self._secret, self._canonical_json(payload), hashlib.sha256).hexdigest()
        return hmac.compare_digest(provided, f"sha256={expected_hex}")
