# 1. The cluster: one kind node (a Docker container). Host ports 80/443 are mapped
#    into the node, so the ingress controller is reachable at http://localhost.
resource "kind_cluster" "this" {
  name           = var.cluster_name
  wait_for_ready = true

  kind_config {
    kind        = "Cluster"
    api_version = "kind.x-k8s.io/v1alpha4"

    node {
      role = "control-plane"

      extra_port_mappings {
        container_port = 80
        host_port      = 80
      }
      extra_port_mappings {
        container_port = 443
        host_port      = 443
      }
    }
  }
}

# 2. Namespaces for the platform pieces
resource "kubernetes_namespace_v1" "ingress" {
  metadata {
    name = "ingress-nginx"
  }
}

resource "kubernetes_namespace_v1" "monitoring" {
  metadata {
    name = "monitoring"
  }
}

resource "kubernetes_namespace_v1" "argocd" {
  metadata {
    name = "argocd"
  }
}

# 3. Ingress controller (listens on the node's ports 80/443)
resource "helm_release" "ingress_nginx" {
  name       = "ingress-nginx"
  repository = "https://kubernetes.github.io/ingress-nginx"
  chart      = "ingress-nginx"
  version    = var.chart_versions.ingress_nginx
  namespace  = kubernetes_namespace_v1.ingress.metadata[0].name
  wait       = true
  timeout    = 600

  values = [file("${path.module}/values/ingress-nginx.yaml")]
}

# 4. metrics-server: CPU/memory usage, needed by the HorizontalPodAutoscaler
resource "helm_release" "metrics_server" {
  name       = "metrics-server"
  repository = "https://kubernetes-sigs.github.io/metrics-server"
  chart      = "metrics-server"
  version    = var.chart_versions.metrics_server
  namespace  = "kube-system"
  wait       = true

  values = [file("${path.module}/values/metrics-server.yaml")]
}

# 5. Prometheus + Grafana (+ the ServiceMonitor / PrometheusRule CRDs)
resource "random_password" "grafana" {
  length  = 20
  special = false
}

resource "helm_release" "kube_prometheus_stack" {
  name       = "kube-prometheus-stack"
  repository = "https://prometheus-community.github.io/helm-charts"
  chart      = "kube-prometheus-stack"
  version    = var.chart_versions.kube_prometheus_stack
  namespace  = kubernetes_namespace_v1.monitoring.metadata[0].name
  wait       = true
  timeout    = 900

  values = [file("${path.module}/values/kube-prometheus-stack.yaml")]

  set_sensitive = [{
    name  = "grafana.adminPassword"
    value = random_password.grafana.result
  }]

  depends_on = [helm_release.ingress_nginx]
}

# 6. Argo CD: pulls the model API chart from Git and keeps the cluster in sync
resource "helm_release" "argo_cd" {
  name       = "argo-cd"
  repository = "https://argoproj.github.io/argo-helm"
  chart      = "argo-cd"
  version    = var.chart_versions.argo_cd
  namespace  = kubernetes_namespace_v1.argocd.metadata[0].name
  wait       = true
  timeout    = 600

  values = [file("${path.module}/values/argo-cd.yaml")]

  depends_on = [helm_release.ingress_nginx]
}
