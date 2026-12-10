# Load test results

Measured 2026-12-10 10:23 UTC with `make load` (k6: ramp to 30 virtual users, hold 3 min; each request = 20 trips).

## Autoscaling (HPA: CPU target 50% of a 100m request, 1-5 replicas)

| | Time | Ready pods | CPU (% of request) |
|---|---|---|---|
| Before | +0s | 2 | 2% |
| First scale-up | +62s | 5 | 491% |
| Peak | +62s | 5 | 491% |
| Back to minimum | +396s | 1 | 2% |
| End of test | +417s | 1 | 2% |

Highest CPU seen: 493% of the request.

## Latency and throughput (k6, through the ingress)

| Requests | Requests/s | Trips predicted/s | p50 | p95 | p99 | max | Errors |
|---|---|---|---|---|---|---|---|
| 55,760 | 206.5 | 4130 | 52 ms | 488 ms | 594 ms | 871 ms | 0.01% (5) |

## Timeline (every 30 s)

| Time | CPU % | HPA desired | Ready pods |
|---|---|---|---|
| +0s | 2% | 2 | 2 |
| +31s | 3% | 2 | 2 |
| +62s | 491% | 5 | 5 |
| +93s | 486% | 5 | 5 |
| +125s | 471% | 5 | 5 |
| +157s | 474% | 5 | 5 |
| +189s | 463% | 5 | 5 |
| +221s | 412% | 5 | 5 |
| +252s | 444% | 5 | 5 |
| +284s | 473% | 5 | 5 |
| +314s | 470% | 5 | 5 |
| +345s | 55% | 5 | 5 |
| +376s | 2% | 5 | 5 |
| +406s | 2% | 1 | 1 |
