"""Verify the Streamlit question journey."""

from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import Mock
from uuid import UUID, uuid4

import pytest
from streamlit.testing.v1 import AppTest

from support_desk.domain import AnswerDraft, SavedInteraction, SavedInteractionSummary
from support_desk.ui import ApiQuestionFailure, HttpQuestionClient

UI_SCRIPT = (
    Path(__file__).resolve().parents[2]
    / "src"
    / "support_desk"
    / "composition"
    / "ui.py"
)


def _unexpected_ask(
    client: HttpQuestionClient, question: str, submission_id: UUID | None = None
) -> AnswerDraft:
    """Fail if the UI submits a blank question.

    Args:
        client:
            Configured HTTP client.
        question:
            Operator-authored question.
        submission_id:
            Idempotency key for the submitted question.

    Raises:
        AssertionError:
            The UI called the API for whitespace.
    """

    raise AssertionError("Blank question reached the API.")


def _fail_ask(
    client: HttpQuestionClient, question: str, submission_id: UUID | None = None
) -> AnswerDraft:
    """Return a declared API failure.

    Args:
        client:
            Configured HTTP client.
        question:
            Operator-authored question.
        submission_id:
            Idempotency key for the submitted question.

    Raises:
        ApiQuestionFailure:
            Generation is currently busy.
    """

    raise ApiQuestionFailure(
        "generation_busy", "Generation is busy; please try again later."
    )


def test_displays_unreviewed_draft_and_evidence(
    monkeypatch: pytest.MonkeyPatch, draft: AnswerDraft
) -> None:
    """Follow an authored question through the form to its evidence.

    Args:
        monkeypatch:
            Pytest attribute patching helper.
        draft:
            Valid authored draft fixture.
    """

    questions: list[tuple[str, UUID | None]] = []

    def ask(
        client: HttpQuestionClient, question: str, submission_id: UUID | None = None
    ) -> AnswerDraft:
        """Record the UI request and return deterministic guidance.

        Args:
            client:
                Configured HTTP client.
            question:
                Operator-authored question.
            submission_id:
                Idempotency key for the submitted question.

        Returns:
            Deterministic answer draft.
        """

        questions.append((question, submission_id))
        return draft

    monkeypatch.setattr(HttpQuestionClient, "ask", ask)
    app = AppTest.from_file(UI_SCRIPT)
    app.run()
    app.text_area[0].input("  How many boards can a Free workspace have?  ")
    app.button[0].click().run()

    assert not app.exception
    assert questions[0][0] == "How many boards can a Free workspace have?"
    assert isinstance(questions[0][1], UUID)
    assert app.success[0].value == "Draft saved."
    app.button[0].click().run()
    assert questions == [questions[0], questions[0]]
    assert any("Unreviewed draft" in warning.value for warning in app.warning)
    assert any(draft.answer in markdown.value for markdown in app.markdown)
    assert any("BL-PLANS" in markdown.value for markdown in app.markdown)


def test_prompts_for_nonempty_question(monkeypatch: pytest.MonkeyPatch) -> None:
    """Reject whitespace before making an API request.

    Args:
        monkeypatch:
            Pytest attribute patching helper.
    """

    monkeypatch.setattr(HttpQuestionClient, "ask", _unexpected_ask)
    app = AppTest.from_file(UI_SCRIPT)
    app.run()
    app.text_area[0].input("   ")
    app.button[0].click().run()

    assert not app.exception
    assert app.warning[0].value == (
        "Enter a product question before generating a draft."
    )


def test_displays_safe_api_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    """Display useful retry guidance returned by the API.

    Args:
        monkeypatch:
            Pytest attribute patching helper.
    """

    monkeypatch.setattr(HttpQuestionClient, "ask", _fail_ask)
    app = AppTest.from_file(UI_SCRIPT)
    app.run()
    app.text_area[0].input("How many boards?")
    app.button[0].click().run()

    assert not app.exception
    assert app.error[0].value == "Generation is busy; please try again later."


def test_reopens_saved_draft_in_fresh_session(
    monkeypatch: pytest.MonkeyPatch, draft: AnswerDraft
) -> None:
    """Load a persisted question and evidence on a fresh browser session.

    Args:
        monkeypatch:
            Pytest attribute patching helper.
        draft:
            Valid authored draft fixture.
    """

    summary = SavedInteractionSummary(
        id=uuid4(), question="How many boards?", created_at=datetime.now(UTC)
    )
    saved = SavedInteraction(**summary.model_dump(), draft=draft)
    list_saved = Mock(return_value=[summary])
    get_saved = Mock(return_value=saved)
    monkeypatch.setattr(HttpQuestionClient, "list_saved", list_saved)
    monkeypatch.setattr(HttpQuestionClient, "get_saved", get_saved)

    app = AppTest.from_file(UI_SCRIPT).run()
    app.radio[0].set_value("Saved drafts").run()
    assert not app.exception
    list_saved.assert_called_once_with(21, 0)
    get_saved.assert_not_called()

    app.selectbox[0].select(summary).run()
    assert not app.exception
    get_saved.assert_called_once_with(saved.id)
    assert app.text[0].value == saved.question
    assert any("Unreviewed draft" in warning.value for warning in app.warning)
    assert any("BL-PLANS" in markdown.value for markdown in app.markdown)
