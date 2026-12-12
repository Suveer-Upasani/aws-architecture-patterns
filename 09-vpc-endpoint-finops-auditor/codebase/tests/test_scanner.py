"""Unit tests for VPC Endpoint FinOps Auditor (moto + botocore/mock)."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import boto3
import pytest
from botocore.exceptions import ClientError

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from auditor.cli import main as cli_main
from auditor.models import AuditError, RiskSeverity, classify_vpc_risk
from auditor.scanner import VpcEndpointAuditor

try:
    from moto import mock_aws

    HAS_MOTO = True
except ImportError:  # pragma: no cover - optional in offline minimal envs
    HAS_MOTO = False

requires_moto = pytest.mark.skipif(
    not HAS_MOTO,
    reason="moto is not installed; install requirements.txt to run moto EC2 tests",
)


def _setup_mock_ec2_pages(
    vpcs: list[dict[str, Any]],
    nat_gateways: list[dict[str, Any]],
    vpc_endpoints: list[dict[str, Any]],
) -> MagicMock:
    """Create a mocked boto3 Session whose EC2 paginators yield multi-page responses."""
    mock_ec2 = MagicMock()

    def get_paginator(op_name: str) -> MagicMock:
        paginator = MagicMock()
        if op_name == "describe_vpcs":
            paginator.paginate.return_value = [{"Vpcs": vpcs}]
        elif op_name == "describe_nat_gateways":
            paginator.paginate.return_value = [{"NatGateways": nat_gateways}]
        elif op_name == "describe_vpc_endpoints":
            paginator.paginate.return_value = [{"VpcEndpoints": vpc_endpoints}]
        else:
            raise AssertionError(f"Unexpected paginator: {op_name}")
        return paginator

    mock_ec2.get_paginator.side_effect = get_paginator
    mock_session = MagicMock()
    mock_session.client.return_value = mock_ec2
    return mock_session


def test_classify_vpc_risk_levels() -> None:
    assert classify_vpc_risk(2, ["s3", "dynamodb"])[0] == RiskSeverity.HIGH
    assert classify_vpc_risk(1, ["dynamodb"])[0] == RiskSeverity.MEDIUM
    assert classify_vpc_risk(0, ["s3", "dynamodb"])[0] == RiskSeverity.LOW
    assert classify_vpc_risk(2, [])[0] == RiskSeverity.NONE


def test_auditor_flags_and_sorts_vpcs_with_paginators() -> None:
    vpcs = [
        {"VpcId": "vpc-compliant", "CidrBlock": "10.0.0.0/16", "IsDefault": False, "Tags": [{"Key": "Name", "Value": "prod-ok"}]},
        {"VpcId": "vpc-high-risk", "CidrBlock": "10.1.0.0/16", "IsDefault": False, "Tags": [{"Key": "Name", "Value": "prod-exposed"}]},
        {"VpcId": "vpc-med-risk", "CidrBlock": "10.2.0.0/16", "IsDefault": False, "Tags": [{"Key": "Name", "Value": "stage-partial"}]},
        {"VpcId": "vpc-low-risk", "CidrBlock": "10.3.0.0/16", "IsDefault": True},
    ]
    nat_gateways = [
        {"NatGatewayId": "nat-1", "VpcId": "vpc-high-risk", "State": "available"},
        {"NatGatewayId": "nat-2", "VpcId": "vpc-high-risk", "State": "available"},
        {"NatGatewayId": "nat-3", "VpcId": "vpc-med-risk", "State": "available"},
        {"NatGatewayId": "nat-4", "VpcId": "vpc-compliant", "State": "available"},
        {"NatGatewayId": "nat-deleted", "VpcId": "vpc-low-risk", "State": "deleted"},
    ]
    vpc_endpoints = [
        # Compliant VPC has both S3 and DynamoDB Gateway Endpoints
        {"VpcEndpointId": "vpce-1", "VpcId": "vpc-compliant", "VpcEndpointType": "Gateway", "ServiceName": "com.amazonaws.ap-south-1.s3", "State": "available"},
        {"VpcEndpointId": "vpce-2", "VpcId": "vpc-compliant", "VpcEndpointType": "Gateway", "ServiceName": "com.amazonaws.ap-south-1.dynamodb", "State": "available"},
        # High-risk VPC only has Interface Endpoints (should NOT satisfy Gateway Endpoint check)
        {"VpcEndpointId": "vpce-3", "VpcId": "vpc-high-risk", "VpcEndpointType": "Interface", "ServiceName": "com.amazonaws.ap-south-1.ecr.dkr", "State": "available"},
        # Medium-risk VPC has S3 Gateway Endpoint only (missing DynamoDB)
        {"VpcEndpointId": "vpce-4", "VpcId": "vpc-med-risk", "VpcEndpointType": "Gateway", "ServiceName": "com.amazonaws.ap-south-1.s3", "State": "available"},
    ]

    mock_session = _setup_mock_ec2_pages(vpcs, nat_gateways, vpc_endpoints)
    report = VpcEndpointAuditor(region="ap-south-1", session=mock_session).audit()

    assert report.total_vpcs == 4
    assert report.vpcs_with_nat_gateways == 3
    assert report.flagged_vpcs == 2
    assert [f.vpc_id for f in report.findings] == [
        "vpc-high-risk",
        "vpc-med-risk",
        "vpc-low-risk",
        "vpc-compliant",
    ]

    high = report.findings[0]
    assert high.severity == RiskSeverity.HIGH
    assert high.active_nat_gateway_count == 2
    assert high.missing_gateway_endpoints == ["s3", "dynamodb"]
    assert high.interface_endpoint_services == ["ecr.dkr"]
    assert high.is_flagged is True

    med = report.findings[1]
    assert med.severity == RiskSeverity.MEDIUM
    assert med.missing_gateway_endpoints == ["dynamodb"]

    low = report.findings[2]
    assert low.severity == RiskSeverity.LOW
    assert low.active_nat_gateway_count == 0
    assert low.is_flagged is False

    compliant = report.findings[3]
    assert compliant.severity == RiskSeverity.NONE
    assert compliant.missing_gateway_endpoints == []


def test_client_error_surfaces_structured_audit_error() -> None:
    mock_ec2 = MagicMock()
    paginator = MagicMock()
    paginator.paginate.side_effect = ClientError(
        {"Error": {"Code": "UnauthorizedOperation", "Message": "Not authorized"}},
        "DescribeVpcs",
    )
    mock_ec2.get_paginator.return_value = paginator
    mock_session = MagicMock()
    mock_session.client.return_value = mock_ec2

    auditor = VpcEndpointAuditor(region="ap-south-1", session=mock_session)
    with pytest.raises(AuditError) as exc_info:
        auditor.audit()

    assert exc_info.value.code == "UnauthorizedOperation"
    assert exc_info.value.operation == "describe_vpcs"


def test_cli_json_and_error_exit_codes(capsys: pytest.CaptureFixture[str]) -> None:
    mock_session = _setup_mock_ec2_pages(
        vpcs=[{"VpcId": "vpc-123", "CidrBlock": "10.0.0.0/16", "IsDefault": False}],
        nat_gateways=[{"NatGatewayId": "nat-123", "VpcId": "vpc-123", "State": "available"}],
        vpc_endpoints=[],
    )
    with patch("auditor.scanner.boto3.Session", return_value=mock_session):
        exit_code = cli_main(["--region", "ap-south-1", "--json"])

    assert exit_code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["region"] == "ap-south-1"
    assert payload["summary"]["flagged_vpcs"] == 1
    assert payload["findings"][0]["severity"] == "HIGH"


@requires_moto
def test_moto_end_to_end_audit() -> None:
    with mock_aws():
        ec2 = boto3.client("ec2", region_name="ap-south-1")
        vpc_exposed = ec2.create_vpc(CidrBlock="10.10.0.0/16")["Vpc"]["VpcId"]
        subnet = ec2.create_subnet(VpcId=vpc_exposed, CidrBlock="10.10.1.0/24")["Subnet"]["SubnetId"]
        eip = ec2.allocate_address(Domain="vpc")["AllocationId"]
        ec2.create_nat_gateway(SubnetId=subnet, AllocationId=eip)

        vpc_ok = ec2.create_vpc(CidrBlock="10.20.0.0/16")["Vpc"]["VpcId"]
        rt_ok = ec2.create_route_table(VpcId=vpc_ok)["RouteTable"]["RouteTableId"]
        ec2.create_vpc_endpoint(
            VpcId=vpc_ok,
            ServiceName="com.amazonaws.ap-south-1.s3",
            VpcEndpointType="Gateway",
            RouteTableIds=[rt_ok],
        )
        ec2.create_vpc_endpoint(
            VpcId=vpc_ok,
            ServiceName="com.amazonaws.ap-south-1.dynamodb",
            VpcEndpointType="Gateway",
            RouteTableIds=[rt_ok],
        )

        report = VpcEndpointAuditor(region="ap-south-1").audit()
        findings_by_id = {f.vpc_id: f for f in report.findings}

        assert findings_by_id[vpc_exposed].severity == RiskSeverity.HIGH
        assert findings_by_id[vpc_exposed].is_flagged is True
        assert findings_by_id[vpc_ok].severity == RiskSeverity.NONE
        assert findings_by_id[vpc_ok].is_flagged is False
