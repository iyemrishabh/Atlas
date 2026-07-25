"""Component catalog service — manages infrastructure repos for LOBs."""

from __future__ import annotations

from datetime import datetime, timezone

from atlas.common.exceptions import (
    ComponentVersionNotFoundError,
)
from atlas.common.logger import get_logger
from atlas.models.component import Component, ComponentScope, ComponentStatus, ComponentVersion
from atlas.registry.lob_service import LobService
from atlas.state.repository import ComponentRepository

logger = get_logger(__name__)


class CatalogService:
    """Manages the Component Catalog — registration, versioning, and retirement.

    Each LOB registers their infrastructure repos (components) here.
    When an account is onboarded, Atlas queries this catalog to determine
    which components to deploy.
    """

    def __init__(
        self,
        lob_service: LobService | None = None,
        component_repo: ComponentRepository | None = None,
    ) -> None:
        self._lob_service = lob_service or LobService()
        self._repo = component_repo or ComponentRepository()

    def register_component(
        self,
        lob_id: str,
        name: str,
        version: str,
        template_url: str,
        description: str = "",
        scope: ComponentScope = ComponentScope.LOB,
        dependencies: list[str] | None = None,
        parameters: dict[str, str] | None = None,
    ) -> Component:
        """Register a new component (infrastructure repo) for a LOB.

        Args:
            lob_id: LOB that owns this component
            name: Component name (typically matches repo name)
            version: Initial version
            template_url: S3 URL to the CloudFormation template
            description: What this component does
            scope: GLOBAL (all accounts) or LOB (only this LOB's accounts)
            dependencies: Component names that must deploy before this one
            parameters: CloudFormation parameters

        Returns:
            The registered Component.

        Raises:
            LobNotFoundError: If the LOB does not exist.
            LobSuspendedError: If the LOB is suspended.
            ComponentAlreadyExistsError: If the component name is taken.
        """
        # Verify LOB is active
        self._lob_service.get_active_lob(lob_id)

        component = Component(
            lob_id=lob_id,
            name=name,
            version=version,
            description=description,
            scope=scope,
            dependencies=dependencies or [],
            template_url=template_url,
            parameters=parameters or {},
            status=ComponentStatus.REGISTERED,
        )

        created = self._repo.register_component(component)

        logger.info(
            "Component registered",
            extra={
                "lob_id": lob_id,
                "component_name": name,
                "version": version,
                "scope": scope.value,
            },
        )
        return created

    def get_component(self, lob_id: str, component_name: str) -> Component:
        """Get a component by LOB and name.

        Raises:
            ComponentNotFoundError: If the component does not exist.
        """
        return self._repo.get_component(lob_id, component_name)

    def list_components(
        self,
        lob_id: str,
        limit: int = 200,
        last_evaluated_key: dict | None = None,
    ) -> tuple[list[Component], dict | None]:
        """List all components registered to a LOB."""
        return self._repo.list_components_for_lob(
            lob_id, limit=limit, last_evaluated_key=last_evaluated_key
        )

    def update_component(
        self,
        lob_id: str,
        component_name: str,
        new_version: str,
        new_template_url: str,
        parameters: dict[str, str] | None = None,
        description: str | None = None,
    ) -> Component:
        """Update a component to a new version.

        The previous version is saved to version_history for rollback support.

        Args:
            lob_id: LOB that owns the component
            component_name: Component to update
            new_version: New semantic version
            new_template_url: S3 URL to the new CloudFormation template
            parameters: Updated parameters (None = keep existing)
            description: Updated description (None = keep existing)

        Returns:
            The updated Component with version history preserved.

        Raises:
            ComponentNotFoundError: If the component does not exist.
        """
        component = self._repo.get_component(lob_id, component_name)

        # Save current version to history before updating
        component.version_history.append(
            ComponentVersion(
                version=component.version,
                template_url=component.template_url,
                published_at=component.updated_at,
            )
        )

        # Update to new version
        component.version = new_version
        component.template_url = new_template_url
        if parameters is not None:
            component.parameters = parameters
        if description is not None:
            component.description = description
        component.status = ComponentStatus.ACTIVE
        component.updated_at = datetime.now(timezone.utc)

        updated = self._repo.update_component(component)

        logger.info(
            "Component updated to new version",
            extra={
                "lob_id": lob_id,
                "component_name": component_name,
                "old_version": component.version_history[-1].version,
                "new_version": new_version,
            },
        )
        return updated

    def retire_component(self, lob_id: str, component_name: str) -> None:
        """Retire a component — it will no longer be deployed.

        Existing deployments are not affected; the component is simply
        excluded from future onboarding.

        Raises:
            ComponentNotFoundError: If the component does not exist.
        """
        # Verify it exists
        self._repo.get_component(lob_id, component_name)
        self._repo.retire_component(lob_id, component_name)

        logger.info(
            "Component retired",
            extra={"lob_id": lob_id, "component_name": component_name},
        )

    def get_deployable_components(self, lob_id: str) -> list[Component]:
        """Get all components eligible for deployment for a LOB.

        Returns LOB-specific components + all GLOBAL components,
        filtered to only those in a deployable state.
        """
        # Get LOB's own components
        lob_components, _ = self._repo.list_components_for_lob(lob_id, limit=500)

        # Get global baseline components
        global_components = self._repo.list_global_components()

        # Combine, deduplicate by name, and filter to deployable only
        seen: set[str] = set()
        deployables: list[Component] = []
        for comp in lob_components + global_components:
            if comp.name not in seen and comp.is_deployable():
                seen.add(comp.name)
                deployables.append(comp)
        return deployables

    def get_version_template_url(
        self,
        lob_id: str,
        component_name: str,
        version: str,
    ) -> str:
        """Look up the template URL for a specific version (for rollback).

        Raises:
            ComponentNotFoundError: If the component does not exist.
            ComponentVersionNotFoundError: If the version is not in history.
        """
        component = self._repo.get_component(lob_id, component_name)
        url = component.get_version_template(version)
        if url is None:
            raise ComponentVersionNotFoundError(component_name, version)
        return url
