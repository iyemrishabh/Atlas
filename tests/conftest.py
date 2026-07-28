"""Test configuration and shared fixtures."""

from __future__ import annotations

import boto3
import pytest
from moto import mock_aws

from atlas.common.config import get_config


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

        # 6. EventBridge mock bus
        events_client = boto3.client("events", region_name="us-east-1")
        events_client.create_event_bus(Name=config.event_bus_name)

        # 7. Step Functions mock
        sfn_client = boto3.client("stepfunctions", region_name="us-east-1")
        iam = boto3.client("iam", region_name="us-east-1")
        role = iam.create_role(
            RoleName="mock-sfn-role",
            AssumeRolePolicyDocument='{"Statement": [{"Action": "sts:AssumeRole", "Effect": "Allow", "Principal": {"Service": "states.amazonaws.com"}}]}'
        )
        sfn_client.create_state_machine(
            name="mock-state-machine",
            definition='{"StartAt": "Pass", "States": {"Pass": {"Type": "Pass", "End": true}}}',
            roleArn=role["Role"]["Arn"]
        )

        yield dynamodb
