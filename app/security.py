import os

from starlette.requests import Request
from starlette.responses import Response

from .csv_import import MAX_CSV_BYTES

MAX_MULTIPART_BYTES = MAX_CSV_BYTES + 64 * 1024
WRITE_LIMITS = {
    "/trades/import": MAX_MULTIPART_BYTES,
    "/trades/new": 8192,
    "/trades/demo": 8192,
    "/coach": 8192,
    "/api/coach": 8192,
    "/api/trades": 8192,
}
CONTENT_SECURITY_POLICY = (
    "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; "
    "connect-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
)


def validate_write(request: Request) -> tuple[int, str] | None:
    if request.method != "POST" or request.url.path not in WRITE_LIMITS:
        return None
    origin = os.environ.get("RENDER_EXTERNAL_URL") or str(request.base_url)
    if request.headers.get("origin") != origin.rstrip("/"):
        return 403, "Submit journal changes from the TradeMind page."

    maximum = WRITE_LIMITS[request.url.path]
    length = request.headers.get("content-length", "")
    if (
        request.headers.get("transfer-encoding")
        or not length.isascii()
        or not length.isdecimal()
        or len(length) > len(str(maximum))
        or int(length) > maximum
    ):
        detail = (
            "Upload a CSV no larger than 5 MiB."
            if request.url.path == "/trades/import"
            else "The request is too large or has no valid length."
        )
        return 413, detail
    return None


def set_security_headers(response: Response, *, https: bool, enforce_csp: bool) -> None:
    if enforce_csp:
        response.headers["Content-Security-Policy"] = CONTENT_SECURITY_POLICY
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "same-origin"
    response.headers["Permissions-Policy"] = "camera=(), geolocation=(), microphone=()"
    if https:
        response.headers["Strict-Transport-Security"] = "max-age=31536000"
