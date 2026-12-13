pipeline {
    agent any

    environment {
        PROJECT_DIR   = "/home/raja_ehtasham/fraud-mlops"
        IMAGE_NAME    = "fraud-detection-api:latest"
        K8S_NAMESPACE = "fraud-detection"
        MINIKUBE_HOME = "/home/raja_ehtasham"
        KUBECONFIG    = "/home/raja_ehtasham/.kube/config"
    }

    stages {
        stage('Checkout & Verify Workspace') {
            steps {
                sh """
                    cd "${PROJECT_DIR}"
                    test -f src/train.py
                    test -f api/main.py
                    test -f Dockerfile
                    test -f terraform/main.tf
                """
            }
        }

        stage('Train Model & Log to MLflow') {
            steps {
                sh """
                    cd "${PROJECT_DIR}"
                    .venv/bin/python3 src/train.py
                    test -f artifacts/fraud_rf_model.joblib
                    test -f mlflow.db
                """
            }
        }

        stage('Build Docker Image & Load to Minikube') {
            steps {
                sh """
                    cd "${PROJECT_DIR}"
                    docker build -t "${IMAGE_NAME}" .
                    minikube image load "${IMAGE_NAME}"
                """
            }
        }

        stage('Terraform Plan & Apply') {
            steps {
                sh """
                    cd "${PROJECT_DIR}/terraform"
                    terraform init -input=false
                    terraform validate
                    terraform apply -auto-approve -input=false
                    kubectl rollout restart deployment/fraud-detection-rs -n "${K8S_NAMESPACE}"
                kubectl rollout status deployment/fraud-detection-rs -n "${K8S_NAMESPACE}" --timeout=120s
                """
            }
        }

        stage('Cluster Smoke Test') {
            steps {
                sh """
                    kubectl run jenkins-smoke-${BUILD_NUMBER} --rm -i --restart=Never \
                      --image=curlimages/curl:8.11.1 -n "${K8S_NAMESPACE}" -- \
                      curl -sf http://fraud-detection-svc:8000/health
                """
            }
        }
    }

    post {
        success {
            echo "Pipeline succeeded: fraud-detection-api deployed and verified on Kubernetes."
        }
        failure {
            echo "Pipeline failed: inspect stage logs above."
        }
    }
}
