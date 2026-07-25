"""AWS Organizations trigger — handles CreateAccountResult events.

This Lambda handler fires when a new account is created in AWS Organizations.
It parses the account name for a LOB prefix, and if a match is found,
auto-registers the account and triggers the deployment pipeline.
"""

from __future__ import annotations

from typing import Any

from atlas.common.logger import configure_logging, get_logger
from atlas.events.publisher import EventPublisher
from atlas.models.account import AccountType
from atlas.registry.account_service import AccountService
from atlas.registry.lob_service import LobService

logger = get_logger(__name__)


def handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    """Lambda handler for Organizations CreateAccountResult events.

    Expected event structure (from AWS Organizations via EventBridge):
    {
        "source": "aws.organizations",
        "detail-type": "AWS API Call via CloudTrail",
        "detail": {
            "eventName": "CreateAccountResult",
            "serviceEventDetails": {
                "createAccountStatus": {
                    "accountId": "111111111111",
                    "accountName": "costopt-prod-useast1",
                    "state": "SUCCEEDED"
                }
            }
        }
    }

    Account naming convention for auto-detection:
        {lob_prefix}-{account_type}-{region_short}
        e.g., "costopt-prod-useast1", "secops-dev-euwest1"
    """
    configure_logging()

    detail = event.get("detail", {})
    service_details = detail.get("serviceEventDetails", {})
    account_status = service_details.get("createAccountStatus", {})

    account_id = account_status.get("accountId", "")
    account_name = account_status.get("accountName", "")
    state = account_status.get("state", "")

    if state != "SUCCEEDED":
        logger.info(
            "Ignoring non-successful account creation",
            extra={"account_id": account_id, "state": state},
        )
        return {"status": "IGNORED", "reason": f"Account creation state: {state}"}

    logger.info(
        "Organizations CreateAccountResult received",
        extra={"account_id": account_id, "account_name": account_name},
    )

    # Parse account name for LOB prefix
    lob_prefix = _extract_prefix(account_name)
    if not lob_prefix:
        logger.warning(
            "Could not extract LOB prefix from account name",
            extra={"account_name": account_name},
        )
        publisher = EventPublisher()
        publisher.publish_unmapped_account_detected(account_id, account_name)
        return {
            "status": "UNMAPPED",
            "account_id": account_id,
            "account_name": account_name,
        }

    # Look up LOB by prefix
    lob_service = LobService()
    lob = lob_service.resolve_lob_by_prefix(lob_prefix)

    if lob is None:
        logger.warning(
            "No LOB found for prefix",
            extra={"prefix": lob_prefix, "account_name": account_name},
        )
        publisher = EventPublisher()
        publisher.publish_unmapped_account_detected(account_id, account_name)
        return {
            "status": "UNMAPPED",
            "prefix": lob_prefix,
            "account_id": account_id,
        }

    if not lob.is_active():
        logger.warning(
            "LOB is not active — skipping auto-registration",
            extra={"lob_id": lob.lob_id, "lob_status": lob.status.value},
        )
        return {
            "status": "SKIPPED",
            "reason": f"LOB '{lob.lob_id}' is {lob.status.value}",
        }

    # Parse account type and determine defaults
    account_type = _extract_account_type(account_name)
    environments = _default_environments(account_type)
    regions = _default_regions()

    # Auto-register the account (this triggers deployment via EventBridge)
    account_service = AccountService()
    account_service.register_account(
        lob_id=lob.lob_id,
        account_id=account_id,
        account_alias=account_name,
        account_type=account_type,
        environments=environments,
        regions=regions,
    )

    logger.info(
        "Account auto-registered from Organizations event",
        extra={
            "lob_id": lob.lob_id,
            "account_id": account_id,
            "account_type": account_type.value,
        },
    )

    return {
        "status": "REGISTERED",
        "lob_id": lob.lob_id,
        "account_id": account_id,
        "account_type": account_type.value,
    }


def _extract_prefix(account_name: str) -> str | None:
    """Extract the LOB prefix from an account name.

    Convention: {prefix}-{type}-{region_short}
    Example: "costopt-prod-useast1" → "costopt"
    """
    if not account_name:
        return None

    parts = account_name.split("-")
    if len(parts) < 2:
        return None

    return parts[0]


def _extract_account_type(account_name: str) -> AccountType:
    """Infer account type from account name.

    Example: "costopt-prod-useast1" → PRODUCTION
    """
    name_lower = account_name.lower()

    type_mapping = {
        "prod": AccountType.PRODUCTION,
        "staging": AccountType.STAGING,
        "stg": AccountType.STAGING,
        "dev": AccountType.DEVELOPMENT,
        "sandbox": AccountType.SANDBOX,
        "sbx": AccountType.SANDBOX,
    }

    for keyword, account_type in type_mapping.items():
        if keyword in name_lower:
            return account_type

    return AccountType.DEVELOPMENT  # default


def _default_environments(account_type: AccountType) -> list[str]:
    """Return default environments based on account type."""
    env_mapping = {
        AccountType.SANDBOX: ["dev"],
        AccountType.DEVELOPMENT: ["dev", "test"],
        AccountType.STAGING: ["staging"],
        AccountType.PRODUCTION: ["dev", "test", "prod"],
    }
    return env_mapping.get(account_type, ["dev"])


def _default_regions() -> list[str]:
    """Return default deployment regions."""
    return ["us-east-1", "eu-west-1", "ap-south-1", "us-west-2"]
