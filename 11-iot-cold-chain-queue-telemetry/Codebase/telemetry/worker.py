"""SQS batch worker that persists cold-chain telemetry to DynamoDB and alerts via SNS."""

from __future__ import annotations

from decimal import Decimal

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

from telemetry.models import MAX_SAFE_TEMP_C, MIN_SAFE_TEMP_C, SensorReading

BOTO_CONFIG = Config(
    retries={"max_attempts": 5, "mode": "adaptive"},
    connect_timeout=5,
    read_timeout=25,
)


class ColdChainQueueWorker:
    """Consumes IoT telemetry batches from SQS, persists to DynamoDB, and alerts via SNS."""

    def __init__(
        self,
        queue_url: str,
        table_name: str,
        sns_topic_arn: str,
        region_name: str = "ap-south-1",
        profile_name: str | None = None,
        session: boto3.Session | None = None,
    ) -> None:
        self._queue_url = queue_url
        self._sns_topic_arn = sns_topic_arn

        active_session = session or boto3.Session(
            profile_name=profile_name,
            region_name=region_name,
        )
        self._sqs = active_session.client("sqs", config=BOTO_CONFIG)
        self._sns = active_session.client("sns", config=BOTO_CONFIG)
        dynamodb = active_session.resource("dynamodb", config=BOTO_CONFIG)
        self._table = dynamodb.Table(table_name)

    def poll_and_process(self, max_messages: int = 10) -> dict[str, int]:
        """Long-poll SQS, persist valid readings, alert on excursions, and leave bad JSON for DLQ."""
        try:
            response = self._sqs.receive_message(
                QueueUrl=self._queue_url,
                MaxNumberOfMessages=max(1, min(max_messages, 10)),
                WaitTimeSeconds=5,
            )
        except ClientError as exc:
            code = exc.response.get("Error", {}).get("Code", "Unknown")
            raise RuntimeError(f"SQS receive_message failed ({code}): {exc}") from exc

        messages = response.get("Messages", [])
        stats = {"processed": 0, "alerts_sent": 0, "failed": 0}

        for msg in messages:
            receipt_handle = msg["ReceiptHandle"]
            try:
                reading = SensorReading.from_payload(msg["Body"])
                self._persist_reading(reading)

                if reading.is_excursion:
                    self._send_excursion_alert(reading)
                    stats["alerts_sent"] += 1

                self._sqs.delete_message(
                    QueueUrl=self._queue_url,
                    ReceiptHandle=receipt_handle,
                )
                stats["processed"] += 1
            except (ValueError, KeyError, TypeError):
                # Leave invalid message unacknowledged so SQS redrive moves it to DLQ
                stats["failed"] += 1

        return stats

    def _persist_reading(self, reading: SensorReading) -> None:
        try:
            self._table.put_item(
                Item={
                    "device_id": reading.device_id,
                    "timestamp_utc": reading.timestamp_utc,
                    "facility": reading.facility,
                    "temperature_c": Decimal(str(reading.temperature_c)),
                    "humidity_pct": Decimal(str(reading.humidity_pct)),
                    "door_open": reading.door_open,
                    "status": reading.status,
                }
            )
        except ClientError as exc:
            code = exc.response.get("Error", {}).get("Code", "Unknown")
            raise RuntimeError(f"DynamoDB put_item failed ({code}): {exc}") from exc

    def _send_excursion_alert(self, reading: SensorReading) -> None:
        message = (
            f"COLD CHAIN EXCURSION DETECTED\n"
            f"Device: {reading.device_id} ({reading.facility})\n"
            f"Temperature: {reading.temperature_c} C "
            f"(Safe range: {MIN_SAFE_TEMP_C} C - {MAX_SAFE_TEMP_C} C)\n"
            f"Door Open: {reading.door_open}\n"
            f"Timestamp: {reading.timestamp_utc}"
        )
        try:
            self._sns.publish(
                TopicArn=self._sns_topic_arn,
                Subject=f"[ALERT] Cold-Chain Excursion on {reading.device_id}",
                Message=message,
            )
        except ClientError as exc:
            code = exc.response.get("Error", {}).get("Code", "Unknown")
            raise RuntimeError(f"SNS publish failed ({code}): {exc}") from exc
