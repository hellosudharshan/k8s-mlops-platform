# Local Kubernetes MLOps platform. Needs Docker, terraform, kubectl, helm (and k6 for make load).
# Works in Git Bash on Windows.
TF := terraform -chdir=terraform

.PHONY: up deploy load dashboards test down

up:             ## create the kind cluster + ingress, metrics-server, Prometheus/Grafana, Argo CD
	$(TF) init -input=false
	$(TF) apply -auto-approve -input=false

deploy:         ## hand the model API to Argo CD (it syncs the chart from Git)
	kubectl apply -f argocd/application.yaml

load:           ## k6 load test; watches the HPA and writes docs/load-test.md
	bash scripts/load-test.sh

dashboards:     ## URLs and local logins
	@echo "Model API : http://localhost/docs"
	@echo "Grafana   : http://grafana.localhost   user: admin  password: $$($(TF) output -raw grafana_admin_password)"
	@echo "Argo CD   : http://argocd.localhost    user: admin  password: $$(kubectl -n argocd get secret argocd-initial-admin-secret -o jsonpath='{.data.password}' | base64 -d)"
	@echo "Prometheus: kubectl -n monitoring port-forward svc/kube-prometheus-stack-prometheus 9090"

test:
	python -m pytest -q

down:           ## delete the cluster and everything in it
	$(TF) destroy -auto-approve -input=false
