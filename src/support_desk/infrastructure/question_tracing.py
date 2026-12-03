"""Trace the question endpoint with static request metadata."""

from opentelemetry.trace import StatusCode, Tracer
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from support_desk.infrastructure.telemetry import trace_operation


class QuestionTracingMiddleware:
    """Correlate question requests with downstream agent and tool work."""

    def __init__(self, app: ASGIApp, tracer: Tracer) -> None:
        """Store the downstream application and its tracer.

        Args:
            app:
                Downstream ASGI application.
            tracer:
                Application-owned tracer.
        """

        self._app = app
        self._tracer = tracer

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Trace the question route and record its response status.

        Args:
            scope:
                ASGI request or lifespan scope.
            receive:
                ASGI input channel.
            send:
                ASGI output channel.
        """

        if (
            scope["type"] != "http"
            or scope["method"] != "POST"
            or scope["path"] != "/questions"
        ):
            await self._app(scope, receive, send)
            return

        with trace_operation(
            self._tracer, "POST /questions", "CHAIN", "request_failed", request=True
        ) as span:

            async def send_with_status(message: Message) -> None:
                """Record the HTTP response status and forward the message.

                Args:
                    message:
                        ASGI output message.
                """

                if message["type"] == "http.response.start":
                    status: int = message["status"]
                    span.set_attribute("http.response.status_code", status)
                    if status >= 400:
                        span.set_status(StatusCode.ERROR)
                await send(message)

            await self._app(scope, receive, send_with_status)
