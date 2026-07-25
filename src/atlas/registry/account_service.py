"""Account registration service — the core business flow for onboarding accounts."""

from __future__ import annotations

from datetime import datetime, timezone

from atlas.common.exceptions import (
    AccountAlreadyRegisteredError,
)
from atlas.common.logger import get_logger
from atlas.events.publisher import EventPublisher
from atlas.models.account import AccountRegistration, AccountType, RegistrationStatus
from atlas.registry.lob_service import LobService
from atlas.state.repository import AccountRepository

logger = get_logger(__name__)


class AccountService:
    """Manages account registration and the event-driven deployment trigger.

    This is the most important service in Atlas — it's the entry point
    for the entire deployment automation pipeline:

    1. Team registers account via API
    2. AccountService validates and writes to DynamoDB
    3. AccountService publishes AccountRegistered event
    4. EventBridge routes event to AccountOnboardingFn
    5. Lambda loads LOB's components and starts Step Functions
    """

    def __init__(
        self,
        lob_service: LobService | None = None,
        account_repo: AccountRepository | None = None,
        event_publisher: EventPublisher | None = None,
    ) -> None:
        self._lob_service = lob_service or LobService()
        self._repo = account_repo or AccountRepository()
        self._publisher = event_publisher or EventPublisher()

    def register_account(
        self,
        lob_id: str,
        account_id: str,
        account_alias: str,
        account_type: AccountType,
        environments: list[str],
        regions: list[str],
        metadata: dict[str, str] | None = None,
    ) -> AccountRegistration:
        """Register an AWS account for a LOB. This triggers automated deployment.

        Validates:
        1. LOB exists and is ACTIVE
        2. Account ID is 12-digit format (enforced by Pydantic)
        3. Account is not already registered to another LOB

        On success, publishes an AccountRegistered event to EventBridge
        which triggers the deployment pipeline.

        Args:
            lob_id: LOB to register the account for
            account_id: 12-digit AWS account ID
            account_alias: Human-readable name
            account_type: SANDBOX / DEVELOPMENT / STAGING / PRODUCTION
            environments: Environments to deploy (e.g. ['dev', 'test', 'prod'])
            regions: AWS regions to deploy to
            metadata: Extensible key-value pairs

        Returns:
            The created AccountRegistration with status PENDING_DEPLOYMENT.

        Raises:
            LobNotFoundError: If the LOB does not exist.
            LobSuspendedError: If the LOB is suspended.
            AccountAlreadyRegisteredError: If the account is owned by another LOB.
        """
        logger.set_correlation(lob_id=lob_id, account_id=account_id)

        # Step 1: Verify LOB exists and is active
        lob = self._lob_service.get_active_lob(lob_id)

        # Step 2: Check cross-LOB uniqueness
        existing_owner = self._repo.get_account_owner(account_id)
        if existing_owner is not None:
            raise AccountAlreadyRegisteredError(account_id, existing_owner)

        # Step 3: Create registration
        registration = AccountRegistration(
            lob_id=lob_id,
            account_id=account_id,
            account_alias=account_alias,
            account_type=account_type,
            environments=environments,
            regions=regions,
            status=RegistrationStatus.PENDING_DEPLOYMENT,
            metadata=metadata or {},
        )

        self._repo.register_account(registration)

        # Step 4: Publish event to trigger deployment pipeline
        self._publisher.publish_account_registered(
            lob_id=lob_id,
            lob_prefix=lob.prefix,
            account_id=account_id,
            account_alias=account_alias,
            account_type=account_type.value,
            environments=environments,
            regions=regions,
        )

        logger.info(
            "Account registered — deployment pipeline triggered",
            extra={
                "account_alias": account_alias,
                "account_type": account_type.value,
                "environments": environments,
                "regions": regions,
            },
        )

        return registration

    def get_account(self, lob_id: str, account_id: str) -> AccountRegistration:
        """Get an account registration.

        Raises:
            AccountNotFoundError: If the registration does not exist.
        """
        return self._repo.get_account(lob_id, account_id)

    def list_accounts(
        self,
        lob_id: str,
        limit: int = 50,
        last_evaluated_key: dict | None = None,
    ) -> tuple[list[AccountRegistration], dict | None]:
        """List all accounts registered to a LOB."""
        return self._repo.list_accounts_for_lob(
            lob_id, limit=limit, last_evaluated_key=last_evaluated_key
        )

    def deregister_account(self, lob_id: str, account_id: str) -> None:
        """Deregister an account (mark as INACTIVE).

        This does NOT delete deployed stacks — it only prevents
        future deployments to this account.

        Raises:
            AccountNotFoundError: If the registration does not exist.
        """
        logger.set_correlation(lob_id=lob_id, account_id=account_id)

        # Verify it exists
        self._repo.get_account(lob_id, account_id)

        # Mark inactive
        self._repo.deregister_account(lob_id, account_id)

        logger.info("Account deregistered — future deployments blocked")

    def mark_account_deployed(self, lob_id: str, account_id: str) -> None:
        """Mark an account as fully deployed (called after successful onboarding).

        Transitions status from PENDING_DEPLOYMENT to ACTIVE.
        """
        self._repo.update_account_status(
            lob_id=lob_id,
            account_id=account_id,
            status=RegistrationStatus.ACTIVE.value,
            deployed_at=datetime.now(timezone.utc),
        )
        logger.info(
            "Account marked as deployed",
            extra={"lob_id": lob_id, "account_id": account_id},
        )

    def mark_account_failed(self, lob_id: str, account_id: str) -> None:
        """Mark an account onboarding as failed."""
        self._repo.update_account_status(
            lob_id=lob_id,
            account_id=account_id,
            status=RegistrationStatus.FAILED.value,
        )
        logger.warning(
            "Account onboarding failed",
            extra={"lob_id": lob_id, "account_id": account_id},
        )
