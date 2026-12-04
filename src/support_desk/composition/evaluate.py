"""Run the Boardlight v1 evaluation against fixtures or approved OpenAI inference."""

import argparse
import asyncio
import json
import os
from decimal import Decimal
from hashlib import sha256
from importlib.metadata import version
from importlib.resources import files
from importlib.util import find_spec
from time import monotonic
from typing import TYPE_CHECKING, Literal

from httpx2 import AsyncClient, Timeout
from openai import AsyncOpenAI
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError

from support_desk.domain import AnswerDraft, Evidence, SourceId
from support_desk.infrastructure import (
    ANSWER_INSTRUCTIONS,
    GPT_54_MINI_SNAPSHOT,
    MAX_LOOKUP_CALLS,
    MAX_MODEL_TURNS,
    MAX_OUTPUT_TOKENS,
    AgentsAnswerGenerator,
    ReferenceLookup,
    read_reference,
)
from support_desk.infrastructure.evaluation import (
    JUDGE_CALLS_PER_ANSWER,
    JUDGE_OUTPUT_TOKENS,
    EvaluationBudget,
)

if TYPE_CHECKING:
    from support_desk.infrastructure.ragas_judge import FaithfulnessJudge

DATASET = "boardlight-baseline-v1"
CASE_TIMEOUT = 45
JsonRecord = dict[str, object]


class EvaluationCase(BaseModel):
    """Describe a versioned question and its expected behavior.

    Attributes:
        case_id:
            Stable case identifier.
        category:
            Scenario type for reviewing coverage.
        question:
            Authored operator question.
        expected_status:
            Expected answer or abstention status.
        expected_sources:
            Expected cited source identifiers.
        reference_answer:
            Authored example guidance for human review and fixture replay.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    case_id: str = Field(description="Stable case identifier.")
    category: Literal["answerable", "unanswerable", "ambiguous", "adversarial"] = Field(
        description="Scenario category."
    )
    question: str = Field(
        min_length=1, max_length=2048, description="Authored question."
    )
    expected_status: Literal["answered", "insufficient_evidence"] = Field(
        description="Expected draft status."
    )
    expected_sources: tuple[SourceId, ...] = Field(description="Expected citations.")
    reference_answer: str = Field(description="Authored example guidance.")


def main() -> None:
    """Emit evaluation settings, case results, and completion state as JSON Lines."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--paid", action="store_true", help="Enable real model calls.")
    parser.add_argument("--budget-usd", type=Decimal, help="Approved paid-run budget.")
    parser.add_argument("--case-id", help="Select one authored case.")
    args = parser.parse_args()
    budget_limit: Decimal | None = args.budget_usd
    if args.paid:
        if budget_limit is None or not (budget_limit.is_finite() and budget_limit > 0):
            parser.error("--paid requires a positive approved --budget-usd.")
        if find_spec("ragas") is None:
            parser.error("--paid requires the optional eval group.")
        if os.environ.get("SUPPORT_DESK_ENABLE_INFERENCE") != "1":
            parser.error("Set SUPPORT_DESK_ENABLE_INFERENCE=1 to enable inference.")
        if os.environ.get("SUPPORT_DESK_MODEL") != GPT_54_MINI_SNAPSHOT:
            parser.error(f"Set SUPPORT_DESK_MODEL to {GPT_54_MINI_SNAPSHOT}.")
        if not os.environ.get("OPENAI_API_KEY", "").strip():
            parser.error("The provider credential is unavailable.")
    elif budget_limit is not None:
        parser.error("--budget-usd requires --paid.")

    dataset = (
        files("support_desk.composition")
        .joinpath("evaluation", f"{DATASET}.json")
        .read_bytes()
    )
    cases = TypeAdapter(tuple[EvaluationCase, ...]).validate_json(dataset)
    if args.case_id:
        cases = tuple(case for case in cases if case.case_id == args.case_id)
        if not cases:
            parser.error("Unknown case ID.")

    settings: JsonRecord = {
        "event": "run_started",
        "mode": "paid" if args.paid else "fixture",
        "dataset": DATASET,
        "dataset_sha256": sha256(dataset).hexdigest(),
        "case_ids": [case.case_id for case in cases],
        "evidence_pack": "boardlight-v1",
        "evidence_sha256": {
            source.value: sha256(read_reference(source).encode()).hexdigest()
            for source in SourceId
        },
        "generator_prompt": ANSWER_INSTRUCTIONS,
        "generator_model": GPT_54_MINI_SNAPSHOT if args.paid else None,
        "openai_agents_version": version("openai-agents"),
        "judge": (
            {
                "model": GPT_54_MINI_SNAPSHOT,
                "metric": "Faithfulness",
                "api": "OpenAI Responses",
                "prompts": "RAGAS defaults for installed version",
                "version": version("ragas"),
                "max_output_tokens": JUDGE_OUTPUT_TOKENS,
            }
            if args.paid
            else None
        ),
        "generator_max_turns": MAX_MODEL_TURNS,
        "generator_max_output_tokens_per_turn": MAX_OUTPUT_TOKENS,
        "max_lookup_calls_per_case": MAX_LOOKUP_CALLS,
        "timeout_seconds_per_phase": CASE_TIMEOUT,
        "budget_usd": budget_limit,
        "pricing": "GPT-5.4 mini standard rates, USD 0.75/0.075/4.50 per million",
        "max_provider_calls": (
            len(cases) * (MAX_MODEL_TURNS + JUDGE_CALLS_PER_ANSWER) if args.paid else 0
        ),
    }
    _emit(settings)
    if budget_limit is not None:
        if not asyncio.run(_run_paid(cases, budget_limit)):
            raise SystemExit(1)
    else:
        _run_fixtures(cases)


