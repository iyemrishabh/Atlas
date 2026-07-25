"""Lambda handlers for /lobs endpoints."""

from __future__ import annotations

from typing import Any

from atlas.api.validators import (
    RegisterLobRequest,
    UpdateLobRequest,
    error_response,
    parse_request_body,
    success_response,
)
from atlas.common.exceptions import (
    AtlasError,
    LobAlreadyExistsError,
    LobNotFoundError,
    LobPrefixConflictError,
)
from atlas.common.logger import configure_logging, get_logger
from atlas.registry.lob_service import LobService

logger = get_logger(__name__)


def handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    """Route /lobs requests to the appropriate handler."""
    configure_logging()

    http_method = event.get("httpMethod", "")
    path_params = event.get("pathParameters") or {}
    lob_id = path_params.get("lob_id")

    try:
        if http_method == "POST" and not lob_id:
            return _register_lob(event)
        elif http_method == "GET" and not lob_id:
            return _list_lobs(event)
        elif http_method == "GET" and lob_id:
            return _get_lob(lob_id)
        elif http_method == "PATCH" and lob_id:
            return _update_lob(lob_id, event)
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


def _register_lob(event: dict[str, Any]) -> dict[str, Any]:
    req = parse_request_body(event.get("body"), RegisterLobRequest)
    assert isinstance(req, RegisterLobRequest)

    service = LobService()
    lob = service.register_lob(
        lob_id=req.lob_id,
        prefix=req.prefix,
        display_name=req.display_name,
        owner_email=req.owner_email,
        cost_center=req.cost_center,
        metadata=req.metadata,
    )

    return success_response(lob.to_dynamo_item(), 201)


def _list_lobs(event: dict[str, Any]) -> dict[str, Any]:
    query_params = event.get("queryStringParameters") or {}
    limit = int(query_params.get("limit", "50"))

    service = LobService()
    lobs, next_key = service.list_lobs(limit=limit)

    return success_response({
        "items": [lob.to_dynamo_item() for lob in lobs],
        "count": len(lobs),
        "next_key": next_key,
    })


def _get_lob(lob_id: str) -> dict[str, Any]:
    service = LobService()
    lob = service.get_lob(lob_id)
    return success_response(lob.to_dynamo_item())


def _update_lob(lob_id: str, event: dict[str, Any]) -> dict[str, Any]:
    req = parse_request_body(event.get("body"), UpdateLobRequest)
    assert isinstance(req, UpdateLobRequest)

    service = LobService()
    lob = service.update_lob(
        lob_id=lob_id,
        display_name=req.display_name,
        owner_email=req.owner_email,
        cost_center=req.cost_center,
        metadata=req.metadata,
    )

    return success_response(lob.to_dynamo_item())


def _error_status_code(error: AtlasError) -> int:
    """Map domain errors to HTTP status codes."""
    if isinstance(error, LobNotFoundError):
        return 404
    if isinstance(error, (LobAlreadyExistsError, LobPrefixConflictError)):
        return 409
    return 400
