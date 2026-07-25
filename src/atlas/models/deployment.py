"""Deployment domain model — tracks orchestration of component deployments."""

from __future__ import annotations

from datetime import datetime, timezone

from pydantic import BaseModel, Field

from atlas.common.strenum import StrEnum


class DeploymentStatus(StrEnum):
    """Lifecycle status of a deployment."""

    PENDING = "PENDING"
    PLANNING = "PLANNING"
    IN_PROGRESS = "IN_PROGRESS"
    VALIDATING = "VALIDATING"
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"
    PARTIALLY_FAILED = "PARTIALLY_FAILED"
    ROLLING_BACK = "ROLLING_BACK"
    CANCELLED = "CANCELLED"


class DeploymentTrigger(StrEnum):
    """What initiated the deployment."""

    MANUAL = "MANUAL"
    ACCOUNT_REGISTRATION = "ACCOUNT_REGISTRATION"
    ORG_EVENT = "ORG_EVENT"
    SCHEDULED = "SCHEDULED"
    MANUAL_ROLLBACK = "MANUAL_ROLLBACK"


class Deployment(BaseModel):
    """Top-level orchestration unit representing a batch of deployments.

    A Deployment is created when a LOB registers a new account or manually
    triggers a deployment. It contains the full deployment matrix:
    components × accounts × environments × regions.

    The deployment tracks overall status while individual DeploymentTargets
    track each cell of the matrix.
    """

    deployment_id: str = Field(
        ...,
        description="Unique deployment identifier, e.g. 'dep-abc123'",
    )
    lob_id: str = Field(
        ...,
        description="LOB that owns this deployment",
    )
    status: DeploymentStatus = Field(
        default=DeploymentStatus.PENDING,
        description="Current deployment status",
    )
    trigger: DeploymentTrigger = Field(
        ...,
        description="What initiated this deployment",
    )
    target_accounts: list[str] = Field(
        ...,
        min_length=1,
        description="AWS account IDs to deploy to (must be registered to this LOB)",
    )
    components: list[str] = Field(
        ...,
        min_length=1,
        description="Component names to deploy",
    )
    component_version_overrides: dict[str, str] = Field(
        default_factory=dict,
        description="Optional version overrides for rollback, e.g. {'budget-alerts': '1.0'}",
    )
    environments: list[str] = Field(
        ...,
        min_length=1,
        description="Target environments, e.g. ['dev', 'test', 'prod']",
    )
    regions: list[str] = Field(
        ...,
        min_length=1,
        description="Target AWS regions",
    )
    total_targets: int = Field(
        default=0,
        description="Total number of deployment targets (matrix cells)",
    )
    succeeded_targets: int = Field(
        default=0,
        description="Number of targets that completed successfully",
    )
    failed_targets: int = Field(
        default=0,
        description="Number of targets that failed",
    )
    step_function_execution_arn: str | None = Field(
        default=None,
        description="ARN of the Step Functions execution orchestrating this deployment",
    )
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
    )
    updated_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
    )
    completed_at: datetime | None = Field(
        default=None,
        description="Timestamp when the deployment finished (success or failure)",
    )

    def calculate_total_targets(self) -> int:
        """Calculate the total deployment matrix size."""
        return (
            len(self.components)
            * len(self.target_accounts)
            * len(self.environments)
            * len(self.regions)
        )

    def is_terminal(self) -> bool:
        """Check if the deployment has reached a final state."""
        return self.status in (
            DeploymentStatus.SUCCEEDED,
            DeploymentStatus.FAILED,
            DeploymentStatus.PARTIALLY_FAILED,
            DeploymentStatus.CANCELLED,
        )

    def to_dynamo_item(self) -> dict:
        """Serialize to a flat dict suitable for DynamoDB."""
        item: dict = {
            "deployment_id": self.deployment_id,
            "lob_id": self.lob_id,
            "status": self.status.value,
            "trigger": self.trigger.value,
            "target_accounts": self.target_accounts,
            "components": self.components,
            "component_version_overrides": dict(self.component_version_overrides),
            "environments": self.environments,
            "regions": self.regions,
            "total_targets": self.total_targets,
            "succeeded_targets": self.succeeded_targets,
            "failed_targets": self.failed_targets,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
        }
        if self.step_function_execution_arn:
            item["step_function_execution_arn"] = self.step_function_execution_arn
        if self.completed_at:
            item["completed_at"] = self.completed_at.isoformat()
        return item

    @classmethod
    def from_dynamo_item(cls, item: dict) -> Deployment:
        """Deserialize from a DynamoDB item."""
        completed_at = None
        if item.get("completed_at"):
            completed_at = datetime.fromisoformat(item["completed_at"])

        return cls(
            deployment_id=item["deployment_id"],
            lob_id=item["lob_id"],
            status=DeploymentStatus(item["status"]),
            trigger=DeploymentTrigger(item["trigger"]),
            target_accounts=item["target_accounts"],
            components=item["components"],
            component_version_overrides=item.get("component_version_overrides", {}),
            environments=item["environments"],
            regions=item["regions"],
            total_targets=item.get("total_targets", 0),
            succeeded_targets=item.get("succeeded_targets", 0),
            failed_targets=item.get("failed_targets", 0),
            step_function_execution_arn=item.get("step_function_execution_arn"),
            created_at=datetime.fromisoformat(item["created_at"]),
            updated_at=datetime.fromisoformat(item["updated_at"]),
            completed_at=completed_at,
        )
