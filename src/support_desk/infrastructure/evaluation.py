"""Bound the paid evaluation's provider requests and capture observed usage."""

import json
from decimal import Decimal
from importlib import import_module
from math import isfinite
from os import environ
from typing import TypeVar

from httpx2 import Request, Response
from openai import AsyncOpenAI
from pydantic import BaseModel

from support_desk.domain import AnswerDraft

# Evaluation uses the same standard pricing snapshot for generation and judging.
from support_desk.infrastructure.model_pricing import (
    GPT_54_MINI_SNAPSHOT,
    estimate_gpt_54_mini_cost,
)
from support_desk.infrastructure.references import read_reference

JUDGE_OUTPUT_TOKENS = 2048
JUDGE_CALLS_PER_ANSWER = 2
JudgeOutput = TypeVar("JudgeOutput", bound=BaseModel)


class EvaluationBudget:
    """Track request reservations and observed costs for a serial evaluation.

    Attributes:
        limit:
            Approved estimated-cost ceiling.
        max_calls:
            Maximum submitted provider requests.
        reserved:
            Cumulative preflight estimates for submitted requests.
        costs:
            Observed estimated costs in request order, with unknown entries.
        blocked:
            Whether a request failed preflight.
    """

    def __init__(self, limit: Decimal, max_calls: int) -> None:
        """Initialize the approved limits.

        Args:
            limit:
                Approved estimated-cost ceiling.
            max_calls:
                Maximum submitted provider requests.
        """

        self.limit = limit
        self.max_calls = max_calls
        self.reserved = Decimal()
        self.costs: list[Decimal | None] = []
        self.blocked = False

    async def reserve(self, request: Request) -> None:
        """Check model settings and reserve a conservative request estimate.

        Args:
            request:
                Provider request about to be submitted.

        Raises:
            RuntimeError:
                Settings or preflight limits prevent submission.
        """

        body = json.loads(request.content)
        output_cap = body.get("max_output_tokens", body.get("max_completion_tokens"))
        if (
            body.get("model") != GPT_54_MINI_SNAPSHOT
            or body.get("store") is not False
            or body.get("previous_response_id")
            or body.get("conversation")
            or type(output_cap) is not int
            or not 1 <= output_cap <= JUDGE_OUTPUT_TOKENS
        ):
            self.blocked = True
            raise RuntimeError("The evaluation request settings are out of bounds.")

        # Use serialized bytes as a conservative input proxy plus framing allowance.
        estimate = estimate_gpt_54_mini_cost(len(request.content) + 1024, 0, output_cap)
        if len(self.costs) >= self.max_calls or self.reserved + estimate > self.limit:
            self.blocked = True
            raise RuntimeError("The evaluation request exceeds the approved budget.")

        self.reserved += estimate
        request.extensions["evaluation_call"] = len(self.costs)
        self.costs.append(None)

    async def observe(self, response: Response) -> None:
        """Record reported usage even if the case ultimately fails.

        Args:
            response:
                Provider response to a reserved request.
        """

        if not response.is_success:
            return

        await response.aread()
        try:
            usage = response.json().get("usage") or {}
        except ValueError:
            return

        if "input_tokens" in usage:
            input_tokens = usage["input_tokens"]
            output_tokens = usage.get("output_tokens")
            details = usage.get("input_tokens_details") or {}
        else:
            input_tokens = usage.get("prompt_tokens")
            output_tokens = usage.get("completion_tokens")
            details = usage.get("prompt_tokens_details") or {}

        cached = details.get("cached_tokens", 0)
        if isinstance(input_tokens, int) and isinstance(output_tokens, int):
            self.costs[response.request.extensions["evaluation_call"]] = (
                estimate_gpt_54_mini_cost(input_tokens, cached, output_tokens)
            )


class FaithfulnessJudge:
    """Score the claims in an answered draft against its cited Boardlight sources."""

    def __init__(self, client: AsyncOpenAI) -> None:
        """Configure the pinned RAGAS metric and provider snapshot.

        Args:
            client:
                Budgeted OpenAI client shared with the generator.
        """

        environ["RAGAS_DO_NOT_TRACK"] = "true"
        faithfulness = import_module("ragas.metrics.collections").Faithfulness
        instructor_base = import_module("ragas.llms.base").InstructorBaseRagasLLM
        instructor_base.register(_FaithfulnessResponses)

        self._metric = faithfulness(llm=_FaithfulnessResponses(client))

    async def score(self, question: str, draft: AnswerDraft) -> float | None:
        """Assess whether the cited context supports the draft's claims.

        Args:
            question:
                Authored evaluation question.
            draft:
                Answered draft with validated citations.

        Returns:
            Faithfulness score, or None when RAGAS found no scorable claims.
        """

        result = await self._metric.ascore(
            user_input=question,
            response=draft.answer,
            retrieved_contexts=[
                read_reference(item.source_id) for item in draft.evidence
            ],
        )
        score = float(result.value)
        return score if isfinite(score) else None


class _FaithfulnessResponses:
    """Send RAGAS prompts through OpenAI Responses with structured output."""

    def __init__(self, client: AsyncOpenAI) -> None:
        """Store the budgeted provider client.

        Args:
            client:
                OpenAI client shared with the generator.
        """

        self._client = client

    def generate(self, prompt: str, response_model: type[JudgeOutput]) -> JudgeOutput:
        """Reject synchronous calls to the asynchronous judge client.

        Args:
            prompt:
                Rendered RAGAS prompt.
            response_model:
                RAGAS schema for the judge response.

        Raises:
            NotImplementedError:
                The judge requires asynchronous evaluation.
        """

        raise NotImplementedError("Use asynchronous Faithfulness evaluation.")

    async def agenerate(
        self, prompt: str, response_model: type[JudgeOutput]
    ) -> JudgeOutput:
        """Generate one structured response for the Faithfulness metric.

        Args:
            prompt:
                Rendered RAGAS statement extraction or entailment prompt.
            response_model:
                RAGAS schema for the judge response.

        Returns:
            Parsed judge response.

        Raises:
            ValueError:
                OpenAI did not return a complete, parsed judge response.
        """

        response = await self._client.responses.parse(
            model=GPT_54_MINI_SNAPSHOT,
            input=prompt,
            text_format=response_model,
            max_output_tokens=JUDGE_OUTPUT_TOKENS,
            reasoning={"effort": "none"},
            store=False,
        )
        parsed = response.output_parsed
        if response.status != "completed" or parsed is None:
            raise ValueError("The judge did not return a complete structured response.")
        return parsed
