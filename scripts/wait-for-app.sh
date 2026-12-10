#!/usr/bin/env bash
# Wait until Argo CD reports the model-api app Synced + Healthy and the pods are ready.
set -euo pipefail
for i in $(seq 1 60); do
  status=$(kubectl -n argocd get application model-api \
    -o jsonpath='{.status.sync.status} {.status.health.status} {.status.sync.revision}' 2>/dev/null || true)
  echo "argo cd: ${status:-pending}"
  case "$status" in "Synced Healthy"*) break ;; esac
  sleep 10
done
kubectl -n model-api rollout status deploy/model-api --timeout=300s
