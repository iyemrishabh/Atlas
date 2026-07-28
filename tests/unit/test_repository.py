"""Unit tests for the State Repository."""

from __future__ import annotations

import pytest

from atlas.models.lob import Lob, LobStatus
from atlas.state.repository import LobRepository, DeploymentRepository
from atlas.common.exceptions import LobNotFoundError, DeploymentNotFoundError


def test_repository_lob_operations(mock_dynamodb: None) -> None:
    repo = LobRepository()

    lob = Lob(
        lob_id="test-lob",
        prefix="tst",
        display_name="Test LOB",
        owner_email="test@example.com",
    )

    # Put and get LOB
    repo.create_lob(lob)
    fetched = repo.get_lob("test-lob")
    assert fetched.prefix == "tst"

    # Get non-existent
    with pytest.raises(LobNotFoundError):
        repo.get_lob("non-existent")

    # List LOBs
    lobs, _ = repo.list_lobs()
    assert len(lobs) == 1
    assert lobs[0].lob_id == "test-lob"

def test_repository_deployment_not_found(mock_dynamodb: None) -> None:
    repo = DeploymentRepository()
    with pytest.raises(DeploymentNotFoundError):
        repo.get_deployment("fake-id")
