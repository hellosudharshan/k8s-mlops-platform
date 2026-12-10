// k6 load test for the model API (through the ingress at http://localhost).
//   k6 run load/k6.js            (make load runs this and watches the HPA)
import http from 'k6/http';
import { check } from 'k6';

const BASE_URL = __ENV.BASE_URL || 'http://localhost';
const BATCH = 20; // trips per request: makes each request do real model work

export const options = {
  stages: [
    { duration: '1m', target: 30 }, // ramp up
    { duration: '3m', target: 30 }, // hold
    { duration: '30s', target: 0 }, // ramp down
  ],
  summaryTrendStats: ['avg', 'med', 'p(95)', 'p(99)', 'max'],
};

function randomTrip() {
  const hour = Math.floor(Math.random() * 24);
  return {
    PULocationID: 1 + Math.floor(Math.random() * 265),
    DOLocationID: 1 + Math.floor(Math.random() * 265),
    trip_distance: Math.round(Math.random() * 120) / 10,
    pickup_datetime: `2024-03-${10 + Math.floor(Math.random() * 18)}T${String(hour).padStart(2, '0')}:15:00`,
  };
}

export default function () {
  const trips = Array.from({ length: BATCH }, randomTrip);
  const res = http.post(`${BASE_URL}/predict`, JSON.stringify({ trips }), {
    headers: { 'Content-Type': 'application/json' },
  });
  check(res, { 'status is 200': (r) => r.status === 200 });
}

export function handleSummary(data) {
  const d = data.metrics.http_req_duration.values;
  const line = `requests=${data.metrics.http_reqs.values.count} rps=${data.metrics.http_reqs.values.rate.toFixed(1)} ` +
    `p50=${d.med.toFixed(0)}ms p95=${d['p(95)'].toFixed(0)}ms errors=${(data.metrics.http_req_failed.values.rate * 100).toFixed(2)}%\n`;
  return { 'docs/k6-summary.json': JSON.stringify(data, null, 2), stdout: line };
}
