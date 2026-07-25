"""DynamoDB repository layer for Atlas state management.

Provides typed CRUD operations for all Atlas DynamoDB tables with
optimistic locking via conditional writes, pagination support,
and LOB-scoped queries.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import boto3
from boto3.dynamodb.conditions import Attr, Key

from atlas.common.config import get_config
from atlas.common.exceptions import (
    AccountAlreadyRegisteredError,
    AccountNotFoundError,
    ComponentAlreadyExistsError,
    ComponentNotFoundError,
    DeploymentNotFoundError,
    LobAlreadyExistsError,
    LobNotFoundError,
)
from atlas.common.logger import get_logger
from atlas.models.account import AccountRegistration
from atlas.models.component import Component
from atlas.models.deployment import Deployment
from atlas.models.lob import Lob
from atlas.models.target import DeploymentTarget

logger = get_logger(__name__)


def _get_table(table_name: str) -> Any:
    """Get a DynamoDB table resource."""
    dynamodb = boto3.resource("dynamodb", region_name=get_config().aws_region)
    return dynamodb.Table(table_name)


# =============================================================================
# LOB Repository
# =============================================================================


class LobRepository:
    """CRUD operations for the LobsTable."""

    def __init__(self, table_name: str | None = None) -> None:
        self._table_name = table_name or get_config().lobs_table_name

    @property
    def _table(self) -> Any:
        return _get_table(self._table_name)

    def create_lob(self, lob: Lob) -> Lob:
        """Create a new LOB. Fails if lob_id already exists.

        Raises:
            LobAlreadyExistsError: If the lob_id is already taken.
        """
        try:
            self._table.put_item(
                Item=lob.to_dynamo_item(),
                ConditionExpression=Attr("lob_id").not_exists(),
            )
        except self._table.meta.client.exceptions.ConditionalCheckFailedException:
            raise LobAlreadyExistsError(lob.lob_id)

        logger.info("LOB created", extra={"lob_id": lob.lob_id})
        return lob

    def get_lob(self, lob_id: str) -> Lob:
        """Get a LOB by ID.

        Raises:
            LobNotFoundError: If the LOB does not exist.
        """
        response = self._table.get_item(Key={"lob_id": lob_id})
        item = response.get("Item")
        if not item:
            raise LobNotFoundError(lob_id)
        return Lob.from_dynamo_item(item)

    def list_lobs(
        self,
        limit: int = 50,
        last_evaluated_key: dict | None = None,
    ) -> tuple[list[Lob], dict | None]:
        """List all LOBs with pagination.

        Returns:
            Tuple of (lobs, next_page_key). next_page_key is None if no more pages.
        """
        scan_kwargs: dict[str, Any] = {"Limit": limit}
        if last_evaluated_key:
            scan_kwargs["ExclusiveStartKey"] = last_evaluated_key

        response = self._table.scan(**scan_kwargs)
        lobs = [Lob.from_dynamo_item(item) for item in response.get("Items", [])]
        next_key = response.get("LastEvaluatedKey")
        return lobs, next_key

    def update_lob(self, lob: Lob) -> Lob:
        """Update a LOB's mutable fields.

        Raises:
            LobNotFoundError: If the LOB does not exist.
        """
        lob.updated_at = datetime.now(timezone.utc)
        try:
            self._table.put_item(
                Item=lob.to_dynamo_item(),
                ConditionExpression=Attr("lob_id").exists(),
            )
        except self._table.meta.client.exceptions.ConditionalCheckFailedException:
            raise LobNotFoundError(lob.lob_id)

        logger.info("LOB updated", extra={"lob_id": lob.lob_id})
        return lob

    def get_lob_by_prefix(self, prefix: str) -> Lob | None:
        """Look up a LOB by its unique prefix (via PrefixIndex GSI).

        Returns:
            The matching LOB, or None if no match.
        """
        response = self._table.query(
            IndexName="PrefixIndex",
            KeyConditionExpression=Key("prefix").eq(prefix),
            Limit=1,
        )
        items = response.get("Items", [])
        if not items:
            return None
        return Lob.from_dynamo_item(items[0])


# =============================================================================
# Account Repository
# =============================================================================


class AccountRepository:
    """CRUD operations for the AccountRegistryTable."""

    def __init__(self, table_name: str | None = None) -> None:
        self._table_name = table_name or get_config().account_registry_table_name

    @property
    def _table(self) -> Any:
        return _get_table(self._table_name)

    def register_account(self, registration: AccountRegistration) -> AccountRegistration:
        """Register an account for a LOB. Fails if already registered.

        Raises:
            AccountAlreadyRegisteredError: If the account is already registered to any LOB.
        """
        try:
            self._table.put_item(
                Item=registration.to_dynamo_item(),
                ConditionExpression=Attr("account_id").not_exists(),
            )
        except self._table.meta.client.exceptions.ConditionalCheckFailedException:
            raise AccountAlreadyRegisteredError(
                registration.account_id, registration.lob_id
            )

        logger.info(
            "Account registered",
            extra={
                "lob_id": registration.lob_id,
                "account_id": registration.account_id,
            },
        )
        return registration

    def get_account(self, lob_id: str, account_id: str) -> AccountRegistration:
        """Get an account registration.

        Raises:
            AccountNotFoundError: If the registration does not exist.
        """
        response = self._table.get_item(
            Key={"lob_id": lob_id, "account_id": account_id}
        )
        item = response.get("Item")
        if not item:
            raise AccountNotFoundError(lob_id, account_id)
        return AccountRegistration.from_dynamo_item(item)

    def list_accounts_for_lob(
        self,
        lob_id: str,
        limit: int = 50,
        last_evaluated_key: dict | None = None,
    ) -> tuple[list[AccountRegistration], dict | None]:
        """List all accounts registered to a LOB."""
        query_kwargs: dict[str, Any] = {
            "KeyConditionExpression": Key("lob_id").eq(lob_id),
            "Limit": limit,
        }
        if last_evaluated_key:
            query_kwargs["ExclusiveStartKey"] = last_evaluated_key

        response = self._table.query(**query_kwargs)
        accounts = [
            AccountRegistration.from_dynamo_item(item)
            for item in response.get("Items", [])
        ]
        next_key = response.get("LastEvaluatedKey")
        return accounts, next_key

    def get_account_owner(self, account_id: str) -> str | None:
        """Check which LOB owns an account (via AccountLookupIndex GSI).

        Returns:
            The lob_id that owns the account, or None.
        """
        response = self._table.query(
            IndexName="AccountLookupIndex",
            KeyConditionExpression=Key("account_id").eq(account_id),
            Limit=1,
        )
        items = response.get("Items", [])
        if not items:
            return None
        return items[0]["lob_id"]

    def update_account_status(
        self,
        lob_id: str,
        account_id: str,
        status: str,
        deployed_at: datetime | None = None,
    ) -> None:
        """Update an account registration's status."""
        update_expr = "SET #status = :status, updated_at = :now"
        expr_values: dict[str, Any] = {
            ":status": status,
            ":now": datetime.now(timezone.utc).isoformat(),
        }

        if deployed_at:
            update_expr += ", deployed_at = :deployed_at"
            expr_values[":deployed_at"] = deployed_at.isoformat()

        self._table.update_item(
            Key={"lob_id": lob_id, "account_id": account_id},
            UpdateExpression=update_expr,
            ExpressionAttributeNames={"#status": "status"},
            ExpressionAttributeValues=expr_values,
        )

    def deregister_account(self, lob_id: str, account_id: str) -> None:
        """Mark an account as INACTIVE."""
        self.update_account_status(lob_id, account_id, "INACTIVE")
        logger.info(
            "Account deregistered",
            extra={"lob_id": lob_id, "account_id": account_id},
        )


