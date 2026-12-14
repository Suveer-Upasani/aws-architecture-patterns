"""Unit tests for AWS IoT Cold-Chain Telemetry publisher & SQS worker."""

from __future__ import annotations

import json
import sys
from decimal import Decimal
from pathlib import Path
from unittest.mock import MagicMock

import boto3
import pytest
from botocore.exceptions import ClientError

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from telemetry.cli import main as cli_main
from telemetry.models import SensorReading
from telemetry.publisher import IoTTelemetryPublisher
from telemetry.worker import ColdChainQueueWorker

try:
    from moto import mock_aws

    HAS_MOTO = True
except ImportError:  # pragma: no cover - optional in offline minimal envs
    HAS_MOTO = False

requires_moto = pytest.mark.skipif(
    not HAS_MOTO,
    reason="moto is not installed; install requirements.txt to run moto AWS tests",
)


def test_sensor_reading_excursion_and_validation() -> None:
    normal = SensorReading.from_payload(
        json.dumps(
            {
                "device_id": "reefer-01",
                "facility": "Pune-Hub",
                "temperature_c": 5.2,
                "humidity_pct": 48.5,
            }
        )
    )
    assert normal.is_excursion is False
    assert normal.status == "NORMAL"

    low_excursion = SensorReading.from_payload(
        json.dumps(
            {
                "device_id": "reefer-02",
                "facility": "Pune-Hub",
                "temperature_c": 1.4,
                "humidity_pct": 50.0,
            }
        )
    )
    assert low_excursion.is_excursion is True
    assert low_excursion.status == "EXCURSION_ALERT"

    with pytest.raises(ValueError):
        SensorReading.from_payload("{invalid-json")

    with pytest.raises(ValueError):
        SensorReading.from_payload(json.dumps({"device_id": "reefer-03"}))


def test_publisher_publishes_qos1_and_handles_client_error() -> None:
    mock_iot_data = MagicMock()
    mock_session = MagicMock()
    mock_session.client.return_value = mock_iot_data

    publisher = IoTTelemetryPublisher(region_name="ap-south-1", session=mock_session)
    reading = publisher.generate_reading("reefer-01", "Pune-Hub", force_excursion=True)
    assert reading.is_excursion is True

    publisher.publish_reading("coldchain/telemetry/reefer", reading)
    mock_iot_data.publish.assert_called_once()
    kwargs = mock_iot_data.publish.call_args.kwargs
    assert kwargs["topic"] == "coldchain/telemetry/reefer"
    assert kwargs["qos"] == 1
    assert json.loads(kwargs["payload"].decode("utf-8"))["device_id"] == "reefer-01"

    mock_iot_data.publish.side_effect = ClientError(
        {"Error": {"Code": "UnauthorizedException", "Message": "Denied"}},
        "Publish",
    )
    with pytest.raises(RuntimeError, match="UnauthorizedException"):
        publisher.publish_reading("coldchain/telemetry/reefer", reading)


def test_worker_batch_processing_with_mocks() -> None:
    mock_sqs = MagicMock()
    mock_sns = MagicMock()
    mock_table = MagicMock()
    mock_ddb = MagicMock()
    mock_ddb.Table.return_value = mock_table

    mock_session = MagicMock()
    mock_session.client.side_effect = lambda svc, **_kw: mock_sqs if svc == "sqs" else mock_sns
    mock_session.resource.return_value = mock_ddb

    mock_sqs.receive_message.return_value = {
        "Messages": [
            {
                "ReceiptHandle": "rh-1",
                "Body": json.dumps(
                    {
                        "device_id": "reefer-01",
                        "facility": "Pune-Hub",
                        "temperature_c": 4.5,
                        "humidity_pct": 50.0,
                        "door_open": False,
                        "timestamp_utc": "2026-12-14T13:00:00+00:00",
                    }
                ),
            },
            {
                "ReceiptHandle": "rh-2",
                "Body": json.dumps(
                    {
                        "device_id": "reefer-02",
                        "facility": "Pune-Hub",
                        "temperature_c": 10.4,
                        "humidity_pct": 65.0,
                        "door_open": True,
                        "timestamp_utc": "2026-12-14T13:01:00+00:00",
                    }
                ),
            },
            {"ReceiptHandle": "rh-3", "Body": "{invalid-json"},
        ]
    }

    worker = ColdChainQueueWorker(
        queue_url="https://sqs.ap-south-1.amazonaws.com/123456789012/coldchain-telemetry-q",
        table_name="ColdChainTelemetry",
        sns_topic_arn="arn:aws:sns:ap-south-1:123456789012:coldchain-alerts",
        session=mock_session,
    )
    stats = worker.poll_and_process(max_messages=10)

    assert stats == {"processed": 2, "alerts_sent": 1, "failed": 1}
    assert mock_table.put_item.call_count == 2
    first_item = mock_table.put_item.call_args_list[0].kwargs["Item"]
    assert first_item["temperature_c"] == Decimal("4.5")
    assert first_item["status"] == "NORMAL"
    mock_sns.publish.assert_called_once()
    # Invalid JSON message rh-3 must remain unacknowledged for SQS DLQ redrive
    deleted_handles = [c.kwargs["ReceiptHandle"] for c in mock_sqs.delete_message.call_args_list]
    assert deleted_handles == ["rh-1", "rh-2"]


def test_cli_consume_requires_queue_and_topic() -> None:
    with pytest.raises(SystemExit):
        cli_main(["--mode", "consume"])


@requires_moto
def test_worker_processes_normal_and_excursion_messages() -> None:
    region = "ap-south-1"
    with mock_aws():
        sqs = boto3.client("sqs", region_name=region)
        sns = boto3.client("sns", region_name=region)
        ddb = boto3.client("dynamodb", region_name=region)

        queue_url = sqs.create_queue(QueueName="coldchain-telemetry-q")["QueueUrl"]
        topic_arn = sns.create_topic(Name="coldchain-alerts")["TopicArn"]
        ddb.create_table(
            TableName="ColdChainTelemetry",
            KeySchema=[
                {"AttributeName": "device_id", "KeyType": "HASH"},
                {"AttributeName": "timestamp_utc", "KeyType": "RANGE"},
            ],
            AttributeDefinitions=[
                {"AttributeName": "device_id", "AttributeType": "S"},
                {"AttributeName": "timestamp_utc", "AttributeType": "S"},
            ],
            BillingMode="PAY_PER_REQUEST",
        )

        normal_msg = json.dumps(
            {
                "device_id": "reefer-01",
                "facility": "Pune-Hub",
                "temperature_c": 4.5,
                "humidity_pct": 50.0,
                "door_open": False,
                "timestamp_utc": "2026-12-14T13:00:00+00:00",
            }
        )
        excursion_msg = json.dumps(
            {
                "device_id": "reefer-02",
                "facility": "Pune-Hub",
                "temperature_c": 10.4,
                "humidity_pct": 65.0,
                "door_open": True,
                "timestamp_utc": "2026-12-14T13:01:00+00:00",
            }
        )
        malformed_msg = "{invalid-json"

        for body in (normal_msg, excursion_msg, malformed_msg):
            sqs.send_message(QueueUrl=queue_url, MessageBody=body)

        worker = ColdChainQueueWorker(
            queue_url=queue_url,
            table_name="ColdChainTelemetry",
            sns_topic_arn=topic_arn,
            region_name=region,
        )
        stats = worker.poll_and_process(max_messages=10)

        assert stats["processed"] == 2
        assert stats["alerts_sent"] == 1
        assert stats["failed"] == 1

        items = ddb.scan(TableName="ColdChainTelemetry")["Items"]
        assert len(items) == 2
