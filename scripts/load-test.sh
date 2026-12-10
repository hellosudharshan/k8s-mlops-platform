#!/usr/bin/env bash
# make load: run k6 against the API and record what the HPA does, then write
# docs/load-test.md from the measured numbers.
set -euo pipefail
NS=model-api
LOG=docs/hpa-watch.log
PY=$(command -v python3 || command -v python)
mkdir -p docs

hpa() { kubectl -n $NS get hpa model-api -o jsonpath="{.$1}" 2>/dev/null || true; }

sample() {  # time, CPU % of request, HPA current/desired replicas, ready pods
  local cpu cur des ready
  cpu=$(hpa 'status.currentMetrics[0].resource.current.averageUtilization')
  cur=$(hpa 'status.currentReplicas')
  des=$(hpa 'status.desiredReplicas')
  ready=$(kubectl -n $NS get deploy model-api -o jsonpath='{.status.readyReplicas}')
  echo "$(date +%s),${cpu:-0},${cur:-0},${des:-0},${ready:-0}"
}

watch_hpa() { while true; do sample >> "$LOG"; sleep 10; done; }

echo "time,cpu_pct,current_replicas,desired_replicas,ready_pods" > "$LOG"
watch_hpa &
WATCHER=$!
trap 'kill $WATCHER 2>/dev/null || true' EXIT

echo "== before: $(tail -1 "$LOG")"
sleep 20
echo "== running k6 (about 4.5 minutes)"
k6 run --quiet load/k6.js | tee docs/k6-stdout.txt

echo "== waiting for the HPA to scale back down (up to 6 minutes)"
for _ in $(seq 1 36); do
  replicas=$(hpa 'status.currentReplicas')
  min=$(hpa 'spec.minReplicas')
  [ "$replicas" = "$min" ] && break
  sleep 10
done
sleep 10
kill $WATCHER 2>/dev/null || true

"$PY" scripts/load_report.py
echo "== results written to docs/load-test.md"
