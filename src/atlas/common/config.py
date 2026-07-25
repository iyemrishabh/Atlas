"""Environment-based configuration for Atlas.

All configuration is read from environment variables, with sensible defaults
for local development. Lambda functions set these via the SAM template.

Usage:
    from atlas.common.config import get_config

    config = get_config()
    table_name = config.lobs_table_name
"""

from __future__ import annotations

import os
from functools import lru_cache

from pydantic import BaseModel, Field


class AtlasConfig(BaseModel):
    """Centralized configuration loaded from environment variables."""

    # --- DynamoDB table names ---
    lobs_table_name: str = Field(
        default="atlas-lobs",
        description="DynamoDB table for LOB metadata",
    )
    account_registry_table_name: str = Field(
        default="atlas-account-registry",
        description="DynamoDB table for account-to-LOB mappings",
    )
    component_catalog_table_name: str = Field(
        default="atlas-component-catalog",
        description="DynamoDB table for LOB component registrations",
    )
    deployments_table_name: str = Field(
        default="atlas-deployments",
        description="DynamoDB table for deployment state",
    )
    deployment_targets_table_name: str = Field(
        default="atlas-deployment-targets",
        description="DynamoDB table for per-target deployment status",
    )

    # --- EventBridge ---
    event_bus_name: str = Field(
        default="atlas-events",
        description="Custom EventBridge event bus name",
    )
    event_source: str = Field(
        default="atlas",
        description="EventBridge event source identifier",
    )

    # --- Step Functions ---
    state_machine_arn: str = Field(
        default="",
        description="ARN of the deployment orchestrator state machine",
    )

    # --- Cross-account ---
    cross_account_role_name_pattern: str = Field(
        default="atlas-{prefix}-deployer",
        description="IAM role name pattern for cross-account deployment. {prefix} is replaced with LOB prefix.",
    )

    # --- General ---
    aws_region: str = Field(
        default="us-east-1",
        description="Default AWS region for Atlas control plane",
    )
    log_level: str = Field(
        default="INFO",
        description="Logging level (DEBUG, INFO, WARNING, ERROR)",
    )
    stage: str = Field(
        default="dev",
        description="Deployment stage (dev, test, prod)",
    )

    # --- Deployment limits ---
    max_concurrent_targets: int = Field(
        default=10,
        description="Max parallel CloudFormation deployments per phase",
    )
    stack_timeout_minutes: int = Field(
        default=30,
        description="CloudFormation stack operation timeout in minutes",
    )

    def get_cross_account_role_name(self, prefix: str) -> str:
        """Build the cross-account IAM role name for a LOB."""
        return self.cross_account_role_name_pattern.replace("{prefix}", prefix)

    def get_cross_account_role_arn(self, account_id: str, prefix: str) -> str:
        """Build the full ARN for the cross-account IAM role."""
        role_name = self.get_cross_account_role_name(prefix)
        return f"arn:aws:iam::{account_id}:role/{role_name}"


def _load_config_from_env() -> AtlasConfig:
    """Load configuration from environment variables.

    Environment variable names follow the pattern:
    ATLAS_{FIELD_NAME_UPPER}

    Example: ATLAS_LOBS_TABLE_NAME, ATLAS_EVENT_BUS_NAME
    """
    env_values: dict[str, str | int] = {}
    prefix = "ATLAS_"

    for field_name in AtlasConfig.model_fields:
        env_key = f"{prefix}{field_name.upper()}"
        env_value = os.environ.get(env_key)
        if env_value is not None:
            # Handle integer fields
            field_info = AtlasConfig.model_fields[field_name]
            if field_info.annotation is int:
                env_values[field_name] = int(env_value)
            else:
                env_values[field_name] = env_value

    return AtlasConfig(**env_values)


@lru_cache(maxsize=1)
def get_config() -> AtlasConfig:
    """Get the singleton configuration instance.

    Configuration is loaded once from environment variables and cached.
    Call get_config.cache_clear() in tests to reset.
    """
    return _load_config_from_env()
