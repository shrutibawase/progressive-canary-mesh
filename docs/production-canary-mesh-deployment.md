# Production Docker, Kubernetes Helm & Canary Observability Guide

## Non-Root Container Deployment

`progressive-canary-mesh` packages a multi-stage Python 3.13 slim container running as unprivileged UID/GID `10001:10001`:

```bash
docker build -t ghcr.io/shrutibawase/progressive-canary-mesh:1.0.0 .
docker run -d -p 9116:9116 --read-only --cap-drop=ALL ghcr.io/shrutibawase/progressive-canary-mesh:1.0.0
curl -fsS http://127.0.0.1:9116/healthz
```

## Kubernetes Helm Installation

Deploy the Canary Judge & Prometheus Exporter into `gitops-ops`:

```bash
helm upgrade --install canary-mesh ./deploy/helm/canary-mesh \
  --namespace gitops-ops \
  --create-namespace
```

## Live Evaluation & Grafana Dashboards

- Send paired baseline/canary telemetry batches to `POST /evaluate` (`:9116`) for automated `PROMOTE`, `HOLD`, or `ROLLBACK` judgments.
- Prometheus scrapes `:9116/metrics` via pod annotations (`prometheus.io/scrape: "true"`).
- Import `deploy/grafana_canary_dashboard.json` (`uid: progressive-canary-mesh-v1`) to inspect decision rates, confidence scores, active traffic weights, and global regional splits.
