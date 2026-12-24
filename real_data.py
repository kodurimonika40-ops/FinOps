"""Uploads live CloudWatch readings for one EC2, S3 and DynamoDB resource."""
import csv, io, time
from datetime import datetime, timedelta, timezone

import boto3
import requests

REGION = "ap-south-1"
INSTANCE_ID = "i-0e3a8b35ac068a72d"
BUCKET = "pranavi-finops-4821"
TABLE = "finops-billing"
URL = "http://127.0.0.1:5000"

# Mumbai on-demand list prices in USD, checked December 2026
USD_TO_INR = 92.4
EC2_USD_PER_HOUR = {"t3.micro": 0.0112, "t2.micro": 0.0124, "t3.small": 0.0224}
S3_USD_PER_GB_MONTH = 0.025
DDB_USD_PER_MILLION_WRITES = 0.71

# Ask the server which instance type it is (no extra IAM permission needed)
meta = "http://169.254.169.254/latest"
token = requests.put(f"{meta}/api/token", timeout=5,
                     headers={"X-aws-ec2-metadata-token-ttl-seconds": "60"}).text
INSTANCE_TYPE = requests.get(f"{meta}/meta-data/instance-type", timeout=5,
                             headers={"X-aws-ec2-metadata-token": token}).text
if INSTANCE_TYPE not in EC2_USD_PER_HOUR:
    raise SystemExit(f"Add the price for {INSTANCE_TYPE} to EC2_USD_PER_HOUR")

EC2_PER_HOUR = EC2_USD_PER_HOUR[INSTANCE_TYPE] * USD_TO_INR
S3_PER_GB_MONTH = S3_USD_PER_GB_MONTH * USD_TO_INR
DDB_PER_MILLION_WRITES = DDB_USD_PER_MILLION_WRITES * USD_TO_INR

cw = boto3.client("cloudwatch", region_name=REGION)


def read(namespace, metric, dims, stat, hours, period):
    now = datetime.now(timezone.utc)
    points = cw.get_metric_statistics(
        Namespace=namespace, MetricName=metric,
        Dimensions=[{"Name": k, "Value": v} for k, v in dims.items()],
        StartTime=now - timedelta(hours=hours), EndTime=now,
        Period=period, Statistics=[stat])["Datapoints"]
    return max(points, key=lambda p: p["Timestamp"])[stat] if points else 0


while True:
    cpu = read("AWS/EC2", "CPUUtilization", {"InstanceId": INSTANCE_ID}, "Average", 1, 300)
    gb = read("AWS/S3", "BucketSizeBytes",
              {"BucketName": BUCKET, "StorageType": "StandardStorage"},
              "Average", 72, 86400) / 1024**3
    writes = read("AWS/DynamoDB", "ConsumedWriteCapacityUnits",
                  {"TableName": TABLE}, "Sum", 1, 3600)

    # cost = estimated monthly cost at current usage
    rows = [
        (f"EC2 {INSTANCE_TYPE}", EC2_PER_HOUR * 730, cpu),
        ("S3", gb * S3_PER_GB_MONTH, min(gb / 5 * 100, 100)),        # % of 5 GB
        ("DynamoDB", writes * 730 / 1e6 * DDB_PER_MILLION_WRITES,
         min(writes / 3600 / 25 * 100, 100)),                         # % of 25 writes/sec
    ]

    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["date", "service", "region", "tag", "cost", "utilization"])
    for service, cost, use in rows:
        w.writerow([datetime.now().date(), service, REGION, "finops",
                    f"{cost:.4f}", f"{use:.4f}"])

    s = requests.Session()
    s.post(f"{URL}/login", data={"email": "admin@example.com", "password": "admin123"})
    r = s.post(f"{URL}/upload", files={"file": ("real.csv", out.getvalue())})
    print("cpu", round(cpu, 2), "s3 GB", round(gb, 6), "writes", writes, "status", r.status_code)
    time.sleep(300)
