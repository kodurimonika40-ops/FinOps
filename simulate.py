"""Simulated usage of 5 AWS services, priced at Mumbai on-demand rates (USD)."""
import csv, io, random, time
from datetime import date

import requests

URL = "http://127.0.0.1:5000"  # run on the same server as the app
INR = 92.4

# monthly cost in USD for a usage level u (0-100 %)
SERVICES = {
    "EC2 t3.micro": lambda u: 0.0112 * 730,          # billed per running hour
    "RDS db.t3.micro": lambda u: 0.025 * 730,        # billed per running hour
    "S3 Standard": lambda u: u * 0.025,              # 100% = 100 GB
    "DynamoDB": lambda u: u / 100 * 10 * 0.71,       # 100% = 10M writes
    "Lambda": lambda u: u / 100 * 5 * (0.20 + 25000 * 0.0000166667),  # 100% = 5M calls, 128 MB, 200 ms
}
use = {name: random.uniform(20, 70) for name in SERVICES}

s = requests.Session()
s.post(f"{URL}/login", data={"email": "admin@example.com", "password": "admin123"})

while True:
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["date", "service", "region", "tag", "cost", "utilization"])
    for name, cost in SERVICES.items():
        use[name] = min(95, max(5, use[name] + random.uniform(-8, 8)))
        w.writerow([date.today(), name, "ap-south-1", "simulated",
                    round(cost(use[name]) * INR, 2), round(use[name], 1)])
    r = s.post(f"{URL}/upload", files={"file": ("sim.csv", out.getvalue())})
    print("updated 5 services, status", r.status_code)
    time.sleep(30)
