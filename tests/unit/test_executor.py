"""Unit tests for the CloudFormation Executor."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from atlas.engine.executor import CloudFormationExecutor


@patch("atlas.engine.executor.boto3.client")
def test_executor_deploy_stack_create(mock_boto3_client) -> None:
    # Setup mocks
    mock_sts = MagicMock()
    mock_sts.assume_role.return_value = {
        "Credentials": {
            "AccessKeyId": "AKIA...",
            "SecretAccessKey": "SECRET",
            "SessionToken": "TOKEN",
        }
    }
    from botocore.exceptions import ClientError
    mock_cf = MagicMock()
    mock_cf.exceptions.ClientError = ClientError
    mock_cf.describe_stacks.side_effect = ClientError({"Error": {"Code": "ValidationError"}}, "DescribeStacks")
    mock_cf.create_stack.return_value = {"StackId": "arn:aws:cloudformation:us-east-1:111:stack/test-stack/123"}
    
    def boto3_client_side_effect(service, **kwargs):
        if service == "sts":
            return mock_sts
        elif service == "cloudformation":
            return mock_cf
        raise ValueError(f"Unknown service: {service}")

    mock_boto3_client.side_effect = boto3_client_side_effect

    executor = CloudFormationExecutor()
    result = executor.deploy_stack(
        account_id="111111111111",
        region="us-east-1",
        lob_prefix="test",
        component_name="vpc",
        environment="dev",
        template_url="https://s3.amazonaws.com/bucket/template.yaml",
        parameters={"VpcCidr": "10.0.0.0/16"},
        lob_id="test-lob",
    )

    assert result["operation"] == "CREATE"
    assert result["stack_id"] == "arn:aws:cloudformation:us-east-1:111:stack/test-stack/123"
    mock_sts.assume_role.assert_called_once()
    mock_cf.create_stack.assert_called_once()
    
    create_kwargs = mock_cf.create_stack.call_args[1]
    assert create_kwargs["StackName"] == "test-vpc-dev"
    assert create_kwargs["Parameters"] == [{"ParameterKey": "VpcCidr", "ParameterValue": "10.0.0.0/16"}]


@patch("atlas.engine.executor.boto3.client")
def test_executor_deploy_stack_update(mock_boto3_client) -> None:
    # Setup mocks
    mock_sts = MagicMock()
    mock_sts.assume_role.return_value = {
        "Credentials": {
            "AccessKeyId": "AKIA...",
            "SecretAccessKey": "SECRET",
            "SessionToken": "TOKEN",
        }
    }
    mock_cf = MagicMock()
    mock_cf.describe_stacks.return_value = {
        "Stacks": [{"StackName": "test-vpc-dev", "StackStatus": "CREATE_COMPLETE"}]
    }
    mock_cf.update_stack.return_value = {"StackId": "arn:aws:cloudformation:us-east-1:111:stack/test-stack/123"}
    
    def boto3_client_side_effect(service, **kwargs):
        if service == "sts":
            return mock_sts
        elif service == "cloudformation":
            return mock_cf
        raise ValueError(f"Unknown service: {service}")

    mock_boto3_client.side_effect = boto3_client_side_effect

    executor = CloudFormationExecutor()
    result = executor.deploy_stack(
        account_id="111111111111",
        region="us-east-1",
        lob_prefix="test",
        component_name="vpc",
        environment="dev",
        template_url="https://s3.amazonaws.com/bucket/template.yaml",
    )

    assert result["operation"] == "UPDATE"
    mock_cf.update_stack.assert_called_once()
