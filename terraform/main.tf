terraform {
  required_version = ">= 1.5.0"
  required_providers {
    kubernetes = {
      source  = "hashicorp/kubernetes"
      version = "~> 2.32"
    }
  }
}

variable "kubeconfig_path" {
  type        = string
  default     = "/home/raja_ehtasham/.kube/config"
  description = "Path to kubeconfig file"
}

variable "namespace" {
  type        = string
  default     = "fraud-detection"
  description = "Kubernetes namespace for the fraud detection system"
}

variable "replicas" {
  type        = number
  default     = 2
  description = "Number of ReplicaSet pods for high availability"
}

provider "kubernetes" {
  config_path = var.kubeconfig_path
}

resource "kubernetes_namespace" "fraud" {
  metadata {
    name = var.namespace
    labels = {
      app     = "fraud-detection-api"
      managed = "terraform"
    }
  }
}

resource "kubernetes_replica_set" "fraud_replicaset" {
metadata {
name      = "fraud-detection-rs"
namespace = kubernetes_namespace.fraud.metadata[0].name
labels = {
  app = "fraud-detection-api"
}
}

spec {
replicas = var.replicas

selector {
  match_labels = {
    app = "fraud-detection-api"
  }
}

template {
  metadata {
    labels = {
      app = "fraud-detection-api"
    }
    annotations = {
      "prometheus.io/scrape" = "true"
      "prometheus.io/path"   = "/metrics"
      "prometheus.io/port"   = "8000"
    }
  }

  spec {
    container {
      name              = "fraud-api"
      image             = "fraud-detection-api:latest"
      image_pull_policy = "IfNotPresent"

      port {
        container_port = 8000
        name           = "http"
      }

      env {
        name  = "MODEL_PATH"
        value = "/app/artifacts/fraud_rf_model.joblib"
      }

      readiness_probe {
        http_get {
          path = "/health"
          port = 8000
        }
        initial_delay_seconds = 5
        period_seconds        = 10
      }

      liveness_probe {
        http_get {
          path = "/health"
          port = 8000
        }
        initial_delay_seconds = 15
        period_seconds        = 15
      }

      resources {
        requests = {
          cpu    = "250m"
          memory = "256Mi"
        }
        limits = {
          cpu    = "1000m"
          memory = "1Gi"
        }
      }
    }
  }
}
}
}

resource "kubernetes_service" "fraud_svc" {
  metadata {
    name      = "fraud-detection-svc"
    namespace = kubernetes_namespace.fraud.metadata[0].name
    labels = {
      app = "fraud-detection-api"
    }
  }

  spec {
    type = "NodePort"
    selector = {
      app = "fraud-detection-api"
    }

    port {
      name        = "http"
      port        = 8000
      target_port = 8000
      node_port   = 30080
    }
  }
}

output "namespace" {
  value = kubernetes_namespace.fraud.metadata[0].name
}

output "service_nodeport" {
  value = kubernetes_service.fraud_svc.spec[0].port[0].node_port
}
