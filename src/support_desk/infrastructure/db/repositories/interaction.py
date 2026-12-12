"""Read saved support interactions from PostgreSQL."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import selectinload

from support_desk.domain import (
    AttemptOutcome,
    SavedInteraction,
    SavedInteractionSummary,
)
from support_desk.infrastructure.db.models import (
    GenerationAttemptModel,
    InteractionModel,
)
from support_desk.infrastructure.db.repositories.draft import to_answer_draft


class DbInteractionRepository:
    """Read persisted drafts within an authenticated operator's history."""

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        """Store the asynchronous session factory.

        Args:
            session_factory:
                Factory creating one session per repository operation.
        """

        self._session_factory = session_factory

    async def list_saved(
        self, operator_subject: str, limit: int, offset: int
    ) -> list[SavedInteractionSummary]:
        """List questions with a completed draft for one authenticated owner.

        Args:
            operator_subject:
                Authenticated owner of the saved interactions.
            limit:
                Maximum number of summaries to return.
            offset:
                Number of summaries to skip.

        Returns:
            Saved questions in reverse acceptance order.
        """

        statement = (
            select(
                InteractionModel.id,
                InteractionModel.question,
                InteractionModel.created_at,
            )
            .where(
                InteractionModel.operator_subject == operator_subject,
                InteractionModel.attempts.any(
                    GenerationAttemptModel.outcome == AttemptOutcome.SUCCEEDED.value
                ),
            )
            .order_by(InteractionModel.created_at.desc(), InteractionModel.id.desc())
            .limit(limit)
            .offset(offset)
        )
        async with self._session_factory() as session:
            rows = await session.execute(statement)
            return [
                SavedInteractionSummary(
                    id=interaction_id, question=question, created_at=created_at
                )
                for interaction_id, question, created_at in rows
            ]

    async def get_saved(
        self, operator_subject: str, interaction_id: UUID
    ) -> SavedInteraction | None:
        """Load a completed draft and evidence for its authenticated owner.

        Args:
            operator_subject:
                Authenticated owner of the saved interaction.
            interaction_id:
                Stable support-interaction identity.

        Returns:
            Matching saved interaction if visible to the owner.
        """

        statement = (
            select(GenerationAttemptModel)
            .join(GenerationAttemptModel.interaction)
            .where(
                InteractionModel.id == interaction_id,
                InteractionModel.operator_subject == operator_subject,
                GenerationAttemptModel.outcome == AttemptOutcome.SUCCEEDED.value,
            )
            .options(
                selectinload(GenerationAttemptModel.evidence),
                selectinload(GenerationAttemptModel.interaction),
            )
        )
        async with self._session_factory() as session:
            attempt = await session.scalar(statement)
            if attempt is None:
                return None
            return SavedInteraction(
                id=attempt.interaction.id,
                question=attempt.interaction.question,
                created_at=attempt.interaction.created_at,
                draft=to_answer_draft(attempt),
            )
