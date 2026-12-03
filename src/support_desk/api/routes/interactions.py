"""Expose an operator's saved questions and drafts."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response

from support_desk.api.dependencies import require_operator, require_saved_interactions
from support_desk.api.errors import ApiError, api_error_handler
from support_desk.api.schemas import ErrorResponse
from support_desk.application import SavedInteractionService
from support_desk.domain import (
    AuthenticatedActor,
    SavedInteraction,
    SavedInteractionSummary,
)

router = APIRouter(
    prefix="/interactions",
    tags=["interactions"],
    responses={code: {"model": ErrorResponse} for code in (401, 403, 503)},
)


@router.get("")
async def list_saved(
    response: Response,
    operator: Annotated[AuthenticatedActor, Depends(require_operator)],
    service: Annotated[SavedInteractionService, Depends(require_saved_interactions)],
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    offset: Annotated[int, Query(ge=0, le=2147483647)] = 0,
) -> list[SavedInteractionSummary]:
    """List saved product questions from the authenticated operator's history.

    Args:
        response:
            Outgoing HTTP response.
        operator:
            Authenticated and authorized operator.
        service:
            Application service for saved interaction reads.
        limit:
            Maximum number of summaries to return.
        offset:
            Number of summaries to skip.

    Returns:
        Saved questions in reverse acceptance order.
    """

    response.headers["Cache-Control"] = "no-store"
    return await service.list_saved(operator, limit, offset)


@router.get("/{interaction_id}", responses={404: {"model": ErrorResponse}})
async def get_saved(
    interaction_id: UUID,
    response: Response,
    operator: Annotated[AuthenticatedActor, Depends(require_operator)],
    service: Annotated[SavedInteractionService, Depends(require_saved_interactions)],
) -> SavedInteraction:
    """Reopen a saved product question and draft.

    Args:
        interaction_id:
            Stable support-interaction identity.
        response:
            Outgoing HTTP response.
        operator:
            Authenticated and authorized operator.
        service:
            Application service for saved interaction reads.

    Returns:
        Saved question, draft, and versioned evidence.

    Raises:
        ApiError:
            The saved interaction could not be found in the operator's history.
    """

    saved = await service.get_saved(operator, interaction_id)
    if saved is None:
        raise ApiError(
            status_code=404,
            code="interaction_not_found",
            message="Saved draft was not found.",
            headers={"Cache-Control": "no-store"},
        )
    response.headers["Cache-Control"] = "no-store"
    return saved


async def interaction_storage_error(request: Request, error: Exception) -> Response:
    """Return a safe response when saved history cannot be read.

    Args:
        request:
            Current HTTP request.
        error:
            Application error for the failed read.

    Returns:
        Safe API error response.
    """

    return await api_error_handler(
        request,
        ApiError(
            status_code=503,
            code="persistence_unavailable",
            message="Saved draft storage is unavailable.",
        ),
    )
