# k8s-mlops-platform

[![CI](https://github.com/hellosudharshan/k8s-mlops-platform/actions/workflows/ci.yml/badge.svg)](https://github.com/hellosudharshan/k8s-mlops-platform/actions/workflows/ci.yml)
[![Release](https://github.com/hellosudharshan/k8s-mlops-platform/actions/workflows/release.yml/badge.svg)](https://github.com/hellosudharshan/k8s-mlops-platform/actions/workflows/release.yml)
[![Platform (kind end-to-end)](https://github.com/hellosudharshan/k8s-mlops-platform/actions/workflows/platform.yml/badge.svg)](https://github.com/hellosudharshan/k8s-mlops-platform/actions/workflows/platform.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

A local, production-style **Kubernetes platform for serving an ML model**. Terraform creates the
cluster, **Argo CD** deploys the model API from Git, the API **autoscales** under load, and
**Prometheus and Grafana** monitor it. **GitHub Actions** builds, scans and publishes the image.
Everything runs on a laptop in Docker, at zero cost.

## The problem

Training a model is the easy half. Running it in production means answering platform questions:
how is the cluster created reproducibly, how does a new model version reach the cluster safely,
what happens when traffic spikes, how do we know it is healthy, and how do we roll back? This
project answers each with the standard open-source tool, on a cluster you can create and delete
in about two minutes.

The model is the NYC taxi trip-duration LightGBM model from
[taxi-duration-mlops](https://github.com/hellosudharshan/taxi-duration-mlops). The same feature
code and best settings are used, the model is trained during the Docker build (validation RMSE
4.929 min, MAE 3.008 on February 2024), and baked into the image, so no MLflow server is needed
at runtime.

## Architecture

```mermaid
flowchart LR
    DEV[git push to main] --> GH[GitHub]
    GH --> CI[GitHub Actions<br/>build - Trivy scan - push]
    CI -->|image :commit-sha| REG[(ghcr.io<br/>hellosudharshan/model-api)]
    CI -->|writes the image tag| DB[deploy branch]
    subgraph KIND[kind cluster, created by Terraform]
      ARGO[Argo CD] -->|sync chart| API[model-api pods<br/>Deployment + HPA 1-5]
      ING[ingress-nginx] --> API
      PROM[Prometheus] -->|scrape /metrics| API
      GRAF[Grafana] --> PROM
      MS[metrics-server] -->|CPU| HPA[HPA]
      HPA --> API
    end
    DB -->|watched every 30 s| ARGO
    REG -->|pull| API
    USER[curl / k6 at http://localhost] --> ING
```

| Layer | What | Where |
|---|---|---|
| Cluster as code | Terraform: kind cluster + ingress-nginx, metrics-server, kube-prometheus-stack, Argo CD (pinned versions) | [`terraform/`](terraform) |
| App packaging | Helm chart: Deployment (probes, limits, non-root, read-only FS), Service, Ingress, ConfigMap, HPA, PDB, ServiceMonitor, PrometheusRule, Grafana dashboard | [`charts/model-api/`](charts/model-api) |
| GitOps | Argo CD `Application` watching the `deploy` branch, auto-sync with prune + self-heal | [`argocd/application.yaml`](argocd/application.yaml) |
| Model API | FastAPI: `/predict`, `/health`, `/livez`, `/model-info`, `/metrics` | [`app/`](app) |
| CI/CD | PR checks, release (build, Trivy, ghcr.io, deploy branch), full end-to-end run on kind | [`.github/workflows/`](.github/workflows) |
| Load test | k6 + HPA watcher, writes [`docs/load-test.md`](docs/load-test.md) | [`load/`](load), [`scripts/`](scripts) |

## Run it in 3 commands

You need Docker Desktop (4 CPUs and 6 GB for Docker), `terraform`, `kubectl`, `make`, and `k6`
for the load test. On Windows, install them with `winget` (`Hashicorp.Terraform`,
`Kubernetes.kubectl`, `GnuWin32.Make`, `k6.k6`) and use Git Bash.

```bash
git clone https://github.com/hellosudharshan/k8s-mlops-platform && cd k8s-mlops-platform
make up        # terraform apply: cluster + ingress + metrics-server + Prometheus/Grafana + Argo CD (~2 min)
make deploy    # Argo CD syncs the model API from Git
```

```bash
curl -X POST http://localhost/predict -H 'Content-Type: application/json' \
  -d '{"PULocationID": 43, "DOLocationID": 151, "trip_distance": 1.8, "pickup_datetime": "2024-03-05T08:30:00"}'
# {"predicted_duration_min":[11.06]}
```

`make dashboards` prints the Grafana (http://grafana.localhost) and Argo CD
(http://argocd.localhost) URLs and their local passwords (generated, never committed).
`make load` runs the load test. **Tear down:** `make down` (terraform destroy) removes everything.

## Verified results

Everything below comes from the [Platform workflow](.github/workflows/platform.yml), which runs the
exact `make` targets on a fresh GitHub-hosted runner (4 CPUs, 16 GB): `make up` from a clean
state, `make deploy`, `curl` through the ingress, a Git change and a rollback, `make load`,
Prometheus checks, `make test`, then `make down` and `make up` again.

| Check | Result |
|---|---|
| `make up` from a clean state | 128 s |
| `curl` POST /predict through the ingress | `{"predicted_duration_min":[11.06]}` |
| `make test` | 8 passed |
| GitOps: commit that sets `minReplicas: 2` | Argo CD synced the new revision; 2 ready pods 8 s after pointing it at the commit |
| Rollback with `argocd app rollback` (history id 0) | HPA back to `minReplicas: 1` |
| Prometheus | model-api target up; alert rules `ModelApiHighErrorRate`, `ModelApiHighLatencyP95` loaded |
| `make down`, then `make up` again | 0 cluster containers left; rebuilt in 116 s; `curl` returned the same prediction |

### Load test ([docs/load-test.md](docs/load-test.md))

k6 ramps to 30 virtual users and holds for 3 minutes; each request predicts a batch of 20 trips.

| Requests | Requests/s | Trips predicted/s | p50 | p95 | p99 | max | Errors |
|---|---|---|---|---|---|---|---|
| 55,760 | 206.5 | ~4,130 | 52 ms | 488 ms | 594 ms | 871 ms | 0.01% (5 requests) |

| | Time | Ready pods | CPU (% of the 100m request) |
|---|---|---|---|
| Before | +0 s | 2 | 2% |
| Scaled up | +62 s | **5** (max) | 491% |
| Back to minimum | +396 s | 1 | 2% |

What this shows, honestly:

- The HPA reacted within about a minute and went straight to its **maximum of 5 pods**.
- Each pod then ran at its **CPU limit** (500m = 500% of the 100m request), so the platform was
  saturated: p95 latency (488 ms) sat just under the 500 ms alert threshold.
- More replicas, bigger requests/limits, or scaling on requests per second would be the next step.
- The test started with 2 pods because the GitOps demo had just run; the pod count dropped to the
  minimum of 1 about 100 s after the load ended (60 s scale-down window).
- 5 of 55,760 requests failed; the cause was not investigated.

## Screenshots

All taken during the end-to-end run.

**Argo CD**: the model-api app, Synced + Healthy, following the `deploy` branch

![Argo CD](docs/images/argocd_app.png)

**Grafana dashboard during the load test**: traffic, latency, pods 1 → 2 → 5, CPU per pod
(this screenshot was taken before a later fix to the error-rate panel's axis)

![Grafana](docs/images/grafana_dashboard.png)

**`kubectl get hpa` during the load test**

![kubectl get hpa](docs/images/kubectl_get_hpa.png)

**A green CI run**

![CI](docs/images/ci_green.png)

## What happens on `git push`

1. **CI** ([ci.yml](.github/workflows/ci.yml)): ruff, pytest, `helm lint`, kubeconform on the
   rendered manifests and the Argo CD Application, `terraform fmt -check` and `validate`.
2. **Release** ([release.yml](.github/workflows/release.yml)): build the image, **Trivy** scan
   (fails on CRITICAL), push `ghcr.io/hellosudharshan/model-api:<commit-sha>`, then write that tag
   into `charts/model-api/values-image.yaml` on the **`deploy` branch**. Only the built-in
   `GITHUB_TOKEN` is used.
3. **Argo CD** notices the new commit on `deploy` (it checks every 30 s), renders the Helm chart
   and applies it: a rolling update starts new pods with the new image; readiness probes decide
   when they get traffic.

Why a separate `deploy` branch? The CI bot never commits to `main`, so `main` only contains human
changes, and the deployed state is still fully described in Git (the GitOps "environment branch"
pattern).

## How this maps to AWS EKS / GCP GKE

| Here (local) | AWS | GCP |
|---|---|---|
| kind cluster | EKS | GKE |
| Terraform with the kind provider | Terraform with the AWS provider (`aws_eks_cluster`, or the EKS module) | Terraform with the Google provider (`google_container_cluster`) |
| ingress-nginx | AWS Load Balancer Controller (ALB Ingress) | GKE Ingress (Google Cloud Load Balancer) / Gateway API |
| ghcr.io | Amazon ECR | Artifact Registry |
| kube-prometheus-stack | Amazon Managed Prometheus + Amazon Managed Grafana | Google Cloud Managed Service for Prometheus + Cloud Monitoring |
| metrics-server + HPA | same (plus Cluster Autoscaler / Karpenter for nodes) | same (plus the GKE cluster autoscaler) |
| Argo CD | Argo CD on EKS | Argo CD on GKE (or Config Sync) |
| Generated local passwords | AWS Secrets Manager + External Secrets | Secret Manager + External Secrets |

## Design choices

- **Platform vs app:** Terraform owns the platform (cluster, ingress, monitoring, Argo CD);
  Argo CD owns the app. Changing the app never needs `terraform apply`.
- **Pinned everything:** Python packages, Terraform providers, Helm charts, tool versions, and
  the Trivy action pinned to a full commit SHA (tags can be moved, commits cannot).
- **Secure defaults:** non-root user (uid 10001), read-only root filesystem, all capabilities
  dropped, seccomp `RuntimeDefault`, a multi-stage image without the training-only packages.
- **Readiness vs liveness:** `/health` (model loaded) gates traffic; `/livez` (process alive)
  restarts a hung container.
- **Short scale-down window (60 s)** in dev so the load test shows the scale-down; prod values use
  300 s, 2-10 replicas and larger requests ([values-prod.yaml](charts/model-api/values-prod.yaml)).

## Limitations

- **ingress-nginx has been retired upstream.** It is still used here because it is the simplest
  local ingress; a new project should use the Gateway API (e.g. Envoy Gateway).
- **Single-node kind cluster:** the HPA adds pods, not nodes; at 5 pods every pod hit its CPU limit.
- **Verified on Linux (GitHub Actions), not on Windows.** The commands are plain `make`, `bash`,
  `terraform` and `kubectl`, but Windows itself was not tested. Port 80 must be free on the host.
- **Local passwords:** Grafana's is generated by Terraform (kept in local state), Argo CD's is the
  initial admin secret. Fine for a laptop, not for a shared cluster.
- The GitOps demo in CI points Argo CD at a temporary branch (then deletes it) instead of a
  human pushing to `deploy`; the mechanism is the same.

## Next steps

- **Secrets management:** Sealed Secrets or External Secrets Operator.
- **Progressive delivery:** canary releases with Argo Rollouts, using the Prometheus metrics as the
  success check.
- **Autoscaling on load, not CPU:** KEDA on requests per second; Karpenter / cluster autoscaler
  for nodes; GPU node pools for bigger models.
- **Supply chain:** sign images with cosign and verify them with a policy controller; SBOMs.
- **Gateway API** instead of ingress-nginx.

## License

[MIT](LICENSE). Model data: [NYC TLC trip records](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page) (public).
