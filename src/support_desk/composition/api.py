"""Configure the local API process from explicit provider settings."""

import os
from collections.abc import AsyncGenerator
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from typing import Literal, Self

from fastapi import FastAPI
from openai import AsyncOpenAI
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    HttpUrl,
    SecretStr,
    field_validator,
    model_validator,
)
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
    create_database_engine,
    create_session_factory,
)


class AuthenticationSettings(BaseModel):
    """Configure local or Cognito operator authentication.

    Attributes:
        mode:
            Authentication adapter selected for this process.
        issuer:
            Cognito user-pool issuer for deployed authentication.
        client_id:
            Cognito app client allowed to authenticate operators.
        operator_group:
            Cognito group authorized for operator use cases.
    """

    model_config = ConfigDict(frozen=True, extra="forbid", str_strip_whitespace=True)

    mode: Literal["local", "cognito"] = Field(
        description="Authentication adapter selected for this process."
    )
    issuer: HttpUrl | None = Field(
        description="Cognito user-pool issuer for deployed authentication."
    )
    client_id: str = Field(
        max_length=128,
        description="Cognito app client allowed to authenticate operators.",
    )
    operator_group: str = Field(
        min_length=1,
        max_length=128,
        description="Cognito group authorized for operator use cases.",
    )

    @model_validator(mode="after")
    def validate_mode_configuration(self) -> Self:
        """Require complete and mode-appropriate authentication settings.

        Returns:
            Validated authentication settings.

        Raises:
            ValueError:
                Cognito settings are incomplete or supplied in local mode.
        """

        if self.mode == "cognito":
            if self.issuer is None or not self.client_id:
                raise ValueError(
                    "Cognito authentication requires issuer and client ID."
                )
            if self.issuer.scheme != "https":
                raise ValueError("Cognito issuer must use HTTPS.")
        elif self.issuer is not None or self.client_id:
            raise ValueError("Local authentication does not accept Cognito settings.")

        return self

    @classmethod
    def from_environment(cls) -> Self:
        """Read and validate authentication settings from the environment.

        Returns:
            Validated authentication settings.

        Raises:
            ValueError:
                Authentication settings are invalid or incomplete.
        """

        return cls.model_validate(
            {
                "mode": os.environ.get("SUPPORT_DESK_AUTH_MODE", "local"),
                "issuer": os.environ.get("SUPPORT_DESK_COGNITO_ISSUER") or None,
                "client_id": os.environ.get("SUPPORT_DESK_COGNITO_CLIENT_ID", ""),
                "operator_group": os.environ.get(
                    "SUPPORT_DESK_OPERATOR_GROUP", "operators"
                ),
            }
        )


class InferenceSettings(BaseModel):
    """Configure optional model inference.

    Attributes:
        enabled:
            Whether model inference is explicitly enabled.
        model:
            OpenAI Responses model identifier.
        api_key:
            OpenAI provider credential.
    """

    model_config = ConfigDict(frozen=True, extra="forbid", str_strip_whitespace=True)

    enabled: bool = Field(description="Whether model inference is explicitly enabled.")
    model: str = Field(description="OpenAI Responses model identifier.")
    api_key: SecretStr = Field(description="OpenAI provider credential.", repr=False)

    @field_validator("enabled", mode="before")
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
    def validate_enabled_configuration(self) -> Self:
        """Require provider settings when inference is enabled.

        Returns:
            Validated inference settings.

        Raises:
            ValueError:
                Enabled inference lacks a model or API key.
        """

        if self.enabled and (
            not self.model or not self.api_key.get_secret_value().strip()
        ):
            raise ValueError("Enabled inference requires a model and API key.")

        return self

    @classmethod
    def from_environment(cls) -> Self:
        """Read and validate inference settings from the environment.

        Returns:
            Validated inference settings.

        Raises:
            ValueError:
                The enable flag is invalid or enabled settings are incomplete.
        """

        return cls.model_validate(
            {
                "enabled": os.environ.get("SUPPORT_DESK_ENABLE_INFERENCE", ""),
                "model": os.environ.get("SUPPORT_DESK_MODEL", "").strip(),
                "api_key": os.environ.get("OPENAI_API_KEY", "").strip(),
            }
        )


