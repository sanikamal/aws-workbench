from __future__ import annotations

import time
from typing import Any

import boto3
from botocore.exceptions import BotoCoreError, ClientError


def _sanitize_prompt_config(config: dict) -> dict:
    """
    Strip fields that Bedrock rejects when promptCreationMode is DEFAULT.

    If promptCreationMode is "DEFAULT" (or absent), return only the two
    fields Bedrock accepts for DEFAULT entries: promptType and promptCreationMode.

    If promptCreationMode is "OVERRIDDEN", return the entry unchanged.
    """
    if config.get("promptCreationMode", "DEFAULT") == "OVERRIDDEN":
        return config
    return {
        "promptType": config["promptType"],
        "promptCreationMode": "DEFAULT",
    }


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


def create_and_route_version(client, agent_id: str) -> dict[str, Any]:
    """
    Publish a new agent version and update the first alias to route traffic to it.

    Steps:
      1. Call create_agent_version to publish a new version.
      2. List all aliases (auto-paginated).
      3. If at least one alias exists, update the first one to point at the new version.
      4. If no aliases exist, print a warning and skip the alias update.

    Returns a dict with 'version' (int) and 'alias_updated' (bool).
    """
    # 1. Publish new version.
    version_response = client.create_agent_version(agentId=agent_id)
    version_number = int(version_response["agentVersion"]["agentVersion"])
    print(f"  Published agent version: {version_number}")

    # 2. List all aliases with auto-pagination.
    aliases: list[dict[str, Any]] = []
    next_token = None
    while True:
        kwargs: dict[str, Any] = {"agentId": agent_id}
        if next_token:
            kwargs["nextToken"] = next_token
        alias_response = client.list_agent_aliases(**kwargs)
        aliases.extend(alias_response.get("agentAliasSummaries", []))
        next_token = alias_response.get("nextToken")
        if not next_token:
            break

    # 3. Update first alias, or warn if none exist.
    if not aliases:
        print(
            f"  ⚠ Warning: no alias found for agent '{agent_id}'. "
            f"Version {version_number} was published but no alias was updated."
        )
        return {"version": version_number, "alias_updated": False}

    first_alias = aliases[0]
    alias_id = first_alias["agentAliasId"]
    alias_name = first_alias["agentAliasName"]

    client.update_agent_alias(
        agentId=agent_id,
        agentAliasId=alias_id,
        agentAliasName=alias_name,
        routingConfiguration=[{"agentVersion": str(version_number)}],
    )
    print(f"  Alias '{alias_name}' ({alias_id}) now routes to version {version_number}.")

    return {"version": version_number, "alias_updated": True}


def enable_agent_cache(
    session: boto3.Session,
    agent_id: str,
    region: str | None = None,
    ttl: str | None = None,
) -> dict[str, Any]:
    """
    Enable prompt caching on a Bedrock Agent via additionalModelRequestFields.

    Retrieves current agent configuration, calls update_agent with the
    ORCHESTRATION prompt override and cache_control set to ephemeral,
    then prepares the agent and polls until PREPARED.

    Args:
        ttl: Optional TTL string. Pass '1h' to include a TTL of 1 hour in the
             cache_control field. Any other value (including None) uses the
             default ephemeral cache with no explicit TTL (Bedrock default: 5 min).

    Returns a dict with agent_id, agent_name, status, action, version, and alias_updated.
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

    # Sanitize non-ORCHESTRATION entries: strip fields that Bedrock rejects for DEFAULT mode.
    sanitized_other_configs = [_sanitize_prompt_config(c) for c in other_configs]

    # Build the new ORCHESTRATION config.
    if orchestration_entry is not None:
        # Start from the existing entry so all current fields are preserved.
        new_orchestration: dict[str, Any] = dict(orchestration_entry)
    else:
        # No existing entry — build a minimal one.
        new_orchestration = {
            "promptType": "ORCHESTRATION",
        }

    # The ORCHESTRATION entry must be OVERRIDDEN so that additionalModelRequestFields
    # is accepted by Bedrock.
    new_orchestration["promptCreationMode"] = "OVERRIDDEN"
    new_orchestration.setdefault("promptState", "ENABLED")

    # Build cache_control based on the requested TTL.
    if ttl == "1h":
        cache_control: dict[str, Any] = {"type": "ephemeral", "ttl": "1h"}
    else:
        cache_control = {"type": "ephemeral"}

    # Merge in (or overwrite) the cache_control field only.
    new_orchestration["additionalModelRequestFields"] = {"cache_control": cache_control}

    new_prompt_configurations = sanitized_other_configs + [new_orchestration]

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

    version_info = create_and_route_version(client, agent_id)

    return {
        "agent_id": agent_id,
        "agent_name": agent["agentName"],
        "status": final_status,
        "action": "enabled",
        "version": version_info["version"],
        "alias_updated": version_info["alias_updated"],
    }


def disable_agent_cache(
    session: boto3.Session, agent_id: str, region: str | None = None
) -> dict[str, Any]:
    """
    Disable prompt caching on a Bedrock Agent by removing only the ORCHESTRATION
    prompt configuration entry.

    Retrieves current agent configuration, drops the ORCHESTRATION entry (letting
    Bedrock use its built-in default for orchestration), and preserves every other
    prompt configuration (PRE_PROCESSING, POST_PROCESSING, etc.) byte-for-byte.

    Returns a dict with agent_id, agent_name, status, action, version, and alias_updated.
    """
    client = get_bedrock_agent_client(session, region)
    agent = get_agent(session, agent_id, region)

    # Retrieve existing prompt configurations from the agent.
    existing_configs: list[dict[str, Any]] = (
        agent.get("promptOverrideConfiguration", {}).get("promptConfigurations", [])
    )

    # Keep every entry that is NOT ORCHESTRATION, sanitized to strip fields that
    # Bedrock rejects for DEFAULT-mode entries.
    other_configs: list[dict[str, Any]] = [
        _sanitize_prompt_config(config)
        for config in existing_configs
        if config.get("promptType") != "ORCHESTRATION"
    ]

    update_kwargs: dict[str, Any] = {
        "agentId": agent_id,
        "agentName": agent["agentName"],
        "foundationModel": agent["foundationModel"],
        "agentResourceRoleArn": agent["agentResourceRoleArn"],
        "instruction": agent.get("instruction", ""),
        "promptOverrideConfiguration": {"promptConfigurations": other_configs},
    }

    if "idleSessionTTLInSeconds" in agent:
        update_kwargs["idleSessionTTLInSeconds"] = agent["idleSessionTTLInSeconds"]

    try:
        client.update_agent(**update_kwargs)
    except (ClientError, BotoCoreError) as exc:
        raise RuntimeError(f"Unable to update agent '{agent_id}': {exc}") from exc

    final_status = prepare_and_poll(client, agent_id)

    version_info = create_and_route_version(client, agent_id)

    return {
        "agent_id": agent_id,
        "agent_name": agent["agentName"],
        "status": final_status,
        "action": "disabled",
        "version": version_info["version"],
        "alias_updated": version_info["alias_updated"],
    }
