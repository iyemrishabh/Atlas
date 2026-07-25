"""EventBridge publisher for Atlas lifecycle events.

All Atlas events are published to a custom event bus with a standardized
envelope format. Events include lob_id for LOB-scoped filtering.
"""

from __future__ import annotations

import json
from typing import Any

import boto3

from atlas.common.config import get_config
from atlas.common.logger import get_logger

logger = get_logger(__name__)


class EventPublisher:
    """Publishes lifecycle events to the Atlas EventBridge bus."""

    def __init__(
        self,
        event_bus_name: str | None = None,
        event_source: str | None = None,
    ) -> None:
        config = get_config()
        self._event_bus_name = event_bus_name or config.event_bus_name
        self._event_source = event_source or config.event_source
        self._client = boto3.client("events", region_name=config.aws_region)

    def _publish(self, detail_type: str, detail: dict[str, Any]) -> str:
        """Publish an event to EventBridge.

        Args:
            detail_type: Event type, e.g. 'AccountRegistered'
            detail: Event payload (must be JSON-serializable)

        Returns:
            EventBridge event ID.
        """
        response = self._client.put_events(
            Entries=[
                {
                    "Source": self._event_source,
                    "DetailType": detail_type,
                    "Detail": json.dumps(detail, default=str),
                    "EventBusName": self._event_bus_name,
                }
            ]
        )

        # Check for failed entries
        failed = response.get("FailedEntryCount", 0)
        if failed > 0:
            entries = response.get("Entries", [])
            error_msg = entries[0].get("ErrorMessage", "Unknown") if entries else "Unknown"
            logger.error(
                "Failed to publish event",
                extra={"detail_type": detail_type, "error": error_msg},
            )
            return ""

        event_id = response["Entries"][0]["EventId"]
        logger.info(
            "Event published",
            extra={"detail_type": detail_type, "event_id": event_id},
        )
        return event_id

    # --- Account lifecycle events ---

    def publish_account_registered(
        self,
        lob_id: str,
        lob_prefix: str,
        account_id: str,
        account_alias: str,
        account_type: str,
        environments: list[str],
        regions: list[str],
    ) -> str:
        """Publish when a LOB registers a new account.

        This is the primary trigger for the deployment pipeline.
        """
        return self._publish(
            detail_type="AccountRegistered",
            detail={
                "lob_id": lob_id,
                "lob_prefix": lob_prefix,
                "account_id": account_id,
                "account_alias": account_alias,
                "account_type": account_type,
                "environments": environments,
                "regions": regions,
            },
        )

    def publish_account_onboarding_complete(
        self,
        lob_id: str,
        account_id: str,
        deployment_id: str,
        total_targets: int,
        succeeded_targets: int,
        failed_targets: int,
    ) -> str:
        """Publish when all components are deployed to an account."""
        return self._publish(
            detail_type="AccountOnboardingComplete",
            detail={
                "lob_id": lob_id,
                "account_id": account_id,
                "deployment_id": deployment_id,
                "total_targets": total_targets,
                "succeeded_targets": succeeded_targets,
                "failed_targets": failed_targets,
            },
        )

    # --- Deployment lifecycle events ---

    def publish_deployment_started(
        self,
        lob_id: str,
        deployment_id: str,
        total_targets: int,
    ) -> str:
        return self._publish(
            detail_type="DeploymentStarted",
            detail={
                "lob_id": lob_id,
                "deployment_id": deployment_id,
                "total_targets": total_targets,
            },
        )

    def publish_deployment_succeeded(
        self,
        lob_id: str,
        deployment_id: str,
        total_targets: int,
    ) -> str:
        return self._publish(
            detail_type="DeploymentSucceeded",
            detail={
                "lob_id": lob_id,
                "deployment_id": deployment_id,
                "total_targets": total_targets,
            },
        )

    def publish_deployment_failed(
        self,
        lob_id: str,
        deployment_id: str,
        failed_targets: int,
        total_targets: int,
    ) -> str:
        return self._publish(
            detail_type="DeploymentFailed",
            detail={
                "lob_id": lob_id,
                "deployment_id": deployment_id,
                "failed_targets": failed_targets,
                "total_targets": total_targets,
            },
        )

    # --- Component lifecycle events ---

    def publish_component_deploy_started(
        self,
        lob_id: str,
        deployment_id: str,
        component_name: str,
        account_id: str,
        environment: str,
        region: str,
    ) -> str:
        return self._publish(
            detail_type="ComponentDeployStarted",
            detail={
                "lob_id": lob_id,
                "deployment_id": deployment_id,
                "component_name": component_name,
                "account_id": account_id,
                "environment": environment,
                "region": region,
            },
        )

    def publish_component_deploy_succeeded(
        self,
        lob_id: str,
        deployment_id: str,
        component_name: str,
        account_id: str,
        environment: str,
        region: str,
        stack_id: str,
    ) -> str:
        return self._publish(
            detail_type="ComponentDeploySucceeded",
            detail={
                "lob_id": lob_id,
                "deployment_id": deployment_id,
                "component_name": component_name,
                "account_id": account_id,
                "environment": environment,
                "region": region,
                "stack_id": stack_id,
            },
        )

    def publish_component_deploy_failed(
        self,
        lob_id: str,
        deployment_id: str,
        component_name: str,
        account_id: str,
        environment: str,
        region: str,
        error: str,
    ) -> str:
        return self._publish(
            detail_type="ComponentDeployFailed",
            detail={
                "lob_id": lob_id,
                "deployment_id": deployment_id,
                "component_name": component_name,
                "account_id": account_id,
                "environment": environment,
                "region": region,
                "error": error,
            },
        )

    # --- Organization events ---

    def publish_unmapped_account_detected(
        self,
        account_id: str,
        account_name: str,
    ) -> str:
        """Publish when an Organizations event has no matching LOB prefix."""
        return self._publish(
            detail_type="UnmappedAccountDetected",
            detail={
                "account_id": account_id,
                "account_name": account_name,
                "message": "No LOB prefix matched this account name. Manual registration required.",
            },
        )
