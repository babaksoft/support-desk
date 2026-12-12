"""Export PostgreSQL repository implementations."""

from support_desk.infrastructure.db.repositories.generation import (
    DbGenerationRepository,
)
from support_desk.infrastructure.db.repositories.interaction import (
    DbInteractionRepository,
)

__all__ = ["DbGenerationRepository", "DbInteractionRepository"]
