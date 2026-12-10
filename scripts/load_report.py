"""Turns docs/hpa-watch.log and docs/k6-summary.json into docs/load-test.md.
Only measured numbers; nothing is estimated."""

import csv
import json
from datetime import UTC, datetime
from pathlib import Path

DOCS = Path("docs")


def main():
    rows = list(csv.DictReader((DOCS / "hpa-watch.log").open()))
    for r in rows:
        for key in ("time", "cpu_pct", "current_replicas", "desired_replicas", "ready_pods"):
            r[key] = int(r[key] or 0)
    k6 = json.loads((DOCS / "k6-summary.json").read_text())["metrics"]
    dur, reqs = k6["http_req_duration"]["values"], k6["http_reqs"]["values"]
    failed = k6["http_req_failed"]["values"]["rate"]
    failed_count = k6["http_req_failed"]["values"].get("passes", 0)  # requests that failed

    start = rows[0]["time"]
    before, after = rows[0], rows[-1]
    peak = max(rows, key=lambda r: r["ready_pods"])
    first_scale = next((r for r in rows if r["ready_pods"] > before["ready_pods"]), None)
    lowest = min(r["ready_pods"] for r in rows if r["time"] > peak["time"])  # the HPA minimum
    back_down = next((r for r in rows if r["time"] > peak["time"]
                      and r["ready_pods"] == lowest), None)

    def t(r):
        return f"+{r['time'] - start}s" if r else "-"

    lines = [
        "# Load test results",
        "",
        f"Measured {datetime.fromtimestamp(start, UTC):%Y-%m-%d %H:%M} UTC with "
        "`make load` (k6: ramp to 30 virtual users, hold 3 min; each request = 20 trips).",
        "",
        "## Autoscaling (HPA: CPU target 50% of a 100m request, 1-5 replicas)",
        "",
        "| | Time | Ready pods | CPU (% of request) |",
        "|---|---|---|---|",
        f"| Before | {t(before)} | {before['ready_pods']} | {before['cpu_pct']}% |",
        f"| First scale-up | {t(first_scale)} | {first_scale['ready_pods'] if first_scale else '-'}"
        f" | {first_scale['cpu_pct'] if first_scale else '-'}% |",
        f"| Peak | {t(peak)} | {peak['ready_pods']} | {peak['cpu_pct']}% |",
        f"| Back to minimum | {t(back_down)} | {back_down['ready_pods'] if back_down else '-'}"
        f" | {back_down['cpu_pct'] if back_down else '-'}% |",
        f"| End of test | {t(after)} | {after['ready_pods']} | {after['cpu_pct']}% |",
        "",
        f"Highest CPU seen: {max(r['cpu_pct'] for r in rows)}% of the request.",
        "",
        "## Latency and throughput (k6, through the ingress)",
        "",
        "| Requests | Requests/s | Trips predicted/s | p50 | p95 | p99 | max | Errors |",
        "|---|---|---|---|---|---|---|---|",
        f"| {reqs['count']:,} | {reqs['rate']:.1f} | {reqs['rate'] * 20:.0f} | {dur['med']:.0f} ms"
        f" | {dur['p(95)']:.0f} ms | {dur['p(99)']:.0f} ms | {dur['max']:.0f} ms"
        f" | {failed * 100:.2f}% ({failed_count}) |",
        "",
        "## Timeline (every 30 s)",
        "",
        "| Time | CPU % | HPA desired | Ready pods |",
        "|---|---|---|---|",
    ]
    for r in rows[::3]:
        lines.append(f"| {t(r)} | {r['cpu_pct']}% | {r['desired_replicas']} | {r['ready_pods']} |")
    (DOCS / "load-test.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines[:22]))


if __name__ == "__main__":
    main()
