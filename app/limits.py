from starlette.responses import JSONResponse
from .domain import LIMIT


class BodyLimit:
    """Bound both streamed and length-delimited bodies before the request parser runs."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] not in ("POST", "PUT", "PATCH"):
            return await self.app(scope, receive, send)
        chunks = []
        size = 0
        while True:
            msg = await receive()
            if msg["type"] == "http.disconnect":
                return
            body = msg.get("body", b"")
            size += len(body)
            if size > LIMIT + 100000:
                return await JSONResponse({"detail": "Request is too large."}, 413)(
                    scope, receive, send
                )
            chunks.append(body)
            if not msg.get("more_body", False):
                break
        finished = False

        async def replay():
            nonlocal finished
            if finished:
                return await receive()
            finished = True
            return {
                "type": "http.request",
                "body": b"".join(chunks),
                "more_body": False,
            }

        return await self.app(scope, replay, send)
