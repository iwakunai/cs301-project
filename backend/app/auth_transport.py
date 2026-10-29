"""Bound authentication request bodies before JSON parsing, including chunked input."""
import asyncio
from starlette.responses import JSONResponse


class AuthBodyLimit:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        protected = scope["type"] == "http" and scope.get("method") not in {"GET", "HEAD", "OPTIONS"} and (scope.get("path", "").startswith("/api/v1/auth/") or scope.get("path", "").endswith("/password-recovery"))
        if not protected:
            return await self.app(scope, receive, send)
        events, size = [], 0
        try:
            async with asyncio.timeout(15):
                while True:
                    event = await receive()
                    if event["type"] == "http.disconnect":
                        return
                    size += len(event.get("body", b""))
                    if size > 4096:
                        return await JSONResponse({"detail": {"code": "AUTH_INPUT_LIMIT", "message": "Authentication input is too large."}}, status_code=413)(scope, receive, send)
                    events.append(event)
                    if not event.get("more_body", False):
                        break
        except TimeoutError:
            return await JSONResponse({"detail": {"code": "AUTH_INPUT_TIMEOUT", "message": "Authentication input timed out."}}, status_code=408)(scope, receive, send)

        async def replay():
            return events.pop(0) if events else await receive()
        await self.app(scope, replay, send)
