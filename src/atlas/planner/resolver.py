"""Dependency resolver — DAG builder with cycle detection and topological sort.

Builds a Directed Acyclic Graph (DAG) from component dependencies,
detects circular dependencies, and produces a topologically sorted
execution order.
"""

from __future__ import annotations

from collections import defaultdict, deque
from typing import TYPE_CHECKING

from atlas.common.exceptions import DependencyCycleError, DependencyNotFoundError
from atlas.common.logger import get_logger

if TYPE_CHECKING:
    from atlas.models.component import Component

logger = get_logger(__name__)


class DependencyResolver:
    """Resolves component dependencies into a valid execution order.

    Uses Kahn's algorithm for topological sorting, which naturally
    detects cycles and produces a deterministic ordering.

    Example:
        resolver = DependencyResolver()
        resolver.add_component("iam-baseline", [])
        resolver.add_component("networking", ["iam-baseline"])
        resolver.add_component("monitoring", ["networking"])
        order = resolver.resolve()
        # → ["iam-baseline", "networking", "monitoring"]
    """

    def __init__(self) -> None:
        # Adjacency list: component → list of components that depend on it
        self._graph: dict[str, list[str]] = defaultdict(list)
        # In-degree: component → number of dependencies
        self._in_degree: dict[str, int] = {}
        # All registered component names
        self._components: set[str] = set()
        # Dependency map: component → its dependencies
        self._dependencies: dict[str, list[str]] = {}

    def add_component(self, name: str, dependencies: list[str]) -> None:
        """Register a component and its dependencies.

        Args:
            name: Component name.
            dependencies: List of component names this depends on.
        """
        self._components.add(name)
        self._dependencies[name] = dependencies

        if name not in self._in_degree:
            self._in_degree[name] = 0

        for dep in dependencies:
            self._graph[dep].append(name)
            self._in_degree[name] = self._in_degree.get(name, 0) + 1
            # Ensure dependency is tracked even if not yet added
            if dep not in self._in_degree:
                self._in_degree[dep] = 0

    def add_components(self, components: list[Component]) -> None:
        """Register multiple components from Component models.

        Args:
            components: List of Component domain objects.
        """
        for component in components:
            self.add_component(component.name, component.dependencies)

    def validate(self) -> None:
        """Validate the dependency graph.

        Checks:
        1. All dependencies reference existing components.
        2. No circular dependencies exist.

        Raises:
            DependencyNotFoundError: If a dependency is not registered.
            DependencyCycleError: If circular dependencies are detected.
        """
        # Check all dependencies exist
        for name, deps in self._dependencies.items():
            for dep in deps:
                if dep not in self._components:
                    raise DependencyNotFoundError(name, dep)

        # Check for cycles by attempting topological sort
        self._topological_sort()

    def resolve(self) -> list[str]:
        """Resolve dependencies and return execution order.

        Returns:
            Topologically sorted list of component names.

        Raises:
            DependencyNotFoundError: If a dependency is not registered.
            DependencyCycleError: If circular dependencies are detected.
        """
        self.validate()
        order = self._topological_sort()

        logger.info(
            "Dependency resolution complete",
            extra={
                "component_count": len(order),
                "execution_order": order,
            },
        )
        return order

    def _topological_sort(self) -> list[str]:
        """Kahn's algorithm for topological sorting.

        Returns:
            Sorted list of component names.

        Raises:
            DependencyCycleError: If a cycle is detected.
        """
        # Work on copies to keep the resolver reusable
        in_degree = dict(self._in_degree)
        graph = {k: list(v) for k, v in self._graph.items()}

        # Start with all nodes that have no dependencies
        queue: deque[str] = deque()
        for node in self._components:
            if in_degree.get(node, 0) == 0:
                queue.append(node)

        sorted_order: list[str] = []

        while queue:
            # Sort the queue for deterministic output
            node = queue.popleft()
            sorted_order.append(node)

            for neighbor in graph.get(node, []):
                in_degree[neighbor] -= 1
                if in_degree[neighbor] == 0:
                    queue.append(neighbor)

        if len(sorted_order) != len(self._components):
            # Cycle detected — find the components involved
            cycle_nodes = [
                name for name in self._components if name not in sorted_order
            ]
            raise DependencyCycleError(sorted(cycle_nodes))

        return sorted_order

    def get_dependency_depth(self, component_name: str) -> int:
        """Get the maximum depth of a component in the dependency tree.

        Components with no dependencies have depth 0.
        """
        order = self.resolve()
        depths: dict[str, int] = {}

        for name in order:
            deps = self._dependencies.get(name, [])
            if not deps:
                depths[name] = 0
            else:
                depths[name] = max(depths.get(dep, 0) for dep in deps) + 1

        return depths.get(component_name, 0)
