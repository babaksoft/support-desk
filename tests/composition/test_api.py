"""Verify API composition from environment settings."""

from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from pytest import MonkeyPatch

from support_desk.composition.api import (
    AuthenticationSettings,
    DatabaseSettings,
    InferenceSettings,
    build_app,
)


def test_builds_disabled_api_without_provider_settings(
    monkeypatch: MonkeyPatch,
) -> None:
    """Build the default live but unready API without provider access.

    Args:
        monkeypatch:
            Environment isolation fixture.
    """

    for name in (
        "SUPPORT_DESK_ENABLE_INFERENCE",
        "SUPPORT_DESK_MODEL",
        "OPENAI_API_KEY",
        "SUPPORT_DESK_AUTH_MODE",
        "SUPPORT_DESK_COGNITO_ISSUER",
        "SUPPORT_DESK_COGNITO_CLIENT_ID",
        "SUPPORT_DESK_OPERATOR_GROUP",
        "SUPPORT_DESK_PHOENIX",
    ):
        monkeypatch.delenv(name, raising=False)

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
        InferenceSettings.from_environment()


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
        InferenceSettings.from_environment()


def test_builds_enabled_api_without_contacting_provider(
    monkeypatch: MonkeyPatch,
) -> None:
    """Build a ready API while keeping the provider credential out of repr.

    Args:
        monkeypatch:
            Environment isolation fixture.
    """

    monkeypatch.setenv("SUPPORT_DESK_ENABLE_INFERENCE", "1")
    monkeypatch.setenv("SUPPORT_DESK_MODEL", "synthetic-model")
    monkeypatch.setenv("OPENAI_API_KEY", "synthetic-key")
    monkeypatch.setenv(
        "DATABASE_URL", "postgresql+psycopg://synthetic:synthetic@localhost/test"
    )

    settings = InferenceSettings.from_environment()
    assert settings.enabled is True
    assert settings.model == "synthetic-model"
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

    monkeypatch.delenv("DATABASE_URL", raising=False)
    with pytest.raises(ValueError, match="DATABASE_URL is required"):
        DatabaseSettings.from_environment()


def test_defaults_to_explicit_local_authentication(
    monkeypatch: MonkeyPatch,
) -> None:
    """Use the local-only operator adapter when no cloud settings exist.

    Args:
        monkeypatch:
            Environment isolation fixture.
    """

    for name in (
        "SUPPORT_DESK_AUTH_MODE",
        "SUPPORT_DESK_COGNITO_ISSUER",
        "SUPPORT_DESK_COGNITO_CLIENT_ID",
        "SUPPORT_DESK_OPERATOR_GROUP",
    ):
        monkeypatch.delenv(name, raising=False)

    settings = AuthenticationSettings.from_environment()

    assert settings.mode == "local"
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
        AuthenticationSettings.from_environment()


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
        AuthenticationSettings.from_environment()
