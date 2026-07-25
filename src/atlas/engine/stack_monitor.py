"""CloudFormation stack monitor — polls stack status until terminal."""

from __future__ import annotations

from typing import Any

from atlas.common.logger import get_logger

logger = get_logger(__name__)

# Terminal stack statuses
SUCCESSFUL_STATUSES = {
    "CREATE_COMPLETE",
    "UPDATE_COMPLETE",
    "IMPORT_COMPLETE",
}

FAILED_STATUSES = {
    "CREATE_FAILED",
    "ROLLBACK_COMPLETE",
    "ROLLBACK_FAILED",
    "UPDATE_ROLLBACK_COMPLETE",
    "UPDATE_ROLLBACK_FAILED",
    "DELETE_FAILED",
    "IMPORT_ROLLBACK_COMPLETE",
    "IMPORT_ROLLBACK_FAILED",
}

IN_PROGRESS_STATUSES = {
    "CREATE_IN_PROGRESS",
    "ROLLBACK_IN_PROGRESS",
    "DELETE_IN_PROGRESS",
    "UPDATE_IN_PROGRESS",
    "UPDATE_COMPLETE_CLEANUP_IN_PROGRESS",
    "UPDATE_ROLLBACK_IN_PROGRESS",
    "UPDATE_ROLLBACK_COMPLETE_CLEANUP_IN_PROGRESS",
    "REVIEW_IN_PROGRESS",
    "IMPORT_IN_PROGRESS",
    "IMPORT_ROLLBACK_IN_PROGRESS",
}


class StackMonitor:
    """Monitors CloudFormation stack operations and returns structured results.

    Used by Step Functions to poll stack status during deployment.
    The orchestrator calls check_stack_status() in a wait loop until
    the stack reaches a terminal state.
    """

    def check_stack_status(
        self,
        cf_client: Any,
        stack_name: str,
    ) -> dict[str, Any]:
        """Check the current status of a CloudFormation stack.

        Returns:
            Dict with:
            - status: 'IN_PROGRESS', 'SUCCEEDED', or 'FAILED'
            - stack_status: Raw CF status string
            - reason: Status reason (for failures)
        """
        try:
            response = cf_client.describe_stacks(StackName=stack_name)
            stacks = response.get("Stacks", [])

            if not stacks:
                return {
                    "status": "FAILED",
                    "stack_status": "NOT_FOUND",
                    "reason": f"Stack '{stack_name}' not found",
                }

            stack = stacks[0]
            stack_status = stack.get("StackStatus", "UNKNOWN")
            reason = stack.get("StackStatusReason", "")

            if stack_status in SUCCESSFUL_STATUSES:
                logger.info(
                    "Stack operation succeeded",
                    extra={"stack_name": stack_name, "status": stack_status},
                )
                return {
                    "status": "SUCCEEDED",
                    "stack_status": stack_status,
                    "stack_id": stack.get("StackId", ""),
                    "reason": reason,
                }

            if stack_status in FAILED_STATUSES:
                logger.error(
                    "Stack operation failed",
                    extra={
                        "stack_name": stack_name,
                        "status": stack_status,
                        "reason": reason,
                    },
                )
                return {
                    "status": "FAILED",
                    "stack_status": stack_status,
                    "reason": reason or f"Stack entered {stack_status}",
                }

            # Still in progress
            return {
                "status": "IN_PROGRESS",
                "stack_status": stack_status,
                "reason": reason,
            }

        except Exception as e:
            logger.error(
                "Error checking stack status",
                extra={"stack_name": stack_name, "error": str(e)},
            )
            return {
                "status": "FAILED",
                "stack_status": "CHECK_ERROR",
                "reason": str(e),
            }
