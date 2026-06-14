"""
Centralised API key auth — used by all routers and as Starlette middleware.

Accepts two formats (both work everywhere):
  X-API-Key: vaakya-demo-key-local
  Authorization: Bearer vaakya-demo-key-local
"""
from fastapi import Header, HTTPException, Request
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

from config import settings

_VALID_KEYS: frozenset[str] = frozenset({settings.DEV_API_KEY, settings.SEED_ORG_API_KEY})
_PROTECTED_PREFIXES = ("/apps/", "/orgs/")
_AUTH_ERROR = "Valid API key required — send X-API-Key or Authorization: Bearer <key>"


def _extract_key(x_api_key: str | None, authorization: str | None) -> str | None:
    if x_api_key:
        return x_api_key
    if authorization:
        parts = authorization.split()
        if len(parts) == 2 and parts[0].lower() == "bearer":
            return parts[1]
    return None


async def require_api_key(
    x_api_key: str | None = Header(default=None),
    authorization: str | None = Header(default=None),
) -> None:
    """FastAPI dependency — add to any route that needs API key auth."""
    key = _extract_key(x_api_key, authorization)
    if not key or key not in _VALID_KEYS:
        raise HTTPException(401, _AUTH_ERROR)


class ApiKeyMiddleware(BaseHTTPMiddleware):
    """
    Starlette middleware that validates API keys for /apps/* and /orgs/* routes
    and attaches the key to request.state so route handlers can read it.
    Routers also use require_api_key dependency for OpenAPI schema visibility.
    """

    async def dispatch(self, request: Request, call_next):
        # Pass CORS preflight through — the CORSMiddleware handles it downstream.
        if request.method == "OPTIONS":
            return await call_next(request)
        if any(request.url.path.startswith(p) for p in _PROTECTED_PREFIXES):
            key = _extract_key(
                request.headers.get("x-api-key"),
                request.headers.get("authorization"),
            )
            if not key or key not in _VALID_KEYS:
                return JSONResponse({"detail": _AUTH_ERROR}, status_code=401)
            request.state.api_key = key
        return await call_next(request)
