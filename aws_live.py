"""Read-only AWS data. Credentials come from `aws configure`, never from this code."""
import json, os
from datetime import datetime, timedelta, timezone
from functools import lru_cache

import boto3
from botocore.exceptions import BotoCoreError, ClientError

REGIONS = os.environ.get("FINOPS_REGIONS", "ap-south-1,us-east-1").split(",")
# List prices (USD) for usage-billed services; verify on the AWS pricing pages.
DDB_PER_MILLION_WRITES = {"ap-south-1": 0.71, "us-east-1": 0.625}
LAMBDA_PER_MILLION, LAMBDA_PER_GB_SECOND = 0.20, 0.0000166667


@lru_cache(maxsize=256)
def price(code, **filters):
    """First on-demand unit price from the AWS Price List API, or None."""
    client = boto3.client("pricing", region_name="us-east-1")
    found = client.get_products(ServiceCode=code, Filters=[
        {"Type": "TERM_MATCH", "Field": k, "Value": v} for k, v in filters.items()])
    for raw in found["PriceList"]:
        for term in json.loads(raw)["terms"].get("OnDemand", {}).values():
            for dim in term["priceDimensions"].values():
                usd = float(dim["pricePerUnit"].get("USD", 0))
                if usd > 0 and dim.get("beginRange", "0") == "0":
                    return usd
    return None


def metric(cw, namespace, name, dims, stat, hours, period):
    """CloudWatch datapoints for the last `hours`, as a list of numbers."""
    end = datetime.now(timezone.utc)
    points = cw.get_metric_statistics(
        Namespace=namespace, MetricName=name, Statistics=[stat], Period=period,
        Dimensions=[{"Name": k, "Value": v} for k, v in dims.items()],
        StartTime=end - timedelta(hours=hours), EndTime=end)["Datapoints"]
    return [p[stat] for p in sorted(points, key=lambda p: p["Timestamp"])]


def row(service, kind, name, region, usd, use=None):
    return dict(service=service, type=kind, name=name, region=region, usd=usd, use=use)


def pages(client, operation, key):
    for page in client.get_paginator(operation).paginate():
        yield from page[key]


def ec2(region, cw):
    client = boto3.client("ec2", region_name=region)
    for res in pages(client, "describe_instances", "Reservations"):
        for i in res["Instances"]:
            if i["State"]["Name"] != "running":
                continue
            os_name = "Windows" if "Windows" in i.get("PlatformDetails", "") else "Linux"
            hourly = price("AmazonEC2", regionCode=region, instanceType=i["InstanceType"],
                           operatingSystem=os_name, tenancy="Shared",
                           preInstalledSw="NA", capacitystatus="Used")
            cpu = metric(cw, "AWS/EC2", "CPUUtilization", {"InstanceId": i["InstanceId"]}, "Average", 1, 300)
            name = next((t["Value"] for t in i.get("Tags", []) if t["Key"] == "Name"), i["InstanceId"])
            yield row("EC2", i["InstanceType"], name, region,
                      hourly * 730 if hourly else None, cpu[-1] if cpu else None)


def rds(region, cw):
    engines = {"mysql": "MySQL", "postgres": "PostgreSQL", "mariadb": "MariaDB"}
    client = boto3.client("rds", region_name=region)
    for db in pages(client, "describe_db_instances", "DBInstances"):
        engine = engines.get(db["Engine"])
        hourly = engine and price("AmazonRDS", regionCode=region, instanceType=db["DBInstanceClass"],
                                  databaseEngine=engine,
                                  deploymentOption="Multi-AZ" if db["MultiAZ"] else "Single-AZ")
        cpu = metric(cw, "AWS/RDS", "CPUUtilization", {"DBInstanceIdentifier": db["DBInstanceIdentifier"]}, "Average", 1, 300)
        yield row("RDS", db["DBInstanceClass"], db["DBInstanceIdentifier"], region,
                  hourly * 730 if hourly else None, cpu[-1] if cpu else None)


def s3(region, cw):
    client = boto3.client("s3", region_name=region)
    for bucket in client.list_buckets()["Buckets"]:
        where = client.get_bucket_location(Bucket=bucket["Name"])["LocationConstraint"] or "us-east-1"
        if where != region:
            continue
        size = metric(cw, "AWS/S3", "BucketSizeBytes",
                      {"BucketName": bucket["Name"], "StorageType": "StandardStorage"}, "Average", 72, 86400)
        gb = size[-1] / 1024 ** 3 if size else 0
        per_gb = price("AmazonS3", regionCode=region, volumeType="Standard")
        yield row("S3", f"{gb:.2f} GB", bucket["Name"], region, gb * per_gb if per_gb else None)


def dynamodb(region, cw):
    client = boto3.client("dynamodb", region_name=region)
    for table in pages(client, "list_tables", "TableNames"):
        info = client.describe_table(TableName=table)["Table"]
        used = sum(metric(cw, "AWS/DynamoDB", "ConsumedWriteCapacityUnits", {"TableName": table}, "Sum", 24, 3600))
        provisioned = info.get("ProvisionedThroughput", {}).get("WriteCapacityUnits", 0)
        on_demand = info.get("BillingModeSummary", {}).get("BillingMode") == "PAY_PER_REQUEST"
        rate = DDB_PER_MILLION_WRITES.get(region)
        usd = used * 30 / 1e6 * rate if on_demand and rate else None
        use = min(100, used / (provisioned * 86400) * 100) if provisioned else None
        yield row("DynamoDB", "On-demand (writes)" if on_demand else "Provisioned", table, region, usd, use)


def lambdas(region, cw):
    client = boto3.client("lambda", region_name=region)
    for fn in pages(client, "list_functions", "Functions"):
        dims = {"FunctionName": fn["FunctionName"]}
        calls = sum(metric(cw, "AWS/Lambda", "Invocations", dims, "Sum", 720, 86400))
        ms = sum(metric(cw, "AWS/Lambda", "Duration", dims, "Sum", 720, 86400))
        usd = calls / 1e6 * LAMBDA_PER_MILLION + ms / 1000 * fn["MemorySize"] / 1024 * LAMBDA_PER_GB_SECOND
        yield row("Lambda", f"{fn['MemorySize']} MB", fn["FunctionName"], region, usd)


def get_live():
    resources, errors = [], []
    for region in REGIONS:
        for collect in (ec2, rds, s3, dynamodb, lambdas):
            try:
                cw = boto3.client("cloudwatch", region_name=region)
                resources.extend(collect(region, cw))
            except (BotoCoreError, ClientError) as exc:
                errors.append(f"{collect.__name__} ({region}): {exc}")
    return {"resources": resources, "errors": errors,
            "updated": datetime.now(timezone.utc).isoformat()}
