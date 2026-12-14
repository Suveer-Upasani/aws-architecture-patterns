"""Typed telemetry reading model and 2.0 C - 8.0 C cold-chain excursion rules."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

MIN_SAFE_TEMP_C = 2.0
MAX_SAFE_TEMP_C = 8.0


@dataclass(frozen=True)
class SensorReading:
    """Validated cold-chain reefer telemetry reading."""

    device_id: str
    facility: str
    temperature_c: float
    humidity_pct: float
    door_open: bool
    timestamp_utc: str

    @property
    def is_excursion(self) -> bool:
        """Return True when temperature falls outside the 2.0 C - 8.0 C band."""
        return (
            self.temperature_c < MIN_SAFE_TEMP_C
            or self.temperature_c > MAX_SAFE_TEMP_C
        )

    @property
    def status(self) -> str:
        """Return classification status stored with the telemetry record."""
        return "EXCURSION_ALERT" if self.is_excursion else "NORMAL"

    def to_json(self) -> str:
        """Serialize reading to a JSON payload string."""
        return json.dumps(
            {
                "device_id": self.device_id,
                "facility": self.facility,
                "temperature_c": self.temperature_c,
                "humidity_pct": self.humidity_pct,
                "door_open": self.door_open,
                "timestamp_utc": self.timestamp_utc,
            }
        )

    @classmethod
    def from_payload(cls, raw_body: str) -> SensorReading:
        """Parse and validate a JSON telemetry payload string."""
        data: Any = json.loads(raw_body)
        if not isinstance(data, dict):
            raise ValueError("Telemetry payload must be a JSON object.")

        required = ("device_id", "facility", "temperature_c", "humidity_pct")
        for key in required:
            if key not in data or data[key] is None:
                raise ValueError(f"Missing required telemetry field: {key}")

        temperature_c = float(data["temperature_c"])
        humidity_pct = float(data["humidity_pct"])
        if not (math.isfinite(temperature_c) and math.isfinite(humidity_pct)):
            raise ValueError("Numeric telemetry fields must be finite.")

        return cls(
            device_id=str(data["device_id"]),
            facility=str(data["facility"]),
            temperature_c=temperature_c,
            humidity_pct=humidity_pct,
            door_open=bool(data.get("door_open", False)),
            timestamp_utc=str(
                data.get("timestamp_utc")
                or datetime.now(timezone.utc).isoformat()
            ),
        )
