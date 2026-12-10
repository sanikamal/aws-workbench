from __future__ import annotations

from typing import Any
import boto3
from botocore.exceptions import BotoCoreError, ClientError


def get_bedrock_client(session: boto3.Session, region: str | None = None):
    """Return a Boto3 Bedrock client for the given session and region."""
    return session.client("bedrock", region_name=region or session.region_name)


def list_guardrails(session: boto3.Session, region: str | None = None) -> list[dict[str, Any]]:
    """List all guardrails in the specified AWS account and region with auto-pagination."""
    client = get_bedrock_client(session, region)
    guardrails: list[dict[str, Any]] = []
    next_token = None

    try:
        while True:
            kwargs = {}
            if next_token:
                kwargs["nextToken"] = next_token

            response = client.list_guardrails(**kwargs)
            guardrails.extend(response.get("guardrails", []))

            next_token = response.get("nextToken")
            if not next_token:
                break

    except (ClientError, BotoCoreError) as exc:
        raise RuntimeError(
            f"Unable to list Bedrock guardrails in region '{region or session.region_name}': {exc}"
        ) from exc

    return guardrails


def list_guardrail_versions(
    session: boto3.Session, guardrail_id: str, region: str | None = None
) -> list[dict[str, Any]]:
    """List all versions for a specific Bedrock guardrail identifier."""
    client = get_bedrock_client(session, region)
    versions: list[dict[str, Any]] = []
    next_token = None

    try:
        while True:
            kwargs = {"guardrailIdentifier": guardrail_id}
            if next_token:
                kwargs["nextToken"] = next_token

            response = client.list_guardrails(**kwargs)
            versions.extend(response.get("guardrails", []))

            next_token = response.get("nextToken")
            if not next_token:
                break

    except (ClientError, BotoCoreError) as exc:
        raise RuntimeError(
            f"Unable to list versions for guardrail '{guardrail_id}': {exc}"
        ) from exc

    return versions


def get_guardrail_details(
    session: boto3.Session,
    guardrail_id: str,
    version: str = "DRAFT",
    region: str | None = None,
) -> dict[str, Any]:
    """Fetch complete configuration details for a specific Bedrock guardrail and version."""
    client = get_bedrock_client(session, region)
    try:
        return client.get_guardrail(
            guardrailIdentifier=guardrail_id,
            guardrailVersion=version,
        )
    except (ClientError, BotoCoreError) as exc:
        raise RuntimeError(
            f"Unable to fetch guardrail details for '{guardrail_id}' (version '{version}'): {exc}"
        ) from exc


