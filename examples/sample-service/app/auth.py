"""Authentication middleware (static bearer token)."""

from fastapi import Header, HTTPException


class AuthError(HTTPException):
    def __init__(self) -> None:
        super().__init__(status_code=401, detail="Unauthorized")


def require_token(expected: str):
    """Return a FastAPI dependency that checks the Authorization header."""

    def _dependency(authorization: str = Header(default="")) -> None:
        # NOTE: simple constant-token auth; no rotation, no per-user identity.
        if not authorization.startswith("Bearer "):
            raise AuthError()
        token = authorization.removeprefix("Bearer ").strip()
        if token != expected:
            raise AuthError()

    return _dependency
