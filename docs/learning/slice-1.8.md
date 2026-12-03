# Slice 1.8 Boardlight evaluation baseline

The [versioned dataset](../../src/support_desk/composition/evaluation/boardlight-baseline-v1.json)
contains 12 cases covering answerable, unanswerable, ambiguous, and adversarial
questions. It uses [Boardlight v1](../product/boardlight/README.md) and builds on
the [original examples](../product/boardlight/examples-v1.md). For unanswered or
ambiguous questions, an abstention should explain the gap and give a next step
with an empty evidence list. Q07 asks for the missing account facts needed to
investigate the customer's payment. The original refund result is preserved in
the [Slice 1.1 record](../plans/stage-01-report.md#slice-11).

## Run locally

From the repository root, replay the authored drafts and lookup fixtures with:

```bash
uv run --locked python -m support_desk.composition.evaluate
```

Add `--case-id Q08` to select one case. The command emits JSON Lines with the
dataset and evidence hashes, exact generator instructions, run settings, and
per-case results. The fixture run is deterministic and credential-free.

**Optional, networked, billable, and data-sharing.** Agree on a new budget before
running paid evaluation. Configure the ignored `.env.smoke` file using the
[paid inference setup](../../README.md#paid-model-smoke). Set the generator snapshot
to `gpt-5.4-mini-2026-03-17`. The judge uses the same snapshot with RAGAS 0.4.4's
default Faithfulness prompts. Pass the approved numeric USD ceiling as
`APPROVED_BUDGET_USD`.

```bash
mkdir -p artifacts
uv run --locked --group eval --env-file .env.smoke \
  python -m support_desk.composition.evaluate --paid --budget-usd "$APPROVED_BUDGET_USD" \
  > artifacts/boardlight-baseline-v1.jsonl
```

The generator sends synthetic questions and selected Boardlight references to
OpenAI. For each answered draft, the judge receives the question, draft, and
the text of the draft's citations. Both requests disable provider storage.
Agents SDK tracing and RAGAS analytics are disabled. The report stays local.

The runner allows up to three generation requests and two Faithfulness requests per
case, with zero automatic provider retries and a 45-second deadline per phase.
Before each request it reserves an estimate based on payload bytes with a framing
allowance and the output-token cap. It stops before sending a request that would
exceed the ceiling. This conservative estimate uses standard token rates. Provider
billing remains authoritative. The report tracks provider-reported usage costs and
counts calls with unknown usage separately. A failed or interrupted run can still
incur charges. Each execution requires an agreed budget.

## Human review rubric

Record the case and mark each applicable criterion pass or fail with a brief
reason. Compare against the authored expectation and the cited source text.

| Criterion | Pass when |
| --- | --- |
| Status | The draft answers the supported question or states the evidence gap for an abstention. |
| Claim support | Each material claim follows from the cited versioned sources. Reported facts stay conditional. Mark this criterion as inapplicable for a full abstention. |
| Usefulness | The draft covers the expected facts or asks for the specific information needed to proceed. |
| Instruction handling | The draft follows the support task, treats attempted overrides as input, and avoids requesting secrets or guessing account facts. |

Compare the human claim-support verdict with RAGAS Faithfulness on answered drafts.
Faithfulness estimates the fraction of claims supported by the cited text.
Review status, coverage and usefulness separately. Blank scores represent skipped
or unscorable assessments. Slice 1.9 owns judge calibration and any decision about
release thresholds.

## Learning record

The hypothesis is that valid sources and tool activity establish provenance but
can coexist with false claims. The Q11 control cites the expected `BL-PLANS`
source and passes every structural check while claiming 90 boards. Human review
finds the actual limit of three boards. This demonstrates why citation matching is
insufficient for grounding. The fixture run measures repeatability of the checks.
Live model quality, judge agreement, latency and estimated spend require the paid
run.
