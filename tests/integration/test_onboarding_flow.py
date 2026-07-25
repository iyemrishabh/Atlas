"""End-to-end integration test for full account onboarding & deployment pipeline flow."""

from __future__ import annotations

import boto3
import pytest
from moto import mock_aws

from atlas.common.config import get_config
from atlas.models.account import AccountType
from atlas.models.component import ComponentScope
from atlas.registry.account_service import AccountService
from atlas.registry.catalog_service import CatalogService
from atlas.registry.lob_service import LobService
from atlas.state.repository import DeploymentRepository


@pytest.fixture
def aws_credentials(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    monkeypatch.setenv("AWS_SECURITY_TOKEN", "testing")
    monkeypatch.setenv("AWS_SESSION_TOKEN", "testing")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")


@pytest.fixture
def mock_atlas_infrastructure(aws_credentials: None):
    with mock_aws():
        config = get_config()
        dynamodb = boto3.resource("dynamodb", region_name="us-east-1")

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

        # 4. DeploymentsTable
        dynamodb.create_table(
            TableName=config.deployments_table_name,
            KeySchema=[{"AttributeName": "deployment_id", "KeyType": "HASH"}],
            AttributeDefinitions=[
                {"AttributeName": "deployment_id", "AttributeType": "S"},
                {"AttributeName": "lob_id", "AttributeType": "S"},
            ],
            GlobalSecondaryIndexes=[
                {
                    "IndexName": "LobDeploymentsIndex",
                    "KeySchema": [{"AttributeName": "lob_id", "KeyType": "HASH"}],
                    "Projection": {"ProjectionType": "ALL"},
                }
            ],
            BillingMode="PAY_PER_REQUEST",
        )

        # 5. DeploymentTargetsTable
        dynamodb.create_table(
            TableName=config.deployment_targets_table_name,
            KeySchema=[
                {"AttributeName": "deployment_id", "KeyType": "HASH"},
                {"AttributeName": "target_key", "KeyType": "RANGE"},
            ],
            AttributeDefinitions=[
                {"AttributeName": "deployment_id", "AttributeType": "S"},
                {"AttributeName": "target_key", "AttributeType": "S"},
            ],
            BillingMode="PAY_PER_REQUEST",
        )

        # EventBridge mock
        events = boto3.client("events", region_name="us-east-1")
        events.create_event_bus(Name=config.event_bus_name)

        yield


def test_full_onboarding_e2e_flow(mock_atlas_infrastructure: None) -> None:
    # 1. Register LOB
    lob_service = LobService()
    lob = lob_service.register_lob(
        lob_id="cost-optimization",
        prefix="costopt",
        display_name="Cost Optimization LOB",
        owner_email="cost@company.com",
    )
    assert lob.prefix == "costopt"

    # 2. Register components (DAG dependencies)
    catalog = CatalogService()
    catalog.register_component(
        lob_id="cost-optimization",
        name="iam-baseline",
        version="1.0.0",
        template_url="s3://t/iam.yaml",
        scope=ComponentScope.GLOBAL,
        dependencies=[],
    )
    catalog.register_component(
        lob_id="cost-optimization",
        name="networking",
        version="1.0.0",
        template_url="s3://t/net.yaml",
        scope=ComponentScope.LOB,
        dependencies=["iam-baseline"],
    )
    catalog.register_component(
        lob_id="cost-optimization",
        name="monitoring-alarms",
        version="1.1.0",
        template_url="s3://t/mon.yaml",
        scope=ComponentScope.LOB,
        dependencies=["networking"],
    )

    # 3. Register Account -> Triggers AccountRegistered event
    account_service = AccountService()
    reg = account_service.register_account(
        lob_id="cost-optimization",
        account_id="999999999999",
        account_alias="costopt-prod-mumbai",
        account_type=AccountType.PRODUCTION,
        environments=["dev", "prod"],
        regions=["ap-south-1", "us-east-1"],
    )
    assert reg.status == "PENDING_DEPLOYMENT"

    # 4. Verify catalog deployable set
    deployables = catalog.get_deployable_components("cost-optimization")
    assert len(deployables) == 3
    names = [c.name for c in deployables]
    assert "iam-baseline" in names
    assert "networking" in names
    assert "monitoring-alarms" in names

    # 5. Check state management
    dep_repo = DeploymentRepository()
    deployments, _ = dep_repo.list_deployments_for_lob("cost-optimization")
    # No deployment created directly by AccountService yet (the handler does that when triggered by EventBridge)
    assert len(deployments) == 0
