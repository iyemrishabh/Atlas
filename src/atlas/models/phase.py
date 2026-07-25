"""Phase domain model — ordered execution group of components."""

from __future__ import annotations

from pydantic import BaseModel, Field


class Phase(BaseModel):
    """An ordered execution group within a deployment.

    Components within the same phase have no inter-dependencies and can
    be deployed in parallel. Phases execute sequentially — Phase 2 only
    starts after all targets in Phase 1 have completed.

    Example:
        Phase 1: [iam-baseline, tag-enforcer]       ← parallel, no deps
        Phase 2: [networking, security-hub]          ← parallel, depend on Phase 1
        Phase 3: [monitoring-alarms, cost-dashboard] ← parallel, depend on Phase 2
    """

    phase_number: int = Field(
        ...,
        ge=1,
        description="Execution order (1-based)",
    )
    components: list[str] = Field(
        ...,
        min_length=1,
        description="Component names that can execute in parallel within this phase",
    )

    @property
    def size(self) -> int:
        """Number of components in this phase."""
        return len(self.components)
