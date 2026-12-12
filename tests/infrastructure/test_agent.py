"""Exercise the real SDK loop using synthetic provider responses."""

import asyncio
import json
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest
from agents import ModelBehaviorError, UserError
from httpx2 import ASGITransport, AsyncClient
from openai import AsyncOpenAI
from openai.types.responses import Response
from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import (
    ExportTraceServiceRequest,
)
from opentelemetry.proto.trace.v1.trace_pb2 import Status
from prometheus_client import generate_latest
from requests import Response as CollectorResponse

from support_desk.api import create_app
from support_desk.domain import AnswerDraft, SourceId
from support_desk.infrastructure import (
    AgentsAnswerGenerator,
    LocalOperatorAuthenticator,
    OperationalMetrics,
    QuestionTracingMiddleware,
    RequestMetricsMiddleware,
    create_phoenix_provider,
    manage_tracing,
)
from support_desk.infrastructure.agent import MAX_OUTPUT_TOKENS
from support_desk.infrastructure.model_pricing import GPT_54_MINI_SNAPSHOT
from tests.fakes import build_answer_service


@pytest.mark.parametrize(
    "scenario",
    ["answered", "insufficient", "unread_source", "missing_usage", "cancelled"],
)
@pytest.mark.asyncio
async def test_sdk_executes_tool_and_validates_draft(
    draft: AnswerDraft, scenario: str
) -> None:
    """Follow a real SDK function call into the lookup and structured output.

    Args:
        draft:
            Valid authored draft fixture.
        scenario:
            Answer or failure condition to exercise.
    """

    calls = _response(
        [
            {
                "type": "function_call",
                "id": "fc_1",
                "call_id": "call_1",
                "name": "lookup_references",
                "arguments": '{"source_ids":["BL-PLANS"]}',
                "status": "completed",
            }
        ]
    )
    if scenario == "insufficient":
        draft = AnswerDraft(
            status="insufficient_evidence",
            answer="Refund rules are unspecified; ask an operator.",
            evidence=(),
            review_status="unreviewed",
        )
    elif scenario == "unread_source":
        draft = AnswerDraft.model_validate(
            {
                **draft.model_dump(),
                "evidence": [{"source_id": "BL-ACCESS", "version": "1"}],
            }
        )
    final = _final(draft)
    metrics = OperationalMetrics()
    second_response: Response | BaseException = final
    if scenario == "missing_usage":
        final.usage = None
    if scenario == "cancelled":
        second_response = asyncio.CancelledError()

    async with AsyncOpenAI(api_key="synthetic", max_retries=0) as client:
        mocked = AsyncMock(side_effect=[calls, second_response])
        with patch.object(client.responses, "create", mocked):
            generator = AgentsAnswerGenerator(
                client, "synthetic-model", metrics=metrics
            )
            if scenario == "unread_source":
                with pytest.raises(ValueError, match="lookup tool"):
                    await generator.generate("How many boards?")
            elif scenario == "cancelled":
                with pytest.raises(asyncio.CancelledError):
                    await generator.generate("How many boards?")
            else:
                assert await generator.generate("How many boards?") == draft

        assert mocked.await_count == 2
        second_input = mocked.await_args_list[1].kwargs["input"]
        assert any(
            item.get("type") == "function_call_output" and "3 | 5" in item["output"]
            for item in second_input
        )
        for call in mocked.await_args_list:
            assert call.kwargs["max_output_tokens"] == MAX_OUTPUT_TOKENS
            assert call.kwargs["store"] is False
            assert call.kwargs["parallel_tool_calls"] is False

    has_usage = scenario in ("answered", "insufficient")
    assert metrics.registry.get_sample_value(
        "support_desk_model_runs_total", {"usage": "unknown"}
    ) == int(not has_usage)
    assert metrics.registry.get_sample_value(
        "support_desk_observed_model_calls_total"
    ) == (2 if has_usage else 0)
    assert (
        metrics.registry.get_sample_value(
            "support_desk_estimated_model_cost_usd_total", {"model": "synthetic-model"}
        )
        is None
    )


