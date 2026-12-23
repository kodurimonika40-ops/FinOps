"""Copies each uploaded CSV to S3 and its rows to DynamoDB."""
import os
import uuid
from decimal import Decimal

import boto3

REGION = os.environ.get("AWS_REGION", "ap-south-1")
BUCKET = os.environ.get("S3_BUCKET")
TABLE = os.environ.get("DYNAMODB_TABLE")


def save_upload(user_id, csv_bytes, rows):
    if not BUCKET or not TABLE:
        raise RuntimeError("Set S3_BUCKET and DYNAMODB_TABLE first.")

    upload_id = uuid.uuid4().hex
    s3 = boto3.client("s3", region_name=REGION)
    s3.put_object(Bucket=BUCKET, Key=f"uploads/{user_id}/{upload_id}.csv", Body=csv_bytes)

    table = boto3.resource("dynamodb", region_name=REGION).Table(TABLE)
    # Read the table's own key names, so any partition/sort key works.
    types = {a["AttributeName"]: a["AttributeType"] for a in table.attribute_definitions}
    keys = [k["AttributeName"] for k in table.key_schema]

    with table.batch_writer() as batch:
        for date, service, region, tag, cost, utilization in rows:
            item = {
                "user_id": str(user_id), "upload_id": upload_id,
                "date": date, "service": service, "region": region, "tag": tag,
                "cost": Decimal(str(cost)), "utilization": Decimal(str(utilization)),
            }
            for position, name in enumerate(keys):
                # With a sort key, group by user; otherwise every row needs a unique key.
                unique = uuid.uuid4().int % 10**18
                if len(keys) == 2 and position == 0:
                    unique = int(user_id)
                item[name] = unique if types[name] == "N" else str(unique)
            batch.put_item(Item=item)
