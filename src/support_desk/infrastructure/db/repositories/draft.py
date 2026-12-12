"""Reconstruct domain drafts from PostgreSQL generation records."""

from support_desk.domain import AnswerDraft
from support_desk.infrastructure.db.models import GenerationAttemptModel


def to_answer_draft(attempt: GenerationAttemptModel) -> AnswerDraft:
    """Reconstruct a successful draft from normalized records.

    Args:
        attempt:
            Successful persisted attempt.

    Returns:
        Validated domain draft.

    Raises:
        RuntimeError:
            Required successful values are absent.
    """

    if (
        attempt.answer_status is None
        or attempt.answer is None
        or attempt.review_status is None
    ):
        raise RuntimeError("Successful generation attempt is incomplete.")

    # Older abstentions may have stored citations from the sources inspected.
    evidence = []
    if attempt.answer_status == "answered":
        evidence = [
            {"source_id": item.source_id, "version": item.source_version}
            for item in attempt.evidence
        ]
    return AnswerDraft.model_validate(
        {
            "status": attempt.answer_status,
            "answer": attempt.answer,
            "review_status": attempt.review_status,
            "evidence": evidence,
        }
    )
