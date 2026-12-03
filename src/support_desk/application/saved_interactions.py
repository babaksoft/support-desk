"""Read saved drafts for the authenticated operator."""

from uuid import UUID

from support_desk.application.errors import InteractionStorageUnavailable
from support_desk.domain import (
    AuthenticatedActor,
    SavedInteraction,
    SavedInteractionRepository,
    SavedInteractionSummary,
)


class SavedInteractionService:
    """Scope saved interaction reads to the authenticated actor's subject."""

    def __init__(self, repository: SavedInteractionRepository) -> None:
        """Initialize access to saved interactions.

        Args:
            repository:
                Persistence contract for saved interaction reads.
        """

        self._repository = repository

    async def list_saved(
        self, actor: AuthenticatedActor, limit: int, offset: int
    ) -> list[SavedInteractionSummary]:
        """List the operator's saved questions.

        Args:
            actor:
                Authenticated operator.
            limit:
                Maximum number of summaries to return.
            offset:
                Number of summaries to skip.

        Returns:
            Ordered page of saved questions.

        Raises:
            InteractionStorageUnavailable:
                The repository failed to read the page.
        """

        try:
            return await self._repository.list_saved(actor.subject, limit, offset)
        except Exception as exc:
            raise InteractionStorageUnavailable from exc

    async def get_saved(
        self, actor: AuthenticatedActor, interaction_id: UUID
    ) -> SavedInteraction | None:
        """Reopen one of the operator's saved drafts.

        Args:
            actor:
                Authenticated operator.
            interaction_id:
                Stable support-interaction identity.

        Returns:
            Matching saved interaction if visible to the operator.

        Raises:
            InteractionStorageUnavailable:
                The repository failed to read the interaction.
        """

        try:
            return await self._repository.get_saved(actor.subject, interaction_id)
        except Exception as exc:
            raise InteractionStorageUnavailable from exc
