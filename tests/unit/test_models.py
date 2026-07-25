"""Unit tests for Atlas domain models."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from atlas.models.account import AccountRegistration, AccountType, RegistrationStatus
from atlas.models.component import Component, ComponentScope
from atlas.models.lob import Lob
from atlas.models.target import DeploymentTarget


def test_lob_model_valid() -> None:
    lob = Lob(
        lob_id="cost-optimization",
        prefix="costopt",
        display_name="Cost Optimization Team",
        owner_email="cost@company.com",
        cost_center="CC-4200",
    )
    assert lob.lob_id == "cost-optimization"
    assert lob.prefix == "costopt"
    assert lob.is_active() is True

    item = lob.to_dynamo_item()
    assert item["lob_id"] == "cost-optimization"
    assert item["status"] == "ACTIVE"

    restored = Lob.from_dynamo_item(item)
    assert restored.lob_id == lob.lob_id
    assert restored.prefix == lob.prefix


def test_lob_invalid_id() -> None:
    with pytest.raises(ValidationError):
        Lob(
            lob_id="INVALID_SLUG!!",
            prefix="costopt",
            display_name="Test",
            owner_email="test@company.com",
        )


def test_account_registration_validation() -> None:
    acc = AccountRegistration(
        lob_id="cost-optimization",
        account_id="123456789012",
        account_alias="costopt-prod-useast1",
        account_type=AccountType.PRODUCTION,
        environments=["dev", "prod"],
        regions=["us-east-1"],
    )
    assert acc.account_id == "123456789012"
    assert acc.status == RegistrationStatus.PENDING_DEPLOYMENT

    with pytest.raises(ValidationError):
        # invalid 10-digit account_id
        AccountRegistration(
            lob_id="cost-optimization",
            account_id="1234567890",
            account_alias="short",
            account_type=AccountType.DEVELOPMENT,
            environments=["dev"],
            regions=["us-east-1"],
        )


def test_component_scope_and_version_history() -> None:
    comp = Component(
        lob_id="cost-optimization",
        name="monitoring-alarms",
        version="1.0.0",
        template_url="s3://templates/v1.0.0.yaml",
        scope=ComponentScope.LOB,
    )
    assert comp.is_global() is False
    assert comp.is_deployable() is True

    item = comp.to_dynamo_item()
    restored = Component.from_dynamo_item(item)
    assert restored.name == "monitoring-alarms"


def test_deployment_target_matrix_key() -> None:
    key = DeploymentTarget.build_target_key(
        "123456789012", "prod", "us-east-1", "monitoring-alarms"
    )
    assert key == "123456789012#prod#us-east-1#monitoring-alarms"

    parsed = DeploymentTarget.parse_target_key(key)
    assert parsed["account_id"] == "123456789012"
    assert parsed["environment"] == "prod"
    assert parsed["region"] == "us-east-1"
    assert parsed["component_name"] == "monitoring-alarms"
