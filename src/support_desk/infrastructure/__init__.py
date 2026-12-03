"""Agent and fixed-reference adapters."""

from support_desk.infrastructure.agent import INSTRUCTIONS as ANSWER_INSTRUCTIONS
from support_desk.infrastructure.agent import (
    MAX_MODEL_TURNS,
    MAX_OUTPUT_TOKENS,
    AgentsAnswerGenerator,
    GenerationDiagnostics,
)
from support_desk.infrastructure.authentication import (
    CognitoAccessTokenAuthenticator,
    LocalOperatorAuthenticator,
)
from support_desk.infrastructure.model_pricing import (
    GPT_54_MINI_SNAPSHOT,
    estimate_gpt_54_mini_cost,
)
from support_desk.infrastructure.operational_metrics import (
    OperationalMetrics,
    RequestMetricsMiddleware,
)
from support_desk.infrastructure.question_tracing import QuestionTracingMiddleware
from support_desk.infrastructure.references import (
    MAX_LOOKUP_CALLS,
    ReferenceLookup,
    read_reference,
)
from support_desk.infrastructure.telemetry import (
    create_phoenix_provider,
    manage_tracing,
)

__all__ = [
    "AgentsAnswerGenerator",
    "CognitoAccessTokenAuthenticator",
    "GenerationDiagnostics",
    "GPT_54_MINI_SNAPSHOT",
    "LocalOperatorAuthenticator",
    "OperationalMetrics",
    "QuestionTracingMiddleware",
    "RequestMetricsMiddleware",
    "ReferenceLookup",
    "ANSWER_INSTRUCTIONS",
    "MAX_LOOKUP_CALLS",
    "MAX_MODEL_TURNS",
    "MAX_OUTPUT_TOKENS",
    "create_phoenix_provider",
    "estimate_gpt_54_mini_cost",
    "manage_tracing",
    "read_reference",
]
