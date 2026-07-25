"""Unit tests for YAML manifest parser and schema validator."""

from __future__ import annotations

import pytest

from atlas.common.exceptions import ManifestError
from atlas.manifests.parser import parse_manifest, parse_manifest_directory
from atlas.manifests.schema import validate_manifest_set


def test_parse_valid_manifest() -> None:
    yaml_content = """
component:
  name: monitoring-alarms
  version: "1.2.0"
  description: "CloudWatch alarms for cost monitoring"

dependsOn:
  - iam-baseline

deployment:
  engine: cloudformation
  template: "s3://atlas-templates/monitoring/v1.2.0/template.yaml"
  parameters:
    AlertEmail: "cost@company.com"

regions:
  - us-east-1

environments:
  - dev
  - prod
"""
    manifest = parse_manifest(yaml_content)
    assert manifest.component.name == "monitoring-alarms"
    assert manifest.component.version == "1.2.0"
    assert manifest.depends_on == ["iam-baseline"]
    assert manifest.deployment.engine == "cloudformation"
    assert manifest.deployment.parameters["AlertEmail"] == "cost@company.com"


def test_parse_invalid_yaml() -> None:
    with pytest.raises(ManifestError):
        parse_manifest("invalid: yaml: [")


def test_validate_manifest_set_cross_reference() -> None:
    yaml_a = """
component:
  name: iam-baseline
  version: "1.0.0"
deployment:
  engine: cloudformation
  template: "s3://t/1.yaml"
"""
    yaml_b = """
component:
  name: monitoring
  version: "1.0.0"
dependsOn:
  - missing-component
deployment:
  engine: cloudformation
  template: "s3://t/2.yaml"
"""
    m_a = parse_manifest(yaml_a)
    m_b = parse_manifest(yaml_b)

    with pytest.raises(ManifestError) as exc_info:
        validate_manifest_set([m_a, m_b])

    assert "depends on 'missing-component'" in str(exc_info.value)


def test_parse_manifest_directory() -> None:
    manifests = parse_manifest_directory("manifests/examples")
    assert len(manifests) == 4
    names = {m.component.name for m in manifests}
    assert names == {"iam-baseline", "networking", "monitoring", "logging"}
