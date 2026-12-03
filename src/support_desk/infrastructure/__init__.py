"""Agent and fixed-reference adapters."""

from support_desk.infrastructure.agent import (
    AgentsAnswerGenerator,
    GenerationDiagnostics,
)
from support_desk.infrastructure.authentication import (
    CognitoAccessTokenAuthenticator,
    LocalOperatorAuthenticator,
)
from support_desk.infrastructure.question_tracing import QuestionTracingMiddleware
from support_desk.infrastructure.references import ReferenceLookup
from support_desk.infrastructure.telemetry import (
    create_phoenix_provider,
    manage_tracing,
)

__all__ = [
    "AgentsAnswerGenerator",
    "CognitoAccessTokenAuthenticator",
    "GenerationDiagnostics",
    "LocalOperatorAuthenticator",
    "QuestionTracingMiddleware",
    "ReferenceLookup",
    "create_phoenix_provider",
    "manage_tracing",
]