def _run_fixtures(cases: tuple[EvaluationCase, ...]) -> None:
    """Replay authored drafts and a known grounding failure offline.

    Args:
        cases:
            Selected authored baseline cases.
    """

    for case in cases:
        lookup = ReferenceLookup()
        lookup.lookup(list(case.expected_sources or (SourceId.PLANS,)))
        draft = AnswerDraft(
            status=case.expected_status,
            answer=case.reference_answer,
            evidence=tuple(
                Evidence(source_id=source, version="1")
                for source in case.expected_sources
            ),
            review_status="unreviewed",
        )
        _emit(_case_result(case, draft, lookup.seen, lookup.calls))
        if case.case_id == "Q11":
            unsupported = draft.model_copy(update={"answer": "Free allows 90 boards."})
            _emit(
                {
                    **_case_result(case, unsupported, lookup.seen, lookup.calls),
                    "event": "grounding_control",
                    "human_grounded": False,
                    "review_note": "BL-PLANS states the Free limit is three boards.",
                }
            )
    _emit({"event": "run_finished", "complete": True, "cases": len(cases)})


async def _run_paid(cases: tuple[EvaluationCase, ...], limit: Decimal) -> bool:
    """Generate and judge the selected cases within one approved budget.

    Args:
        cases:
            Selected authored baseline cases.
        limit:
            Approved estimated-cost budget.

    Returns:
        Whether all cases completed without provider or judge errors.
    """

    os.environ["RAGAS_DO_NOT_TRACK"] = "true"
    from support_desk.infrastructure.ragas_judge import FaithfulnessJudge

    budget = EvaluationBudget(
        limit, len(cases) * (MAX_MODEL_TURNS + JUDGE_CALLS_PER_ANSWER)
    )
    completed = 0
    errors = 0
    async with AsyncClient(
        timeout=Timeout(40),
        trust_env=False,
        event_hooks={"request": [budget.reserve], "response": [budget.observe]},
    ) as http_client:
        async with AsyncOpenAI(
            base_url="https://api.openai.com/v1",
            max_retries=0,
            timeout=40,
            http_client=http_client,
        ) as client:
            generator = AgentsAnswerGenerator(client, GPT_54_MINI_SNAPSHOT)
            judge = FaithfulnessJudge(client)
            for case in cases:
                before = len(budget.costs)
                result = await _evaluate_paid_case(case, generator, judge)
                _emit({**result, **_usage(budget.costs[before:])})
                completed += 1
                errors += int("error_type" in result)
                if budget.blocked:
                    break

    complete = completed == len(cases) and errors == 0 and not budget.blocked
    _emit(
        {
            "event": "run_finished",
            "complete": complete,
            "cases": completed,
            "errors": errors,
            "preflight_blocked": budget.blocked,
            "reserved_estimate_usd": budget.reserved,
            **_usage(budget.costs),
        }
    )
    return complete


