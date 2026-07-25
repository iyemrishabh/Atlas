"""Lambda handlers for /lobs/{lob_id}/accounts endpoints."""

from __future__ import annotations

from typing import Any

from atlas.api.validators import (
    RegisterAccountRequest,
    error_response,
    parse_request_body,
    success_response,
)
from atlas.common.exceptions import (
    AccountAlreadyRegisteredError,
    AccountNotFoundError,
    AtlasError,
    LobNotFoundError,
    LobSuspendedError,
)
from atlas.common.logger import configure_logging, get_logger
from atlas.models.account import AccountType
from atlas.registry.account_service import AccountService

logger = get_logger(__name__)


def handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    """Route /lobs/{lob_id}/accounts requests."""
    configure_logging()

    http_method = event.get("httpMethod", "")
    path_params = event.get("pathParameters") or {}
    lob_id = path_params.get("lob_id", "")
    account_id = path_params.get("account_id")

    try:
        if http_method == "POST" and not account_id:
            return _register_account(lob_id, event)
        elif http_method == "GET" and not account_id:
            return _list_accounts(lob_id, event)
        elif http_method == "GET" and account_id:
            return _get_account(lob_id, account_id)
        elif http_method == "DELETE" and account_id:
            return _deregister_account(lob_id, account_id)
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


def _register_account(lob_id: str, event: dict[str, Any]) -> dict[str, Any]:
    req = parse_request_body(event.get("body"), RegisterAccountRequest)
    assert isinstance(req, RegisterAccountRequest)

    service = AccountService()
    registration = service.register_account(
        lob_id=lob_id,
        account_id=req.account_id,
        account_alias=req.account_alias,
        account_type=AccountType(req.account_type),
        environments=req.environments,
        regions=req.regions,
        metadata=req.metadata,
    )

    return success_response(
        {
            **registration.to_dynamo_item(),
            "message": (
                f"Account registered. Deployment auto-triggered for "
                f"{len(req.environments)} envs x {len(req.regions)} regions."
            ),
        },
        201,
    )


def _list_accounts(lob_id: str, event: dict[str, Any]) -> dict[str, Any]:
    query_params = event.get("queryStringParameters") or {}
    limit = int(query_params.get("limit", "50"))

    service = AccountService()
    accounts, next_key = service.list_accounts(lob_id, limit=limit)

    return success_response({
        "items": [a.to_dynamo_item() for a in accounts],
        "count": len(accounts),
        "next_key": next_key,
    })


def _get_account(lob_id: str, account_id: str) -> dict[str, Any]:
    service = AccountService()
    account = service.get_account(lob_id, account_id)
    return success_response(account.to_dynamo_item())


def _deregister_account(lob_id: str, account_id: str) -> dict[str, Any]:
    service = AccountService()
    service.deregister_account(lob_id, account_id)
    return success_response({"message": f"Account '{account_id}' deregistered"})


def _error_status_code(error: AtlasError) -> int:
    if isinstance(error, (LobNotFoundError, AccountNotFoundError)):
        return 404
    if isinstance(error, AccountAlreadyRegisteredError):
        return 409
    if isinstance(error, LobSuspendedError):
        return 403
    return 400