@pytest.mark.asyncio
async def test_reports_sanitized_generation_diagnostics(draft: AnswerDraft) -> None:
    """Aggregate provider usage and accepted lookup behavior.

    Args:
        draft:
            Valid authored draft fixture.
    """

    calls = _response(
        [
            {
                "type": "function_call",
                "id": "fc_1",
                "call_id": "call_1",
                "name": "lookup_references",
                "arguments": '{"source_ids":["BL-PLANS"]}',
                "status": "completed",
            }
        ]
    )

    async with AsyncOpenAI(api_key="synthetic", max_retries=0) as client:
        mocked = AsyncMock(side_effect=[calls, _final(draft)])
        with patch.object(client.responses, "create", mocked):
            diagnostics = await AgentsAnswerGenerator(
                client, "synthetic-model"
            ).generate_with_diagnostics("How many boards?")

    assert diagnostics.draft == draft
    assert diagnostics.model_calls == 2
    assert diagnostics.input_tokens == 200
    assert diagnostics.cached_input_tokens == 40
    assert diagnostics.output_tokens == 20
    assert diagnostics.reasoning_tokens == 10
    assert diagnostics.response_ids == ("resp_synthetic", "resp_synthetic")
    assert diagnostics.source_ids == (SourceId.PLANS,)
    assert diagnostics.lookup_calls == 1


@pytest.mark.parametrize(
    "arguments",
    [
        '{"source_ids":["UNKNOWN"]}',
        '{"source_ids":[]}',
        '{"source_ids":["BL-PLANS","BL-PLANS"]}',
        "invalid json",
    ],
)
@pytest.mark.asyncio
async def test_invalid_tool_arguments_stop_generation(arguments: str) -> None:
    """Fail closed on malformed and invalid tool input.

    Args:
        arguments:
            Synthetic invalid function arguments.
    """

    metrics = OperationalMetrics()
    async with AsyncOpenAI(api_key="synthetic", max_retries=0) as client:
        mocked = AsyncMock(
            return_value=_response(
                [
                    {
                        "type": "function_call",
                        "id": "fc_1",
                        "call_id": "call_1",
                        "name": "lookup_references",
                        "arguments": arguments,
                        "status": "completed",
                    }
                ]
            )
        )
        with (
            patch.object(client.responses, "create", mocked),
            pytest.raises((ModelBehaviorError, UserError)),
        ):
            generator = AgentsAnswerGenerator(
                client, "synthetic-model", metrics=metrics
            )
            await generator.generate("Hi")

        assert mocked.await_count == 1

    assert metrics.registry.get_sample_value("support_desk_tool_failures_total") == 1
    assert (
        metrics.registry.get_sample_value(
            "support_desk_model_runs_total", {"usage": "unknown"}
        )
        == 1
    )


@pytest.mark.asyncio
async def test_rejects_draft_without_lookup(draft: AnswerDraft) -> None:
    """Reject fabricated citations when the model skips the tool.

    Args:
        draft:
            Valid authored draft fixture.
    """

    async with AsyncOpenAI(api_key="synthetic", max_retries=0) as client:
        with (
            patch.object(
                client.responses, "create", AsyncMock(return_value=_final(draft))
            ),
            pytest.raises(ValueError, match="lookup tool"),
        ):
            await AgentsAnswerGenerator(client, "synthetic-model").generate("Hi")


