"""Component domain model — represents a deployable infrastructure repo."""

from __future__ import annotations

from datetime import datetime, timezone

from pydantic import BaseModel, Field

from atlas.common.strenum import StrEnum


class ComponentStatus(StrEnum):
    """Lifecycle status of a component in the catalog."""

    REGISTERED = "REGISTERED"
    ACTIVE = "ACTIVE"
    DEPRECATED = "DEPRECATED"
    RETIRED = "RETIRED"


class ComponentScope(StrEnum):
    """Deployment scope of a component.

    GLOBAL components deploy to every account across all LOBs.
    LOB components deploy only to accounts owned by that LOB.
    """

    GLOBAL = "GLOBAL"
    LOB = "LOB"


class ComponentVersion(BaseModel):
    """A specific version of a component stored in version history."""

    version: str
    template_url: str
    published_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
    )


class Component(BaseModel):
    """An infrastructure package (repo) that can be deployed via CloudFormation.

    Each component maps to one infrastructure repository. It contains a
    CloudFormation template URL, deployment parameters, and dependency
    declarations. Components are scoped to a LOB or marked as GLOBAL
    for baseline infrastructure that every account receives.
    """

    lob_id: str = Field(
        ...,
        description="LOB that owns this component (or 'GLOBAL' for baseline)",
    )
    name: str = Field(
        ...,
        min_length=1,
        max_length=128,
        pattern=r"^[a-z][a-z0-9-]*[a-z0-9]$",
        description="Component name (maps to repo name), e.g. 'monitoring-alarms'",
    )
    version: str = Field(
        ...,
        min_length=1,
        max_length=32,
        description="Current semantic version, e.g. '1.2.0'",
    )
    description: str = Field(
        default="",
        max_length=512,
        description="What this component does",
    )
    scope: ComponentScope = Field(
        default=ComponentScope.LOB,
        description="GLOBAL = deploys to all accounts, LOB = only to owning LOB's accounts",
    )
    dependencies: list[str] = Field(
        default_factory=list,
        description="Component names this depends on (must be deployed first)",
    )
    template_url: str = Field(
        ...,
        description="S3 URL to the CloudFormation template",
    )
    parameters: dict[str, str] = Field(
        default_factory=dict,
        description="CloudFormation parameters to pass during deployment",
    )
    version_history: list[ComponentVersion] = Field(
        default_factory=list,
        description="Previous versions for rollback support",
    )
    status: ComponentStatus = Field(
        default=ComponentStatus.REGISTERED,
        description="Current lifecycle status",
    )
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
    )
    updated_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
    )

    def is_deployable(self) -> bool:
        """Check if this component is eligible for deployment."""
        return self.status in (ComponentStatus.REGISTERED, ComponentStatus.ACTIVE)

    def is_global(self) -> bool:
        """Check if this component deploys to all accounts."""
        return self.scope == ComponentScope.GLOBAL

    def get_version_template(self, target_version: str) -> str | None:
        """Look up a template URL from version history for rollback."""
        if target_version == self.version:
            return self.template_url
        for entry in self.version_history:
            if entry.version == target_version:
                return entry.template_url
        return None

    def to_dynamo_item(self) -> dict:
        """Serialize to a flat dict suitable for DynamoDB."""
        item = self.model_dump(mode="json", exclude_none=True)
        if "name" in item:
            item["component_name"] = item.pop("name")
        return item

    @classmethod
    def from_dynamo_item(cls, item: dict) -> Component:
        """Deserialize from a DynamoDB item."""
        # Copy item to avoid mutating the original dict from DynamoDB
        item_copy = dict(item)
        if "component_name" in item_copy:
            item_copy["name"] = item_copy.pop("component_name")
        return cls.model_validate(item_copy)
