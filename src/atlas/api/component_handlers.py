"""Lambda handlers for /lobs/{lob_id}/components endpoints."""

from __future__ import annotations

from typing import Any

from atlas.api.validators import (
    RegisterComponentRequest,
    UpdateComponentRequest,
    error_response,
    parse_request_body,
    success_response,
)
from atlas.common.exceptions import (
    AtlasError,
    ComponentAlreadyExistsError,
    ComponentNotFoundError,
    LobNotFoundError,
    LobSuspendedError,
)
from atlas.common.logger import configure_logging, get_logger
from atlas.models.component import ComponentScope
from atlas.registry.catalog_service import CatalogService

logger = get_logger(__name__)


def handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    """Route /lobs/{lob_id}/components requests."""
    configure_logging()

    http_method = event.get("httpMethod", "")
    path_params = event.get("pathParameters") or {}
    lob_id = path_params.get("lob_id", "")
    component_name = path_params.get("component_name")

    try:
        if http_method == "POST" and not component_name:
            return _register_component(lob_id, event)
        elif http_method == "GET" and not component_name:
            return _list_components(lob_id, event)
        elif http_method == "GET" and component_name:
            return _get_component(lob_id, component_name)
        elif http_method == "PUT" and component_name:
            return _update_component(lob_id, component_name, event)
        elif http_method == "DELETE" and component_name:
            return _retire_component(lob_id, component_name)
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


def _register_component(lob_id: str, event: dict[str, Any]) -> dict[str, Any]:
    req = parse_request_body(event.get("body"), RegisterComponentRequest)
    assert isinstance(req, RegisterComponentRequest)

    service = CatalogService()
    component = service.register_component(
        lob_id=lob_id,
        name=req.name,
        version=req.version,
        template_url=req.template_url,
        description=req.description,
        scope=ComponentScope(req.scope),
        dependencies=req.dependencies,
        parameters=req.parameters,
    )

    return success_response(component.to_dynamo_item(), 201)


def _list_components(lob_id: str, event: dict[str, Any]) -> dict[str, Any]:
    query_params = event.get("queryStringParameters") or {}
    limit = int(query_params.get("limit", "200"))

    service = CatalogService()
    components, next_key = service.list_components(lob_id, limit=limit)

    return success_response({
        "items": [c.to_dynamo_item() for c in components],
        "count": len(components),
        "next_key": next_key,
    })


def _get_component(lob_id: str, component_name: str) -> dict[str, Any]:
    service = CatalogService()
    component = service.get_component(lob_id, component_name)
    return success_response(component.to_dynamo_item())


def _update_component(
    lob_id: str, component_name: str, event: dict[str, Any]
) -> dict[str, Any]:
    req = parse_request_body(event.get("body"), UpdateComponentRequest)
    assert isinstance(req, UpdateComponentRequest)

    service = CatalogService()
    component = service.update_component(
        lob_id=lob_id,
        component_name=component_name,
        new_version=req.version,
        new_template_url=req.template_url,
        parameters=req.parameters,
        description=req.description,
    )

    return success_response(component.to_dynamo_item())


def _retire_component(lob_id: str, component_name: str) -> dict[str, Any]:
    service = CatalogService()
    service.retire_component(lob_id, component_name)
    return success_response({"message": f"Component '{component_name}' retired"})


def _error_status_code(error: AtlasError) -> int:
    if isinstance(error, (LobNotFoundError, ComponentNotFoundError)):
        return 404
    if isinstance(error, ComponentAlreadyExistsError):
        return 409
    if isinstance(error, LobSuspendedError):
        return 403
    return 400