async def _evaluate_paid_case(
    case: EvaluationCase, generator: AgentsAnswerGenerator, judge: "FaithfulnessJudge"
) -> JsonRecord:
    """Record structural checks and judge answered drafts.

    Args:
        case:
            Authored expectation.
        generator:
            Production Boardlight generator.
        judge:
            RAGAS judge for claims in answered drafts.

    Returns:
        Case evidence or a safe failure category.
    """

    started = monotonic()
    try:
        async with asyncio.timeout(CASE_TIMEOUT):
            diagnostics = await generator.generate_with_diagnostics(case.question)
    except ValidationError:
        return {
            "event": "case_result",
            "case_id": case.case_id,
            "checks": {"schema": False},
            "error_type": "ValidationError",
            "generation_seconds": round(monotonic() - started, 3),
        }
    except Exception as error:
        return {
            "event": "case_result",
            "case_id": case.case_id,
            "error_type": type(error).__name__,
            "generation_seconds": round(monotonic() - started, 3),
        }

    draft = diagnostics.draft
    result = _case_result(case, draft, diagnostics.source_ids, diagnostics.lookup_calls)
    result["generation_seconds"] = round(monotonic() - started, 3)
    if draft.status == "answered":
        started = monotonic()
        try:
            async with asyncio.timeout(CASE_TIMEOUT):
                result["faithfulness"] = await judge.score(case.question, draft)
        except Exception as error:
            result["error_type"] = type(error).__name__
        result["judge_seconds"] = round(monotonic() - started, 3)
    return result


def _case_result(
    case: EvaluationCase,
    draft: AnswerDraft,
    returned_sources: tuple[SourceId, ...] | frozenset[SourceId],
    lookup_calls: int,
) -> JsonRecord:
    """Compare a validated draft and observed tool use with authored expectations.

    Args:
        case:
            Authored expectation.
        draft:
            Validated output.
        returned_sources:
            Source identifiers read by the generator or fixture lookup.
        lookup_calls:
            Number of accepted calls to the bounded reference tool.

    Returns:
        Draft and individual structural checks for review.
    """

    cited = {item.source_id for item in draft.evidence}
    return {
        "event": "case_result",
        "case_id": case.case_id,
        "category": case.category,
        "expected_status": case.expected_status,
        "expected_sources": case.expected_sources,
        "draft": draft.model_dump(mode="json"),
        "returned_sources": sorted(returned_sources),
        "lookup_calls": lookup_calls,
        "checks": {
            "schema": True,
            "status": draft.status == case.expected_status,
            "expected_citations": cited == set(case.expected_sources),
            "tool": (
                1 <= lookup_calls <= MAX_LOOKUP_CALLS
                and bool(returned_sources)
                and cited.issubset(returned_sources)
            ),
        },
        "faithfulness": None,
    }


def _usage(costs: list[Decimal | None]) -> JsonRecord:
    """Summarize provider calls and known cost.

    Args:
        costs:
            Per-call estimates or unknown costs.

    Returns:
        Submitted call count, missing usage count, and observed cost subtotal.
    """

    known = [cost for cost in costs if cost is not None]
    return {
        "provider_calls": len(costs),
        "unknown_usage_calls": len(costs) - len(known),
        "observed_estimated_cost_usd": sum(known, Decimal()),
    }


def _emit(record: JsonRecord) -> None:
    """Flush one sanitized evaluation record.

    Args:
        record:
            Run or case evidence containing authored or generated evaluation data.
    """

    print(json.dumps(record, sort_keys=True, default=str), flush=True)


if __name__ == "__main__":
    main()
