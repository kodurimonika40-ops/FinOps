"""Uploads simulated (Faker) billing data to the FinOps app every 30 seconds."""
import csv, io, random, time

import requests
from faker import Faker

URL = "http://3.110.165.71:5000"  # update if the EC2 public IP changes
fake, rows = Faker(), []

s = requests.Session()
s.post(f"{URL}/login", data={"email": "admin@example.com", "password": "admin123"})

while True:
    for _ in range(5):
        rows.append([
            fake.date_between("-6M", "today"),
            random.choice(["EC2", "S3", "RDS", "Lambda"]),
            random.choice(["ap-south-1", "us-east-1", "ap-southeast-1"]),
            random.choice(["dev", "test", "prod"]),
            random.randint(500, 9000),
            random.randint(5, 95),
        ])
    rows = rows[-40:]  # keeps uploads small

    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["date", "service", "region", "tag", "cost", "utilization"])
    w.writerows(rows)

    r = s.post(f"{URL}/upload", files={"file": ("live.csv", out.getvalue())})
    print("uploaded", len(rows), "rows, status", r.status_code)
    time.sleep(30)