class DatabaseSettings(BaseModel):
    """Configure durable PostgreSQL persistence.

    Attributes:
        url:
            SQLAlchemy PostgreSQL connection URL.
    """

    model_config = ConfigDict(frozen=True, extra="forbid", str_strip_whitespace=True)

    url: SecretStr = Field(
        description="SQLAlchemy PostgreSQL connection URL.",
        repr=False,
    )

    @classmethod
    def from_environment(cls) -> Self:
        """Read and validate database settings from the environment.

        Returns:
            Validated database settings.

        Raises:
            ValueError:
                The database URL is absent.
        """

        url = os.environ.get("DATABASE_URL", "").strip()
        if not url:
            raise ValueError("DATABASE_URL is required when inference is enabled.")

        return cls.model_validate({"url": url})


def build_app() -> FastAPI:
    """Build an API with optional inference and local telemetry.

    Returns:
        Configured API with independently enabled persistence and inference.
    """

    authentication = AuthenticationSettings.from_environment()
    authenticator = _build_authenticator(authentication)
    authorizer = OperatorAuthorizer(required_group=authentication.operator_group)

    inference = InferenceSettings.from_environment()
    endpoint = _local_phoenix_endpoint(authentication.mode)
    resources: list[AbstractAsyncContextManager[object]] = []
    metrics = _local_metrics(authentication.mode)
    if metrics is not None:
        resources.append(metrics.serve("0.0.0.0"))
    service = None
    saved_interactions = None

    if inference.enabled or os.environ.get("DATABASE_URL", "").strip():
        database = DatabaseSettings.from_environment()
        engine = create_database_engine(database.url.get_secret_value())
        resources.append(_manage_database_engine(engine))
        repository = DbGenerationRepository(create_session_factory(engine))
        saved_interactions = SavedInteractionService(repository)

    provider = create_phoenix_provider(endpoint) if endpoint else None
    tracer = provider.get_tracer("support_desk") if provider else None
    if provider is not None:
        resources.insert(0, manage_tracing(provider))

    if inference.enabled:
        client = AsyncOpenAI(
            api_key=inference.api_key.get_secret_value(), max_retries=0, timeout=40
        )
        resources.append(client)
        service = AnswerService(
            AgentsAnswerGenerator(client, inference.model, tracer, metrics),
            repository,
            inference.model,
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


def _local_phoenix_endpoint(auth_mode: str) -> str | None:
    """Resolve explicit local tracing settings to a fixed collector URL.

    Args:
        auth_mode:
            Authentication adapter selected for the API.

    Returns:
        Local OTLP collector URL when tracing is enabled.

    Raises:
        ValueError:
            The tracing mode is unknown or requires local authentication.
    """

    mode = os.environ.get("SUPPORT_DESK_PHOENIX", "off")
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


def _local_metrics(auth_mode: str) -> OperationalMetrics | None:
    """Enable a private scrape listener for local Compose.

    Args:
        auth_mode:
            Authentication adapter selected for the API.

    Returns:
        Process-local metrics when explicitly enabled.

    Raises:
        ValueError:
            The metrics mode is invalid or requires local authentication.
    """

    mode = os.environ.get("SUPPORT_DESK_METRICS", "off")
    if mode == "off":
        return None
    if mode != "compose":
        raise ValueError("SUPPORT_DESK_METRICS must be off or compose.")
    if auth_mode != "local":
        raise ValueError("Compose metrics require local authentication mode.")
    return OperationalMetrics()


def _build_authenticator(
    settings: AuthenticationSettings,
) -> AccessTokenAuthenticator:
    """Construct the configured authentication adapter.

    Args:
        settings:
            Validated authentication settings.

    Returns:
        Local or Cognito access-token authenticator.
    """

    if settings.mode == "local":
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
