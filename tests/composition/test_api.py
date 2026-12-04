"""Verify API composition from environment settings."""

from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from pytest import MonkeyPatch

from support_desk.composition.api import ApiSettings, build_app

pytestmark = pytest.mark.usefixtures("settings_directory")


def test_builds_disabled_api_without_provider_settings() -> None:
    """Build the default live but unready API without provider access."""

    with (
        patch(
            "support_desk.composition.api.create_phoenix_provider"
        ) as create_provider,
        TestClient(build_app()) as client,
    ):
        assert client.get("/health/live").status_code == 200
        assert client.get("/health/ready").status_code == 503

    create_provider.assert_not_called()


@pytest.mark.parametrize("enable_value", ["true", "yes", "2"])
def test_rejects_invalid_inference_flag(
    monkeypatch: MonkeyPatch, enable_value: str
) -> None:
    """Reject ambiguous inference enablement values.

    Args:
        monkeypatch:
            Environment isolation fixture.
        enable_value:
            Unsupported enablement value.
    """

    monkeypatch.setenv("SUPPORT_DESK_ENABLE_INFERENCE", enable_value)
    with pytest.raises(ValueError, match="must be 0 or 1"):
        ApiSettings()


@pytest.mark.parametrize(
    ("model", "api_key"),
    [("", "synthetic-key"), ("synthetic-model", "")],
)
def test_rejects_incomplete_enabled_inference(
    monkeypatch: MonkeyPatch, model: str, api_key: str
) -> None:
    """Reject enabled inference without both required provider settings.

    Args:
        monkeypatch:
            Environment isolation fixture.
        model:
            Synthetic model setting.
        api_key:
            Synthetic provider credential setting.
    """

    monkeypatch.setenv("SUPPORT_DESK_ENABLE_INFERENCE", "1")
    monkeypatch.setenv("SUPPORT_DESK_MODEL", model)
    monkeypatch.setenv("OPENAI_API_KEY", api_key)
    with pytest.raises(ValueError, match="requires a model and API key"):
        ApiSettings()


def test_loads_enabled_api_from_dotenv(
    settings_directory: Path, monkeypatch: MonkeyPatch
) -> None:
    """Load dotenv settings for the API factory and prefer exported values.

    Args:
        settings_directory:
            Working directory for the synthetic dotenv file.
        monkeypatch:
            Environment isolation fixture.
    """

    (settings_directory / ".env").write_text(
        "SUPPORT_DESK_ENABLE_INFERENCE=1\n"
        "SUPPORT_DESK_MODEL=file-model\n"
        "OPENAI_API_KEY=synthetic-key\n"
        "DATABASE_URL=postgresql+psycopg://synthetic:synthetic@localhost/test\n"
        "SUPPORT_DESK_API_URL=http://api:8000\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("SUPPORT_DESK_MODEL", "shell-model")

    settings = ApiSettings()
    assert settings.inference_enabled is True
    assert settings.model == "shell-model"
    assert "synthetic-key" not in repr(settings)
    with TestClient(build_app()) as client:
        assert client.get("/health/ready").status_code == 200


def test_requires_database_when_inference_is_enabled(
    monkeypatch: MonkeyPatch,
) -> None:
    """Reject enabled durable generation without a database destination.

    Args:
        monkeypatch:
            Environment isolation fixture.
    """

    monkeypatch.setenv("SUPPORT_DESK_ENABLE_INFERENCE", "1")
    monkeypatch.setenv("SUPPORT_DESK_MODEL", "synthetic-model")
    monkeypatch.setenv("OPENAI_API_KEY", "synthetic-key")
    with pytest.raises(ValueError, match="DATABASE_URL is required"):
        build_app()


def test_defaults_to_explicit_local_authentication() -> None:
    """Use the local-only operator adapter when no cloud settings exist."""

    settings = ApiSettings()

    assert settings.authentication_mode == "local"
    assert settings.issuer is None
    assert settings.operator_group == "operators"


@pytest.mark.parametrize(
    ("issuer", "client_id"),
    [
        ("", "synthetic-client"),
        ("https://cognito-idp.us-east-1.amazonaws.com/us-east-1_pool", ""),
    ],
)
def test_rejects_incomplete_cognito_authentication(
    monkeypatch: MonkeyPatch,
    issuer: str,
    client_id: str,
) -> None:
    """Reject Cognito mode without both issuer and app client.

    Args:
        monkeypatch:
            Environment isolation fixture.
        issuer:
            Candidate Cognito issuer.
        client_id:
            Candidate Cognito app-client ID.
    """

    monkeypatch.setenv("SUPPORT_DESK_AUTH_MODE", "cognito")
    monkeypatch.setenv("SUPPORT_DESK_COGNITO_ISSUER", issuer)
    monkeypatch.setenv("SUPPORT_DESK_COGNITO_CLIENT_ID", client_id)

    with pytest.raises(ValueError, match="requires issuer and client ID"):
        ApiSettings()


def test_rejects_non_https_cognito_issuer(monkeypatch: MonkeyPatch) -> None:
    """Reject cleartext Cognito issuer configuration.

    Args:
        monkeypatch:
            Environment isolation fixture.
    """

    monkeypatch.setenv("SUPPORT_DESK_AUTH_MODE", "cognito")
    monkeypatch.setenv(
        "SUPPORT_DESK_COGNITO_ISSUER",
        "http://cognito-idp.us-east-1.amazonaws.com/us-east-1_pool",
    )
    monkeypatch.setenv("SUPPORT_DESK_COGNITO_CLIENT_ID", "synthetic-client")

    with pytest.raises(ValueError, match="must use HTTPS"):
        ApiSettings()


def test_empty_shell_settings_override_dotenv(
    settings_directory: Path, monkeypatch: MonkeyPatch
) -> None:
    """Disable inference and persistence with intentional empty exports.

    Args:
        settings_directory:
            Working directory for the synthetic dotenv file.
        monkeypatch:
            Environment isolation fixture.
    """

    (settings_directory / ".env").write_text(
        "SUPPORT_DESK_ENABLE_INFERENCE=1\n"
        "SUPPORT_DESK_MODEL=file-model\n"
        "OPENAI_API_KEY=synthetic-key\n"
        "DATABASE_URL=postgresql+psycopg://synthetic:synthetic@localhost/test\n",
        encoding="utf-8",
    )
    for name in (
        "SUPPORT_DESK_ENABLE_INFERENCE",
        "SUPPORT_DESK_MODEL",
        "OPENAI_API_KEY",
        "DATABASE_URL",
    ):
        monkeypatch.setenv(name, "")

    with (
        patch("support_desk.composition.api.AsyncOpenAI") as provider,
        patch("support_desk.composition.api.create_database_engine") as engine,
        TestClient(build_app()) as client,
    ):
        assert client.get("/health/live").status_code == 200
        assert client.get("/health/ready").status_code == 503

    provider.assert_not_called()
    engine.assert_not_called()
