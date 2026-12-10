from __future__ import annotations

import sys
from typing import Any

import boto3

from aws.bedrock.agent_cache import disable_agent_cache, enable_agent_cache, list_agents
from cli.s3_copy import choose_from_list, print_header, select_account


def select_region(session: boto3.Session) -> str:
    default = session.region_name or "us-east-1"
    return input(f"\nAWS Region [{default}]: ").strip() or default


def format_agent_display(agent: dict[str, Any]) -> str:
    name = agent.get("agentName", "Unnamed")
    agent_id = agent.get("agentId", "Unknown ID")
    status = agent.get("agentStatus", "UNKNOWN")
    return f"{name} (ID: {agent_id} | Status: {status})"


def run_bedrock_agent_cache() -> int:
    print_header("AWS Bedrock Agent Prompt Cache Manager")

    # 1. Account selection
    account = select_account("ACCOUNT")
    if not account:
        return 1

    # 2. Region selection
    region = select_region(account["session"])

    # 3. Create a fresh session with the chosen region
    session = boto3.Session(
        profile_name=account["profile"],
        region_name=region,
    )

    account_id = account["account_id"]

    # Main loop — stays on the agent list until the user exits
    while True:
        # 4. List agents
        print(f"\nFetching Bedrock agents from account {account_id} ({region})...")
        try:
            agents = list_agents(session, region)
        except Exception as exc:
            print(f"\n✗ Unable to list agents: {exc}")
            return 1

        if not agents:
            print(f"\n✗ No Bedrock agents found in account {account_id}.")
            return 0

        # 5. Select agent (0 / Back = exit)
        selected_agent = choose_from_list(
            "Select Bedrock Agent",
            agents,
            display_func=format_agent_display,
            allow_back=True,
        )
        if not selected_agent:
            # User typed 0 / Back
            return 0

        agent_id = selected_agent["agentId"]
        agent_name = selected_agent["agentName"]

        # 6. Choose enable or disable
        print("\nCache Action:")
        print("  1. Enable prompt caching (additionalModelRequestFields)")
        print("  2. Disable prompt caching (revert to default)")

        action_choice = input("\nChoice [1]: ").strip() or "1"
        if action_choice not in ("1", "2"):
            print("\n✗ Invalid choice.")
            continue

        action_label = "Enable" if action_choice == "1" else "Disable"

        # 7. TTL selection (only when enabling)
        ttl: str | None = None
        ttl_label = "N/A"
        if action_choice == "1":
            print("\nCache TTL:")
            print("  1. 5 minutes (default)")
            print("  2. 1 hour")

            ttl_choice = input("\nChoice [1]: ").strip() or "1"
            if ttl_choice == "2":
                ttl = "1h"
                ttl_label = "1 hour"
            else:
                ttl = None
                ttl_label = "5 minutes (default)"

        # 8. Summary
        print(f"\nAWS Bedrock Agent Cache Manager — Summary")
        print("=" * 42)
        print(f"  Account       : {account['profile']} ({account_id})")
        print(f"  Region        : {region}")
        print(f"  Agent Name    : {agent_name}")
        print(f"  Agent ID      : {agent_id}")
        print(f"  Action        : {action_label} prompt caching")
        if action_choice == "1":
            print(f"  Cache TTL     : {ttl_label}")

        # 9. Confirm
        confirm = input("\nProceed? [y/N]: ").strip().lower()
        if confirm not in ("y", "yes"):
            print("\nOperation cancelled.")
            continue

        # 10. Execute
        if action_choice == "1":
            print(f"\nEnabling prompt caching on agent '{agent_name}'...")
            try:
                result = enable_agent_cache(session, agent_id, region, ttl=ttl)
                alias_msg = (
                    f"Alias routed to DRAFT."
                    if result["alias_updated"]
                    else "No alias found — agent is live on DRAFT but no alias was updated."
                )
                print(
                    f"\n✓ Prompt caching ENABLED on agent '{result['agent_name']}'. "
                    f"Status: {result['status']} | Routed to: {result['routed_to']} | {alias_msg}"
                )
            except Exception as exc:
                print(f"\n✗ Failed to enable prompt caching: {exc}")
        else:
            print(f"\nDisabling prompt caching on agent '{agent_name}'...")
            try:
                result = disable_agent_cache(session, agent_id, region)
                alias_msg = (
                    f"Alias routed to DRAFT."
                    if result["alias_updated"]
                    else "No alias found — agent is live on DRAFT but no alias was updated."
                )
                print(
                    f"\n✓ Prompt caching DISABLED on agent '{result['agent_name']}'. "
                    f"Status: {result['status']} | Routed to: {result['routed_to']} | {alias_msg}"
                )
            except Exception as exc:
                print(f"\n✗ Failed to disable prompt caching: {exc}")


def main() -> int:
    try:
        return run_bedrock_agent_cache()
    except KeyboardInterrupt:
        print("\n\nOperation cancelled.")
        return 130
    except Exception as exc:
        print(f"\nUnexpected error: {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
