"""Agent and fixed-reference adapters."""

from support_desk.infrastructure.agent import (
    AgentsAnswerGenerator,
    GenerationDiagnostics,
)
from support_desk.infrastructure.authentication import (
    CognitoAccessTokenAuthenticator,
    LocalOperatorAuthenticator,
)
from support_desk.infrastructure.model_pricing import estimate_gpt_54_mini_cost
from support_desk.infrastructure.operational_metrics import (
    OperationalMetrics,
    RequestMetricsMiddleware,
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
    "OperationalMetrics",
    "QuestionTracingMiddleware",
    "RequestMetricsMiddleware",
    "ReferenceLookup",
    "create_phoenix_provider",
    "estimate_gpt_54_mini_cost",
    "manage_tracing",
]
