"""
AISpec Registry — JWT publisher authentication.

Publisher tokens use HS256 (symmetric HMAC-SHA256) signed with the
server's JWT_SECRET environment variable.  The payload is minimal:

  {
    "sub": "<publisher_id>",   # who this token belongs to
    "iat": <unix timestamp>,   # issued-at (for auditing, no expiry by default)
    "iss": "aispec-registry"   # issuer — lets us reject foreign tokens cleanly
  }

Tokens do not expire by design: publishers embed them in build pipelines
and CI jobs where rotation is painful.  If a token is compromised, the
publisher contacts the registry to have their account suspended.
A future v2 feature could add optional short-lived tokens for higher-risk
operations (e.g. deleting specs).
"""

from datetime import datetime, timezone

import jwt

# The expected issuer claim — any token with a different iss is rejected.
_ISSUER = "aispec-registry"
_ALGORITHM = "HS256"


def create_publisher_token(publisher_id: str, secret_key: str) -> str:
    """
    Create a signed JWT for a publisher.

    Args:
        publisher_id: The publisher's unique identifier (e.g. "google", "acme-corp").
        secret_key:   The server-side secret used for signing (JWT_SECRET env var).

    Returns:
        A compact JWT string suitable for inclusion in an Authorization header
        or request body.
    """
    payload = {
        "sub": publisher_id,
        "iat": int(datetime.now(tz=timezone.utc).timestamp()),
        "iss": _ISSUER,
    }
    return jwt.encode(payload, secret_key, algorithm=_ALGORITHM)


def verify_publisher_token(token: str, secret_key: str) -> str:
    """
    Verify a publisher JWT and return the publisher_id it encodes.

    Args:
        token:      The JWT string from the request.
        secret_key: The server-side secret used to verify the signature.

    Returns:
        The `sub` claim (publisher_id) if the token is valid.

    Raises:
        jwt.ExpiredSignatureError:  Token has an exp claim that is in the past.
        jwt.InvalidIssuerError:     Token was not issued by this registry.
        jwt.InvalidTokenError:      Catch-all for malformed or tampered tokens.
    """
    payload = jwt.decode(
        token,
        secret_key,
        algorithms=[_ALGORITHM],
        options={"require": ["sub", "iat", "iss"]},
        issuer=_ISSUER,
    )
    publisher_id: str = payload["sub"]
    return publisher_id
