"""AWS IoT Core data-plane telemetry publisher simulating cold-chain reefers."""

from __future__ import annotations

import random
from datetime import datetime, timezone

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

from telemetry.models import SensorReading

BOTO_CONFIG = Config(
    retries={"max_attempts": 5, "mode": "adaptive"},
    connect_timeout=5,
    read_timeout=15,
)


class IoTTelemetryPublisher:
    """Publishes cold-chain sensor readings to AWS IoT Core data plane."""

    def __init__(
        self,
        region_name: str = "ap-south-1",
        profile_name: str | None = None,
        session: boto3.Session | None = None,
    ) -> None:
        active_session = session or boto3.Session(
            profile_name=profile_name,
            region_name=region_name,
        )
        self._iot_data = active_session.client("iot-data", config=BOTO_CONFIG)

    def generate_reading(
        self,
        device_id: str,
        facility: str,
        force_excursion: bool = False,
    ) -> SensorReading:
        """Create a synthetic telemetry reading within or outside safe bounds."""
        temp = (
            round(random.uniform(9.2, 12.5), 2)
            if force_excursion
            else round(random.uniform(3.0, 6.8), 2)
        )
        return SensorReading(
            device_id=device_id,
            facility=facility,
            temperature_c=temp,
            humidity_pct=round(random.uniform(42.0, 58.0), 1),
            door_open=force_excursion,
            timestamp_utc=datetime.now(timezone.utc).isoformat(),
        )

    def publish_reading(self, topic: str, reading: SensorReading) -> None:
        """Publish a reading to an AWS IoT Core MQTT topic with QoS 1."""
        try:
            self._iot_data.publish(
                topic=topic,
                qos=1,
                payload=reading.to_json().encode("utf-8"),
            )
        except ClientError as exc:
            code = exc.response.get("Error", {}).get("Code", "Unknown")
            raise RuntimeError(
                f"Failed to publish telemetry to {topic} ({code}): {exc}"
            ) from exc
