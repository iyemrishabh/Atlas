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
        return {
            "lob_id": self.lob_id,
            "component_name": self.name,
            "version": self.version,
            "description": self.description,
            "scope": self.scope.value,
            "dependencies": self.dependencies,
            "template_url": self.template_url,
            "parameters": dict(self.parameters),
            "version_history": [
                {
                    "version": v.version,
                    "template_url": v.template_url,
                    "published_at": v.published_at.isoformat(),
                }
                for v in self.version_history
            ],
            "status": self.status.value,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
        }

    @classmethod
    def from_dynamo_item(cls, item: dict) -> Component:
        """Deserialize from a DynamoDB item."""
        version_history = [
            ComponentVersion(
                version=v["version"],
                template_url=v["template_url"],
                published_at=datetime.fromisoformat(v["published_at"]),
            )
            for v in item.get("version_history", [])
        ]

        return cls(
            lob_id=item["lob_id"],
            name=item["component_name"],
            version=item["version"],
            description=item.get("description", ""),
            scope=ComponentScope(item.get("scope", "LOB")),
            dependencies=item.get("dependencies", []),
            template_url=item["template_url"],
            parameters=item.get("parameters", {}),
            version_history=version_history,
            status=ComponentStatus(item["status"]),
            created_at=datetime.fromisoformat(item["created_at"]),
            updated_at=datetime.fromisoformat(item["updated_at"]),
        )
