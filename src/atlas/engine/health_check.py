"""Post-deployment health checks."""

from __future__ import annotations

from typing import Any

from atlas.common.logger import get_logger
from atlas.engine.stack_monitor import SUCCESSFUL_STATUSES

logger = get_logger(__name__)


class HealthChecker:
    """Validates that deployed stacks are healthy after deployment.

    Currently checks CloudFormation stack status. Extensible for
    custom health checks defined in component manifests (future).
    """

    def check_stack_health(
        self,
        cf_client: Any,
        stack_name: str,
    ) -> dict[str, Any]:
        """Verify a CloudFormation stack is in a healthy state.

        Returns:
            Dict with 'healthy' (bool), 'status', and 'outputs'.
        """
        try:
            response = cf_client.describe_stacks(StackName=stack_name)
            stacks = response.get("Stacks", [])

            if not stacks:
                return {
                    "healthy": False,
                    "status": "NOT_FOUND",
                    "reason": f"Stack '{stack_name}' not found",
                    "outputs": {},
                }

            stack = stacks[0]
            stack_status = stack.get("StackStatus", "UNKNOWN")
            is_healthy = stack_status in SUCCESSFUL_STATUSES

            # Extract stack outputs for downstream consumers
            outputs = {}
            for output in stack.get("Outputs", []):
                key = output.get("OutputKey", "")
                value = output.get("OutputValue", "")
                if key:
                    outputs[key] = value

            result = {
                "healthy": is_healthy,
                "status": stack_status,
                "reason": stack.get("StackStatusReason", ""),
                "outputs": outputs,
            }

            if is_healthy:
                logger.info(
                    "Stack health check passed",
                    extra={"stack_name": stack_name},
                )
            else:
                logger.warning(
                    "Stack health check failed",
                    extra={"stack_name": stack_name, "status": stack_status},
                )

            return result

        except Exception as e:
            logger.error(
                "Health check error",
                extra={"stack_name": stack_name, "error": str(e)},
            )
            return {
                "healthy": False,
                "status": "CHECK_ERROR",
                "reason": str(e),
                "outputs": {},
            }
