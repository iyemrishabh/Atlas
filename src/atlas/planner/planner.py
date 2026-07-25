"""Deployment planner — groups components into phases and builds the target matrix."""

from __future__ import annotations

import uuid
from collections import defaultdict
from typing import TYPE_CHECKING

from atlas.common.logger import get_logger
from atlas.models.phase import Phase
from atlas.models.target import DeploymentTarget
from atlas.planner.resolver import DependencyResolver

if TYPE_CHECKING:
    from atlas.models.component import Component

logger = get_logger(__name__)


class DeploymentPlanner:
    """Plans deployment execution by grouping components into parallel phases
    and expanding the full deployment target matrix.

    Given components with dependencies, the planner:
    1. Resolves dependency order via topological sort
    2. Groups independent components into phases for parallel execution
    3. Expands the matrix: phases × accounts × environments × regions

    Example:
        Components: A(no deps), B(no deps), C(depends on A), D(depends on A,B)
        → Phase 1: [A, B]  (parallel — no deps)
        → Phase 2: [C, D]  (parallel — both depend only on Phase 1)
    """

    def __init__(self, components: list[Component]) -> None:
        self._components = {c.name: c for c in components}
        self._resolver = DependencyResolver()
        self._resolver.add_components(components)

    def build_phases(self) -> list[Phase]:
        """Group components into sequential phases of parallel work.

        Components at the same dependency depth can run in parallel.

        Returns:
            Ordered list of Phases.
        """
        # Resolve execution order
        execution_order = self._resolver.resolve()

        # Calculate depth for each component
        depths: dict[str, int] = {}
        for name in execution_order:
            component = self._components[name]
            if not component.dependencies:
                depths[name] = 0
            else:
                depths[name] = (
                    max(depths[dep] for dep in component.dependencies) + 1
                )

        # Group by depth → each depth level is a phase
        depth_groups: dict[int, list[str]] = defaultdict(list)
        for name in execution_order:
            depth_groups[depths[name]].append(name)

        # Build Phase objects
        phases = [
            Phase(
                phase_number=depth + 1,
                components=sorted(depth_groups[depth]),  # sorted for determinism
            )
            for depth in sorted(depth_groups.keys())
        ]

        logger.info(
            "Execution phases built",
            extra={
                "total_phases": len(phases),
                "phase_sizes": [p.size for p in phases],
            },
        )

        return phases

    def build_target_matrix(
        self,
        deployment_id: str,
        lob_id: str,
        accounts: list[str],
        environments: list[str],
        regions: list[str],
        component_version_overrides: dict[str, str] | None = None,
    ) -> list[DeploymentTarget]:
        """Expand the full deployment matrix into individual targets.

        Creates one DeploymentTarget for each cell:
        component × account × environment × region

        Args:
            deployment_id: Parent deployment ID.
            lob_id: LOB that owns this deployment.
            accounts: Target AWS account IDs.
            environments: Target environments.
            regions: Target AWS regions.
            component_version_overrides: Version overrides for rollback.

        Returns:
            List of DeploymentTarget instances.
        """
        overrides = component_version_overrides or {}
        targets: list[DeploymentTarget] = []

        for component_name, component in self._components.items():
            if not component.is_deployable():
                continue

            version = overrides.get(component_name, component.version)

            for account_id in accounts:
                for env in environments:
                    for region in regions:
                        target_key = DeploymentTarget.build_target_key(
                            account_id, env, region, component_name
                        )
                        target = DeploymentTarget(
                            deployment_id=deployment_id,
                            target_key=target_key,
                            lob_id=lob_id,
                            account_id=account_id,
                            environment=env,
                            region=region,
                            component_name=component_name,
                            component_version=version,
                        )
                        targets.append(target)

        logger.info(
            "Target matrix built",
            extra={
                "deployment_id": deployment_id,
                "total_targets": len(targets),
                "accounts": len(accounts),
                "components": len(self._components),
                "environments": len(environments),
                "regions": len(regions),
            },
        )

        return targets


def generate_deployment_id() -> str:
    """Generate a unique deployment ID."""
    return f"dep-{uuid.uuid4().hex[:12]}"
