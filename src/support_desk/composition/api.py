"""Configure the local API process from explicit provider settings."""

from collections.abc import AsyncGenerator
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from typing import Literal, Self

from fastapi import FastAPI
from openai import AsyncOpenAI
from pydantic import (
    Field,
    HttpUrl,
    SecretStr,
    field_validator,
    model_validator,
)
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.ext.asyncio import AsyncEngine

from support_desk.api import create_app
from support_desk.application import (
    AnswerService,
    OperatorAuthorizer,
    SavedInteractionService,
)
from support_desk.domain import AccessTokenAuthenticator
from support_desk.infrastructure import (
    AgentsAnswerGenerator,
    CognitoAccessTokenAuthenticator,
    LocalOperatorAuthenticator,
    OperationalMetrics,
    QuestionTracingMiddleware,
    RequestMetricsMiddleware,
    create_phoenix_provider,
    manage_tracing,
)
from support_desk.infrastructure.db import (
    DbGenerationRepository,
    DbInteractionRepository,
    create_database_engine,
    create_session_factory,
)


class ApiSettings(BaseSettings):
    """Configure API authentication, model inference, storage, and local telemetry.

    Attributes:
        authentication_mode:
            Authentication adapter selected for this process.
        issuer:
            Cognito user-pool issuer for deployed authentication.
        client_id:
            Cognito app client allowed to authenticate operators.
        operator_group:
            Cognito group authorized for operator use cases.
        inference_enabled:
            Whether model inference is explicitly enabled.
        model:
            OpenAI Responses model identifier.
        api_key:
            OpenAI provider credential.
        database_url:
            SQLAlchemy PostgreSQL connection URL.
        phoenix_mode:
            Local trace collector configuration.
        metrics_mode:
            Local metrics listener configuration.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_ignore_empty=False,
        case_sensitive=True,
        extra="ignore",
        frozen=True,
        hide_input_in_errors=True,
    )

    authentication_mode: Literal["local", "cognito"] = Field(
        default="local",
        validation_alias="SUPPORT_DESK_AUTH_MODE",
        description="Authentication adapter selected for this process.",
    )
    issuer: HttpUrl | None = Field(
        default=None,
        validation_alias="SUPPORT_DESK_COGNITO_ISSUER",
        description="Cognito user-pool issuer for deployed authentication.",
    )
    client_id: str = Field(
        default="",
        validation_alias="SUPPORT_DESK_COGNITO_CLIENT_ID",
        max_length=128,
        description="Cognito app client allowed to authenticate operators.",
    )
    operator_group: str = Field(
        default="operators",
        validation_alias="SUPPORT_DESK_OPERATOR_GROUP",
        min_length=1,
        max_length=128,
        description="Cognito group authorized for operator use cases.",
    )
    inference_enabled: bool = Field(
        default=False,
        validation_alias="SUPPORT_DESK_ENABLE_INFERENCE",
        description="Whether model inference is explicitly enabled.",
    )
    model: str = Field(
        default="",
        validation_alias="SUPPORT_DESK_MODEL",
        description="OpenAI Responses model identifier.",
    )
    api_key: SecretStr = Field(
        default=SecretStr(""),
        validation_alias="OPENAI_API_KEY",
        description="OpenAI provider credential.",
        repr=False,
    )
    database_url: SecretStr = Field(
        default=SecretStr(""),
        validation_alias="DATABASE_URL",
        description="SQLAlchemy PostgreSQL connection URL.",
        repr=False,
    )
    phoenix_mode: str = Field(
        default="off",
        validation_alias="SUPPORT_DESK_PHOENIX",
        description="Local trace collector configuration.",
    )
    metrics_mode: str = Field(
        default="off",
        validation_alias="SUPPORT_DESK_METRICS",
        description="Local metrics listener configuration.",
    )

    @field_validator("issuer", mode="before")
    @classmethod
    def normalize_empty_issuer(cls, value: object) -> object:
        """Treat an empty Cognito issuer as unset.

        Args:
            value:
                Raw issuer value.

        Returns:
            Issuer value or None when empty.
        """

        return None if value == "" else value

    @field_validator(
        "client_id", "operator_group", "model", "api_key", "database_url", mode="before"
    )
    @classmethod
    def strip_setting_whitespace(cls, value: object) -> object:
        """Trim surrounding whitespace from settings that allow it.

        Args:
            value:
                Raw text or secret value.

        Returns:
            Normalized setting value.
        """

        return value.strip() if isinstance(value, str) else value

    @field_validator("inference_enabled", mode="before")
    @classmethod
    def validate_enabled(cls, value: object) -> bool:
        """Accept only explicit boolean or zero/one enablement values.

        Args:
            value:
                Raw enablement value.

        Returns:
            Validated enablement state.

        Raises:
            ValueError:
                The enablement value is ambiguous.
        """

        if value in (None, "", "0", False):
            return False
        if value in ("1", True):
            return True

        raise ValueError("SUPPORT_DESK_ENABLE_INFERENCE must be 0 or 1.")

    @model_validator(mode="after")
    def validate_authentication(self) -> Self:
        """Require complete and mode-appropriate authentication settings.

        Returns:
            Validated API settings.

        Raises:
            ValueError:
                Cognito settings are incomplete or supplied in local mode.
        """

        if self.authentication_mode == "cognito":
            if self.issuer is None or not self.client_id:
                raise ValueError(
                    "Cognito authentication requires issuer and client ID."
                )
            if self.issuer.scheme != "https":
                raise ValueError("Cognito issuer must use HTTPS.")
        elif self.issuer is not None or self.client_id:
            raise ValueError("Local authentication does not accept Cognito settings.")

        return self

    @model_validator(mode="after")
    def validate_inference(self) -> Self:
        """Require a provider and database configuration for enabled inference.

        Returns:
            Validated API settings.

        Raises:
            ValueError:
                Enabled inference lacks a model, API key, or database URL.
        """

        if self.inference_enabled:
            if not self.model or not self.api_key.get_secret_value():
                raise ValueError("Enabled inference requires a model and API key.")
            if not self.database_url.get_secret_value():
                raise ValueError("DATABASE_URL is required when inference is enabled.")

        return self


def build_app() -> FastAPI:
    """Build an API with optional inference and local telemetry.

    Returns:
        Configured API with independently enabled persistence and inference.
    """

    settings = ApiSettings()
    authenticator = _build_authenticator(settings)
    authorizer = OperatorAuthorizer(required_group=settings.operator_group)

    endpoint = _local_phoenix_endpoint(
        settings.phoenix_mode, settings.authentication_mode
    )
    resources: list[AbstractAsyncContextManager[object]] = []
    metrics = _local_metrics(settings.metrics_mode, settings.authentication_mode)
    if metrics is not None:
        resources.append(metrics.serve("0.0.0.0"))
    service = None
    saved_interactions = None

    database_url = settings.database_url.get_secret_value()
    if database_url:
        engine = create_database_engine(database_url)
        resources.append(_manage_database_engine(engine))
        session_factory = create_session_factory(engine)
        saved_interactions = SavedInteractionService(
            DbInteractionRepository(session_factory)
        )

    provider = create_phoenix_provider(endpoint) if endpoint else None
    tracer = provider.get_tracer("support_desk") if provider else None
    if provider is not None:
        resources.insert(0, manage_tracing(provider))

    if settings.inference_enabled:
        client = AsyncOpenAI(
            api_key=settings.api_key.get_secret_value(), max_retries=0, timeout=40
        )
        resources.append(client)
        service = AnswerService(
            AgentsAnswerGenerator(client, settings.model, tracer, metrics),
            DbGenerationRepository(session_factory),
            settings.model,
        )

    app = create_app(
        service,
        managed_resources=resources,
        saved_interactions=saved_interactions,
        authenticator=authenticator,
        operator_authorizer=authorizer,
    )
    if tracer is not None:
        app.add_middleware(QuestionTracingMiddleware, tracer=tracer)
    if metrics is not None:
        app.add_middleware(RequestMetricsMiddleware, metrics=metrics)
    return app


def _local_phoenix_endpoint(mode: str, auth_mode: str) -> str | None:
    """Resolve explicit local tracing settings to a fixed collector URL.

    Args:
        mode:
            Configured local telemetry mode.
        auth_mode:
            Authentication adapter selected for the API.

    Returns:
        Local OTLP collector URL when tracing is enabled.

    Raises:
        ValueError:
            The tracing mode is unknown or requires local authentication.
    """

    if mode == "off":
        return None
    endpoints = {
        "host": "http://127.0.0.1:6006/v1/traces",
        "compose": "http://phoenix:6006/v1/traces",
    }
    if mode not in endpoints:
        raise ValueError("SUPPORT_DESK_PHOENIX must be off, host, or compose.")
    if auth_mode != "local":
        raise ValueError("Local Phoenix tracing requires local authentication mode.")
    return endpoints[mode]


def _local_metrics(mode: str, auth_mode: str) -> OperationalMetrics | None:
    """Enable a private scrape listener for local Compose.

    Args:
        mode:
            Configured local telemetry mode.
        auth_mode:
            Authentication adapter selected for the API.

    Returns:
        Process-local metrics when explicitly enabled.

    Raises:
        ValueError:
            The metrics mode is invalid or requires local authentication.
    """

    if mode == "off":
        return None
    if mode != "compose":
        raise ValueError("SUPPORT_DESK_METRICS must be off or compose.")
    if auth_mode != "local":
        raise ValueError("Compose metrics require local authentication mode.")
    return OperationalMetrics()


def _build_authenticator(settings: ApiSettings) -> AccessTokenAuthenticator:
    """Construct the configured authentication adapter.

    Args:
        settings:
            Validated API settings.

    Returns:
        Local or Cognito access-token authenticator.
    """

    if settings.authentication_mode == "local":
        return LocalOperatorAuthenticator(settings.operator_group)
    if settings.issuer is None:
        raise RuntimeError("Validated Cognito settings lost their issuer.")

    return CognitoAccessTokenAuthenticator(
        issuer=str(settings.issuer),
        client_id=settings.client_id,
    )


@asynccontextmanager
async def _manage_database_engine(
    engine: AsyncEngine,
) -> AsyncGenerator[AsyncEngine]:
    """Dispose the database connection pool during application shutdown.

    Args:
        engine:
            Application-owned asynchronous database engine.

    Yields:
        Engine retained for the application lifetime.
    """

    try:
        yield engine
    finally:
        await engine.dispose()
