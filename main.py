"""Sends small test records to an AWS Kinesis data stream at a fixed interval.

Settings are read in this order (first match wins):

    1. command line options (see ``--help``)
    2. environment variables (see README.md)
    3. built-in defaults

    Option             Environment variable     Default
    --region           AWS_REGION               eu-west-1
    --stream           KINESIS_STREAM_NAME      terraform-kinesis-test
    --interval         SEND_INTERVAL_SECONDS    5
    --count            RECORD_COUNT             1000
    --partition-key    -                        thing_id
    --log-level        LOG_LEVEL                INFO

``--dry-run`` prints the records as JSON to stdout and does not contact AWS.

AWS credentials are resolved by boto3 in the usual way (task role on ECS,
environment variables or ~/.aws elsewhere). No credentials live in this file.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable, Mapping, Sequence

DEFAULT_REGION = "eu-west-1"
DEFAULT_STREAM_NAME = "terraform-kinesis-test"
DEFAULT_INTERVAL = 5.0
DEFAULT_COUNT = 1000
DEFAULT_PARTITION_KEY = "thing_id"
DEFAULT_LOG_LEVEL = "INFO"
LOG_LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR")

EXIT_OK = 0
EXIT_SEND_FAILURES = 1
EXIT_BAD_CONFIG = 2

log = logging.getLogger("producer")


class ConfigError(ValueError):
    """A setting has an invalid value."""


@dataclass(frozen=True)
class Settings:
    region: str = DEFAULT_REGION
    stream_name: str = DEFAULT_STREAM_NAME
    interval: float = DEFAULT_INTERVAL
    count: int = DEFAULT_COUNT
    partition_key: str = DEFAULT_PARTITION_KEY
    log_level: str = DEFAULT_LOG_LEVEL
    dry_run: bool = False


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Send test records to an AWS Kinesis data stream.",
        epilog="Settings not given here are read from environment variables, then defaults.",
    )
    parser.add_argument("--region", help="AWS region of the stream (env: AWS_REGION)")
    parser.add_argument("--stream", help="name of the Kinesis stream (env: KINESIS_STREAM_NAME)")
    parser.add_argument("--interval", help="seconds to wait before each record (env: SEND_INTERVAL_SECONDS)")
    parser.add_argument("--count", help="number of records to send (env: RECORD_COUNT)")
    parser.add_argument("--partition-key", help=f"partition key for every record (default: {DEFAULT_PARTITION_KEY})")
    parser.add_argument("--log-level", choices=LOG_LEVELS, help="logging level (env: LOG_LEVEL)")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="print the records as JSON instead of sending them to AWS",
    )
    return parser


def _pick(cli_value: str | None, environ: Mapping[str, str], env_name: str, default: str) -> str:
    """Return the command line value, else the environment value, else the default."""
    if cli_value is not None:
        return cli_value
    raw = environ.get(env_name)
    if raw is None or raw.strip() == "":
        return default
    return raw


def _parse_non_negative(raw: str, cast: Callable[[str], Any], name: str) -> Any:
    try:
        value = cast(raw)
    except ValueError:
        raise ConfigError(f"{name} must be a number, got {raw!r}") from None
    if value < 0:
        raise ConfigError(f"{name} must not be negative, got {raw!r}")
    return value


def load_settings(argv: Sequence[str] | None = None, environ: Mapping[str, str] | None = None) -> Settings:
    """Combine command line options, environment variables and defaults into Settings.

    Raises ConfigError for values that cannot be used. ``--help`` and unknown
    options are handled by argparse and exit the process.
    """
    env = os.environ if environ is None else environ
    args = build_parser().parse_args(argv)

    stream_name = _pick(args.stream, env, "KINESIS_STREAM_NAME", DEFAULT_STREAM_NAME).strip()
    if not stream_name:
        raise ConfigError("stream name must not be empty")

    log_level = _pick(args.log_level, env, "LOG_LEVEL", DEFAULT_LOG_LEVEL).strip().upper()
    if log_level not in LOG_LEVELS:
        raise ConfigError(f"log level must be one of {', '.join(LOG_LEVELS)}, got {log_level!r}")

    partition_key = args.partition_key or DEFAULT_PARTITION_KEY

    return Settings(
        region=_pick(args.region, env, "AWS_REGION", DEFAULT_REGION).strip(),
        stream_name=stream_name,
        interval=_parse_non_negative(
            _pick(args.interval, env, "SEND_INTERVAL_SECONDS", str(DEFAULT_INTERVAL)),
            float,
            "SEND_INTERVAL_SECONDS",
        ),
        count=_parse_non_negative(
            _pick(args.count, env, "RECORD_COUNT", str(DEFAULT_COUNT)),
            int,
            "RECORD_COUNT",
        ),
        partition_key=partition_key,
        log_level=log_level,
        dry_run=args.dry_run,
    )


def build_payload(sequence: int, now: datetime | None = None) -> dict:
    """Return the JSON document sent as the body of one record."""
    sent_at = (now or datetime.now(timezone.utc)).isoformat()
    return {
        "message": "hello world",
        "name": "Lars",
        "sequence": sequence,
        "sent_at": sent_at,
    }


def create_client(region: str):
    # Imported here so that the unit tests and --dry-run work without the AWS SDK.
    import boto3

    return boto3.client("kinesis", region_name=region)


def send_records(client, settings: Settings, sleep: Callable[[float], None] = time.sleep) -> int:
    """Send ``settings.count`` records and return how many could not be sent.

    A failing record is logged and the loop continues, so a transient AWS error
    does not stop the producer. Any exception from the client (AWS API errors,
    network problems, missing credentials) counts as a failed record.
    """
    failures = 0
    for sequence in range(1, settings.count + 1):
        sleep(settings.interval)
        try:
            client.put_record(
                StreamName=settings.stream_name,
                Data=json.dumps(build_payload(sequence)),
                PartitionKey=settings.partition_key,
            )
            log.info("Record %d/%d sent", sequence, settings.count)
        except Exception:
            failures += 1
            log.exception("Failed to send record %d/%d", sequence, settings.count)
    return failures


def print_dry_run(settings: Settings) -> int:
    for sequence in range(1, settings.count + 1):
        print(json.dumps(build_payload(sequence)))
    return EXIT_OK


def main(
    argv: Sequence[str] | None = None,
    environ: Mapping[str, str] | None = None,
    client_factory: Callable[[str], Any] = create_client,
    sleep: Callable[[float], None] = time.sleep,
) -> int:
    try:
        settings = load_settings(argv, environ)
    except ConfigError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_BAD_CONFIG

    logging.basicConfig(
        level=settings.log_level,
        format="%(asctime)s %(levelname)s %(message)s",
        stream=sys.stdout,
    )

    if settings.dry_run:
        return print_dry_run(settings)

    client = client_factory(settings.region)
    log.info(
        "Sending %d records to stream %s in %s every %ss",
        settings.count,
        settings.stream_name,
        settings.region,
        settings.interval,
    )
    failures = send_records(client, settings, sleep)

    if failures:
        log.error("Finished with %d failed record(s)", failures)
        return EXIT_SEND_FAILURES
    log.info("Finished, all %d records sent", settings.count)
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
