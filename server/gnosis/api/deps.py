from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, Header, HTTPException, Request, status
from sqlalchemy.orm import Session

from gnosis.models import AuthSession
from gnosis.security import SESSION_COOKIE, tokens_match
from gnosis.services.auth import find_session


def get_db(request: Request) -> Iterator[Session]:
    with Session(request.app.state.engine) as session:
        yield session


DbSession = Annotated[Session, Depends(get_db)]


def require_session(request: Request, db: DbSession) -> AuthSession:
    auth = find_session(db, request.cookies.get(SESSION_COOKIE))
    if auth is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="authentication required"
        )
    return auth


def require_write(
    auth: Annotated[AuthSession, Depends(require_session)],
    csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
) -> AuthSession:
    if not tokens_match(auth.csrf_token, csrf_token):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="invalid csrf token")
    return auth


WriteAuth = Annotated[AuthSession, Depends(require_write)]
SessionAuth = Annotated[AuthSession, Depends(require_session)]
