"""Step Functions workflow orchestrator — starts and monitors deployment executions."""

from __future__ import annotations

import json
from typing import Any

import boto3

from atlas.common.config import get_config
from atlas.common.logger import get_logger

logger = get_logger(__name__)


class WorkflowOrchestrator:
    """Interface to AWS Step Functions for deployment orchestration.

    Starts execution of the deployment state machine and provides
    methods to query execution status.
    """

    def __init__(self, state_machine_arn: str | None = None) -> None:
        config = get_config()
        self._state_machine_arn = state_machine_arn or config.state_machine_arn
        self._client = boto3.client("stepfunctions", region_name=config.aws_region)

    def start_deployment(
        self,
        deployment_id: str,
        lob_id: str,
        lob_prefix: str,
        phases: list[dict[str, Any]],
        target_accounts: list[str],
        environments: list[str],
        regions: list[str],
        component_version_overrides: dict[str, str] | None = None,
    ) -> str:
        """Start a Step Functions execution for a deployment.

        Args:
            deployment_id: Unique deployment identifier.
            lob_id: LOB that owns this deployment.
            lob_prefix: LOB prefix for stack naming.
            phases: Ordered list of phase dicts with component groupings.
            target_accounts: AWS account IDs to deploy to.
            environments: Target environments.
            regions: Target AWS regions.
            component_version_overrides: Version overrides for rollback.

        Returns:
            Step Functions execution ARN.
        """
        execution_input = {
            "deployment_id": deployment_id,
            "lob_id": lob_id,
            "lob_prefix": lob_prefix,
            "phases": phases,
            "target_accounts": target_accounts,
            "environments": environments,
            "regions": regions,
            "component_version_overrides": component_version_overrides or {},
        }

        response = self._client.start_execution(
            stateMachineArn=self._state_machine_arn,
            name=deployment_id,
            input=json.dumps(execution_input, default=str),
        )

        execution_arn = response["executionArn"]

        logger.info(
            "Step Functions execution started",
            extra={
                "deployment_id": deployment_id,
                "execution_arn": execution_arn,
                "phase_count": len(phases),
            },
        )

        return execution_arn

    def get_execution_status(self, execution_arn: str) -> dict[str, Any]:
        """Get the current status of a Step Functions execution.

        Returns:
            Dict with 'status', 'start_date', 'stop_date', and optionally 'error'.
        """
        response = self._client.describe_execution(executionArn=execution_arn)

        result: dict[str, Any] = {
            "status": response["status"],
            "start_date": response.get("startDate"),
            "stop_date": response.get("stopDate"),
        }

        if response["status"] == "FAILED":
            result["error"] = response.get("error", "Unknown")
            result["cause"] = response.get("cause", "Unknown")

        return result

    def stop_execution(self, execution_arn: str, reason: str = "Cancelled by user") -> None:
        """Stop a running Step Functions execution."""
        self._client.stop_execution(
            executionArn=execution_arn,
            cause=reason,
        )

        logger.warning(
            "Step Functions execution stopped",
            extra={"execution_arn": execution_arn, "reason": reason},
        )
