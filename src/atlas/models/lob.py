"""LOB (Line of Business) domain model."""

from __future__ import annotations

from datetime import datetime, timezone

from pydantic import BaseModel, Field

from atlas.common.strenum import StrEnum


class LobStatus(StrEnum):
    """Lifecycle status of a LOB on the Atlas platform."""

    ACTIVE = "ACTIVE"
    INACTIVE = "INACTIVE"
    SUSPENDED = "SUSPENDED"


class Lob(BaseModel):
    """A Line of Business that uses Atlas.

    Each LOB has a unique prefix used for resource naming isolation
    (stack names, IAM roles, S3 paths). A LOB owns a set of AWS accounts
    and infrastructure components that are deployed to those accounts.
    """

    lob_id: str = Field(
        ...,
        min_length=3,
        max_length=64,
        pattern=r"^[a-z][a-z0-9-]*[a-z0-9]$",
        description="URL-safe slug identifier, e.g. 'cost-optimization'",
    )
    prefix: str = Field(
        ...,
        min_length=3,
        max_length=8,
        pattern=r"^[a-z][a-z0-9]*$",
        description="Short prefix for resource naming, e.g. 'costopt'",
    )
    display_name: str = Field(
        ...,
        min_length=1,
        max_length=128,
        description="Human-readable name, e.g. 'Cost Optimization Team'",
    )
    owner_email: str = Field(
        ...,
        description="Contact email for the LOB owner",
    )
    cost_center: str = Field(
        default="",
        max_length=32,
        description="Cost center code for billing attribution",
    )
    status: LobStatus = Field(
        default=LobStatus.ACTIVE,
        description="Current lifecycle status",
    )
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
    )
    updated_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
    )
    metadata: dict[str, str] = Field(
        default_factory=dict,
        description="Extensible metadata (slack channel, jira project, etc.)",
    )

    def is_active(self) -> bool:
        """Check if the LOB can accept new deployments."""
        return self.status == LobStatus.ACTIVE

    def to_dynamo_item(self) -> dict[str, str]:
        """Serialize to a flat dict suitable for DynamoDB."""
        return {
            "lob_id": self.lob_id,
            "prefix": self.prefix,
            "display_name": self.display_name,
            "owner_email": self.owner_email,
            "cost_center": self.cost_center,
            "status": self.status.value,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
            "metadata": dict(self.metadata),
        }

    @classmethod
    def from_dynamo_item(cls, item: dict) -> Lob:
        """Deserialize from a DynamoDB item."""
        return cls(
            lob_id=item["lob_id"],
            prefix=item["prefix"],
            display_name=item["display_name"],
            owner_email=item["owner_email"],
            cost_center=item.get("cost_center", ""),
            status=LobStatus(item["status"]),
            created_at=datetime.fromisoformat(item["created_at"]),
            updated_at=datetime.fromisoformat(item["updated_at"]),
            metadata=item.get("metadata", {}),
        )
