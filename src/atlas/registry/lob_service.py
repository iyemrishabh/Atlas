"""LOB management service — business logic for LOB registration and lifecycle."""

from __future__ import annotations

from datetime import datetime, timezone

from atlas.common.exceptions import (
    LobPrefixConflictError,
    LobSuspendedError,
)
from atlas.common.logger import get_logger
from atlas.models.lob import Lob, LobStatus
from atlas.state.repository import LobRepository

logger = get_logger(__name__)


class LobService:
    """Manages LOB registration, retrieval, and lifecycle operations.

    This is the entry point for all LOB-related business logic. It enforces
    uniqueness constraints on both lob_id and prefix, and manages the
    ACTIVE/INACTIVE/SUSPENDED lifecycle.
    """

    def __init__(self, lob_repo: LobRepository | None = None) -> None:
        self._repo = lob_repo or LobRepository()

    def register_lob(
        self,
        lob_id: str,
        prefix: str,
        display_name: str,
        owner_email: str,
        cost_center: str = "",
        metadata: dict[str, str] | None = None,
    ) -> Lob:
        """Register a new Line of Business on the Atlas platform.

        Validates that both lob_id and prefix are globally unique,
        then creates the LOB record.

        Args:
            lob_id: URL-safe slug, e.g. 'cost-optimization'
            prefix: Short prefix for resource naming, e.g. 'costopt'
            display_name: Human-readable name
            owner_email: Contact email
            cost_center: Billing attribution code
            metadata: Extensible key-value pairs

        Returns:
            The created LOB.

        Raises:
            LobAlreadyExistsError: If the lob_id is already taken.
            LobPrefixConflictError: If the prefix is used by another LOB.
        """
        # Check prefix uniqueness via GSI
        existing = self._repo.get_lob_by_prefix(prefix)
        if existing is not None:
            raise LobPrefixConflictError(prefix, existing.lob_id)

        lob = Lob(
            lob_id=lob_id,
            prefix=prefix,
            display_name=display_name,
            owner_email=owner_email,
            cost_center=cost_center,
            metadata=metadata or {},
        )

        created = self._repo.create_lob(lob)

        logger.set_correlation(lob_id=lob_id)
        logger.info(
            "LOB registered successfully",
            extra={"prefix": prefix, "display_name": display_name},
        )
        return created

    def get_lob(self, lob_id: str) -> Lob:
        """Retrieve a LOB by ID.

        Raises:
            LobNotFoundError: If the LOB does not exist.
        """
        return self._repo.get_lob(lob_id)

    def get_active_lob(self, lob_id: str) -> Lob:
        """Retrieve a LOB and verify it is ACTIVE.

        Raises:
            LobNotFoundError: If the LOB does not exist.
            LobSuspendedError: If the LOB is not ACTIVE.
        """
        lob = self._repo.get_lob(lob_id)
        if not lob.is_active():
            raise LobSuspendedError(lob_id)
        return lob

    def list_lobs(
        self,
        limit: int = 50,
        last_evaluated_key: dict | None = None,
    ) -> tuple[list[Lob], dict | None]:
        """List all LOBs with pagination."""
        return self._repo.list_lobs(limit=limit, last_evaluated_key=last_evaluated_key)

    def update_lob(
        self,
        lob_id: str,
        display_name: str | None = None,
        owner_email: str | None = None,
        cost_center: str | None = None,
        metadata: dict[str, str] | None = None,
    ) -> Lob:
        """Update mutable LOB fields.

        Only provided (non-None) fields are updated.

        Raises:
            LobNotFoundError: If the LOB does not exist.
        """
        lob = self._repo.get_lob(lob_id)

        if display_name is not None:
            lob.display_name = display_name
        if owner_email is not None:
            lob.owner_email = owner_email
        if cost_center is not None:
            lob.cost_center = cost_center
        if metadata is not None:
            lob.metadata = metadata

        lob.updated_at = datetime.now(timezone.utc)
        return self._repo.update_lob(lob)

    def suspend_lob(self, lob_id: str) -> Lob:
        """Suspend a LOB, blocking new deployments.

        Raises:
            LobNotFoundError: If the LOB does not exist.
        """
        lob = self._repo.get_lob(lob_id)
        lob.status = LobStatus.SUSPENDED
        lob.updated_at = datetime.now(timezone.utc)
        updated = self._repo.update_lob(lob)

        logger.set_correlation(lob_id=lob_id)
        logger.warning("LOB suspended — new deployments blocked")
        return updated

    def activate_lob(self, lob_id: str) -> Lob:
        """Re-activate a suspended LOB.

        Raises:
            LobNotFoundError: If the LOB does not exist.
        """
        lob = self._repo.get_lob(lob_id)
        lob.status = LobStatus.ACTIVE
        lob.updated_at = datetime.now(timezone.utc)
        updated = self._repo.update_lob(lob)

        logger.set_correlation(lob_id=lob_id)
        logger.info("LOB re-activated")
        return updated

    def resolve_lob_by_prefix(self, prefix: str) -> Lob | None:
        """Look up a LOB by its prefix (used by Organizations integration).

        Returns:
            The matching LOB, or None if no match.
        """
        return self._repo.get_lob_by_prefix(prefix)
