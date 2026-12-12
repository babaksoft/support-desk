"""Render the operator question journey in Streamlit."""

from collections import Counter
from uuid import uuid4

import streamlit as st

from support_desk.domain import AnswerDraft, SavedInteractionSummary
from support_desk.ui.client import (
    ApiClientFailure,
    ApiUnavailable,
    InteractionApi,
    InvalidApiResponse,
    QuestionApi,
)

_HISTORY_PAGE_SIZE = 20


def render_app(
    question_api: QuestionApi,
    interaction_api: InteractionApi,
    operator_email: str | None = None,
) -> None:
    """Render the question form and saved drafts.

    Args:
        question_api:
            API for generating drafts.
        interaction_api:
            API for browsing and reopening saved drafts.
        operator_email:
            Authenticated operator email shown for session awareness.
    """

    st.set_page_config(page_title="Support Desk", page_icon="💬")
    st.title("Support Desk")
    st.caption("Draft Boardlight product guidance from authored evidence.")
    if operator_email is not None:
        st.sidebar.caption(f"Signed in as {operator_email}")
        if st.sidebar.button("Sign out"):
            st.logout()

    view = st.radio(
        "Operator workspace",
        ("Draft a reply", "Saved drafts"),
        horizontal=True,
        label_visibility="collapsed",
    )
    if view == "Saved drafts":
        _render_saved_drafts(interaction_api)
    else:
        _render_question_form(question_api)


def _render_question_form(client: QuestionApi) -> None:
    """Generate an automatically saved draft for an operator question.

    Args:
        client:
            Typed question API client.
    """

    with st.form("question-form"):
        question = st.text_area(
            "Product question",
            max_chars=2048,
            placeholder="How many boards can a Free workspace have?",
        )
        submitted = st.form_submit_button("Generate draft", type="primary")

    if not submitted:
        return
    question = question.strip()
    if not question:
        st.warning("Enter a product question before generating a draft.")
        return

    if st.session_state.get("submitted_question") != question:
        st.session_state.submitted_question = question
        st.session_state.submission_id = uuid4()

    try:
        with st.spinner("Generating an evidence-based draft…"):
            draft = client.ask(question, st.session_state.submission_id)
    except ApiClientFailure as exc:
        if exc.code in {
            "generation_failed",
            "generation_timed_out",
            "submission_conflict",
        }:
            st.session_state.pop("submitted_question", None)
        st.error(exc.message)
        return
    except (ApiUnavailable, InvalidApiResponse) as exc:
        _render_api_error(exc)
        return

    st.success("Draft saved.")
    _render_draft(draft)


def _render_saved_drafts(client: InteractionApi) -> None:
    """Browse pages of saved questions and reopen a selected draft.

    Args:
        client:
            Typed interaction API client.
    """

    offset: int = st.session_state.get("saved_offset", 0)
    try:
        summaries = client.list_saved(_HISTORY_PAGE_SIZE + 1, offset)
        selected = _choose_saved_question(summaries, offset)
        if selected is not None:
            saved = client.get_saved(selected.id)
            st.subheader("Product question")
            st.text(saved.question)
            _render_draft(saved.draft)
    except (ApiClientFailure, ApiUnavailable, InvalidApiResponse) as exc:
        _render_api_error(exc)


def _choose_saved_question(
    summaries: list[SavedInteractionSummary], offset: int
) -> SavedInteractionSummary | None:
    """Render one page of saved questions and its navigation.

    Args:
        summaries:
            Current page plus one extra record when another page exists.
        offset:
            Number of records skipped before this page.

    Returns:
        Selected saved question summary.
    """

    if offset and st.button("Previous page"):
        st.session_state.saved_offset = offset - _HISTORY_PAGE_SIZE
        st.rerun()
    if len(summaries) > _HISTORY_PAGE_SIZE and st.button("Next page"):
        st.session_state.saved_offset = offset + _HISTORY_PAGE_SIZE
        st.rerun()
    if not summaries:
        st.info("No saved drafts on this page." if offset else "No saved drafts yet.")
        return None

    page = summaries[:_HISTORY_PAGE_SIZE]
    labels = {summary.id: _saved_question_label(summary) for summary in page}
    counts = Counter(labels.values())
    for position, summary in enumerate(page, start=1):
        label = labels[summary.id]
        if counts[label] > 1:
            labels[summary.id] = f"{label} · result {position + offset}"

    return st.selectbox(
        "Choose a saved question",
        page,
        index=None,
        format_func=lambda summary: labels[summary.id],
    )


def _saved_question_label(summary: SavedInteractionSummary) -> str:
    """Build a compact label for one saved question.

    Args:
        summary:
            Saved question summary shown as an option.

    Returns:
        Question preview and acceptance time.
    """

    question = " ".join(summary.question.split())
    preview = question[:96] + "…" if len(question) > 96 else question
    return f"{preview} · {summary.created_at:%Y-%m-%d %H:%M:%S %Z}"


def _render_api_error(
    error: ApiClientFailure | ApiUnavailable | InvalidApiResponse,
) -> None:
    """Display a safe API failure.

    Args:
        error:
            Typed client failure.
    """

    if isinstance(error, ApiClientFailure):
        st.error(error.message)
    elif isinstance(error, ApiUnavailable):
        st.error("The Support Desk API is unavailable. Check it and try again.")
    else:
        st.error("The Support Desk API returned an unexpected response.")


def _render_draft(draft: AnswerDraft) -> None:
    """Display an answer draft and its source identities.

    Args:
        draft:
            Valid unreviewed answer draft.
    """

    st.warning("Unreviewed draft — verify the guidance before using it.")
    st.subheader("Draft")
    if draft.status == "insufficient_evidence":
        st.info(draft.answer)
        return

    st.write(draft.answer)
    st.subheader("Evidence")
    for evidence in draft.evidence:
        st.markdown(f"- `{evidence.source_id.value}` · version `{evidence.version}`")
