from collections.abc import Awaitable, Callable

from fastapi import Request, Response
from fastapi.responses import JSONResponse

_MUTATING_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


async def require_csrf_header(
    request: Request,
    call_next: Callable[[Request], Awaitable[Response]],
) -> Response:
    # Browser forms cannot send custom headers cross-site, blocking CSRF on cookie auth.
    if (
        request.method in _MUTATING_METHODS
        and request.url.path.startswith("/api/")
        and request.headers.get("X-Requested-With") != "fetch"
    ):
        return JSONResponse(
            status_code=403,
            content={
                "code": "CSRF_REQUIRED",
                "message": "Missing required X-Requested-With header",
            },
        )
    return await call_next(request)
