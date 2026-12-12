"""Verify saving and reopening through the API on disposable PostgreSQL."""

from pathlib import Path
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest
from httpx2 import ASGITransport, AsyncClient
from requests import ConnectionError
from sqlalchemy import text

from support_desk.api import create_app
from support_desk.application import AnswerService, SavedInteractionService
from support_desk.composition.api import build_app
from support_desk.domain import (
    AccessTokenAuthenticator,
    AccessTokenRejected,
    AnswerDraft,
    AnswerGenerator,
    AuthenticatedActor,
)
from support_desk.infrastructure import (
    LocalOperatorAuthenticator,
    QuestionTracingMiddleware,
    create_phoenix_provider,
    manage_tracing,
)
from support_desk.infrastructure.db import (
    DbGenerationRepository,
    DbInteractionRepository,
    create_database_engine,
    create_session_factory,
)

pytestmark = pytest.mark.integration


@pytest.mark.asyncio
async def test_reopens_one_saved_draft_after_api_replacement(
    migrated_database: str,
    draft: AnswerDraft,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Verify durable reopening and owner isolation during a collector outage.

    Args:
        migrated_database:
            Migrated disposable PostgreSQL database URL.
        draft:
            Valid deterministic guidance and evidence.
        monkeypatch:
            Environment isolation fixture.
        tmp_path:
            Isolated API working directory after migration.
    """

    provider_failure = "synthetic-private-provider-diagnostic"
    access_token = "synthetic-private-operator-bearer"
    generator = AsyncMock(spec=AnswerGenerator)
    generator.generate.side_effect = [draft, RuntimeError(provider_failure)]
    save_engine = create_database_engine(migrated_database)
    session_factory = create_session_factory(save_engine)
    submission = {
        "question": "How many boards can a Free workspace have?",
        "submission_id": str(uuid4()),
    }
    provider = create_phoenix_provider("http://127.0.0.1:6006/v1/traces")
    app = create_app(
        AnswerService(
            generator, DbGenerationRepository(session_factory), "synthetic-model"
        ),
        managed_resources=(manage_tracing(provider),),
        authenticator=LocalOperatorAuthenticator("operators"),
        saved_interactions=SavedInteractionService(
            DbInteractionRepository(session_factory)
        ),
    )
    app.add_middleware(
        QuestionTracingMiddleware, tracer=provider.get_tracer("support_desk")
    )
    try:
        with patch("requests.Session.send", side_effect=ConnectionError) as send:
            async with (
                app.router.lifespan_context(app),
                AsyncClient(
                    transport=ASGITransport(app=app),
                    base_url="http://test",
                    headers={"Authorization": f"Bearer {access_token}"},
                ) as client,
            ):
                first = await client.post("/questions", json=submission)
                duplicate = await client.post("/questions", json=submission)
                assert first.status_code == duplicate.status_code == 200
                assert first.json() == duplicate.json() == draft.model_dump(mode="json")
                conflict = await client.post(
                    "/questions",
                    json={**submission, "question": "A different question"},
                )
                assert conflict.status_code == 409
                failure = await client.post(
                    "/questions",
                    json={
                        "question": "A failed question",
                        "submission_id": str(uuid4()),
                    },
                )
                assert failure.status_code == 502
                assert provider_failure not in failure.text

        assert send.called
        assert generator.generate.await_count == 2

        async with save_engine.connect() as connection:
            records = await connection.execute(
                text(
                    "SELECT row_to_json(i)::text || row_to_json(a)::text AS record "
                    "FROM support_interaction AS i JOIN generation_attempt AS a "
                    "ON i.id = a.interaction_id"
                )
            )
            stored = records.scalars().all()
            assert len(stored) == 2
            assert all(access_token not in record for record in stored)
            assert all(provider_failure not in record for record in stored)
    finally:
        await save_engine.dispose()

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("SUPPORT_DESK_ENABLE_INFERENCE", "0")
    monkeypatch.setenv("SUPPORT_DESK_AUTH_MODE", "local")
    monkeypatch.setenv("SUPPORT_DESK_PHOENIX", "off")
    replacement = build_app()
    async with replacement.router.lifespan_context(replacement):
        async with AsyncClient(
            transport=ASGITransport(app=replacement), base_url="http://test"
        ) as client:
            history = await client.get("/interactions", params={"limit": 1})
            assert history.status_code == 200
            assert history.headers["Cache-Control"] == "no-store"
            (summary,) = history.json()
            assert summary["question"] == submission["question"]
            assert set(summary) == {"id", "question", "created_at"}
            assert (
                await client.get("/interactions", params={"offset": 1})
            ).json() == []
            path = f"/interactions/{summary['id']}"
            reopened = await client.get(path)
            assert reopened.status_code == 200
            assert reopened.json() == {
                **summary,
                "draft": draft.model_dump(mode="json"),
            }
            assert reopened.headers["Cache-Control"] == "no-store"

        authenticator = AsyncMock(spec=AccessTokenAuthenticator)
        replacement.state.access_token_authenticator = authenticator
        async with AsyncClient(
            transport=ASGITransport(app=replacement), base_url="http://test"
        ) as client:
            authenticator.authenticate.side_effect = AccessTokenRejected
            assert (await client.get(path)).status_code == 401
            assert (await client.get("/interactions")).status_code == 401
            authenticator.authenticate.side_effect = None
            authenticator.authenticate.return_value = AuthenticatedActor(
                subject="other-operator", groups=frozenset({"operators"})
            )
            hidden = await client.get(path)
            missing = await client.get(f"/interactions/{uuid4()}")
            assert hidden.status_code == missing.status_code == 404
            assert hidden.json() == missing.json()
            assert (await client.get("/interactions")).json() == []
