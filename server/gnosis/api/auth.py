from fastapi import APIRouter, HTTPException, Request, Response, status

from gnosis.api.deps import DbSession, WriteAuth
from gnosis.config import Settings
from gnosis.schemas.auth import (
    LoginRequest,
    LoginResponse,
    LogoutResponse,
    SessionStatus,
    SetupRequest,
    SetupResponse,
)
from gnosis.security import SESSION_COOKIE, LoginRateLimiter
from gnosis.services.auth import (
    AccountExistsError,
    InvalidCredentialsError,
    LoginRateLimitedError,
    current_account,
    end_session,
    find_session,
    login,
    setup_account,
)

router = APIRouter(prefix="/api")


def _client_key(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _set_session_cookie(response: Response, token: str, settings: Settings) -> None:
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=settings.session_ttl_hours * 3600,
        httponly=True,
        secure=True,
        samesite="lax",
        path="/",
    )


@router.get("/session", response_model=SessionStatus)
def session_status(request: Request, db: DbSession) -> SessionStatus:
    account = current_account(db)
    if account is None:
        return SessionStatus(
            setup_required=True,
            authenticated=False,
            name=None,
            access_mode=None,
            csrf_token=None,
        )
    auth = find_session(db, request.cookies.get(SESSION_COOKIE))
    if auth is None:
        return SessionStatus(
            setup_required=False,
            authenticated=False,
            name=None,
            access_mode=None,
            csrf_token=None,
        )
    return SessionStatus(
        setup_required=False,
        authenticated=True,
        name=account.name,
        access_mode=account.access_mode,
        csrf_token=auth.csrf_token,
    )


@router.post("/setup", status_code=status.HTTP_201_CREATED, response_model=SetupResponse)
def setup(
    payload: SetupRequest,
    request: Request,
    response: Response,
    db: DbSession,
) -> SetupResponse:
    settings = request.app.state.settings
    try:
        account, started = setup_account(db, settings, payload.name, payload.password)
    except AccountExistsError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="account already exists"
        ) from None
    db.commit()
    _set_session_cookie(response, started.token, settings)
    return SetupResponse(
        name=account.name,
        access_mode=account.access_mode,
        csrf_token=started.csrf_token,
    )


@router.post("/login", response_model=LoginResponse)
def login_route(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: DbSession,
) -> LoginResponse:
    settings = request.app.state.settings
    limiter: LoginRateLimiter = request.app.state.login_limiter
    try:
        account, started = login(db, settings, limiter, _client_key(request), payload.password)
    except LoginRateLimitedError:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="too many failed login attempts",
        ) from None
    except InvalidCredentialsError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="invalid password"
        ) from None
    db.commit()
    _set_session_cookie(response, started.token, settings)
    return LoginResponse(name=account.name, csrf_token=started.csrf_token)


@router.post("/logout", response_model=LogoutResponse)
def logout(
    request: Request,
    response: Response,
    _auth: WriteAuth,
    db: DbSession,
) -> LogoutResponse:
    end_session(db, request.cookies.get(SESSION_COOKIE))
    db.commit()
    response.delete_cookie(SESSION_COOKIE, path="/", secure=True, httponly=True, samesite="lax")
    return LogoutResponse(logged_out=True)
