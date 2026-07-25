"""Unit tests for LobService, AccountService, and CatalogService with Moto DynamoDB/EventBridge mocks."""

from __future__ import annotations

import boto3
import pytest
from moto import mock_aws

from atlas.common.config import get_config
from atlas.common.exceptions import (
    AccountAlreadyRegisteredError,
    LobAlreadyExistsError,
    LobPrefixConflictError,
)
from atlas.models.account import AccountType
from atlas.registry.account_service import AccountService
from atlas.registry.catalog_service import CatalogService
from atlas.registry.lob_service import LobService


@pytest.fixture
def aws_credentials(monkeypatch: pytest.MonkeyPatch) -> None:
    """Mocked AWS Credentials for moto."""
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    monkeypatch.setenv("AWS_SECURITY_TOKEN", "testing")
    monkeypatch.setenv("AWS_SESSION_TOKEN", "testing")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")


@pytest.fixture
def mock_dynamodb(aws_credentials: None):
    """Create mock DynamoDB tables."""
    with mock_aws():
        dynamodb = boto3.resource("dynamodb", region_name="us-east-1")
        config = get_config()

        # 1. LobsTable
        dynamodb.create_table(
            TableName=config.lobs_table_name,
            KeySchema=[{"AttributeName": "lob_id", "KeyType": "HASH"}],
            AttributeDefinitions=[
                {"AttributeName": "lob_id", "AttributeType": "S"},
                {"AttributeName": "prefix", "AttributeType": "S"},
            ],
            GlobalSecondaryIndexes=[
                {
                    "IndexName": "PrefixIndex",
                    "KeySchema": [{"AttributeName": "prefix", "KeyType": "HASH"}],
                    "Projection": {"ProjectionType": "ALL"},
                }
            ],
            BillingMode="PAY_PER_REQUEST",
        )

        # 2. AccountRegistryTable
        dynamodb.create_table(
            TableName=config.account_registry_table_name,
            KeySchema=[
                {"AttributeName": "lob_id", "KeyType": "HASH"},
                {"AttributeName": "account_id", "KeyType": "RANGE"},
            ],
            AttributeDefinitions=[
                {"AttributeName": "lob_id", "AttributeType": "S"},
                {"AttributeName": "account_id", "AttributeType": "S"},
            ],
            GlobalSecondaryIndexes=[
                {
                    "IndexName": "AccountLookupIndex",
                    "KeySchema": [{"AttributeName": "account_id", "KeyType": "HASH"}],
                    "Projection": {"ProjectionType": "ALL"},
                }
            ],
            BillingMode="PAY_PER_REQUEST",
        )

        # 3. ComponentCatalogTable
        dynamodb.create_table(
            TableName=config.component_catalog_table_name,
            KeySchema=[
                {"AttributeName": "lob_id", "KeyType": "HASH"},
                {"AttributeName": "component_name", "KeyType": "RANGE"},
            ],
            AttributeDefinitions=[
                {"AttributeName": "lob_id", "AttributeType": "S"},
                {"AttributeName": "component_name", "AttributeType": "S"},
            ],
            BillingMode="PAY_PER_REQUEST",
        )

        # 4. EventBridge mock bus
        events_client = boto3.client("events", region_name="us-east-1")
        events_client.create_event_bus(Name=config.event_bus_name)

        yield dynamodb


def test_lob_service_register_and_get(mock_dynamodb: None) -> None:
    service = LobService()
    lob = service.register_lob(
        lob_id="cost-optimization",
        prefix="costopt",
        display_name="Cost Optimization Team",
        owner_email="cost@company.com",
    )
    assert lob.lob_id == "cost-optimization"

    # Duplicate lob_id raises
    with pytest.raises(LobAlreadyExistsError):
        service.register_lob(
            lob_id="cost-optimization",
            prefix="otherprx",
            display_name="Duplicate",
            owner_email="test@company.com",
        )

    # Duplicate prefix raises
    with pytest.raises(LobPrefixConflictError):
        service.register_lob(
            lob_id="security-team",
            prefix="costopt",
            display_name="Security Team",
            owner_email="sec@company.com",
        )


def test_account_service_registration_flow(mock_dynamodb: None) -> None:
    lob_service = LobService()
    lob_service.register_lob(
        lob_id="cost-optimization",
        prefix="costopt",
        display_name="Cost Optimization Team",
        owner_email="cost@company.com",
    )

    account_service = AccountService()
    acc = account_service.register_account(
        lob_id="cost-optimization",
        account_id="111111111111",
        account_alias="costopt-prod-mumbai",
        account_type=AccountType.PRODUCTION,
        environments=["dev", "prod"],
        regions=["ap-south-1"],
    )
    assert acc.account_id == "111111111111"
    assert acc.lob_id == "cost-optimization"

    # Duplicate account cross-LOB raises error
    lob_service.register_lob(
        lob_id="security-ops",
        prefix="secops",
        display_name="Security Ops",
        owner_email="sec@company.com",
    )

    with pytest.raises(AccountAlreadyRegisteredError):
        account_service.register_account(
            lob_id="security-ops",
            account_id="111111111111",
            account_alias="secops-prod",
            account_type=AccountType.PRODUCTION,
            environments=["prod"],
            regions=["us-east-1"],
        )


def test_catalog_service_version_history_and_rollback(mock_dynamodb: None) -> None:
    lob_service = LobService()
    lob_service.register_lob(
        lob_id="cost-optimization",
        prefix="costopt",
        display_name="Cost Optimization Team",
        owner_email="cost@company.com",
    )

    catalog = CatalogService()
    comp = catalog.register_component(
        lob_id="cost-optimization",
        name="monitoring-alarms",
        version="1.0.0",
        template_url="s3://t/v1.0.0/template.yaml",
    )
    assert comp.version == "1.0.0"

    # Update component to v1.1.0
    updated = catalog.update_component(
        lob_id="cost-optimization",
        component_name="monitoring-alarms",
        new_version="1.1.0",
        new_template_url="s3://t/v1.1.0/template.yaml",
    )
    assert updated.version == "1.1.0"
    assert len(updated.version_history) == 1
    assert updated.version_history[0].version == "1.0.0"

    # Check template URL for previous version (rollback check)
    old_url = catalog.get_version_template_url(
        lob_id="cost-optimization",
        component_name="monitoring-alarms",
        version="1.0.0",
    )
    assert old_url == "s3://t/v1.0.0/template.yaml"
