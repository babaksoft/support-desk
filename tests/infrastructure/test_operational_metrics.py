"""Verify HTTP metric labels and optional scrape configuration."""

import pytest
from fastapi.testclient import TestClient
from prometheus_client import generate_latest

from support_desk.api import create_app
from support_desk.composition.api import build_app
from support_desk.infrastructure import OperationalMetrics, RequestMetricsMiddleware


def test_http_labels_use_route_templates_and_fixed_fallback() -> None:
    """Bound labels for parameterized routes and requests rejected before routing."""

    metrics = OperationalMetrics()
    app = create_app()
    app.add_middleware(RequestMetricsMiddleware, metrics=metrics)
    with TestClient(app) as client:
        for path in ("/interactions/private-id", "/interactions/other-private-id"):
            assert client.get(path).status_code == 503
        assert client.get("/synthetic-private-path").status_code == 404
        assert client.post("/questions", content=b"a" * 17_000).status_code == 413
        assert client.get("/health/live").status_code == 200

    registry = metrics.registry
    assert (
        registry.get_sample_value(
            "support_desk_http_requests_total",
            {"route": "/interactions/{interaction_id}", "status": "503"},
        )
        == 2
    )
    assert (
        registry.get_sample_value(
            "support_desk_http_request_duration_seconds_count",
            {"route": "/interactions/{interaction_id}"},
        )
        == 2
    )
    for status in ("404", "413"):
        assert (
            registry.get_sample_value(
                "support_desk_http_requests_total",
                {"route": "_unmatched", "status": status},
            )
            == 1
        )
    assert b"private" not in generate_latest(registry)


@pytest.mark.usefixtures("settings_directory")
def test_refuses_local_metrics_for_cognito(monkeypatch: pytest.MonkeyPatch) -> None:
    """Require local authentication before enabling the Compose scrape listener.

    Args:
        monkeypatch:
            Environment isolation fixture.
    """

    monkeypatch.setenv("SUPPORT_DESK_AUTH_MODE", "cognito")
    monkeypatch.setenv(
        "SUPPORT_DESK_COGNITO_ISSUER",
        "https://cognito-idp.us-east-1.amazonaws.com/us-east-1_pool",
    )
    monkeypatch.setenv("SUPPORT_DESK_COGNITO_CLIENT_ID", "synthetic-client")
    monkeypatch.setenv("SUPPORT_DESK_PHOENIX", "off")
    monkeypatch.setenv("SUPPORT_DESK_ENABLE_INFERENCE", "0")
    monkeypatch.setenv("SUPPORT_DESK_METRICS", "compose")

    with pytest.raises(ValueError, match="requires? local authentication"):
        build_app()
