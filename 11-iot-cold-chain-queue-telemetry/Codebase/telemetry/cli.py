"""Command-line interface for cold-chain IoT publishing and SQS consumption."""

from __future__ import annotations

import argparse
import json
from collections.abc import Sequence

from telemetry.publisher import IoTTelemetryPublisher
from telemetry.worker import ColdChainQueueWorker


def build_parser() -> argparse.ArgumentParser:
    """Create the CLI argument parser."""
    parser = argparse.ArgumentParser(
        prog="telemetry.cli",
        description="AWS IoT Cold-Chain Telemetry Publisher & SQS Worker",
    )
    parser.add_argument(
        "--mode",
        choices=["publish", "consume"],
        required=True,
        help="Run edge IoT publisher simulation or SQS queue worker.",
    )
    parser.add_argument("--region", default="ap-south-1", help="AWS Region.")
    parser.add_argument("--profile", default=None, help="AWS CLI profile.")

    # Publisher options
    parser.add_argument(
        "--topic",
        default="coldchain/telemetry/reefer",
        help="MQTT topic for IoT Core publish.",
    )
    parser.add_argument(
        "--count", type=int, default=5, help="Number of readings to publish."
    )

    # Consumer options
    parser.add_argument("--queue-url", help="SQS Queue URL.")
    parser.add_argument(
        "--table-name",
        default="ColdChainTelemetry",
        help="DynamoDB table name.",
    )
    parser.add_argument("--topic-arn", help="SNS Topic ARN for alerts.")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint returning POSIX exit status."""
    args = build_parser().parse_args(argv)

    if args.mode == "publish":
        publisher = IoTTelemetryPublisher(
            region_name=args.region,
            profile_name=args.profile,
        )
        for idx in range(1, args.count + 1):
            excursion = idx == args.count
            reading = publisher.generate_reading(
                device_id=f"reefer-pune-{idx:02d}",
                facility="Pune-ColdHub-A",
                force_excursion=excursion,
            )
            publisher.publish_reading(topic=args.topic, reading=reading)
            print(f"Published: {reading.to_json()}")
        return 0

    if not args.queue_url or not args.topic_arn:
        raise SystemExit(
            "--queue-url and --topic-arn are required when --mode consume"
        )

    worker = ColdChainQueueWorker(
        queue_url=args.queue_url,
        table_name=args.table_name,
        sns_topic_arn=args.topic_arn,
        region_name=args.region,
        profile_name=args.profile,
    )
    summary = worker.poll_and_process(max_messages=10)
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
