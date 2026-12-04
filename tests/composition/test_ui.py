"""Verify explicit Streamlit process settings."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from support_desk.composition.ui import UiSettings

pytestmark = pytest.mark.usefixtures("settings_directory")


def test_defaults_to_local_api() -> None:
    """Use the local API when no override is configured."""

    settings = UiSettings()
    assert str(settings.api_url) == "http://127.0.0.1:8000/"
    assert settings.authentication_mode == "local"


def test_reads_valid_api_url(monkeypatch: pytest.MonkeyPatch) -> None:
    """Accept an explicit Compose service URL.

    Args:
        monkeypatch:
            Pytest environment patching helper.
    """

    monkeypatch.setenv("SUPPORT_DESK_API_URL", "http://api:8000")
    assert str(UiSettings().api_url) == "http://api:8000/"


def test_rejects_non_http_api_url(monkeypatch: pytest.MonkeyPatch) -> None:
    """Reject an API setting outside the HTTP transport contract.

    Args:
        monkeypatch:
            Pytest environment patching helper.
    """

    monkeypatch.setenv("SUPPORT_DESK_API_URL", "api:8000")
    with pytest.raises(ValidationError):
        UiSettings()


def test_reads_cognito_authentication_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    """Enable the deployed browser login explicitly.

    Args:
        monkeypatch:
            Pytest environment patching helper.
    """

    monkeypatch.setenv("SUPPORT_DESK_UI_AUTH_MODE", "cognito")
    assert UiSettings().authentication_mode == "cognito"


def test_reads_dotenv_and_respects_shell_overrides(
    settings_directory: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Apply UI-only dotenv settings and validate empty shell overrides.

    Args:
        settings_directory:
            Working directory for the synthetic dotenv file.
        monkeypatch:
            Environment isolation fixture.
    """

    (settings_directory / ".env").write_text(
        "SUPPORT_DESK_API_URL=http://file-api:8000\n"
        "SUPPORT_DESK_UI_AUTH_MODE=cognito\n"
        "SUPPORT_DESK_ENABLE_INFERENCE=0\n",
        encoding="utf-8",
    )

    settings = UiSettings()
    assert str(settings.api_url) == "http://file-api:8000/"
    assert settings.authentication_mode == "cognito"

    monkeypatch.setenv("SUPPORT_DESK_API_URL", "http://shell-api:8000")
    assert str(UiSettings().api_url) == "http://shell-api:8000/"

    monkeypatch.setenv("SUPPORT_DESK_API_URL", "")
    with pytest.raises(ValidationError):
        UiSettings()
