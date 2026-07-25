"""Request/response validation schemas for Atlas API endpoints."""

from __future__ import annotations

import json
import re
from typing import Any

from pydantic import BaseModel, Field, field_validator

# =============================================================================
# Request schemas
# =============================================================================


class RegisterLobRequest(BaseModel):
    """POST /lobs"""

    lob_id: str = Field(..., min_length=3, max_length=64)
    prefix: str = Field(..., min_length=3, max_length=8)
    display_name: str = Field(..., min_length=1, max_length=128)
    owner_email: str
    cost_center: str = ""
    metadata: dict[str, str] = Field(default_factory=dict)

    @field_validator("lob_id")
    @classmethod
    def validate_lob_id(cls, v: str) -> str:
        if not re.match(r"^[a-z][a-z0-9-]*[a-z0-9]$", v):
            raise ValueError("lob_id must be lowercase alphanumeric with hyphens")
        return v

    @field_validator("prefix")
    @classmethod
    def validate_prefix(cls, v: str) -> str:
        if not re.match(r"^[a-z][a-z0-9]*$", v):
            raise ValueError("prefix must be lowercase alphanumeric, no hyphens")
        return v


class UpdateLobRequest(BaseModel):
    """PATCH /lobs/{lob_id}"""

    display_name: str | None = None
    owner_email: str | None = None
    cost_center: str | None = None
    metadata: dict[str, str] | None = None


class RegisterAccountRequest(BaseModel):
    """POST /lobs/{lob_id}/accounts"""

    account_id: str = Field(..., min_length=12, max_length=12)
    account_alias: str = Field(..., min_length=1, max_length=128)
    account_type: str = Field(...)
    environments: list[str] = Field(..., min_length=1)
    regions: list[str] = Field(..., min_length=1)
    metadata: dict[str, str] = Field(default_factory=dict)

    @field_validator("account_id")
    @classmethod
    def validate_account_id(cls, v: str) -> str:
        if not re.match(r"^\d{12}$", v):
            raise ValueError("account_id must be a 12-digit number")
        return v


class RegisterComponentRequest(BaseModel):
    """POST /lobs/{lob_id}/components"""

    name: str = Field(..., min_length=1, max_length=128)
    version: str = Field(..., min_length=1, max_length=32)
    template_url: str
    description: str = ""
    scope: str = "LOB"
    dependencies: list[str] = Field(default_factory=list)
    parameters: dict[str, str] = Field(default_factory=dict)


class UpdateComponentRequest(BaseModel):
    """PUT /lobs/{lob_id}/components/{name}"""

    version: str = Field(..., min_length=1, max_length=32)
    template_url: str
    parameters: dict[str, str] | None = None
    description: str | None = None


class CreateDeploymentRequest(BaseModel):
    """POST /lobs/{lob_id}/deployments"""

    target_accounts: list[str] = Field(..., min_length=1)
    components: list[str] = Field(..., min_length=1)
    environments: list[str] = Field(..., min_length=1)
    regions: list[str] = Field(..., min_length=1)
    component_version_overrides: dict[str, str] = Field(default_factory=dict)


# =============================================================================
# Response helpers
# =============================================================================


def success_response(body: dict[str, Any], status_code: int = 200) -> dict[str, Any]:
    """Build a standardized API Gateway success response."""
    return {
        "statusCode": status_code,
        "headers": {
            "Content-Type": "application/json",
            "Access-Control-Allow-Origin": "*",
        },
        "body": json.dumps(body, default=str),
    }


def error_response(
    message: str,
    error_code: str = "INTERNAL_ERROR",
    status_code: int = 500,
) -> dict[str, Any]:
    """Build a standardized API Gateway error response."""
    return {
        "statusCode": status_code,
        "headers": {
            "Content-Type": "application/json",
            "Access-Control-Allow-Origin": "*",
        },
        "body": json.dumps(
            {
                "error": {
                    "code": error_code,
                    "message": message,
                }
            }
        ),
    }


def parse_request_body(body: str | None, schema: type[BaseModel]) -> BaseModel:
    """Parse and validate a JSON request body against a Pydantic schema.

    Args:
        body: Raw JSON string from API Gateway event.
        schema: Pydantic model class to validate against.

    Returns:
        Validated model instance.

    Raises:
        ValueError: If the body is missing or invalid.
    """
    if not body:
        raise ValueError("Request body is required")

    try:
        data = json.loads(body)
    except json.JSONDecodeError as e:
        raise ValueError(f"Invalid JSON: {e}")

    return schema.model_validate(data)
