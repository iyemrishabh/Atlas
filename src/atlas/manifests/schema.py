"""Manifest schema validation beyond Pydantic's built-in checks.

Provides cross-field validation and business rule enforcement
that can't be expressed in Pydantic model validators alone.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from atlas.common.exceptions import ManifestError

if TYPE_CHECKING:
    from atlas.models.manifest import Manifest


def validate_manifest(manifest: Manifest) -> None:
    """Run all business-rule validations on a parsed manifest.

    Raises:
        ManifestError: If any validation fails.
    """
    _validate_no_self_dependency(manifest)
    _validate_deployment_engine(manifest)
    _validate_template_url(manifest)


def validate_manifest_set(manifests: list[Manifest]) -> None:
    """Validate a set of manifests for cross-manifest consistency.

    Checks that all dependency references point to existing components
    within the set.

    Raises:
        ManifestError: If any cross-manifest validation fails.
    """
    # Validate each manifest individually first
    for manifest in manifests:
        validate_manifest(manifest)

    # Check cross-references
    component_names = {m.component.name for m in manifests}

    for manifest in manifests:
        for dep in manifest.depends_on:
            if dep not in component_names:
                raise ManifestError(
                    f"Component '{manifest.component.name}' depends on '{dep}' "
                    f"which is not in the manifest set. "
                    f"Available components: {sorted(component_names)}"
                )

    # Check for duplicate component names
    seen: set[str] = set()
    for manifest in manifests:
        name = manifest.component.name
        if name in seen:
            raise ManifestError(f"Duplicate component name: '{name}'")
        seen.add(name)


def _validate_no_self_dependency(manifest: Manifest) -> None:
    """Ensure a component doesn't depend on itself."""
    if manifest.component.name in manifest.depends_on:
        raise ManifestError(
            f"Component '{manifest.component.name}' cannot depend on itself"
        )


def _validate_deployment_engine(manifest: Manifest) -> None:
    """Ensure the deployment engine is supported."""
    supported = {"cloudformation"}
    if manifest.deployment.engine not in supported:
        raise ManifestError(
            f"Unsupported deployment engine: '{manifest.deployment.engine}'. "
            f"Supported: {sorted(supported)}"
        )


def _validate_template_url(manifest: Manifest) -> None:
    """Ensure the template URL looks valid."""
    url = manifest.deployment.template
    if not url:
        raise ManifestError(
            f"Component '{manifest.component.name}' has an empty template URL"
        )
    # Accept S3 URLs and relative paths
    if not (url.startswith("s3://") or url.startswith("/") or url.startswith(".")):
        raise ManifestError(
            f"Component '{manifest.component.name}' has invalid template URL: '{url}'. "
            f"Must be an S3 URL (s3://...) or a relative path"
        )
