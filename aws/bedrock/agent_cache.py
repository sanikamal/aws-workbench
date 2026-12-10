from __future__ import annotations

import time
from typing import Any

import boto3
from botocore.exceptions import BotoCoreError, ClientError


def get_bedrock_agent_client(session: boto3.Session, region: str | None = None):
    """Return a Boto3 bedrock-agent client for the given session and region."""
    return session.client("bedrock-agent", region_name=region or session.region_name)


def list_agents(session: boto3.Session, region: str | None = None) -> list[dict[str, Any]]:
    """List all Bedrock agents in the account with auto-pagination."""
    client = get_bedrock_agent_client(session, region)
    agents: list[dict[str, Any]] = []
    next_token = None

    try:
        while True:
            kwargs: dict[str, Any] = {}
            if next_token:
                kwargs["nextToken"] = next_token

            response = client.list_agents(**kwargs)
            agents.extend(response.get("agentSummaries", []))

            next_token = response.get("nextToken")
            if not next_token:
                break

    except (ClientError, BotoCoreError) as exc:
        raise RuntimeError(
            f"Unable to list Bedrock agents in region '{region or session.region_name}': {exc}"
        ) from exc

    return agents


def get_agent(session: boto3.Session, agent_id: str, region: str | None = None) -> dict[str, Any]:
    """Fetch full agent details for the given agent ID."""
    client = get_bedrock_agent_client(session, region)
    try:
        response = client.get_agent(agentId=agent_id)
        return response["agent"]
    except (ClientError, BotoCoreError) as exc:
        raise RuntimeError(f"Unable to fetch Bedrock agent '{agent_id}': {exc}") from exc


def prepare_and_poll(
    client,
    agent_id: str,
    max_attempts: int = 24,
    sleep_seconds: int = 5,
) -> str:
    """
    Call prepare_agent and poll until PREPARED or FAILED.

    Returns the final status string on success.
    Raises RuntimeError on FAILED and TimeoutError when attempts are exhausted.
    """
    client.prepare_agent(agentId=agent_id)

    for _ in range(max_attempts):
        status = client.get_agent(agentId=agent_id)["agent"]["agentStatus"]
        print(f"  Status: {status}")

        if status == "PREPARED":
            return status

        if status == "FAILED":
            raise RuntimeError(
                f"Agent '{agent_id}' preparation failed — check the AWS console."
            )

        time.sleep(sleep_seconds)

    raise TimeoutError(f"Timed out waiting for agent '{agent_id}' to reach PREPARED status.")


def enable_agent_cache(
    session: boto3.Session, agent_id: str, region: str | None = None
) -> dict[str, Any]:
    """
    Enable prompt caching on a Bedrock Agent via additionalModelRequestFields.

    Retrieves current agent configuration, calls update_agent with the
    ORCHESTRATION prompt override and cache_control set to ephemeral,
    then prepares the agent and polls until PREPARED.

    Returns a dict with agent_id, agent_name, status, and action.
    """
    client = get_bedrock_agent_client(session, region)
    agent = get_agent(session, agent_id, region)

    # Retrieve existing prompt configurations from the agent.
    existing_configs: list[dict[str, Any]] = (
        agent.get("promptOverrideConfiguration", {}).get("promptConfigurations", [])
    )

    # Separate the ORCHESTRATION entry (if any) from the rest.
    orchestration_entry: dict[str, Any] | None = None
    other_configs: list[dict[str, Any]] = []
    for config in existing_configs:
        if config.get("promptType") == "ORCHESTRATION":
            orchestration_entry = config
        else:
            other_configs.append(config)

    # Build the new ORCHESTRATION config.
    if orchestration_entry is not None:
        # Start from the existing entry so all current fields are preserved.
        new_orchestration: dict[str, Any] = dict(orchestration_entry)
    else:
        # No existing entry — build a minimal one.
        new_orchestration = {
            "promptType": "ORCHESTRATION",
            "promptCreationMode": "OVERRIDDEN",
            "promptState": "ENABLED",
        }

    # Merge in (or overwrite) the cache_control field only.
    new_orchestration["additionalModelRequestFields"] = {
        "cache_control": {"type": "ephemeral"}
    }

    new_prompt_configurations = other_configs + [new_orchestration]

    update_kwargs: dict[str, Any] = {
        "agentId": agent_id,
        "agentName": agent["agentName"],
        "foundationModel": agent["foundationModel"],
        "agentResourceRoleArn": agent["agentResourceRoleArn"],
        "instruction": agent.get("instruction", ""),
        "promptOverrideConfiguration": {
            "promptConfigurations": new_prompt_configurations,
        },
    }

    if "idleSessionTTLInSeconds" in agent:
        update_kwargs["idleSessionTTLInSeconds"] = agent["idleSessionTTLInSeconds"]

    try:
        client.update_agent(**update_kwargs)
    except (ClientError, BotoCoreError) as exc:
        raise RuntimeError(f"Unable to update agent '{agent_id}': {exc}") from exc

    final_status = prepare_and_poll(client, agent_id)

    return {
        "agent_id": agent_id,
        "agent_name": agent["agentName"],
        "status": final_status,
        "action": "enabled",
    }


def disable_agent_cache(
    session: boto3.Session, agent_id: str, region: str | None = None
) -> dict[str, Any]:
    """
    Disable prompt caching on a Bedrock Agent by reverting to empty promptConfigurations.

    Retrieves current agent configuration, calls update_agent with an empty
    promptConfigurations list (Bedrock default), then prepares the agent and
    polls until PREPARED.

    Returns a dict with agent_id, agent_name, status, and action.
    """
    client = get_bedrock_agent_client(session, region)
    agent = get_agent(session, agent_id, region)

    update_kwargs: dict[str, Any] = {
        "agentId": agent_id,
        "agentName": agent["agentName"],
        "foundationModel": agent["foundationModel"],
        "agentResourceRoleArn": agent["agentResourceRoleArn"],
        "instruction": agent.get("instruction", ""),
        "promptOverrideConfiguration": {"promptConfigurations": []},
    }

    if "idleSessionTTLInSeconds" in agent:
        update_kwargs["idleSessionTTLInSeconds"] = agent["idleSessionTTLInSeconds"]

    try:
        client.update_agent(**update_kwargs)
    except (ClientError, BotoCoreError) as exc:
        raise RuntimeError(f"Unable to update agent '{agent_id}': {exc}") from exc

    final_status = prepare_and_poll(client, agent_id)

    return {
        "agent_id": agent_id,
        "agent_name": agent["agentName"],
        "status": final_status,
        "action": "disabled",
    }
