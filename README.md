# FinOps Cloud Spend Intelligence

Flask dashboard with a live AWS pricing calculator and a sample billing overview.

## Run
1. `pip install -r requirements.txt`
2. `aws configure` (use a read-only user with `iam_policy.json`)
3. `python app.py`, then open http://127.0.0.1:5000

Demo login: admin@example.com / admin123

Live data covers ap-south-1 and us-east-1 (set `FINOPS_REGIONS` to change).
Costs are estimates, not your AWS bill.
