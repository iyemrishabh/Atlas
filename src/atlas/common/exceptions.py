"""Custom exception hierarchy for Atlas.

All Atlas exceptions inherit from AtlasError, making it easy to catch
all platform-specific errors at API boundaries.
"""

from __future__ import annotations


class AtlasError(Exception):
    """Base exception for all Atlas errors."""

    def __init__(self, message: str, error_code: str = "ATLAS_ERROR") -> None:
        self.message = message
        self.error_code = error_code
        super().__init__(self.message)


# --- LOB errors ---


class LobNotFoundError(AtlasError):
    """Raised when a LOB lookup fails."""

    def __init__(self, lob_id: str) -> None:
        super().__init__(
            message=f"LOB '{lob_id}' not found",
            error_code="LOB_NOT_FOUND",
        )
        self.lob_id = lob_id


class LobAlreadyExistsError(AtlasError):
    """Raised when trying to create a LOB that already exists."""

    def __init__(self, lob_id: str) -> None:
        super().__init__(
            message=f"LOB '{lob_id}' already exists",
            error_code="LOB_ALREADY_EXISTS",
        )
        self.lob_id = lob_id


class LobPrefixConflictError(AtlasError):
    """Raised when a LOB prefix is already in use by another LOB."""

    def __init__(self, prefix: str, existing_lob_id: str) -> None:
        super().__init__(
            message=f"Prefix '{prefix}' is already used by LOB '{existing_lob_id}'",
            error_code="LOB_PREFIX_CONFLICT",
        )
        self.prefix = prefix
        self.existing_lob_id = existing_lob_id


class LobSuspendedError(AtlasError):
    """Raised when an operation is attempted on a suspended LOB."""

    def __init__(self, lob_id: str) -> None:
        super().__init__(
            message=f"LOB '{lob_id}' is suspended and cannot accept new operations",
            error_code="LOB_SUSPENDED",
        )
        self.lob_id = lob_id


# --- Account errors ---


class AccountNotFoundError(AtlasError):
    """Raised when an account registration lookup fails."""

    def __init__(self, lob_id: str, account_id: str) -> None:
        super().__init__(
            message=f"Account '{account_id}' not found in LOB '{lob_id}'",
            error_code="ACCOUNT_NOT_FOUND",
        )
        self.lob_id = lob_id
        self.account_id = account_id


class AccountAlreadyRegisteredError(AtlasError):
    """Raised when an account is already registered to a LOB."""

    def __init__(self, account_id: str, existing_lob_id: str) -> None:
        super().__init__(
            message=f"Account '{account_id}' is already registered to LOB '{existing_lob_id}'",
            error_code="ACCOUNT_ALREADY_REGISTERED",
        )
        self.account_id = account_id
        self.existing_lob_id = existing_lob_id


# --- Component errors ---


class ComponentNotFoundError(AtlasError):
    """Raised when a component lookup fails."""

    def __init__(self, lob_id: str, component_name: str) -> None:
        super().__init__(
            message=f"Component '{component_name}' not found in LOB '{lob_id}'",
            error_code="COMPONENT_NOT_FOUND",
        )
        self.lob_id = lob_id
        self.component_name = component_name


class ComponentAlreadyExistsError(AtlasError):
    """Raised when trying to register a component that already exists."""

    def __init__(self, lob_id: str, component_name: str) -> None:
        super().__init__(
            message=f"Component '{component_name}' already exists in LOB '{lob_id}'",
            error_code="COMPONENT_ALREADY_EXISTS",
        )
        self.lob_id = lob_id
        self.component_name = component_name


class ComponentVersionNotFoundError(AtlasError):
    """Raised when a specific component version doesn't exist."""

    def __init__(self, component_name: str, version: str) -> None:
        super().__init__(
            message=f"Version '{version}' not found for component '{component_name}'",
            error_code="COMPONENT_VERSION_NOT_FOUND",
        )
        self.component_name = component_name
        self.version = version


# --- Manifest & dependency errors ---


class ManifestError(AtlasError):
    """Raised when a manifest file is invalid or cannot be parsed."""

    def __init__(self, message: str) -> None:
        super().__init__(message=message, error_code="MANIFEST_ERROR")


class DependencyCycleError(AtlasError):
    """Raised when circular dependencies are detected in components."""

    def __init__(self, cycle: list[str]) -> None:
        cycle_str = " → ".join(cycle)
        super().__init__(
            message=f"Circular dependency detected: {cycle_str}",
            error_code="DEPENDENCY_CYCLE",
        )
        self.cycle = cycle


class DependencyNotFoundError(AtlasError):
    """Raised when a component depends on a non-existent component."""

    def __init__(self, component_name: str, missing_dependency: str) -> None:
        super().__init__(
            message=f"Component '{component_name}' depends on '{missing_dependency}' which does not exist",
            error_code="DEPENDENCY_NOT_FOUND",
        )
        self.component_name = component_name
        self.missing_dependency = missing_dependency


# --- Deployment errors ---


class DeploymentNotFoundError(AtlasError):
    """Raised when a deployment lookup fails."""

    def __init__(self, deployment_id: str) -> None:
        super().__init__(
            message=f"Deployment '{deployment_id}' not found",
            error_code="DEPLOYMENT_NOT_FOUND",
        )
        self.deployment_id = deployment_id


class DeploymentError(AtlasError):
    """Raised when a deployment operation fails."""

    def __init__(self, message: str) -> None:
        super().__init__(message=message, error_code="DEPLOYMENT_ERROR")


class StateTransitionError(AtlasError):
    """Raised when an invalid state transition is attempted."""

    def __init__(self, entity: str, current_state: str, target_state: str) -> None:
        super().__init__(
            message=f"Invalid state transition for {entity}: '{current_state}' → '{target_state}'",
            error_code="INVALID_STATE_TRANSITION",
        )
        self.entity = entity
        self.current_state = current_state
        self.target_state = target_state


# --- Validation errors ---


class ValidationError(AtlasError):
    """Raised when input validation fails."""

    def __init__(self, message: str) -> None:
        super().__init__(message=message, error_code="VALIDATION_ERROR")
