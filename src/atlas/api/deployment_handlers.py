"""Lambda handlers for /lobs/{lob_id}/deployments and /health endpoints."""

from __future__ import annotations

from typing import Any

from atlas.api.validators import (
    CreateDeploymentRequest,
    error_response,
    parse_request_body,
    success_response,
)
from atlas.common.exceptions import (
    AtlasError,
    DeploymentNotFoundError,
    LobNotFoundError,
    LobSuspendedError,
)
from atlas.common.logger import configure_logging, get_logger
from atlas.models.deployment import Deployment, DeploymentStatus, DeploymentTrigger
from atlas.orchestrator.workflow import WorkflowOrchestrator
from atlas.planner.planner import DeploymentPlanner, generate_deployment_id
from atlas.registry.catalog_service import CatalogService
from atlas.registry.lob_service import LobService
from atlas.state.repository import DeploymentRepository

logger = get_logger(__name__)


def handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    """Route /lobs/{lob_id}/deployments and /health requests."""
    configure_logging()

    http_method = event.get("httpMethod", "")
    resource = event.get("resource", "")
    path_params = event.get("pathParameters") or {}
    lob_id = path_params.get("lob_id", "")
    deployment_id = path_params.get("deployment_id")

    try:
        # Health check
        if resource == "/health":
            return _health_check()

        if http_method == "POST" and not deployment_id:
            return _create_deployment(lob_id, event)
        elif http_method == "GET" and not deployment_id:
            return _list_deployments(lob_id, event)
        elif http_method == "GET" and deployment_id:
            return _get_deployment(lob_id, deployment_id)
        else:
            return error_response("Method not allowed", "METHOD_NOT_ALLOWED", 405)
    except AtlasError as e:
        status = _error_status_code(e)
        return error_response(e.message, e.error_code, status)
    except ValueError as e:
        return error_response(str(e), "VALIDATION_ERROR", 400)
    except Exception:
        logger.error("Unexpected error", exc_info=True)
        return error_response("Internal server error", "INTERNAL_ERROR", 500)


def _health_check() -> dict[str, Any]:
    return success_response({"status": "healthy", "service": "atlas"})


def _create_deployment(lob_id: str, event: dict[str, Any]) -> dict[str, Any]:
    req = parse_request_body(event.get("body"), CreateDeploymentRequest)
    assert isinstance(req, CreateDeploymentRequest)

    # Verify LOB is active
    lob_service = LobService()
    lob = lob_service.get_active_lob(lob_id)

    # Load requested components
    catalog = CatalogService()
    components = []
    for name in req.components:
        component = catalog.get_component(lob_id, name)
        components.append(component)

    # Build plan
    deployment_id = generate_deployment_id()
    planner = DeploymentPlanner(components)
    phases = planner.build_phases()
    targets = planner.build_target_matrix(
        deployment_id=deployment_id,
        lob_id=lob_id,
        accounts=req.target_accounts,
        environments=req.environments,
        regions=req.regions,
        component_version_overrides=req.component_version_overrides,
    )

    # Determine trigger type
    trigger = DeploymentTrigger.MANUAL
    if req.component_version_overrides:
        trigger = DeploymentTrigger.MANUAL_ROLLBACK

    # Create deployment
    deployment = Deployment(
        deployment_id=deployment_id,
        lob_id=lob_id,
        status=DeploymentStatus.PENDING,
        trigger=trigger,
        target_accounts=req.target_accounts,
        components=req.components,
        component_version_overrides=req.component_version_overrides,
        environments=req.environments,
        regions=req.regions,
    )

    repo = DeploymentRepository()
    repo.create_deployment(deployment)
    repo.create_targets(targets)

    # Start orchestrator
    orchestrator = WorkflowOrchestrator()
    execution_arn = orchestrator.start_deployment(
        deployment_id=deployment_id,
        lob_id=lob_id,
        lob_prefix=lob.prefix,
        phases=[
            {"phase_number": p.phase_number, "components": p.components}
            for p in phases
        ],
        target_accounts=req.target_accounts,
        environments=req.environments,
        regions=req.regions,
    )

    repo.update_deployment_status(
        deployment_id=deployment_id,
        status=DeploymentStatus.PLANNING.value,
        step_function_execution_arn=execution_arn,
    )

    return success_response(
        {
            "deployment_id": deployment_id,
            "lob_id": lob_id,
            "status": "PLANNING",
            "trigger": trigger.value,
            "execution_arn": execution_arn,
            "total_targets": len(targets),
            "phases": len(phases),
        },
        201,
    )


def _list_deployments(lob_id: str, event: dict[str, Any]) -> dict[str, Any]:
    query_params = event.get("queryStringParameters") or {}
    limit = int(query_params.get("limit", "50"))

    repo = DeploymentRepository()
    deployments, next_key = repo.list_deployments_for_lob(lob_id, limit=limit)

    return success_response({
        "items": [d.to_dynamo_item() for d in deployments],
        "count": len(deployments),
        "next_key": next_key,
    })


def _get_deployment(lob_id: str, deployment_id: str) -> dict[str, Any]:
    repo = DeploymentRepository()
    deployment = repo.get_deployment(deployment_id)

    # Load targets for detail view
    targets, _ = repo.get_targets_for_deployment(deployment_id, limit=1000)

    return success_response({
        "deployment": deployment.to_dynamo_item(),
        "targets": [t.to_dynamo_item() for t in targets],
        "target_count": len(targets),
    })


def _error_status_code(error: AtlasError) -> int:
    if isinstance(error, (LobNotFoundError, DeploymentNotFoundError)):
        return 404
    if isinstance(error, LobSuspendedError):
        return 403
    return 400
