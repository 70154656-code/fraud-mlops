#!/usr/bin/env bash
set -euo pipefail

cd /home/raja_ehtasham/fraud-mlops
msg="${1:-Update fraud model artifact and dataset from latest run}"

git add artifacts/fraud_rf_model.joblib data/transactions.csv

if git diff --cached --quiet; then
  echo "No changes to artifacts/fraud_rf_model.joblib or data/transactions.csv; skipping commit."
else
  git commit -m "$msg"
  git push origin main
fi

git status -s
