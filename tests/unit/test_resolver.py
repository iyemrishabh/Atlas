"""Unit tests for DAG dependency resolver and phase planner."""

from __future__ import annotations

import pytest

from atlas.common.exceptions import DependencyCycleError, DependencyNotFoundError
from atlas.models.component import Component
from atlas.planner.planner import DeploymentPlanner
from atlas.planner.resolver import DependencyResolver


def test_resolver_linear_dependency() -> None:
    resolver = DependencyResolver()
    resolver.add_component("iam-baseline", [])
    resolver.add_component("networking", ["iam-baseline"])
    resolver.add_component("monitoring", ["networking"])

    order = resolver.resolve()
    assert order == ["iam-baseline", "networking", "monitoring"]


def test_resolver_diamond_dependency() -> None:
    resolver = DependencyResolver()
    resolver.add_component("base", [])
    resolver.add_component("dep_a", ["base"])
    resolver.add_component("dep_b", ["base"])
    resolver.add_component("top", ["dep_a", "dep_b"])

    order = resolver.resolve()
    assert order[0] == "base"
    assert set(order[1:3]) == {"dep_a", "dep_b"}
    assert order[3] == "top"


def test_resolver_missing_dependency() -> None:
    resolver = DependencyResolver()
    resolver.add_component("monitoring", ["non-existent-comp"])

    with pytest.raises(DependencyNotFoundError):
        resolver.resolve()


def test_resolver_circular_dependency() -> None:
    resolver = DependencyResolver()
    resolver.add_component("comp_a", ["comp_b"])
    resolver.add_component("comp_b", ["comp_a"])

    with pytest.raises(DependencyCycleError):
        resolver.resolve()


def test_planner_phase_grouping() -> None:
    components = [
        Component(
            lob_id="cost-optimization",
            name="iam-baseline",
            version="1.0.0",
            template_url="s3://t/1.yaml",
            dependencies=[],
        ),
        Component(
            lob_id="cost-optimization",
            name="tag-enforcer",
            version="1.0.0",
            template_url="s3://t/2.yaml",
            dependencies=[],
        ),
        Component(
            lob_id="cost-optimization",
            name="monitoring",
            version="1.0.0",
            template_url="s3://t/3.yaml",
            dependencies=["iam-baseline"],
        ),
        Component(
            lob_id="cost-optimization",
            name="dashboard",
            version="1.0.0",
            template_url="s3://t/4.yaml",
            dependencies=["monitoring", "tag-enforcer"],
        ),
    ]

    planner = DeploymentPlanner(components)
    phases = planner.build_phases()

    assert len(phases) == 3
    # Phase 1: no deps -> iam-baseline, tag-enforcer
    assert set(phases[0].components) == {"iam-baseline", "tag-enforcer"}
    # Phase 2: depends on iam-baseline -> monitoring
    assert phases[1].components == ["monitoring"]
    # Phase 3: depends on monitoring & tag-enforcer -> dashboard
    assert phases[2].components == ["dashboard"]


def test_planner_matrix_expansion() -> None:
    components = [
        Component(
            lob_id="cost-optimization",
            name="monitoring",
            version="1.0.0",
            template_url="s3://t/1.yaml",
        ),
        Component(
            lob_id="cost-optimization",
            name="logging",
            version="1.0.0",
            template_url="s3://t/2.yaml",
        ),
    ]

    planner = DeploymentPlanner(components)
    matrix = planner.build_target_matrix(
        deployment_id="dep-123",
        lob_id="cost-optimization",
        accounts=["111111111111", "222222222222"],
        environments=["dev", "prod"],
        regions=["us-east-1"],
    )

    # 2 components * 2 accounts * 2 envs * 1 region = 8 targets
    assert len(matrix) == 8
