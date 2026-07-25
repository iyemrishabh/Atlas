"""CloudFormation execution engine — deploys stacks cross-account."""

from __future__ import annotations

from typing import Any

import boto3

from atlas.common.config import get_config
from atlas.common.logger import get_logger

logger = get_logger(__name__)


class CloudFormationExecutor:
    """Deploys CloudFormation stacks into target accounts using cross-account roles.

    Stack naming convention: {lob_prefix}-{component_name}-{environment}
    Example: costopt-monitoring-alarms-prod

    Cross-account role: atlas-{prefix}-deployer
    Example: arn:aws:iam::111111111111:role/atlas-costopt-deployer
    """

    def __init__(self) -> None:
        self._config = get_config()
        self._sts_client = boto3.client("sts", region_name=self._config.aws_region)

    def deploy_stack(
        self,
        account_id: str,
        region: str,
        lob_prefix: str,
        component_name: str,
        environment: str,
        template_url: str,
        parameters: dict[str, str] | None = None,
        lob_id: str = "",
    ) -> dict[str, str]:
        """Deploy or update a CloudFormation stack in a target account.

        1. Assumes the cross-account IAM role in the target account
        2. Creates or updates the CloudFormation stack
        3. Returns the stack ID and name

        Args:
            account_id: Target AWS account ID
            region: Target AWS region
            lob_prefix: LOB prefix for stack naming
            component_name: Component being deployed
            environment: Target environment (dev, test, prod)
            template_url: S3 URL to the CloudFormation template
            parameters: CloudFormation parameters
            lob_id: LOB identifier for logging

        Returns:
            Dict with 'stack_id' and 'stack_name'.
        """
        logger.set_correlation(
            lob_id=lob_id,
            account_id=account_id,
            component_name=component_name,
        )

        stack_name = self._build_stack_name(lob_prefix, component_name, environment)

        # Assume cross-account role
        cf_client = self._get_cross_account_cf_client(
            account_id, region, lob_prefix
        )

        # Build CF parameters
        cf_parameters = self._build_cf_parameters(parameters or {})

        # Check if stack exists
        existing_stack = self._get_existing_stack(cf_client, stack_name)

        if existing_stack:
            return self._update_stack(
                cf_client, stack_name, template_url, cf_parameters
            )
        else:
            return self._create_stack(
                cf_client, stack_name, template_url, cf_parameters
            )

    def _get_cross_account_cf_client(
        self,
        account_id: str,
        region: str,
        lob_prefix: str,
    ) -> Any:
        """Assume the cross-account role and return a CF client."""
        role_arn = self._config.get_cross_account_role_arn(account_id, lob_prefix)

        logger.info(
            "Assuming cross-account role",
            extra={"role_arn": role_arn, "region": region},
        )

        response = self._sts_client.assume_role(
            RoleArn=role_arn,
            RoleSessionName=f"atlas-deploy-{lob_prefix}",
            DurationSeconds=3600,
        )

        credentials = response["Credentials"]
        return boto3.client(
            "cloudformation",
            region_name=region,
            aws_access_key_id=credentials["AccessKeyId"],
            aws_secret_access_key=credentials["SecretAccessKey"],
            aws_session_token=credentials["SessionToken"],
        )

    def _create_stack(
        self,
        cf_client: Any,
        stack_name: str,
        template_url: str,
        parameters: list[dict[str, str]],
    ) -> dict[str, str]:
        """Create a new CloudFormation stack."""
        logger.info("Creating CloudFormation stack", extra={"stack_name": stack_name})

        response = cf_client.create_stack(
            StackName=stack_name,
            TemplateURL=template_url,
            Parameters=parameters,
            Capabilities=["CAPABILITY_IAM", "CAPABILITY_NAMED_IAM", "CAPABILITY_AUTO_EXPAND"],
            TimeoutInMinutes=self._config.stack_timeout_minutes,
            Tags=[
                {"Key": "atlas:managed", "Value": "true"},
                {"Key": "atlas:stack-name", "Value": stack_name},
            ],
            OnFailure="ROLLBACK",
        )

        return {
            "stack_id": response["StackId"],
            "stack_name": stack_name,
            "operation": "CREATE",
        }

    def _update_stack(
        self,
        cf_client: Any,
        stack_name: str,
        template_url: str,
        parameters: list[dict[str, str]],
    ) -> dict[str, str]:
        """Update an existing CloudFormation stack."""
        logger.info("Updating CloudFormation stack", extra={"stack_name": stack_name})

        try:
            response = cf_client.update_stack(
                StackName=stack_name,
                TemplateURL=template_url,
                Parameters=parameters,
                Capabilities=["CAPABILITY_IAM", "CAPABILITY_NAMED_IAM", "CAPABILITY_AUTO_EXPAND"],
            )
            return {
                "stack_id": response["StackId"],
                "stack_name": stack_name,
                "operation": "UPDATE",
            }
        except cf_client.exceptions.ClientError as e:
            error_msg = str(e)
            if "No updates are to be performed" in error_msg:
                logger.info("Stack already up to date", extra={"stack_name": stack_name})
                return {
                    "stack_id": stack_name,
                    "stack_name": stack_name,
                    "operation": "NO_CHANGE",
                }
            raise

    def _get_existing_stack(self, cf_client: Any, stack_name: str) -> dict | None:
        """Check if a stack already exists."""
        try:
            response = cf_client.describe_stacks(StackName=stack_name)
            stacks = response.get("Stacks", [])
            if stacks:
                status = stacks[0].get("StackStatus", "")
                # Don't try to update stacks in terminal failure states
                if status in ("DELETE_COMPLETE", "DELETE_IN_PROGRESS"):
                    return None
                return stacks[0]
            return None
        except cf_client.exceptions.ClientError:
            return None

    @staticmethod
    def _build_stack_name(
        lob_prefix: str,
        component_name: str,
        environment: str,
    ) -> str:
        """Build a deterministic CloudFormation stack name."""
        return f"{lob_prefix}-{component_name}-{environment}"

    @staticmethod
    def _build_cf_parameters(
        parameters: dict[str, str],
    ) -> list[dict[str, str]]:
        """Convert a flat dict to CloudFormation parameter format."""
        return [
            {"ParameterKey": key, "ParameterValue": value}
            for key, value in parameters.items()
        ]
