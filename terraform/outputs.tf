output "cluster_name" {
  value = kind_cluster.this.name
}

output "kubeconfig_path" {
  description = "kubeconfig written by kind (kubectl uses it as the current context)"
  value       = kind_cluster.this.kubeconfig_path
}

output "grafana_admin_password" {
  description = "Generated locally; shown by `make dashboards`"
  value       = random_password.grafana.result
  sensitive   = true
}
