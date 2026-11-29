"""JWT issue/verify. Pure (time is passed in)."""

from dataclasses import dataclass
from datetime import datetime, timedelta

import jwt

ALGORITHM = "HS256"


class InvalidToken(Exception):
    pass


@dataclass(frozen=True)
class Principal:
    user_id: str
    name: str


def issue(principal: Principal, secret: str, ttl: timedelta, now: datetime) -> str:
    claims = {"sub": principal.user_id, "name": principal.name, "iat": now, "exp": now + ttl}
    return jwt.encode(claims, secret, algorithm=ALGORITHM)


def verify(token: str, secret: str) -> Principal:
    try:
        claims = jwt.decode(
            token, secret, algorithms=[ALGORITHM], options={"require": ["sub", "exp"]}
        )
    except jwt.PyJWTError as e:
        raise InvalidToken(str(e)) from e
    return Principal(user_id=str(claims["sub"]), name=str(claims.get("name", "")))
