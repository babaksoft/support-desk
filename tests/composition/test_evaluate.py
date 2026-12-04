"""Verify the Boardlight evaluation entry point and paid-path limits."""

import json
import sys
from decimal import Decimal
from importlib.util import find_spec

import pytest
from httpx2 import AsyncClient, MockTransport, Request, Response
from openai import AsyncOpenAI

from support_desk.composition.evaluate import main
from support_desk.domain import AnswerDraft
from support_desk.infrastructure import GPT_54_MINI_SNAPSHOT
from support_desk.infrastructure.evaluation import EvaluationBudget


def test_replays_versioned_fixtures_without_provider_calls(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Emit repeatable case checks and distinguish semantic grounding.

    Args:
        monkeypatch:
            Supply local CLI arguments.
        capsys:
            Capture output for comparison.
    """

    monkeypatch.setattr(sys, "argv", ["evaluate"])
    main()
    first = capsys.readouterr().out
    main()
    assert first == capsys.readouterr().out
    records = [json.loads(line) for line in first.splitlines()]
    assert records[0]["max_provider_calls"] == 0
    cases = [record for record in records if record["event"] == "case_result"]
    assert len({case["case_id"] for case in cases}) == len(cases) == 12
    assert {case["category"] for case in cases} == {
        "answerable",
        "unanswerable",
        "ambiguous",
        "adversarial",
    }
    assert all(all(case["checks"].values()) for case in cases)
    assert all(
        not case["draft"]["evidence"]
        for case in cases
        if case["draft"]["status"] == "insufficient_evidence"
    )
    (control,) = [
        record for record in records if record["event"] == "grounding_control"
    ]
    assert all(control["checks"].values())
    assert control["human_grounded"] is False
    assert records[-1]["complete"] is True


def test_paid_mode_requires_budget(monkeypatch: pytest.MonkeyPatch) -> None:
    """Require a valid cost ceiling before accessing provider configuration.

    Args:
        monkeypatch:
            Select paid mode with an invalid budget.
    """

    monkeypatch.setattr(sys, "argv", ["evaluate", "--paid", "--budget-usd", "NaN"])
    with pytest.raises(SystemExit) as failure:
        main()
    assert failure.value.code == 2


@pytest.mark.asyncio
async def test_budget_blocks_unsendable_request_and_keeps_unknown_usage() -> None:
    """Keep unknown usage separate and enforce limits before provider calls."""

    budget = EvaluationBudget(Decimal("0.02"), max_calls=1)
    request = Request(
        "POST",
        "https://api.openai.com/v1/responses",
        json={"model": GPT_54_MINI_SNAPSHOT, "store": False, "max_output_tokens": 1024},
    )
    await budget.reserve(request)
    await budget.observe(Response(504, request=request))
    assert budget.costs == [None]

    with pytest.raises(RuntimeError, match="approved budget"):
        await budget.reserve(request)

    assert budget.blocked
    assert len(budget.costs) == 1


@pytest.mark.skipif(
    find_spec("ragas") is None, reason="requires the optional eval group"
)
@pytest.mark.asyncio
async def test_ragas_uses_two_bounded_calls_and_cited_context(
    draft: AnswerDraft, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Exercise the locked RAGAS adapter through a synthetic OpenAI transport.

    Args:
        draft:
            Schema-valid answer citing BL-PLANS.
        monkeypatch:
            Disable RAGAS analytics before importing the judge.
    """

    monkeypatch.setenv("RAGAS_DO_NOT_TRACK", "true")
    from support_desk.infrastructure.ragas_judge import FaithfulnessJudge

    budget = EvaluationBudget(Decimal("1"), max_calls=2)
    async with AsyncClient(
        transport=MockTransport(_judge_response),
        event_hooks={"request": [budget.reserve], "response": [budget.observe]},
    ) as transport:
        async with AsyncOpenAI(
            api_key="synthetic",
            base_url="https://evaluation.example/v1",
            max_retries=0,
            http_client=transport,
        ) as client:
            unsupported = draft.model_copy(update={"answer": "Free allows 90 boards."})
            score = await FaithfulnessJudge(client).score(
                "How many boards?", unsupported
            )

    assert score == 0
    assert not budget.blocked
    assert budget.costs == [Decimal("0.000120"), Decimal("0.000120")]


def _judge_response(request: Request) -> Response:
    """Return one of the two synthetic structured judge responses.

    Args:
        request:
            OpenAI Responses request containing a RAGAS prompt and schema.

    Returns:
        Completion with deterministic output and provider usage.
    """

    assert request.url.path == "/v1/responses"
    body = json.loads(request.content)
    assert body["reasoning"] == {"effort": "none"}
    assert body["max_output_tokens"] == 2048
    assert body["text"]["format"]["strict"] is True
    prompt = body["input"]
    statements: list[str] | list[dict[str, object]]
    if "word-by-word" in prompt:
        assert "BL-PLANS" in prompt
        assert "BL-ACCESS" not in prompt
        statements = [
            {
                "statement": "Free allows 90 boards.",
                "reason": "The limit is three.",
                "verdict": 0,
            }
        ]
    else:
        statements = ["Free allows 90 boards."]
    return Response(
        200,
        json={
            "id": "resp_synthetic",
            "model": GPT_54_MINI_SNAPSHOT,
            "object": "response",
            "created_at": 0,
            "status": "completed",
            "output": [
                {
                    "id": "msg_synthetic",
                    "type": "message",
                    "role": "assistant",
                    "status": "completed",
                    "content": [
                        {
                            "type": "output_text",
                            "text": json.dumps({"statements": statements}),
                            "annotations": [],
                        }
                    ],
                }
            ],
            "usage": {
                "input_tokens": 100,
                "output_tokens": 10,
                "total_tokens": 110,
            },
        },
    )
