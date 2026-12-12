"""Command-line interface for the VPC Endpoint FinOps Auditor."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence

import boto3

from auditor.models import AuditError, AuditReport
from auditor.scanner import VpcEndpointAuditor


def build_parser() -> argparse.ArgumentParser:
    """Create the CLI argument parser."""
    parser = argparse.ArgumentParser(
        prog="auditor.cli",
        description="Audit AWS VPCs for active NAT Gateways missing free S3 or DynamoDB Gateway Endpoints.",
    )
    parser.add_argument(
        "--region",
        default=None,
        help="AWS region to inspect (defaults to active AWS session region or ap-south-1).",
    )
    parser.add_argument(
        "--profile",
        default=None,
        help="Optional AWS CLI named profile from ~/.aws/config or ~/.aws/credentials.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="Emit structured JSON output instead of a human-readable summary table.",
    )
    return parser


def resolve_region(region: str | None, profile: str | None) -> str:
    """Resolve target AWS region from flag, session config, or ap-south-1 fallback."""
    if region:
        return region
    session = boto3.Session(profile_name=profile)
    return session.region_name or "ap-south-1"


def format_text_report(report: AuditReport) -> str:
    """Render an AuditReport as a readable terminal summary."""
    lines = [
        f"VPC Endpoint FinOps Audit — Region: {report.region}",
        f"VPCs Scanned: {report.total_vpcs} | With Active NAT GWs: {report.vpcs_with_nat_gateways} | Flagged: {report.flagged_vpcs}",
        "",
    ]

    if not report.findings:
        lines.append("No VPCs found in this region.")
        return "\n".join(lines)

    header = f"{'VPC ID':<22} {'Name':<20} {'NAT GWs':<8} {'S3 GW':<7} {'DDB GW':<7} {'Severity':<8} Recommendation"
    lines.append(header)
    lines.append("-" * len(header))

    for item in report.findings:
        name = (item.name or "-")[:19]
        s3_flag = "YES" if item.has_s3_gateway_endpoint else "NO"
        ddb_flag = "YES" if item.has_dynamodb_gateway_endpoint else "NO"
        lines.append(
            f"{item.vpc_id:<22} {name:<20} {item.active_nat_gateway_count:<8} "
            f"{s3_flag:<7} {ddb_flag:<7} {item.severity.value:<8} {item.recommendation}"
        )

    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint returning POSIX exit status."""
    parser = build_parser()
    args = parser.parse_args(argv)
    target_region = resolve_region(args.region, args.profile)

    try:
        auditor = VpcEndpointAuditor(region=target_region, profile=args.profile)
        report = auditor.audit()
    except AuditError as exc:
        if args.as_json:
            print(json.dumps(exc.to_dict(), indent=2), file=sys.stderr)
        else:
            print(f"Audit failed: {exc}", file=sys.stderr)
        return 1

    if args.as_json:
        print(report.to_json())
    else:
        print(format_text_report(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
