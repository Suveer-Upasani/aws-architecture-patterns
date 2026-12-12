"""EC2 VPC, NAT Gateway, and VPC Endpoint FinOps scanner."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError, NoCredentialsError

from auditor.models import (
    SEVERITY_ORDER,
    AuditError,
    AuditReport,
    VpcAuditFinding,
    classify_vpc_risk,
)

REQUIRED_GATEWAY_SERVICES: tuple[str, ...] = ("s3", "dynamodb")
ACTIVE_RESOURCE_STATES: frozenset[str] = frozenset({"available"})


def _extract_vpc_name(tags: list[dict[str, str]] | None) -> str | None:
    """Extract the Name tag value from an AWS resource tag list."""
    if not tags:
        return None
    for tag in tags:
        if tag.get("Key") == "Name":
            value = tag.get("Value", "").strip()
            return value or None
    return None


def _short_service_name(service_name: str) -> str:
    """Return the trailing service identifier (for example, 's3' or 'ecr.dkr')."""
    if ".amazonaws." in service_name:
        return service_name.split(".amazonaws.", 1)[1].split(".", 1)[-1]
    return service_name.rsplit(".", 1)[-1]


class VpcEndpointAuditor:
    """Scans a region's VPCs for active NAT Gateways missing S3/DynamoDB Gateway Endpoints."""

    def __init__(
        self,
        region: str,
        profile: str | None = None,
        session: boto3.Session | None = None,
    ) -> None:
        self.region = region
        self.session = session or boto3.Session(
            profile_name=profile,
            region_name=region,
        )
        client_config = Config(
            region_name=region,
            retries={"max_attempts": 5, "mode": "adaptive"},
            connect_timeout=5,
            read_timeout=15,
        )
        self.ec2 = self.session.client("ec2", config=client_config)

    def _paginate(self, operation: str, result_key: str, **kwargs: Any) -> list[dict[str, Any]]:
        """Execute a paginated EC2 describe call and normalize AWS SDK errors."""
        try:
            paginator = self.ec2.get_paginator(operation)
            records: list[dict[str, Any]] = []
            for page in paginator.paginate(**kwargs):
                records.extend(page.get(result_key, []))
            return records
        except ClientError as exc:
            err = exc.response.get("Error", {})
            raise AuditError(
                code=err.get("Code", "ClientError"),
                message=err.get("Message", str(exc)),
                operation=operation,
            ) from exc
        except NoCredentialsError as exc:
            raise AuditError(
                code="NoCredentialsError",
                message="Unable to locate AWS credentials via IAM role, profile, or environment.",
                operation=operation,
            ) from exc
        except BotoCoreError as exc:
            raise AuditError(
                code=type(exc).__name__,
                message=str(exc),
                operation=operation,
            ) from exc

    def audit(self) -> AuditReport:
        """Inspect all VPCs in the region and classify Gateway Endpoint coverage."""
        vpcs = self._paginate("describe_vpcs", "Vpcs")
        nat_gateways = self._paginate(
            "describe_nat_gateways",
            "NatGateways",
            Filter=[{"Name": "state", "Values": ["available"]}],
        )
        vpc_endpoints = self._paginate("describe_vpc_endpoints", "VpcEndpoints")

        nats_by_vpc: dict[str, list[str]] = defaultdict(list)
        for nat in nat_gateways:
            if nat.get("State") in ACTIVE_RESOURCE_STATES and nat.get("VpcId"):
                nats_by_vpc[nat["VpcId"]].append(nat["NatGatewayId"])

        gateway_services_by_vpc: dict[str, set[str]] = defaultdict(set)
        interface_services_by_vpc: dict[str, set[str]] = defaultdict(set)
        for endpoint in vpc_endpoints:
            if endpoint.get("State") not in ACTIVE_RESOURCE_STATES:
                continue
            vpc_id = endpoint.get("VpcId")
            service_name = endpoint.get("ServiceName", "")
            endpoint_type = endpoint.get("VpcEndpointType", "")
            if not vpc_id or not service_name:
                continue

            if endpoint_type == "Gateway":
                if service_name.endswith(".s3"):
                    gateway_services_by_vpc[vpc_id].add("s3")
                elif service_name.endswith(".dynamodb"):
                    gateway_services_by_vpc[vpc_id].add("dynamodb")
            elif endpoint_type == "Interface":
                interface_services_by_vpc[vpc_id].add(_short_service_name(service_name))

        findings: list[VpcAuditFinding] = []
        for vpc in vpcs:
            vpc_id = vpc["VpcId"]
            nat_ids = sorted(nats_by_vpc.get(vpc_id, []))
            gw_services = gateway_services_by_vpc.get(vpc_id, set())
            missing = [svc for svc in REQUIRED_GATEWAY_SERVICES if svc not in gw_services]
            severity, recommendation = classify_vpc_risk(len(nat_ids), missing)

            findings.append(
                VpcAuditFinding(
                    vpc_id=vpc_id,
                    cidr_block=vpc.get("CidrBlock", ""),
                    is_default=bool(vpc.get("IsDefault", False)),
                    name=_extract_vpc_name(vpc.get("Tags")),
                    active_nat_gateway_count=len(nat_ids),
                    active_nat_gateway_ids=nat_ids,
                    has_s3_gateway_endpoint="s3" in gw_services,
                    has_dynamodb_gateway_endpoint="dynamodb" in gw_services,
                    interface_endpoint_services=sorted(interface_services_by_vpc.get(vpc_id, set())),
                    missing_gateway_endpoints=missing,
                    severity=severity,
                    recommendation=recommendation,
                )
            )

        findings.sort(key=lambda item: (SEVERITY_ORDER[item.severity], item.vpc_id))

        return AuditReport(
            region=self.region,
            total_vpcs=len(findings),
            vpcs_with_nat_gateways=sum(1 for f in findings if f.active_nat_gateway_count > 0),
            flagged_vpcs=sum(1 for f in findings if f.is_flagged),
            findings=findings,
        )
