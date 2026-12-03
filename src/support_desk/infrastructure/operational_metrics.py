"""Collect bounded operational metrics for a local Prometheus scraper."""

import asyncio
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from time import perf_counter
from typing import Literal

from prometheus_client import CollectorRegistry, Counter, Histogram, start_http_server
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from support_desk.infrastructure.model_pricing import (
    GPT_54_MINI_SNAPSHOT,
    estimate_gpt_54_mini_cost,
)

METRICS_PORT = 9464


class OperationalMetrics:
    """Own the counters and latency histogram for one API process.

    Attributes:
        registry:
            Isolated Prometheus collector registry.
    """

    def __init__(self) -> None:
        """Register application metrics in a process-local registry."""

        self.registry = CollectorRegistry()
        self._requests = Counter(
            "support_desk_http_requests_total",
            "HTTP requests that reach the application, by route template and status.",
            ("route", "status"),
            registry=self.registry,
        )
        self._latency = Histogram(
            "support_desk_http_request_duration_seconds",
            "Time spent serving an HTTP request, by route template.",
            ("route",),
            buckets=(0.005, 0.025, 0.1, 0.5, 1, 2.5, 5, 10, 20, 40, 45, 50, 60),
            registry=self.registry,
        )
        self._tool_failures = Counter(
            "support_desk_tool_failures_total",
            "Exceptions raised by the SDK reference lookup invocation.",
            registry=self.registry,
        )
        self._model_runs = Counter(
            "support_desk_model_runs_total",
            "Generation runs by availability of provider token diagnostics.",
            ("usage",),
            registry=self.registry,
        )
        self._model_runs.labels("observed")
        self._model_runs.labels("unknown")
        self._model_calls = Counter(
            "support_desk_observed_model_calls_total",
            "Provider calls reported in completed runs with usage diagnostics.",
            registry=self.registry,
        )
        self._tokens = Counter(
            "support_desk_observed_model_tokens_total",
            "Provider tokens from observed runs, by disjoint token types.",
            ("type",),
            registry=self.registry,
        )
        self._estimated_cost = Counter(
            "support_desk_estimated_model_cost_usd_total",
            "Estimated token cost in US dollars for observed runs at the pinned rate.",
            ("model",),
            registry=self.registry,
        )

    @asynccontextmanager
    async def serve(
        self, bind_address: str, port: int = METRICS_PORT
    ) -> AsyncGenerator[int]:
        """Serve the registry independently of the application request listener.

        Args:
            bind_address:
                Address on the trusted metrics network.
            port:
                Listener port. Zero selects an available port for verification.

        Yields:
            Bound scrape port.
        """

        server, thread = start_http_server(
            port, addr=bind_address, registry=self.registry
        )
        try:
            yield server.server_port
        finally:
            await asyncio.to_thread(server.shutdown)
            server.server_close()
            await asyncio.to_thread(thread.join)

    def record_request(self, route: str, status: str, elapsed: float) -> None:
        """Record one HTTP outcome and its elapsed time.

        Args:
            route:
                Declared route template or fixed unmatched label.
            status:
                HTTP status code or fixed aborted label.
            elapsed:
                Elapsed time in seconds.
        """

        self._requests.labels(route, status).inc()
        self._latency.labels(route).observe(elapsed)

    def record_tool_failure(self) -> None:
        """Increment the reference lookup failure counter."""

        self._tool_failures.inc()

    def record_model_run(self, usage: Literal["observed", "unknown"]) -> None:
        """Count a generation run by availability of usage diagnostics.

        Args:
            usage:
                Fixed availability label for the run.
        """

        self._model_runs.labels(usage).inc()

    def record_model_usage(
        self,
        model: str,
        calls: int,
        input_tokens: int,
        cached_input_tokens: int,
        output_tokens: int,
    ) -> None:
        """Add provider-reported usage and estimate cost for the priced snapshot.

        Args:
            model:
                Configured provider model identifier.
            calls:
                Provider calls reported by the SDK.
            input_tokens:
                Total provider-reported input tokens.
            cached_input_tokens:
                Cached tokens included in the input total.
            output_tokens:
                Total provider-reported output tokens.
        """

        self.record_model_run("observed")
        self._model_calls.inc(calls)
        self._tokens.labels("uncached_input").inc(
            max(input_tokens - cached_input_tokens, 0)
        )
        self._tokens.labels("cached_input").inc(cached_input_tokens)
        self._tokens.labels("output").inc(output_tokens)
        if model == GPT_54_MINI_SNAPSHOT:
            cost = estimate_gpt_54_mini_cost(
                input_tokens, cached_input_tokens, output_tokens
            )
            self._estimated_cost.labels(GPT_54_MINI_SNAPSHOT).inc(float(cost))


class RequestMetricsMiddleware:
    """Instrument ASGI requests using bounded routing and status metadata."""

    def __init__(self, app: ASGIApp, metrics: OperationalMetrics) -> None:
        """Wrap an ASGI application with request instrumentation.

        Args:
            app:
                Downstream ASGI application.
            metrics:
                Process-local operational metrics.
        """

        self._app = app
        self._metrics = metrics

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Record HTTP results after downstream routing and handling.

        Args:
            scope:
                Connection metadata.
            receive:
                Incoming ASGI messages.
            send:
                Outgoing ASGI messages.
        """

        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return

        started = perf_counter()
        status = "aborted"

        async def send_with_status(message: Message) -> None:
            """Capture the HTTP status and forward the response message.

            Args:
                message:
                    Outgoing ASGI message.
            """

            nonlocal status
            if message["type"] == "http.response.start":
                status = str(message["status"])
            await send(message)

        try:
            await self._app(scope, receive, send_with_status)
        except Exception:
            if status == "aborted":
                status = "500"
            raise
        finally:
            route = getattr(scope.get("route"), "path_format", "_unmatched")
            self._metrics.record_request(route, status, perf_counter() - started)
