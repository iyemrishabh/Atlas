"""YAML manifest parser for component definitions."""

from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import ValidationError as PydanticValidationError

from atlas.common.exceptions import ManifestError
from atlas.common.logger import get_logger
from atlas.models.manifest import Manifest

logger = get_logger(__name__)


def parse_manifest(content: str) -> Manifest:
    """Parse a YAML manifest string into a Manifest model.

    Args:
        content: Raw YAML string.

    Returns:
        Validated Manifest instance.

    Raises:
        ManifestError: If the YAML is invalid or doesn't match the schema.
    """
    try:
        data = yaml.safe_load(content)
    except yaml.YAMLError as e:
        raise ManifestError(f"Invalid YAML syntax: {e}")

    if not isinstance(data, dict):
        raise ManifestError("Manifest must be a YAML mapping (dict), not a scalar or list")

    try:
        return Manifest.model_validate(data)
    except PydanticValidationError as e:
        errors = "; ".join(
            f"{'.'.join(str(loc) for loc in err['loc'])}: {err['msg']}"
            for err in e.errors()
        )
        raise ManifestError(f"Manifest validation failed: {errors}")


def parse_manifest_file(file_path: str | Path) -> Manifest:
    """Parse a YAML manifest from a file path.

    Args:
        file_path: Path to the manifest YAML file.

    Returns:
        Validated Manifest instance.

    Raises:
        ManifestError: If the file cannot be read or contains invalid content.
    """
    path = Path(file_path)
    if not path.exists():
        raise ManifestError(f"Manifest file not found: {path}")
    if not path.is_file():
        raise ManifestError(f"Path is not a file: {path}")

    try:
        content = path.read_text(encoding="utf-8")
    except OSError as e:
        raise ManifestError(f"Cannot read manifest file '{path}': {e}")

    logger.info("Parsing manifest file", extra={"path": str(path)})
    return parse_manifest(content)


def parse_manifest_directory(directory: str | Path) -> list[Manifest]:
    """Parse all YAML manifest files in a directory.

    Looks for files matching *.yaml and *.yml.

    Args:
        directory: Path to a directory containing manifest files.

    Returns:
        List of validated Manifest instances.

    Raises:
        ManifestError: If the directory does not exist or any file is invalid.
    """
    dir_path = Path(directory)
    if not dir_path.is_dir():
        raise ManifestError(f"Manifest directory not found: {dir_path}")

    manifests: list[Manifest] = []
    yaml_files = sorted(list(dir_path.glob("*.yaml")) + list(dir_path.glob("*.yml")))

    if not yaml_files:
        logger.warning("No manifest files found", extra={"directory": str(dir_path)})
        return manifests

    for file_path in yaml_files:
        manifest = parse_manifest_file(file_path)
        manifests.append(manifest)

    logger.info(
        "Parsed manifest directory",
        extra={"directory": str(dir_path), "count": len(manifests)},
    )
    return manifests
