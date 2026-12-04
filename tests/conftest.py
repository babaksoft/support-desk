"""Shared deterministic test fixtures."""

from pathlib import Path

import pytest

from support_desk.domain import AnswerDraft, Evidence, SourceId


@pytest.fixture
def settings_directory(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """Isolate API and UI configuration for settings tests.

    Args:
        monkeypatch:
            Fixture that restores the working directory and environment.
        tmp_path:
            Empty working directory for synthetic configuration.

    Returns:
        Directory where tests can create a synthetic dotenv file.
    """

    monkeypatch.chdir(tmp_path)
    for name in (
        "DATABASE_URL",
        "OPENAI_API_KEY",
        "SUPPORT_DESK_API_URL",
        "SUPPORT_DESK_AUTH_MODE",
        "SUPPORT_DESK_COGNITO_CLIENT_ID",
        "SUPPORT_DESK_COGNITO_ISSUER",
        "SUPPORT_DESK_ENABLE_INFERENCE",
        "SUPPORT_DESK_METRICS",
        "SUPPORT_DESK_MODEL",
        "SUPPORT_DESK_OPERATOR_GROUP",
        "SUPPORT_DESK_PHOENIX",
        "SUPPORT_DESK_UI_AUTH_MODE",
    ):
        monkeypatch.delenv(name, raising=False)
    return tmp_path


@pytest.fixture
def draft() -> AnswerDraft:
    """Provide a valid unreviewed answer.

    Returns:
        Authored product guidance with a versioned source.
    """

    return AnswerDraft(
        status="answered",
        answer="Free supports three boards per workspace.",
        evidence=(Evidence(source_id=SourceId.PLANS, version="1"),),
        review_status="unreviewed",
    )
