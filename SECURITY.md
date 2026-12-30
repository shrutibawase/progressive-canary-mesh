# Security & Release Safety Policy

## Progressive Delivery Security Controls

1. **Deployment Freeze Enforcement**: Multi-window burn-rate freeze gates (`14.4x` 1h / `6.0x` 6h) and active change-freeze windows block automated rollouts unless break-glass authorization (`break_glass_approved=True`) is supplied.
2. **Webhook Authenticity**: Outbound release notifications carry canonical HMAC-SHA256 `X-Canary-Signature-256` signatures verified via constant-time comparison (`hmac.compare_digest`).
3. **Immutable Rollout Audits**: Every state transition (`PROGRESSING`, `PAUSED_HOLD`, `PROMOTED`, `ABORTED_ROLLED_BACK`) records a deterministic SHA-256 `receipt_sha256`.
4. **Hardened Runtime Container**: Ships non-root (`USER 10001:10001`), read-only root filesystem compatible, with `allowPrivilegeEscalation: false` and dropped Linux capabilities (`drop: ["ALL"]`).

## Reporting a Vulnerability

Please report suspected vulnerabilities privately to **Shruti Bawase** (`shrutibawase01@gmail.com`) rather than opening public GitHub issues.
