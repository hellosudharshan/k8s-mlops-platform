variable "cluster_name" {
  description = "Name of the kind cluster"
  type        = string
  default     = "mlops"
}

variable "chart_versions" {
  description = "Pinned Helm chart versions"
  type        = map(string)
  default = {
    ingress_nginx         = "4.15.1"
    metrics_server        = "3.14.0"
    kube_prometheus_stack = "94.7.1"
    argo_cd               = "10.20.7"
  }
}
