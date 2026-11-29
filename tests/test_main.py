"""Unit tests for the producer. They need no AWS account and no boto3.

Run from the repository root with:  python -m unittest -v
"""

import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timezone
from unittest import mock

import main


class FakeKinesis:
    """Records put_record calls and fails on the given (1-based) call numbers."""

    def __init__(self, fail_on=()):
        self.calls = []
        self.fail_on = set(fail_on)

    def put_record(self, **kwargs):
        self.calls.append(kwargs)
        if len(self.calls) in self.fail_on:
            raise RuntimeError("simulated AWS error")
        return {"SequenceNumber": str(len(self.calls))}


class LoadSettingsTests(unittest.TestCase):
    def test_defaults_when_nothing_is_set(self):
        self.assertEqual(main.load_settings([], {}), main.Settings())

    def test_environment_overrides_defaults(self):
        env = {
            "AWS_REGION": "us-east-1",
            "KINESIS_STREAM_NAME": "my-stream",
            "SEND_INTERVAL_SECONDS": "0",
            "RECORD_COUNT": "3",
            "LOG_LEVEL": "debug",
        }
        settings = main.load_settings([], env)
        self.assertEqual(settings.region, "us-east-1")
        self.assertEqual(settings.stream_name, "my-stream")
        self.assertEqual(settings.interval, 0.0)
        self.assertEqual(settings.count, 3)
        self.assertEqual(settings.log_level, "DEBUG")

    def test_command_line_overrides_environment(self):
        settings = main.load_settings(["--count", "2", "--region", "eu-central-1"], {"RECORD_COUNT": "9"})
        self.assertEqual(settings.count, 2)
        self.assertEqual(settings.region, "eu-central-1")

    def test_blank_environment_value_falls_back_to_default(self):
        settings = main.load_settings([], {"AWS_REGION": "   ", "RECORD_COUNT": ""})
        self.assertEqual(settings.region, main.DEFAULT_REGION)
        self.assertEqual(settings.count, main.DEFAULT_COUNT)

    def test_dry_run_flag(self):
        self.assertTrue(main.load_settings(["--dry-run"], {}).dry_run)
        self.assertFalse(main.load_settings([], {}).dry_run)

    def test_non_numeric_interval_is_rejected(self):
        with self.assertRaises(main.ConfigError):
            main.load_settings([], {"SEND_INTERVAL_SECONDS": "abc"})

    def test_negative_count_is_rejected(self):
        with self.assertRaises(main.ConfigError):
            main.load_settings(["--count", "-1"], {})

    def test_fractional_count_is_rejected(self):
        with self.assertRaises(main.ConfigError):
            main.load_settings([], {"RECORD_COUNT": "2.5"})

    def test_unknown_log_level_is_rejected(self):
        with self.assertRaises(main.ConfigError):
            main.load_settings([], {"LOG_LEVEL": "LOUD"})

    def test_empty_stream_name_is_rejected(self):
        with self.assertRaises(main.ConfigError):
            main.load_settings(["--stream", "  "], {})


class BuildPayloadTests(unittest.TestCase):
    def test_payload_contains_sequence_and_timestamp(self):
        now = datetime(2026, 1, 2, 3, 4, 5, tzinfo=timezone.utc)
        payload = main.build_payload(7, now=now)
        self.assertEqual(payload["sequence"], 7)
        self.assertEqual(payload["sent_at"], now.isoformat())
        self.assertEqual(payload["message"], "hello world")
        json.dumps(payload)  # must be serialisable

    def test_default_timestamp_is_utc(self):
        self.assertTrue(main.build_payload(1)["sent_at"].endswith("+00:00"))


class SendRecordsTests(unittest.TestCase):
    def test_sends_every_record_with_stream_and_partition_key(self):
        settings = main.Settings(stream_name="s", count=3, interval=0.5, partition_key="pk")
        client = FakeKinesis()
        sleeps = []

        failures = main.send_records(client, settings, sleep=sleeps.append)

        self.assertEqual(failures, 0)
        self.assertEqual(len(client.calls), 3)
        self.assertEqual(client.calls[0]["StreamName"], "s")
        self.assertEqual(client.calls[0]["PartitionKey"], "pk")
        self.assertEqual(json.loads(client.calls[2]["Data"])["sequence"], 3)
        self.assertEqual(sleeps, [0.5, 0.5, 0.5])

    def test_continues_after_a_failed_record(self):
        settings = main.Settings(count=3, interval=0)
        client = FakeKinesis(fail_on={2})

        with redirect_stdout(io.StringIO()):
            failures = main.send_records(client, settings, sleep=lambda _: None)

        self.assertEqual(failures, 1)
        self.assertEqual(len(client.calls), 3)

    def test_zero_count_sends_nothing(self):
        client = FakeKinesis()
        self.assertEqual(main.send_records(client, main.Settings(count=0), sleep=lambda _: None), 0)
        self.assertEqual(client.calls, [])


class MainTests(unittest.TestCase):
    def test_dry_run_prints_payloads_and_creates_no_client(self):
        factory = mock.Mock(side_effect=AssertionError("no AWS client expected"))
        out = io.StringIO()

        with redirect_stdout(out):
            code = main.main(["--dry-run", "--count", "2"], environ={}, client_factory=factory)

        self.assertEqual(code, main.EXIT_OK)
        factory.assert_not_called()
        lines = out.getvalue().splitlines()
        self.assertEqual(len(lines), 2)
        self.assertEqual(json.loads(lines[1])["sequence"], 2)

    def test_returns_zero_when_all_records_are_sent(self):
        client = FakeKinesis()
        with redirect_stdout(io.StringIO()):
            code = main.main(
                ["--count", "2", "--interval", "0"],
                environ={},
                client_factory=lambda region: client,
                sleep=lambda _: None,
            )
        self.assertEqual(code, main.EXIT_OK)
        self.assertEqual(len(client.calls), 2)

    def test_returns_one_when_a_record_fails(self):
        client = FakeKinesis(fail_on={1})
        with redirect_stdout(io.StringIO()):
            code = main.main(
                ["--count", "1", "--interval", "0"],
                environ={},
                client_factory=lambda region: client,
                sleep=lambda _: None,
            )
        self.assertEqual(code, main.EXIT_SEND_FAILURES)

    def test_bad_configuration_returns_two_without_sending(self):
        factory = mock.Mock()
        err = io.StringIO()
        with redirect_stderr(err):
            code = main.main(["--count", "many"], environ={}, client_factory=factory)
        self.assertEqual(code, main.EXIT_BAD_CONFIG)
        factory.assert_not_called()
        self.assertIn("RECORD_COUNT must be a number", err.getvalue())


if __name__ == "__main__":
    unittest.main()