def prepare_guardrail_config(
    guardrail_detail: dict[str, Any],
    name: str | None = None,
    description: str | None = None,
    kms_key_id: str | None = None,
) -> dict[str, Any]:
    """
    Transform a GetGuardrail API response structure into CreateGuardrail/UpdateGuardrail kwargs.
    """
    kwargs: dict[str, Any] = {
        "name": name or guardrail_detail.get("name", ""),
        "blockedInputMessaging": guardrail_detail.get(
            "blockedInputMessaging", "Operation blocked by security policy."
        ),
        "blockedOutputsMessaging": guardrail_detail.get(
            "blockedOutputsMessaging", "Operation blocked by security policy."
        ),
    }

    desc = description if description is not None else guardrail_detail.get("description")
    if desc:
        kwargs["description"] = desc

    if kms_key_id:
        kwargs["kmsKeyId"] = kms_key_id

    passthrough_keys = ("inputAction", "outputAction", "inputEnabled", "outputEnabled")

    # Topic Policy
    topic_policy = guardrail_detail.get("topicPolicy")
    if topic_policy and "topics" in topic_policy and topic_policy["topics"]:
        topics_config = []
        for topic in topic_policy["topics"]:
            t_cfg = {
                "name": topic["name"],
                "definition": topic["definition"],
                "type": topic.get("type", "DENY"),
            }
            if "examples" in topic and topic["examples"]:
                t_cfg["examples"] = topic["examples"]
            for k in passthrough_keys:
                if k in topic and topic[k] is not None:
                    t_cfg[k] = topic[k]
            topics_config.append(t_cfg)

        topic_policy_config: dict[str, Any] = {"topicsConfig": topics_config}
        if "tierConfig" in topic_policy and topic_policy["tierConfig"]:
            topic_policy_config["tierConfig"] = topic_policy["tierConfig"]
        kwargs["topicPolicyConfig"] = topic_policy_config

    # Content Policy
    content_policy = guardrail_detail.get("contentPolicy")
    if content_policy and "filters" in content_policy and content_policy["filters"]:
        filters_config = []
        for flt in content_policy["filters"]:
            f_cfg = {
                "type": flt["type"],
                "inputStrength": flt["inputStrength"],
                "outputStrength": flt["outputStrength"],
            }
            for list_key in ("inputModalities", "outputModalities"):
                if list_key in flt and flt[list_key]:
                    f_cfg[list_key] = flt[list_key]
            for k in passthrough_keys:
                if k in flt and flt[k] is not None:
                    f_cfg[k] = flt[k]
            filters_config.append(f_cfg)
        kwargs["contentPolicyConfig"] = {"filtersConfig": filters_config}

    # Word Policy
    word_policy = guardrail_detail.get("wordPolicy")
    if word_policy:
        word_policy_config: dict[str, Any] = {}
        if "words" in word_policy and word_policy["words"]:
            words_config = []
            for w in word_policy["words"]:
                w_cfg = {"text": w["text"]}
                for k in passthrough_keys:
                    if k in w and w[k] is not None:
                        w_cfg[k] = w[k]
                words_config.append(w_cfg)
            word_policy_config["wordsConfig"] = words_config

        if "managedWordLists" in word_policy and word_policy["managedWordLists"]:
            managed_config = []
            for mw in word_policy["managedWordLists"]:
                mw_cfg = {"type": mw["type"]}
                for k in passthrough_keys:
                    if k in mw and mw[k] is not None:
                        mw_cfg[k] = mw[k]
                managed_config.append(mw_cfg)
            word_policy_config["managedWordListsConfig"] = managed_config

        if word_policy_config:
            kwargs["wordPolicyConfig"] = word_policy_config

    # Sensitive Information Policy
    sensitive_policy = guardrail_detail.get("sensitiveInformationPolicy")
    if sensitive_policy:
        sensitive_config: dict[str, Any] = {}
        if "piiEntities" in sensitive_policy and sensitive_policy["piiEntities"]:
            pii_config = []
            for pii in sensitive_policy["piiEntities"]:
                p_cfg = {"type": pii["type"], "action": pii["action"]}
                for k in passthrough_keys:
                    if k in pii and pii[k] is not None:
                        p_cfg[k] = pii[k]
                pii_config.append(p_cfg)
            sensitive_config["piiEntitiesConfig"] = pii_config

        if "regexes" in sensitive_policy and sensitive_policy["regexes"]:
            regexes_config = []
            for reg in sensitive_policy["regexes"]:
                r_cfg = {"name": reg["name"], "pattern": reg["pattern"], "action": reg["action"]}
                if "description" in reg and reg["description"]:
                    r_cfg["description"] = reg["description"]
                for k in passthrough_keys:
                    if k in reg and reg[k] is not None:
                        r_cfg[k] = reg[k]
                regexes_config.append(r_cfg)
            sensitive_config["regexesConfig"] = regexes_config

        if sensitive_config:
            kwargs["sensitiveInformationPolicyConfig"] = sensitive_config

    # Contextual Grounding Policy
    grounding_policy = guardrail_detail.get("contextualGroundingPolicy")
    if grounding_policy and "filters" in grounding_policy and grounding_policy["filters"]:
        filters_config = []
        for cg in grounding_policy["filters"]:
            cg_cfg = {"type": cg["type"], "threshold": cg["threshold"]}
            for k in passthrough_keys:
                if k in cg and cg[k] is not None:
                    cg_cfg[k] = cg[k]
            filters_config.append(cg_cfg)
        kwargs["contextualGroundingPolicyConfig"] = {"filtersConfig": filters_config}

    return kwargs


def copy_guardrail(
    source_session: boto3.Session,
    source_guardrail_id: str,
    destination_session: boto3.Session,
    destination_guardrail_name: str | None = None,
    source_version: str = "DRAFT",
    source_region: str | None = None,
    destination_region: str | None = None,
    publish_version: bool = False,
    existing_destination_guardrail_id: str | None = None,
    kms_key_id: str | None = None,
) -> dict[str, Any]:
    """Copy or update a Bedrock Guardrail between accounts/regions."""
    source_details = get_guardrail_details(
        session=source_session,
        guardrail_id=source_guardrail_id,
        version=source_version,
        region=source_region,
    )

    dest_client = get_bedrock_client(destination_session, destination_region)
    target_name = destination_guardrail_name or source_details.get("name")
    config_kwargs = prepare_guardrail_config(
        guardrail_detail=source_details,
        name=target_name,
        kms_key_id=kms_key_id,
    )

    try:
        if existing_destination_guardrail_id:
            config_kwargs["guardrailIdentifier"] = existing_destination_guardrail_id
            response = dest_client.update_guardrail(**config_kwargs)
            guardrail_id = response["guardrailId"]
            guardrail_arn = response["guardrailArn"]
            action_taken = "updated"
        else:
            response = dest_client.create_guardrail(**config_kwargs)
            guardrail_id = response["guardrailId"]
            guardrail_arn = response["guardrailArn"]
            action_taken = "created"

        version_created = response.get("version", "DRAFT")

        if publish_version:
            ver_resp = dest_client.create_guardrail_version(
                guardrailIdentifier=guardrail_id,
                description=f"Copied from source guardrail '{source_guardrail_id}' (v{source_version})",
            )
            version_created = ver_resp.get("version", version_created)

        return {
            "guardrail_id": guardrail_id,
            "guardrail_arn": guardrail_arn,
            "version": version_created,
            "name": target_name,
            "action": action_taken,
        }

    except (ClientError, BotoCoreError) as exc:
        raise RuntimeError(
            f"Failed to copy guardrail to destination account/region: {exc}"
        ) from exc