"""Export explicitly instrumented Support Desk spans to local Phoenix."""

import asyncio
from collections.abc import AsyncGenerator, Generator
from contextlib import asynccontextmanager, contextmanager

from opentelemetry import context
from opentelemetry.exporter.otlp.proto.http import Compression
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.sdk.trace.sampling import ALWAYS_ON
from opentelemetry.trace import Span, SpanKind, StatusCode, Tracer
from requests import PreparedRequest, Request, Session


def create_phoenix_provider(endpoint: str) -> TracerProvider:
    """Configure bounded background delivery to the local Phoenix collector.

    Args:
        endpoint:
            Explicit local OTLP HTTP traces URL.

    Returns:
        Application-owned tracer provider.
    """

    session = _LocalTraceSession()
    session.trust_env = False
    session.max_redirects = 0
    exporter = OTLPSpanExporter(
        endpoint=endpoint,
        compression=Compression.NoCompression,
        timeout=1,
        session=session,
    )
    provider = TracerProvider(
        resource=Resource(
            {
                "service.name": "support-desk",
                "openinference.project.name": "support-desk",
            }
        ),
        sampler=ALWAYS_ON,
        shutdown_on_exit=False,
    )
    provider.add_span_processor(
        BatchSpanProcessor(
            exporter,
            max_queue_size=256,
            max_export_batch_size=64,
            schedule_delay_millis=1000,
        )
    )
    return provider


@asynccontextmanager
async def manage_tracing(provider: TracerProvider) -> AsyncGenerator[None]:
    """Drain the trace queue on application shutdown.

    Args:
        provider:
            Application-owned tracer provider.

    Yields:
        Control for the application lifetime.
    """

    try:
        yield
    finally:
        await asyncio.to_thread(provider.shutdown)


@contextmanager
def trace_operation(
    tracer: Tracer,
    name: str,
    span_kind: str,
    error_type: str,
    *,
    request: bool = False,
) -> Generator[Span]:
    """Trace an operation with a static span name and failure category.

    Args:
        tracer:
            Application-owned tracer.
        name:
            Static operation name.
        span_kind:
            OpenInference span kind.
        error_type:
            Static category for an exception escaping this operation.
        request:
            Whether the operation starts a new server-side trace.

    Yields:
        Current span for allowlisted outcome attributes.
    """

    with tracer.start_as_current_span(
        name,
        context=context.Context() if request else None,
        kind=SpanKind.SERVER if request else SpanKind.INTERNAL,
        attributes={"openinference.span.kind": span_kind},
        record_exception=False,
        set_status_on_exception=False,
    ) as span:
        try:
            yield span
        except asyncio.CancelledError:
            span.set_attribute("error.type", "cancelled")
            span.set_status(StatusCode.ERROR)
            raise
        except Exception:
            span.set_attribute("error.type", error_type)
            span.set_status(StatusCode.ERROR)
            raise


class _LocalTraceSession(Session):
    """Keep local OTLP transport headers independent of exporter environment settings."""

    def prepare_request(self, request: Request) -> PreparedRequest:
        """Prepare a Phoenix request with the local transport's content type.

        Args:
            request:
                Outbound OTLP request assembled by the exporter.

        Returns:
            HTTP request with application-selected transport headers.
        """

        request.headers = {"Content-Type": "application/x-protobuf"}
        return super().prepare_request(request)