# =============================================================================
# Component Repository
# =============================================================================


class ComponentRepository:
    """CRUD operations for the ComponentCatalogTable."""

    def __init__(self, table_name: str | None = None) -> None:
        self._table_name = table_name or get_config().component_catalog_table_name

    @property
    def _table(self) -> Any:
        return _get_table(self._table_name)

    def register_component(self, component: Component) -> Component:
        """Register a component for a LOB. Fails if already registered.

        Raises:
            ComponentAlreadyExistsError: If the component name is already taken for this LOB.
        """
        try:
            self._table.put_item(
                Item=component.to_dynamo_item(),
                ConditionExpression=Attr("component_name").not_exists(),
            )
        except self._table.meta.client.exceptions.ConditionalCheckFailedException:
            raise ComponentAlreadyExistsError(component.lob_id, component.name)

        logger.info(
            "Component registered",
            extra={"lob_id": component.lob_id, "component_name": component.name},
        )
        return component

    def get_component(self, lob_id: str, component_name: str) -> Component:
        """Get a component by LOB and name.

        Raises:
            ComponentNotFoundError: If the component does not exist.
        """
        response = self._table.get_item(
            Key={"lob_id": lob_id, "component_name": component_name}
        )
        item = response.get("Item")
        if not item:
            raise ComponentNotFoundError(lob_id, component_name)
        return Component.from_dynamo_item(item)

    def list_components_for_lob(
        self,
        lob_id: str,
        limit: int = 200,
        last_evaluated_key: dict | None = None,
    ) -> tuple[list[Component], dict | None]:
        """List all components registered to a LOB."""
        query_kwargs: dict[str, Any] = {
            "KeyConditionExpression": Key("lob_id").eq(lob_id),
            "Limit": limit,
        }
        if last_evaluated_key:
            query_kwargs["ExclusiveStartKey"] = last_evaluated_key

        response = self._table.query(**query_kwargs)
        components = [
            Component.from_dynamo_item(item) for item in response.get("Items", [])
        ]
        next_key = response.get("LastEvaluatedKey")
        return components, next_key

    def update_component(self, component: Component) -> Component:
        """Update a component (new version, parameters, etc.)."""
        component.updated_at = datetime.now(timezone.utc)
        self._table.put_item(Item=component.to_dynamo_item())
        logger.info(
            "Component updated",
            extra={
                "lob_id": component.lob_id,
                "component_name": component.name,
                "version": component.version,
            },
        )
        return component

    def retire_component(self, lob_id: str, component_name: str) -> None:
        """Mark a component as RETIRED."""
        self._table.update_item(
            Key={"lob_id": lob_id, "component_name": component_name},
            UpdateExpression="SET #status = :status, updated_at = :now",
            ExpressionAttributeNames={"#status": "status"},
            ExpressionAttributeValues={
                ":status": "RETIRED",
                ":now": datetime.now(timezone.utc).isoformat(),
            },
        )
        logger.info(
            "Component retired",
            extra={"lob_id": lob_id, "component_name": component_name},
        )

    def list_global_components(self) -> list[Component]:
        """List all GLOBAL-scoped components (baseline infra for all accounts).

        Uses a scan with filter — acceptable because GLOBAL components
        are a small, bounded set (typically < 20).
        """
        response = self._table.scan(
            FilterExpression=Attr("scope").eq("GLOBAL"),
        )
        return [Component.from_dynamo_item(item) for item in response.get("Items", [])]


