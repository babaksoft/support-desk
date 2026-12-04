"""Score paid evaluation drafts with RAGAS Faithfulness and OpenAI Responses."""

from math import isfinite
from typing import TypeVar

from openai import AsyncOpenAI
from pydantic import BaseModel
from ragas.llms.base import InstructorBaseRagasLLM
from ragas.metrics.collections import Faithfulness

from support_desk.domain import AnswerDraft
from support_desk.infrastructure.evaluation import JUDGE_OUTPUT_TOKENS
from support_desk.infrastructure.model_pricing import GPT_54_MINI_SNAPSHOT
from support_desk.infrastructure.references import read_reference

JudgeOutput = TypeVar("JudgeOutput", bound=BaseModel)


class FaithfulnessJudge:
    """Score the claims in an answered draft against its cited Boardlight sources."""

    def __init__(self, client: AsyncOpenAI) -> None:
        """Configure the pinned RAGAS metric and provider snapshot.

        Args:
            client:
                Budgeted OpenAI client shared with the generator.
        """

        self._metric = Faithfulness(llm=_FaithfulnessResponses(client))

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


class _FaithfulnessResponses(InstructorBaseRagasLLM):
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
