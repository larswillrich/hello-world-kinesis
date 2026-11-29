"""Sends a small test record to an AWS Kinesis data stream at a fixed interval.

Configuration is read from environment variables (see README.md):

    AWS_REGION             Region of the stream            (default: eu-west-1)
    KINESIS_STREAM_NAME    Name of the Kinesis stream      (default: terraform-kinesis-test)
    SEND_INTERVAL_SECONDS  Pause between two records        (default: 5)
    RECORD_COUNT           Number of records to send        (default: 1000)

AWS credentials are resolved by boto3 in the usual way (task role on ECS,
environment variables or ~/.aws elsewhere). No credentials live in this file.
"""

import json
import logging
import os
import sys
import time

import boto3
from botocore.exceptions import BotoCoreError, ClientError

log = logging.getLogger("producer")


def env_number(name: str, default: float, cast=float) -> float:
    """Read a numeric setting from the environment, falling back to a default."""
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return cast(default)
    try:
        value = cast(raw)
    except ValueError:
        raise SystemExit(f"Environment variable {name} must be a number, got {raw!r}")
    if value < 0:
        raise SystemExit(f"Environment variable {name} must not be negative, got {raw!r}")
    return value


def build_payload() -> dict:
    return {"message": "hello world", "name": "Lars"}


def main() -> int:
    logging.basicConfig(
        level=os.environ.get("LOG_LEVEL", "INFO").upper(),
        format="%(asctime)s %(levelname)s %(message)s",
        stream=sys.stdout,
    )

    region = os.environ.get("AWS_REGION", "eu-west-1")
    stream_name = os.environ.get("KINESIS_STREAM_NAME", "terraform-kinesis-test")
    interval = env_number("SEND_INTERVAL_SECONDS", 5.0, float)
    count = int(env_number("RECORD_COUNT", 1000, int))

    kinesis_client = boto3.client("kinesis", region_name=region)
    log.info("Sending %d records to stream %s in %s every %ss", count, stream_name, region, interval)

    failures = 0
    for i in range(1, count + 1):
        time.sleep(interval)
        try:
            kinesis_client.put_record(
                StreamName=stream_name,
                Data=json.dumps(build_payload()),
                PartitionKey="thing_id",
            )
            log.info("Record %d/%d sent", i, count)
        except (BotoCoreError, ClientError):
            # Keep the producer running; a transient AWS error should not stop the loop.
            failures += 1
            log.exception("Failed to send record %d/%d", i, count)

    if failures:
        log.error("Finished with %d failed record(s)", failures)
        return 1
    log.info("Finished, all %d records sent", count)
    return 0


if __name__ == "__main__":
    sys.exit(main())
