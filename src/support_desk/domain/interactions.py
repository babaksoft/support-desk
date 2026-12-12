"""Define saved product-question values and their read contract."""

from datetime import datetime
from typing import Protocol
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from support_desk.domain.answers import AnswerDraft


class InteractionSummary(BaseModel):
    """Identify a saved product question with a generated draft.

    Attributes:
        id:
            Stable support-interaction identity.
        question:
            Original product question.
        created_at:
            Time the interaction was accepted.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: UUID = Field(description="Stable support-interaction identity.")
    question: str = Field(
        min_length=1, max_length=2048, description="Original product question."
    )
    created_at: datetime = Field(description="Time the interaction was accepted.")


class Interaction(InteractionSummary):
    """Describe a saved question and its unreviewed draft.

    Attributes:
        id:
            Stable support-interaction identity.
        question:
            Original product question.
        created_at:
            Time the interaction was accepted.
        draft:
            Stored draft and its versioned evidence.
    """

    draft: AnswerDraft = Field(description="Stored draft and its versioned evidence.")


class InteractionRepository(Protocol):
    """Read saved drafts within one operator's interaction history."""

    async def list_saved(
        self, operator_subject: str, limit: int, offset: int
    ) -> list[InteractionSummary]:
        """List saved questions in reverse acceptance order.

        Args:
            operator_subject:
                Authenticated owner of the saved interactions.
            limit:
                Maximum number of summaries to return.
            offset:
                Number of summaries to skip.

        Returns:
            Ordered page of saved interaction summaries.
        """

        ...

    async def get_saved(
        self, operator_subject: str, interaction_id: UUID
    ) -> Interaction | None:
        """Find a saved question and its draft within the owner's history.

        Args:
            operator_subject:
                Authenticated owner of the saved interaction.
            interaction_id:
                Stable support-interaction identity.

        Returns:
            Matching saved interaction if visible to the owner.
        """

        ...
