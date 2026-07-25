"""DeploymentTarget domain model — a single cell of the deployment matrix."""

from __future__ import annotations

from datetime import datetime, timezone

from pydantic import BaseModel, Field

from atlas.common.strenum import StrEnum


class TargetStatus(StrEnum):
    """Status of an individual deployment target."""

    PENDING = "PENDING"
    IN_PROGRESS = "IN_PROGRESS"
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"
    SKIPPED = "SKIPPED"
    ROLLED_BACK = "ROLLED_BACK"


class DeploymentTarget(BaseModel):
    """A single cell of the deployment matrix.

    Represents one component being deployed to one account in one
    environment in one region. This is the most granular unit of
    work in Atlas.

    Target key format: {account_id}#{environment}#{region}#{component_name}
    Example: "111111111111#prod#us-east-1#monitoring-alarms"
    """

    deployment_id: str = Field(
        ...,
        description="Parent deployment ID",
    )
    target_key: str = Field(
        ...,
        description="Composite key: account#env#region#component",
    )
    lob_id: str = Field(
        ...,
        description="LOB that owns this deployment",
    )
    account_id: str = Field(
        ...,
        description="Target AWS account ID",
    )
    environment: str = Field(
        ...,
        description="Target environment (dev, test, prod)",
    )
    region: str = Field(
        ...,
        description="Target AWS region",
    )
    component_name: str = Field(
        ...,
        description="Component being deployed",
    )
    component_version: str = Field(
        default="",
        description="Version of the component being deployed",
    )
    status: TargetStatus = Field(
        default=TargetStatus.PENDING,
        description="Current deployment status for this target",
    )
    stack_id: str | None = Field(
        default=None,
        description="CloudFormation stack ID once created",
    )
    stack_name: str | None = Field(
        default=None,
        description="CloudFormation stack name (prefix-component-env)",
    )
    error: str | None = Field(
        default=None,
        description="Error message if deployment failed",
    )
    started_at: datetime | None = Field(
        default=None,
        description="When deployment started for this target",
    )
    completed_at: datetime | None = Field(
        default=None,
        description="When deployment finished for this target",
    )

    @staticmethod
    def build_target_key(
        account_id: str,
        environment: str,
        region: str,
        component_name: str,
    ) -> str:
        """Build the composite sort key for DynamoDB."""
        return f"{account_id}#{environment}#{region}#{component_name}"

    @staticmethod
    def parse_target_key(target_key: str) -> dict[str, str]:
        """Parse a composite target key into its parts."""
        parts = target_key.split("#")
        if len(parts) != 4:
            msg = f"Invalid target key format: '{target_key}'. Expected 'account#env#region#component'"
            raise ValueError(msg)
        return {
            "account_id": parts[0],
            "environment": parts[1],
            "region": parts[2],
            "component_name": parts[3],
        }

    def is_terminal(self) -> bool:
        """Check if this target has reached a final state."""
        return self.status in (
            TargetStatus.SUCCEEDED,
            TargetStatus.FAILED,
            TargetStatus.SKIPPED,
            TargetStatus.ROLLED_BACK,
        )

    def mark_started(self) -> None:
        """Record that deployment has started for this target."""
        self.status = TargetStatus.IN_PROGRESS
        self.started_at = datetime.now(timezone.utc)

    def mark_succeeded(self, stack_id: str | None = None) -> None:
        """Record successful deployment."""
        self.status = TargetStatus.SUCCEEDED
        self.completed_at = datetime.now(timezone.utc)
        if stack_id:
            self.stack_id = stack_id

    def mark_failed(self, error: str) -> None:
        """Record failed deployment."""
        self.status = TargetStatus.FAILED
        self.completed_at = datetime.now(timezone.utc)
        self.error = error

    def to_dynamo_item(self) -> dict:
        """Serialize to a flat dict suitable for DynamoDB."""
        item: dict = {
            "deployment_id": self.deployment_id,
            "target_key": self.target_key,
            "lob_id": self.lob_id,
            "account_id": self.account_id,
            "environment": self.environment,
            "region": self.region,
            "component_name": self.component_name,
            "component_version": self.component_version,
            "status": self.status.value,
        }
        if self.stack_id:
            item["stack_id"] = self.stack_id
        if self.stack_name:
            item["stack_name"] = self.stack_name
        if self.error:
            item["error"] = self.error
        if self.started_at:
            item["started_at"] = self.started_at.isoformat()
        if self.completed_at:
            item["completed_at"] = self.completed_at.isoformat()
        return item

    @classmethod
    def from_dynamo_item(cls, item: dict) -> DeploymentTarget:
        """Deserialize from a DynamoDB item."""
        return cls(
            deployment_id=item["deployment_id"],
            target_key=item["target_key"],
            lob_id=item["lob_id"],
            account_id=item["account_id"],
            environment=item["environment"],
            region=item["region"],
            component_name=item["component_name"],
            component_version=item.get("component_version", ""),
            status=TargetStatus(item["status"]),
            stack_id=item.get("stack_id"),
            stack_name=item.get("stack_name"),
            error=item.get("error"),
            started_at=datetime.fromisoformat(item["started_at"]) if item.get("started_at") else None,
            completed_at=datetime.fromisoformat(item["completed_at"]) if item.get("completed_at") else None,
        )
