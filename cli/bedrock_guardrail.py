from __future__ import annotations

import sys
from typing import Any
import boto3

from aws.bedrock.guardrail import (
    copy_guardrail,
    get_guardrail_details,
    list_guardrails,
    list_guardrail_versions,
)
from cli.s3_copy import choose_from_list, print_header, select_account


def select_region(session: boto3.Session) -> str:
    default = session.region_name or "us-east-1"
    return input(f"\nAWS Region [{default}]: ").strip() or default


def format_guardrail_display(g: dict[str, Any]) -> str:
    name = g.get("name", "Unnamed")
    gid = g.get("id", "Unknown ID")
    status = g.get("status", "UNKNOWN")
    version = g.get("version", "DRAFT")
    return f"{name} (ID: {gid} | Version: {version} | Status: {status})"


def run_bedrock_guardrail_copy() -> int:
    print_header("AWS Bedrock Guardrail Cross-Account Copier")

    # 1. Source Selection
    source_account = select_account("SOURCE")
    if not source_account:
        return 1

    source_session = source_account["session"]
    source_region = select_region(source_session)
    source_session = boto3.Session(
        profile_name=source_account["profile"],
        region_name=source_region,
    )

    print(
        f"\nFetching Bedrock guardrails from account "
        f"{source_account['account_id']} ({source_region})..."
    )

    try:
        source_guardrails = list_guardrails(source_session, source_region)
    except Exception as exc:
        print(f"\n✗ Unable to list guardrails: {exc}")
        return 1

    if not source_guardrails:
        print(f"\n✗ No Bedrock guardrails found in account {source_account['account_id']}.")
        return 0

    selected_guardrail = choose_from_list(
        "Select Source Bedrock Guardrail",
        source_guardrails,
        display_func=format_guardrail_display,
    )

    if not selected_guardrail:
        return 0

    source_guardrail_id = selected_guardrail["id"]
    source_guardrail_name = selected_guardrail["name"]

    # Version selection
    try:
        versions = list_guardrail_versions(source_session, source_guardrail_id, source_region)
    except Exception:
        versions = []

    selected_version = "DRAFT"
    if len(versions) > 1:
        v_choice = choose_from_list(
            "Select Version to Copy",
            versions,
            display_func=lambda v: f"Version {v.get('version', 'DRAFT')} (Updated: {v.get('updatedAt', 'N/A')})",
        )
        if v_choice:
            selected_version = v_choice.get("version", "DRAFT")

    print(f"\nFetching details for '{source_guardrail_name}' (v{selected_version})...")
    try:
        source_details = get_guardrail_details(
            source_session,
            source_guardrail_id,
            version=selected_version,
            region=source_region,
        )
    except Exception as exc:
        print(f"\n✗ Failed to retrieve guardrail details: {exc}")
        return 1

    # 2. Destination Selection
    destination_account = select_account("DESTINATION")
    if not destination_account:
        return 1

    dest_session = destination_account["session"]
    destination_region = select_region(dest_session)
    dest_session = boto3.Session(
        profile_name=destination_account["profile"],
        region_name=destination_region,
    )

    print(
        f"\nChecking existing guardrails in target account "
        f"{destination_account['account_id']} ({destination_region})..."
    )
    try:
        dest_guardrails = list_guardrails(dest_session, destination_region)
    except Exception as exc:
        print(f"\n⚠ Could not check destination guardrails: {exc}")
        dest_guardrails = []

    matching_dest = next(
        (g for g in dest_guardrails if g.get("name") == source_guardrail_name),
        None,
    )

    destination_guardrail_name = source_guardrail_name
    existing_dest_id = None

    if matching_dest:
        print(f"\n⚠ Guardrail '{source_guardrail_name}' exists in destination account.")
        print(f"  Existing ID: {matching_dest['id']}")
        print("\nOptions:")
        print("  1. Update existing guardrail")
        print("  2. Create new guardrail with different name")
        print("  0. Cancel")

        choice = input("\nChoice [1]: ").strip() or "1"
        if choice == "1":
            existing_dest_id = matching_dest["id"]
        elif choice == "2":
            new_name = input(
                f"\nEnter new guardrail name [{source_guardrail_name}-copy]: "
            ).strip()
            destination_guardrail_name = new_name or f"{source_guardrail_name}-copy"
        else:
            print("\nOperation cancelled.")
            return 0
    else:
        custom_name = input(f"\nDestination Guardrail Name [{source_guardrail_name}]: ").strip()
        if custom_name:
            destination_guardrail_name = custom_name

    publish_choice = (
        input("\nPublish a new numbered version in destination after copy? [y/N]: ")
        .strip()
        .lower()
    )
    publish_version = publish_choice in {"y", "yes"}

    # 3. Summary & Confirmation
    print_header("Bedrock Guardrail Copy Summary")
    print(f"  Source Account       : {source_account['profile']} ({source_account['account_id']})")
    print(f"  Source Region        : {source_region}")
    print(f"  Source Guardrail ID  : {source_guardrail_id}")
    print(f"  Source Guardrail Name: {source_guardrail_name}")
    print(f"  Source Version       : {selected_version}")
    print("  " + "-" * 50)
    print(f"  Target Account       : {destination_account['profile']} ({destination_account['account_id']})")
    print(f"  Target Region        : {destination_region}")
    print(f"  Target Guardrail Name: {destination_guardrail_name}")
    if existing_dest_id:
        print(f"  Target Operation     : UPDATE (ID: {existing_dest_id})")
    else:
        print("  Target Operation     : CREATE NEW")
    print(f"  Publish Version      : {'Yes' if publish_version else 'No (DRAFT only)'}")

    confirm = input("\nProceed with copy? [y/N]: ").strip().lower()
    if confirm not in {"y", "yes"}:
        print("\nCopy cancelled.")
        return 0

    print("\nCopying Bedrock Guardrail...")
    try:
        result = copy_guardrail(
            source_session=source_session,
            source_guardrail_id=source_guardrail_id,
            destination_session=dest_session,
            destination_guardrail_name=destination_guardrail_name,
            source_version=selected_version,
            source_region=source_region,
            destination_region=destination_region,
            publish_version=publish_version,
            existing_destination_guardrail_id=existing_dest_id,
        )

        print_header("Bedrock Guardrail Copy Complete")
        print(f"  Guardrail Name : {result['name']}")
        print(f"  Guardrail ID   : {result['guardrail_id']}")
        print(f"  Guardrail ARN  : {result['guardrail_arn']}")
        print(f"  Version        : {result['version']}")
        print(f"  Operation      : {result['action'].upper()}")
        print(f"  Target Account : {destination_account['account_id']}")
        print(f"  Target Region  : {destination_region}")
        print("\n✓ Bedrock guardrail successfully copied!")
        return 0

    except Exception as exc:
        print(f"\n✗ Copy failed: {exc}")
        return 1


def main() -> int:
    try:
        return run_bedrock_guardrail_copy()
    except KeyboardInterrupt:
        print("\n\nOperation cancelled.")
        return 130
    except Exception as exc:
        print(f"\nUnexpected error: {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())