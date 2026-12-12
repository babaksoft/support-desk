"""Call the Support Desk API through typed request and response values."""

from typing import Protocol
from uuid import UUID, uuid4

import httpx
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError

from support_desk.api.schemas import AnswerRequest
from support_desk.domain import AnswerDraft, SavedInteraction, SavedInteractionSummary


class QuestionApi(Protocol):
    """Request an answer draft from the application API."""

    def ask(self, question: str, submission_id: UUID | None = None) -> AnswerDraft:
        """Submit an operator question.

        Args:
            question:
                Valid operator-authored product question.
            submission_id:
                Optional key reused when resending this submission.

        Returns:
            Unreviewed answer draft from the API.

        Raises:
            ApiClientFailure:
                The API rejected or could not generate the draft.
            ApiUnavailable:
                The API could not be reached before the client deadline.
            InvalidApiResponse:
                The API response violated its declared contract.
        """

        ...


class InteractionApi(Protocol):
    """Read the authenticated operator's saved interactions."""

    def list_saved(self, limit: int, offset: int) -> list[SavedInteractionSummary]:
        """List saved product questions from the authenticated operator's history.

        Args:
            limit:
                Maximum number of summaries to return.
            offset:
                Number of summaries to skip.

        Returns:
            Ordered page of saved question summaries.
        """

        ...

    def get_saved(self, interaction_id: UUID) -> SavedInteraction:
        """Reopen a saved question and its draft.

        Args:
            interaction_id:
                Stable support-interaction identity.

        Returns:
            Saved question and draft.
        """

        ...


class ApiClientFailure(Exception):
    """Report an operator-safe failure returned by the API.

    Attributes:
        code:
            Stable API failure code.
        message:
            Safe operator-facing explanation.
    """

    def __init__(self, code: str, message: str) -> None:
        """Initialize an API failure.

        Args:
            code:
                Stable API failure code.
            message:
                Safe operator-facing explanation.
        """

        super().__init__(message)
        self.code = code
        self.message = message


class ApiUnavailable(Exception):
    """Report that the API could not be reached."""


class InvalidApiResponse(Exception):
    """Report that the API broke its response contract."""


class ApiClient:
    """Submit questions and read saved interactions through FastAPI.

    Attributes:
        base_url:
            Root URL of the Support Desk API.
        timeout_seconds:
            Overall HTTP request timeout in seconds.
        access_token:
            Operator access token sent as bearer authorization.
    """

    def __init__(
        self,
        base_url: str,
        timeout_seconds: float = 50.0,
        access_token: str | None = None,
    ) -> None:
        """Initialize the Support Desk API client.

        Args:
            base_url:
                Root URL of the Support Desk API.
            timeout_seconds:
                Overall HTTP request timeout in seconds.
            access_token:
                Operator access token sent as bearer authorization.
        """

        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds
        self.access_token = access_token

    def ask(self, question: str, submission_id: UUID | None = None) -> AnswerDraft:
        """Submit an operator question.

        Args:
            question:
                Valid operator-authored product question.
            submission_id:
                Optional key reused when resending this submission.

        Returns:
            Unreviewed answer draft from the API.

        Raises:
            ApiClientFailure:
                The API returned a declared safe failure.
            ApiUnavailable:
                The API could not be reached before the client deadline.
            InvalidApiResponse:
                The API response violated its declared contract.
        """

        request = AnswerRequest(
            question=question, submission_id=submission_id or uuid4()
        )
        try:
            response = httpx.post(
                f"{self.base_url}/questions",
                json=request.model_dump(mode="json"),
                headers=self._authorization_headers(),
                timeout=self.timeout_seconds,
            )
        except httpx.RequestError as exc:
            raise ApiUnavailable from exc

        return self._parse_response(response, TypeAdapter(AnswerDraft))

    def list_saved(self, limit: int, offset: int) -> list[SavedInteractionSummary]:
        """Fetch one page of saved questions for the authenticated operator.

        Args:
            limit:
                Maximum number of summaries to return.
            offset:
                Number of summaries to skip.

        Returns:
            Ordered page of saved questions.
        """

        response = self._get("/interactions", {"limit": limit, "offset": offset})
        return self._parse_response(
            response, TypeAdapter(list[SavedInteractionSummary])
        )

    def get_saved(self, interaction_id: UUID) -> SavedInteraction:
        """Fetch the selected question, draft, and evidence by interaction ID.

        Args:
            interaction_id:
                Stable identity of the selected interaction.

        Returns:
            Saved question and draft.
        """

        response = self._get(f"/interactions/{interaction_id}")
        return self._parse_response(response, TypeAdapter(SavedInteraction))

    def _get(self, path: str, params: dict[str, int] | None = None) -> httpx.Response:
        """Issue an authenticated GET to the application API.

        Args:
            path:
                API path to read.
            params:
                Optional numeric query parameters.

        Returns:
            HTTP response from the API.

        Raises:
            ApiUnavailable:
                The API could not be reached before the client deadline.
        """

        try:
            return httpx.get(
                f"{self.base_url}{path}",
                params=params,
                headers=self._authorization_headers(),
                timeout=min(self.timeout_seconds, 5),
            )
        except httpx.RequestError as exc:
            raise ApiUnavailable from exc

    def _parse_response[Result](
        self, response: httpx.Response, adapter: TypeAdapter[Result]
    ) -> Result:
        """Parse the declared success or safe failure contract.

        Args:
            response:
                HTTP response returned by the API.
            adapter:
                Validator for the successful response body.

        Returns:
            Validated successful response.

        Raises:
            InvalidApiResponse:
                The body broke the declared contract.
        """

        if response.is_error:
            self._raise_api_failure(response)

        try:
            return adapter.validate_json(response.content)
        except ValidationError as exc:
            raise InvalidApiResponse from exc

    def _authorization_headers(self) -> dict[str, str]:
        """Build the optional bearer authorization header.

        Returns:
            HTTP headers containing the access token when configured.
        """

        if self.access_token is None:
            return {}
        return {"Authorization": f"Bearer {self.access_token}"}

    @staticmethod
    def _raise_api_failure(response: httpx.Response) -> None:
        """Raise a typed failure from an unsuccessful response.

        Args:
            response:
                Unsuccessful API response.

        Raises:
            ApiClientFailure:
                The response contains a declared safe failure.
            InvalidApiResponse:
                The response does not contain a declared safe failure.
        """

        try:
            failure = _ErrorPayload.model_validate(response.json())
        except (ValueError, ValidationError) as exc:
            raise InvalidApiResponse from exc

        raise ApiClientFailure(failure.code, failure.message)


class _ErrorPayload(BaseModel):
    """Validate a safe API error response.

    Attributes:
        code:
            Stable machine-readable failure code.
        message:
            Safe operator-facing failure explanation.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    code: str = Field(min_length=1, max_length=64, description="Stable failure code.")
    message: str = Field(
        min_length=1,
        max_length=256,
        description="Safe operator-facing failure explanation.",
    )
