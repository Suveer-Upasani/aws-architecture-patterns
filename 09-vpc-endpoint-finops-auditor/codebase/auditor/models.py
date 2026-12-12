"""Typed domain models, risk classification, and structured error types."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any


class RiskSeverity(str, Enum):
    """FinOps exposure severity for missing VPC Gateway Endpoints."""

    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"
    NONE = "NONE"


SEVERITY_ORDER: dict[RiskSeverity, int] = {
    RiskSeverity.HIGH: 0,
    RiskSeverity.MEDIUM: 1,
    RiskSeverity.LOW: 2,
    RiskSeverity.NONE: 3,
}


class AuditError(RuntimeError):
    """Structured AWS SDK error surfaced from EC2 discovery calls."""

    def __init__(self, code: str, message: str, operation: str | None = None) -> None:
        self.code = code
        self.message = message
        self.operation = operation
        prefix = f"[{code}] " if code else ""
        op_suffix = f" (operation={operation})" if operation else ""
        super().__init__(f"{prefix}{message}{op_suffix}")

    def to_dict(self) -> dict[str, Any]:
        """Serialize the error into a JSON-compatible dictionary."""
        return {
            "error": {
                "code": self.code,
                "message": self.message,
                "operation": self.operation,
            }
        }


def classify_vpc_risk(
    active_nat_gateway_count: int,
    missing_gateway_endpoints: list[str],
) -> tuple[RiskSeverity, str]:
    """Classify FinOps risk and generate an actionable recommendation."""
    if not missing_gateway_endpoints:
        return (
            RiskSeverity.NONE,
            "Compliant: S3 and DynamoDB Gateway Endpoints are active.",
        )

    missing_label = " and ".join(svc.upper() for svc in missing_gateway_endpoints)
    if active_nat_gateway_count > 0:
        severity = (
            RiskSeverity.HIGH
            if len(missing_gateway_endpoints) >= 2
            else RiskSeverity.MEDIUM
        )
        return (
            severity,
            f"Create free {missing_label} Gateway Endpoint(s) to eliminate NAT Gateway egress charges ($0.045/GB).",
        )

    return (
        RiskSeverity.LOW,
        f"Add free {missing_label} Gateway Endpoint(s) proactively before provisioning NAT Gateways.",
    )


@dataclass(frozen=True)
class VpcAuditFinding:
    """Audit result for a single VPC within a target AWS region."""

    vpc_id: str
    cidr_block: str
    is_default: bool
    name: str | None = None
    active_nat_gateway_count: int = 0
    active_nat_gateway_ids: list[str] = field(default_factory=list)
    has_s3_gateway_endpoint: bool = False
    has_dynamodb_gateway_endpoint: bool = False
    interface_endpoint_services: list[str] = field(default_factory=list)
    missing_gateway_endpoints: list[str] = field(default_factory=list)
    severity: RiskSeverity = RiskSeverity.NONE
    recommendation: str = ""

    @property
    def is_flagged(self) -> bool:
        """Return True when the VPC has active NAT Gateways and lacks any free Gateway Endpoint."""
        return self.active_nat_gateway_count > 0 and bool(self.missing_gateway_endpoints)

    def to_dict(self) -> dict[str, Any]:
        """Serialize the finding into a JSON-compatible dictionary."""
        data = asdict(self)
        data["severity"] = self.severity.value
        data["is_flagged"] = self.is_flagged
        return data


@dataclass(frozen=True)
class AuditReport:
    """Aggregated regional VPC endpoint FinOps audit report."""

    region: str
    total_vpcs: int
    vpcs_with_nat_gateways: int
    flagged_vpcs: int
    findings: list[VpcAuditFinding] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Serialize the report into a JSON-compatible dictionary."""
        return {
            "region": self.region,
            "summary": {
                "total_vpcs": self.total_vpcs,
                "vpcs_with_nat_gateways": self.vpcs_with_nat_gateways,
                "flagged_vpcs": self.flagged_vpcs,
            },
            "findings": [finding.to_dict() for finding in self.findings],
        }

    def to_json(self, indent: int = 2) -> str:
        """Render the report as formatted JSON."""
        return json.dumps(self.to_dict(), indent=indent)
