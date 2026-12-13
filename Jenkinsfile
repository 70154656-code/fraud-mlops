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
                    set -e
                    kubectl run jenkins-smoke-${BUILD_NUMBER} --rm -i --restart=Never \
                      --image=curlimages/curl:8.11.1 -n "${K8S_NAMESPACE}" -- \
                      curl -sf http://fraud-detection-svc:8000/health

                    kubectl run jenkins-predict-${BUILD_NUMBER} --rm -i --restart=Never \
                      --image=curlimages/curl:8.11.1 -n "${K8S_NAMESPACE}" -- sh -c '
                        set -e
                        curl -fsS -X POST http://fraud-detection-svc:8000/predict -H "Content-Type: application/json" \
                          -d "{\\"amount\\": 24.09, \\"transaction_hour\\": 9, \\"merchant_risk_score\\": 0.20, \\"distance_from_home_km\\": 1.79, \\"tx_count_last_1h\\": 1, \\"avg_tx_amount_30d\\": 80.32, \\"is_foreign_ip\\": 0, \\"is_card_present\\": 1}"
                        echo ""
                        curl -fsS -X POST http://fraud-detection-svc:8000/predict -H "Content-Type: application/json" \
                          -d "{\\"amount\\": 85.0, \\"transaction_hour\\": 15, \\"merchant_risk_score\\": 0.55, \\"distance_from_home_km\\": 18.0, \\"tx_count_last_1h\\": 3, \\"avg_tx_amount_30d\\": 55.0, \\"is_foreign_ip\\": 0, \\"is_card_present\\": 1}"
                        echo ""
                        curl -fsS -X POST http://fraud-detection-svc:8000/predict -H "Content-Type: application/json" \
                          -d "{\\"amount\\": 950.0, \\"transaction_hour\\": 2, \\"merchant_risk_score\\": 0.92, \\"distance_from_home_km\\": 420.0, \\"tx_count_last_1h\\": 6, \\"avg_tx_amount_30d\\": 40.0, \\"is_foreign_ip\\": 1, \\"is_card_present\\": 0}"
                        echo ""
                        curl -fsS http://fraud-detection-svc:8000/metrics | grep "^fraud_predictions_total"
                      '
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
