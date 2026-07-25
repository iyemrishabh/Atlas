"""State transition enforcement for Atlas domain objects.

Defines valid state transitions as a directed graph. Any transition not
explicitly listed here will be rejected with a StateTransitionError.
"""

from __future__ import annotations

from atlas.common.exceptions import StateTransitionError
from atlas.models.account import RegistrationStatus
from atlas.models.deployment import DeploymentStatus
from atlas.models.target import TargetStatus

# --- Deployment state machine ---
# PENDING → PLANNING → IN_PROGRESS → VALIDATING → SUCCEEDED
#                     → IN_PROGRESS → FAILED
#                     → IN_PROGRESS → PARTIALLY_FAILED
#                     → any → CANCELLED

VALID_DEPLOYMENT_TRANSITIONS: dict[DeploymentStatus, set[DeploymentStatus]] = {
    DeploymentStatus.PENDING: {
        DeploymentStatus.PLANNING,
        DeploymentStatus.CANCELLED,
    },
    DeploymentStatus.PLANNING: {
        DeploymentStatus.IN_PROGRESS,
        DeploymentStatus.FAILED,
        DeploymentStatus.CANCELLED,
    },
    DeploymentStatus.IN_PROGRESS: {
        DeploymentStatus.VALIDATING,
        DeploymentStatus.SUCCEEDED,
        DeploymentStatus.FAILED,
        DeploymentStatus.PARTIALLY_FAILED,
        DeploymentStatus.ROLLING_BACK,
        DeploymentStatus.CANCELLED,
    },
    DeploymentStatus.VALIDATING: {
        DeploymentStatus.SUCCEEDED,
        DeploymentStatus.FAILED,
        DeploymentStatus.PARTIALLY_FAILED,
    },
    DeploymentStatus.ROLLING_BACK: {
        DeploymentStatus.FAILED,
        DeploymentStatus.PARTIALLY_FAILED,
    },
    # Terminal states — no transitions out
    DeploymentStatus.SUCCEEDED: set(),
    DeploymentStatus.FAILED: set(),
    DeploymentStatus.PARTIALLY_FAILED: set(),
    DeploymentStatus.CANCELLED: set(),
}

# --- Deployment target state machine ---

VALID_TARGET_TRANSITIONS: dict[TargetStatus, set[TargetStatus]] = {
    TargetStatus.PENDING: {
        TargetStatus.IN_PROGRESS,
        TargetStatus.SKIPPED,
    },
    TargetStatus.IN_PROGRESS: {
        TargetStatus.SUCCEEDED,
        TargetStatus.FAILED,
        TargetStatus.ROLLED_BACK,
    },
    # Terminal states
    TargetStatus.SUCCEEDED: set(),
    TargetStatus.FAILED: set(),
    TargetStatus.SKIPPED: set(),
    TargetStatus.ROLLED_BACK: set(),
}

# --- Account registration state machine ---

VALID_REGISTRATION_TRANSITIONS: dict[RegistrationStatus, set[RegistrationStatus]] = {
    RegistrationStatus.PENDING_DEPLOYMENT: {
        RegistrationStatus.ACTIVE,
        RegistrationStatus.FAILED,
        RegistrationStatus.INACTIVE,
    },
    RegistrationStatus.ACTIVE: {
        RegistrationStatus.INACTIVE,
        RegistrationStatus.PENDING_DEPLOYMENT,  # re-deployment
    },
    RegistrationStatus.FAILED: {
        RegistrationStatus.PENDING_DEPLOYMENT,  # retry
        RegistrationStatus.INACTIVE,
    },
    RegistrationStatus.INACTIVE: set(),  # terminal
}


def validate_deployment_transition(
    current: DeploymentStatus,
    target: DeploymentStatus,
) -> None:
    """Validate a deployment state transition.

    Raises:
        StateTransitionError: If the transition is not allowed.
    """
    allowed = VALID_DEPLOYMENT_TRANSITIONS.get(current, set())
    if target not in allowed:
        raise StateTransitionError(
            entity="Deployment",
            current_state=current.value,
            target_state=target.value,
        )


def validate_target_transition(
    current: TargetStatus,
    target: TargetStatus,
) -> None:
    """Validate a deployment target state transition.

    Raises:
        StateTransitionError: If the transition is not allowed.
    """
    allowed = VALID_TARGET_TRANSITIONS.get(current, set())
    if target not in allowed:
        raise StateTransitionError(
            entity="DeploymentTarget",
            current_state=current.value,
            target_state=target.value,
        )


def validate_registration_transition(
    current: RegistrationStatus,
    target: RegistrationStatus,
) -> None:
    """Validate an account registration state transition.

    Raises:
        StateTransitionError: If the transition is not allowed.
    """
    allowed = VALID_REGISTRATION_TRANSITIONS.get(current, set())
    if target not in allowed:
        raise StateTransitionError(
            entity="AccountRegistration",
            current_state=current.value,
            target_state=target.value,
        )
