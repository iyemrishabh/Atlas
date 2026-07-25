"""Manifest schema — Pydantic models for component YAML manifests."""

from __future__ import annotations

from pydantic import BaseModel, Field


class ManifestDeploymentSpec(BaseModel):
    """Deployment configuration within a manifest."""

    engine: str = Field(
        default="cloudformation",
        description="Deployment engine (currently only 'cloudformation')",
    )
    template: str = Field(
        ...,
        description="S3 URL or relative path to the CloudFormation template",
    )
    parameters: dict[str, str] = Field(
        default_factory=dict,
        description="CloudFormation parameters",
    )


class ManifestComponentSpec(BaseModel):
    """Component metadata within a manifest."""

    name: str = Field(
        ...,
        description="Component name (must match repo name convention)",
    )
    version: str = Field(
        ...,
        description="Semantic version of this component",
    )
    description: str = Field(
        default="",
        description="What this component does",
    )


class Manifest(BaseModel):
    """Parsed representation of a component's YAML manifest file.

    Each infrastructure repo contains a manifest.yaml that describes
    the component, its dependencies, deployment config, and target
    environments/regions.

    Example manifest.yaml:
    ```yaml
    component:
      name: monitoring-alarms
      version: "1.2.0"
      description: "CloudWatch alarms for cost monitoring"

    dependsOn:
      - iam-baseline
      - networking

    deployment:
      engine: cloudformation
      template: "s3://atlas-templates/monitoring/v1.2.0/template.yaml"
      parameters:
        AlertEmail: "cost-team@company.com"
        RetentionDays: "90"

    regions:
      - us-east-1
      - eu-west-1
      - ap-south-1
      - us-west-2

    environments:
      - dev
      - test
      - prod
    ```
    """

    component: ManifestComponentSpec = Field(
        ...,
        description="Component identity and version",
    )
    depends_on: list[str] = Field(
        default_factory=list,
        alias="dependsOn",
        description="Component names this depends on",
    )
    deployment: ManifestDeploymentSpec = Field(
        ...,
        description="Deployment engine and template configuration",
    )
    regions: list[str] = Field(
        default_factory=list,
        description="Target AWS regions (overrides account-level defaults if set)",
    )
    environments: list[str] = Field(
        default_factory=list,
        description="Target environments (overrides account-level defaults if set)",
    )

    model_config = {"populate_by_name": True}