@pytest.mark.parametrize("valid_tool_input", [True, False])
@pytest.mark.asyncio
async def test_exports_correlated_allowlisted_question_trace(
    draft: AnswerDraft, valid_tool_input: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Inspect the actual serialized OTLP batch for a real SDK tool call.

    Args:
        draft:
            Valid authored draft fixture.
        valid_tool_input:
            Whether the lookup should succeed or reject model-supplied arguments.
        monkeypatch:
            Environment isolation fixture.
    """

    monkeypatch.setenv("OTEL_RESOURCE_ATTRIBUTES", "private=private-resource")
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_HEADERS", "authorization=private-export")
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_TRACES_ENDPOINT", "http://unused.invalid")
    endpoint = "http://127.0.0.1:6006/v1/traces"
    question = "synthetic-private-question"
    token = "synthetic-private-operator-token"
    submission_id = str(uuid4())
    arguments = (
        '{"source_ids":["BL-PLANS"]}'
        if valid_tool_input
        else '{"source_ids":["BL-PLANS","BL-PLANS"]}'
    )
    calls = _response(
        [
            {
                "type": "function_call",
                "id": "fc_1",
                "call_id": "call_1",
                "name": "lookup_references",
                "arguments": arguments,
                "status": "completed",
            }
        ]
    )
    metrics = OperationalMetrics()
    collector_response = CollectorResponse()
    collector_response.status_code = 200
    with patch("requests.Session.send", return_value=collector_response) as send:
        provider = create_phoenix_provider(endpoint)
        tracer = provider.get_tracer("support_desk")
        async with AsyncOpenAI(api_key="synthetic", max_retries=0) as client:
            generator = AgentsAnswerGenerator(
                client, GPT_54_MINI_SNAPSHOT, tracer, metrics
            )
            app = create_app(
                build_answer_service(generator),
                authenticator=LocalOperatorAuthenticator("operators"),
                managed_resources=(manage_tracing(provider),),
            )
            app.add_middleware(QuestionTracingMiddleware, tracer=tracer)
            app.add_middleware(RequestMetricsMiddleware, metrics=metrics)
            with patch.object(
                client.responses,
                "create",
                AsyncMock(side_effect=[calls, _final(draft)]),
            ):
                async with (
                    app.router.lifespan_context(app),
                    AsyncClient(
                        transport=ASGITransport(app=app), base_url="http://test"
                    ) as api,
                ):
                    submission = {"question": question, "submission_id": submission_id}
                    response = await api.post(
                        "/questions?private=query",
                        headers={"Authorization": f"Bearer {token}"},
                        json=submission,
                    )

    expected_status = 200 if valid_tool_input else 502
    assert response.status_code == expected_status
    assert (
        metrics.registry.get_sample_value(
            "support_desk_http_requests_total",
            {"route": "/questions", "status": str(expected_status)},
        )
        == 1
    )
    assert metrics.registry.get_sample_value(
        "support_desk_observed_model_calls_total"
    ) == (2 if valid_tool_input else 0)
    assert metrics.registry.get_sample_value(
        "support_desk_estimated_model_cost_usd_total", {"model": GPT_54_MINI_SNAPSHOT}
    ) == (pytest.approx(0.000213) if valid_tool_input else None)

    send.assert_called_once()
    request = send.call_args.args[0]
    assert request.url == endpoint
    assert request.headers.get("Authorization") is None
    batch = ExportTraceServiceRequest.FromString(request.body)
    (resource_spans,) = batch.resource_spans
    assert {item.key for item in resource_spans.resource.attributes} == {
        "service.name",
        "openinference.project.name",
    }
    (scope_spans,) = resource_spans.scope_spans
    spans = {span.name: span for span in scope_spans.spans}
    assert set(spans) == {"POST /questions", "Generate answer", "lookup_references"}
    root = spans["POST /questions"]
    agent = spans["Generate answer"]
    tool = spans["lookup_references"]
    assert root.trace_id == agent.trace_id == tool.trace_id
    assert not root.parent_span_id
    assert root.span_id == agent.parent_span_id
    assert agent.span_id == tool.parent_span_id
    assert all(not span.events and not span.status.message for span in spans.values())
    expected_attributes: dict[str, dict[str, str | int]] = {
        root.name: {"http.response.status_code": expected_status},
        agent.name: {} if valid_tool_input else {"error.type": "generation_failed"},
        tool.name: {} if valid_tool_input else {"error.type": "lookup_failed"},
    }
    for span in spans.values():
        attributes = {item.key: item.value for item in span.attributes}
        assert attributes.pop("openinference.span.kind").string_value in {
            "CHAIN",
            "AGENT",
            "TOOL",
        }
        assert set(attributes) == set(expected_attributes[span.name])
        for key, value in expected_attributes[span.name].items():
            field = "int_value" if isinstance(value, int) else "string_value"
            assert getattr(attributes[key], field) == value
        expected_code = (
            Status.STATUS_CODE_UNSET if valid_tool_input else Status.STATUS_CODE_ERROR
        )
        assert span.status.code == expected_code
    for private in (
        question,
        token,
        draft.answer,
        arguments,
        submission_id,
        "resp_synthetic",
    ):
        assert private.encode() not in request.body
        assert private.encode() not in generate_latest(metrics.registry)


def _response(output: list[dict[str, object]]) -> Response:
    """Build a synthetic provider response.

    Args:
        output:
            Responses API output items.

    Returns:
        Typed provider response.
    """

    return Response.model_validate(
        {
            "id": "resp_synthetic",
            "created_at": 0,
            "model": "synthetic-model",
            "object": "response",
            "output": output,
            "parallel_tool_calls": False,
            "tool_choice": "auto",
            "tools": [],
            "status": "completed",
            "usage": {
                "input_tokens": 100,
                "input_tokens_details": {
                    "cache_write_tokens": 0,
                    "cached_tokens": 20,
                },
                "output_tokens": 10,
                "output_tokens_details": {"reasoning_tokens": 5},
                "total_tokens": 110,
            },
        }
    )


def _final(draft: AnswerDraft) -> Response:
    """Build a synthetic structured final response.

    Args:
        draft:
            Draft to serialize into the provider message.

    Returns:
        Typed final provider response.
    """

    return _response(
        [
            {
                "type": "message",
                "id": "msg_1",
                "role": "assistant",
                "status": "completed",
                "content": [
                    {
                        "type": "output_text",
                        "text": json.dumps(draft.model_dump(mode="json")),
                        "annotations": [],
                    }
                ],
            }
        ]
    )
