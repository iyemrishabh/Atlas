"""Account registration trigger — handles AccountRegistered events from EventBridge.

This Lambda handler fires when a LOB registers a new account via the API.
It loads the LOB's components, resolves dependencies, builds the deployment
plan, and starts the Step Functions orchestrator.
"""

from __future__ import annotations

from typing import Any

from atlas.common.logger import configure_logging, get_logger
from atlas.models.deployment import Deployment, DeploymentStatus, DeploymentTrigger
from atlas.orchestrator.workflow import WorkflowOrchestrator
from atlas.planner.planner import DeploymentPlanner, generate_deployment_id
from atlas.registry.catalog_service import CatalogService
from atlas.state.repository import DeploymentRepository

logger = get_logger(__name__)


def handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    """Lambda handler for AccountRegistered EventBridge events.

    Event detail format:
    {
        "lob_id": "cost-optimization",
        "lob_prefix": "costopt",
        "account_id": "111111111111",
        "account_alias": "costopt-prod-useast1",
        "account_type": "PRODUCTION",
        "environments": ["dev", "test", "prod"],
        "regions": ["us-east-1", "eu-west-1", "ap-south-1", "us-west-2"]
    }
    """
    configure_logging()

    detail = event.get("detail", {})
    lob_id = detail["lob_id"]
    lob_prefix = detail["lob_prefix"]
    account_id = detail["account_id"]
    environments = detail["environments"]
    regions = detail["regions"]

    logger.set_correlation(lob_id=lob_id, account_id=account_id)
    logger.info("AccountRegistered event received — starting onboarding")

    # Step 1: Load LOB's deployable components (LOB-specific + GLOBAL)
    catalog = CatalogService()
    components = catalog.get_deployable_components(lob_id)

    if not components:
        logger.warning("No deployable components found for LOB — skipping deployment")
        return {
            "status": "SKIPPED",
            "reason": "No deployable components registered",
            "lob_id": lob_id,
            "account_id": account_id,
        }

    # Step 2: Build deployment plan
    deployment_id = generate_deployment_id()
    planner = DeploymentPlanner(components)
    phases = planner.build_phases()
    targets = planner.build_target_matrix(
        deployment_id=deployment_id,
        lob_id=lob_id,
        accounts=[account_id],
        environments=environments,
        regions=regions,
    )

    # Step 3: Create deployment record
    deployment = Deployment(
        deployment_id=deployment_id,
        lob_id=lob_id,
        status=DeploymentStatus.PENDING,
        trigger=DeploymentTrigger.ACCOUNT_REGISTRATION,
        target_accounts=[account_id],
        components=[c.name for c in components],
        environments=environments,
        regions=regions,
    )

    repo = DeploymentRepository()
    repo.create_deployment(deployment)
    repo.create_targets(targets)

    # Step 4: Start Step Functions orchestrator
    orchestrator = WorkflowOrchestrator()
    execution_arn = orchestrator.start_deployment(
        deployment_id=deployment_id,
        lob_id=lob_id,
        lob_prefix=lob_prefix,
        phases=[
            {"phase_number": p.phase_number, "components": p.components}
            for p in phases
        ],
        target_accounts=[account_id],
        environments=environments,
        regions=regions,
    )

    # Update deployment with execution ARN
    repo.update_deployment_status(
        deployment_id=deployment_id,
        status=DeploymentStatus.PLANNING.value,
        step_function_execution_arn=execution_arn,
    )

    logger.info(
        "Deployment orchestration started",
        extra={
            "deployment_id": deployment_id,
            "execution_arn": execution_arn,
            "component_count": len(components),
            "phase_count": len(phases),
            "target_count": len(targets),
        },
    )

    return {
        "status": "STARTED",
        "deployment_id": deployment_id,
        "execution_arn": execution_arn,
        "lob_id": lob_id,
        "account_id": account_id,
        "component_count": len(components),
        "target_count": len(targets),
    }