# =============================================================================
# Deployment Repository
# =============================================================================


class DeploymentRepository:
    """CRUD operations for the DeploymentsTable and DeploymentTargetsTable."""

    def __init__(
        self,
        deployments_table_name: str | None = None,
        targets_table_name: str | None = None,
    ) -> None:
        config = get_config()
        self._deployments_table_name = (
            deployments_table_name or config.deployments_table_name
        )
        self._targets_table_name = (
            targets_table_name or config.deployment_targets_table_name
        )

    @property
    def _deployments_table(self) -> Any:
        return _get_table(self._deployments_table_name)

    @property
    def _targets_table(self) -> Any:
        return _get_table(self._targets_table_name)

    # --- Deployments ---

    def create_deployment(self, deployment: Deployment) -> Deployment:
        """Create a new deployment record."""
        deployment.total_targets = deployment.calculate_total_targets()
        self._deployments_table.put_item(Item=deployment.to_dynamo_item())
        logger.info(
            "Deployment created",
            extra={
                "deployment_id": deployment.deployment_id,
                "lob_id": deployment.lob_id,
                "total_targets": deployment.total_targets,
            },
        )
        return deployment

    def get_deployment(self, deployment_id: str) -> Deployment:
        """Get a deployment by ID.

        Raises:
            DeploymentNotFoundError: If the deployment does not exist.
        """
        response = self._deployments_table.get_item(
            Key={"deployment_id": deployment_id}
        )
        item = response.get("Item")
        if not item:
            raise DeploymentNotFoundError(deployment_id)
        return Deployment.from_dynamo_item(item)

    def list_deployments_for_lob(
        self,
        lob_id: str,
        limit: int = 50,
        last_evaluated_key: dict | None = None,
    ) -> tuple[list[Deployment], dict | None]:
        """List deployments for a LOB (via LobDeploymentsIndex GSI)."""
        query_kwargs: dict[str, Any] = {
            "IndexName": "LobDeploymentsIndex",
            "KeyConditionExpression": Key("lob_id").eq(lob_id),
            "ScanIndexForward": False,  # newest first
            "Limit": limit,
        }
        if last_evaluated_key:
            query_kwargs["ExclusiveStartKey"] = last_evaluated_key

        response = self._deployments_table.query(**query_kwargs)
        deployments = [
            Deployment.from_dynamo_item(item) for item in response.get("Items", [])
        ]
        next_key = response.get("LastEvaluatedKey")
        return deployments, next_key

    def update_deployment_status(
        self,
        deployment_id: str,
        status: str,
        succeeded_targets: int | None = None,
        failed_targets: int | None = None,
        completed_at: datetime | None = None,
        step_function_execution_arn: str | None = None,
    ) -> None:
        """Update deployment status and counters."""
        update_parts = ["#status = :status", "updated_at = :now"]
        expr_values: dict[str, Any] = {
            ":status": status,
            ":now": datetime.now(timezone.utc).isoformat(),
        }

        if succeeded_targets is not None:
            update_parts.append("succeeded_targets = :succeeded")
            expr_values[":succeeded"] = succeeded_targets
        if failed_targets is not None:
            update_parts.append("failed_targets = :failed")
            expr_values[":failed"] = failed_targets
        if completed_at:
            update_parts.append("completed_at = :completed")
            expr_values[":completed"] = completed_at.isoformat()
        if step_function_execution_arn:
            update_parts.append("step_function_execution_arn = :sfn_arn")
            expr_values[":sfn_arn"] = step_function_execution_arn

        self._deployments_table.update_item(
            Key={"deployment_id": deployment_id},
            UpdateExpression="SET " + ", ".join(update_parts),
            ExpressionAttributeNames={"#status": "status"},
            ExpressionAttributeValues=expr_values,
        )

    # --- Deployment Targets ---

    def create_targets(self, targets: list[DeploymentTarget]) -> None:
        """Batch write deployment targets."""
        with self._targets_table.batch_writer() as batch:
            for target in targets:
                batch.put_item(Item=target.to_dynamo_item())

        logger.info(
            "Deployment targets created",
            extra={
                "deployment_id": targets[0].deployment_id if targets else "unknown",
                "count": len(targets),
            },
        )

    def get_targets_for_deployment(
        self,
        deployment_id: str,
        limit: int = 1000,
        last_evaluated_key: dict | None = None,
    ) -> tuple[list[DeploymentTarget], dict | None]:
        """Get all targets for a deployment."""
        query_kwargs: dict[str, Any] = {
            "KeyConditionExpression": Key("deployment_id").eq(deployment_id),
            "Limit": limit,
        }
        if last_evaluated_key:
            query_kwargs["ExclusiveStartKey"] = last_evaluated_key

        response = self._targets_table.query(**query_kwargs)
        targets = [
            DeploymentTarget.from_dynamo_item(item)
            for item in response.get("Items", [])
        ]
        next_key = response.get("LastEvaluatedKey")
        return targets, next_key

    def update_target_status(
        self,
        deployment_id: str,
        target_key: str,
        status: str,
        stack_id: str | None = None,
        error: str | None = None,
    ) -> None:
        """Update a single deployment target's status."""
        update_parts = ["#status = :status"]
        expr_values: dict[str, Any] = {":status": status}
        now = datetime.now(timezone.utc).isoformat()

        if status == "IN_PROGRESS":
            update_parts.append("started_at = :started")
            expr_values[":started"] = now
        if status in ("SUCCEEDED", "FAILED", "SKIPPED", "ROLLED_BACK"):
            update_parts.append("completed_at = :completed")
            expr_values[":completed"] = now
        if stack_id:
            update_parts.append("stack_id = :stack_id")
            expr_values[":stack_id"] = stack_id
        if error:
            update_parts.append("error = :error")
            expr_values[":error"] = error

        self._targets_table.update_item(
            Key={"deployment_id": deployment_id, "target_key": target_key},
            UpdateExpression="SET " + ", ".join(update_parts),
            ExpressionAttributeNames={"#status": "status"},
            ExpressionAttributeValues=expr_values,
        )
