"""Account Registration domain model."""

from __future__ import annotations

from datetime import datetime, timezone

from pydantic import BaseModel, Field, field_validator

from atlas.common.strenum import StrEnum


class AccountType(StrEnum):
    """Classification of an AWS account's purpose."""

    SANDBOX = "SANDBOX"
    DEVELOPMENT = "DEVELOPMENT"
    STAGING = "STAGING"
    PRODUCTION = "PRODUCTION"


class RegistrationStatus(StrEnum):
    """Lifecycle status of an account registration."""

    PENDING_DEPLOYMENT = "PENDING_DEPLOYMENT"
    ACTIVE = "ACTIVE"
    INACTIVE = "INACTIVE"
    FAILED = "FAILED"


class AccountRegistration(BaseModel):
    """Maps an AWS account to a LOB with deployment configuration.

    When an account is registered, Atlas knows which LOB owns it
    and which environments/regions to target for deployments.
    An account can only belong to one LOB at a time.
    """

    lob_id: str = Field(
        ...,
        description="LOB that owns this account",
    )
    account_id: str = Field(
        ...,
        min_length=12,
        max_length=12,
        pattern=r"^\d{12}$",
        description="12-digit AWS account ID",
    )
    account_alias: str = Field(
        ...,
        min_length=1,
        max_length=128,
        description="Human-readable name, e.g. 'costopt-prod-useast1'",
    )
    account_type: AccountType = Field(
        ...,
        description="Account classification (sandbox, dev, staging, prod)",
    )
    environments: list[str] = Field(
        ...,
        min_length=1,
        description="Environments to deploy in this account, e.g. ['dev', 'test', 'prod']",
    )
    regions: list[str] = Field(
        ...,
        min_length=1,
        description="AWS regions to deploy to, e.g. ['us-east-1', 'eu-west-1']",
    )
    status: RegistrationStatus = Field(
        default=RegistrationStatus.PENDING_DEPLOYMENT,
        description="Current registration status",
    )
    registered_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
    )
    deployed_at: datetime | None = Field(
        default=None,
        description="Timestamp of last successful full deployment",
    )
    metadata: dict[str, str] = Field(
        default_factory=dict,
        description="Extensible metadata",
    )

    @field_validator("environments")
    @classmethod
    def validate_environments(cls, v: list[str]) -> list[str]:
        """Ensure environment names are valid."""
        allowed = {"dev", "test", "staging", "prod"}
        for env in v:
            if env not in allowed:
                msg = f"Invalid environment '{env}'. Allowed: {sorted(allowed)}"
                raise ValueError(msg)
        return v

    @field_validator("regions")
    @classmethod
    def validate_regions(cls, v: list[str]) -> list[str]:
        """Ensure region names follow AWS format."""
        for region in v:
            if not _is_valid_aws_region(region):
                msg = f"Invalid AWS region format: '{region}'"
                raise ValueError(msg)
        return v

    def is_active(self) -> bool:
        """Check if the account is actively receiving deployments."""
        return self.status == RegistrationStatus.ACTIVE

    def to_dynamo_item(self) -> dict:
        """Serialize to a flat dict suitable for DynamoDB."""
        item: dict = {
            "lob_id": self.lob_id,
            "account_id": self.account_id,
            "account_alias": self.account_alias,
            "account_type": self.account_type.value,
            "environments": self.environments,
            "regions": self.regions,
            "status": self.status.value,
            "registered_at": self.registered_at.isoformat(),
            "metadata": dict(self.metadata),
        }
        if self.deployed_at is not None:
            item["deployed_at"] = self.deployed_at.isoformat()
        return item

    @classmethod
    def from_dynamo_item(cls, item: dict) -> AccountRegistration:
        """Deserialize from a DynamoDB item."""
        deployed_at = None
        if item.get("deployed_at"):
            deployed_at = datetime.fromisoformat(item["deployed_at"])

        return cls(
            lob_id=item["lob_id"],
            account_id=item["account_id"],
            account_alias=item["account_alias"],
            account_type=AccountType(item["account_type"]),
            environments=item["environments"],
            regions=item["regions"],
            status=RegistrationStatus(item["status"]),
            registered_at=datetime.fromisoformat(item["registered_at"]),
            deployed_at=deployed_at,
            metadata=item.get("metadata", {}),
        )


def _is_valid_aws_region(region: str) -> bool:
    """Check if a string looks like a valid AWS region identifier."""
    import re

    return bool(re.match(r"^[a-z]{2}-[a-z]+-\d$", region))
