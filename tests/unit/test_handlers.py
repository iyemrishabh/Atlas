"""Unit tests for API handlers."""

from __future__ import annotations

import json
from unittest.mock import patch, MagicMock

from atlas.api import lob_handlers, account_handlers, component_handlers, deployment_handlers
from atlas.models.lob import Lob


def test_lob_handler_register():
    event = {
        "httpMethod": "POST",
        "body": json.dumps({
            "lob_id": "test-lob",
            "prefix": "tst",
            "display_name": "Test LOB",
            "owner_email": "test@example.com"
        })
    }
    
    with patch("atlas.api.lob_handlers.LobService") as mock_service:
        mock_instance = mock_service.return_value
        mock_instance.register_lob.return_value = Lob(
            lob_id="test-lob",
            prefix="tst",
            display_name="Test LOB",
            owner_email="test@example.com"
        )
        
        response = lob_handlers.handler(event, {})
        assert response["statusCode"] == 201
        body = json.loads(response["body"])
        assert body["lob_id"] == "test-lob"

def test_account_handler_register():
    event = {
        "httpMethod": "POST",
        "pathParameters": {"lob_id": "test-lob"},
        "body": json.dumps({
            "account_id": "111111111111",
            "account_alias": "test-account",
            "account_type": "DEVELOPMENT",
            "environments": ["dev"],
            "regions": ["us-east-1"]
        })
    }
    
    with patch("atlas.api.account_handlers.AccountService") as mock_service:
        mock_instance = mock_service.return_value
        # Use a MagicMock for the returned model to avoid needing to construct it properly
        mock_reg = MagicMock()
        mock_reg.to_dynamo_item.return_value = {"account_id": "111111111111"}
        mock_instance.register_account.return_value = mock_reg
        
        response = account_handlers.handler(event, {})
        assert response["statusCode"] == 201
        body = json.loads(response["body"])
        assert body["account_id"] == "111111111111"

def test_component_handler_register():
    event = {
        "httpMethod": "POST",
        "pathParameters": {"lob_id": "test-lob"},
        "body": json.dumps({
            "name": "test-comp",
            "version": "1.0",
            "scope": "LOB",
            "template_url": "s3://foo/bar.yaml"
        })
    }
    
    with patch("atlas.api.component_handlers.CatalogService") as mock_service:
        mock_instance = mock_service.return_value
        mock_comp = MagicMock()
        mock_comp.to_dynamo_item.return_value = {"component_name": "test-comp"}
        mock_instance.register_component.return_value = mock_comp
        
        response = component_handlers.handler(event, {})
        assert response["statusCode"] == 201
        body = json.loads(response["body"])
        assert body["component_name"] == "test-comp"

def test_deployment_handler_create():
    event = {
        "httpMethod": "POST",
        "pathParameters": {"lob_id": "test-lob"},
        "body": json.dumps({
            "trigger": "MANUAL",
            "target_accounts": ["111111111111"],
            "components": ["test-comp"],
            "environments": ["dev"],
            "regions": ["us-east-1"]
        })
    }
    
    with patch("atlas.api.deployment_handlers.WorkflowOrchestrator") as mock_workflow, \
         patch("atlas.api.deployment_handlers.LobService") as mock_lob, \
         patch("atlas.api.deployment_handlers.CatalogService") as mock_cat, \
         patch("atlas.api.deployment_handlers.DeploymentPlanner") as mock_planner, \
         patch("atlas.api.deployment_handlers.DeploymentRepository") as mock_repo, \
         patch("atlas.api.deployment_handlers.generate_deployment_id", return_value="deploy-123"):
        
        mock_instance = mock_workflow.return_value
        mock_instance.start_deployment.return_value = "arn:aws:states:execution"
        
        # mock planner
        mock_planner_inst = mock_planner.return_value
        mock_planner_inst.create_plan.return_value = ([], [])
        
        response = deployment_handlers.handler(event, {})
        assert response["statusCode"] == 201
        body = json.loads(response["body"])
        assert body["deployment_id"] == "deploy-123"
