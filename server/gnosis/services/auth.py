import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from gnosis.config import Settings
from gnosis.db.repositories import AccountRepository, AuthSessionRepository
from gnosis.models import Account, AuthSession
from gnosis.security import (
    LoginRateLimiter,
    hash_password,
    hash_token,
    new_token,
    verify_password,
)


class AccountExistsError(Exception):
    pass


class InvalidCredentialsError(Exception):
    pass


class LoginRateLimitedError(Exception):
    pass


@dataclass(frozen=True)
class StartedSession:
    token: str
    csrf_token: str
    expires_at: str


def now_iso() -> str:
    return datetime.now(UTC).isoformat()


def current_account(db: Session) -> Account | None:
    return AccountRepository(db).get()


def setup_required(db: Session) -> bool:
    return current_account(db) is None


def setup_account(
    db: Session, settings: Settings, name: str, password: str
) -> tuple[Account, StartedSession]:
    accounts = AccountRepository(db)
    if accounts.get() is not None:
        raise AccountExistsError
    account = Account(
        id=str(uuid.uuid4()),
        name=name,
        password_hash=hash_password(password),
        access_mode=settings.gnosis_access_mode,
    )
    accounts.create(account)
    return account, _start_session(db, settings, account.id)


def login(
    db: Session,
    settings: Settings,
    limiter: LoginRateLimiter,
    client_key: str,
    password: str,
) -> tuple[Account, StartedSession]:
    if limiter.is_limited(client_key):
        raise LoginRateLimitedError
    account = current_account(db)
    if account is None or not verify_password(account.password_hash, password):
        limiter.record_failure(client_key)
        raise InvalidCredentialsError
    limiter.reset(client_key)
    return account, _start_session(db, settings, account.id)


def find_session(db: Session, token: str | None, now: str | None = None) -> AuthSession | None:
    if not token:
        return None
    return AuthSessionRepository(db).find(hash_token(token), now or now_iso())


def end_session(db: Session, token: str | None) -> None:
    if token:
        AuthSessionRepository(db).delete(hash_token(token))


def _start_session(db: Session, settings: Settings, account_id: str) -> StartedSession:
    token = new_token()
    csrf_token = new_token()
    now = datetime.now(UTC)
    expires = now + timedelta(hours=settings.session_ttl_hours)
    repository = AuthSessionRepository(db)
    repository.delete_expired(now.isoformat())
    repository.create(
        account_id=account_id,
        token_hash=hash_token(token),
        csrf_token=csrf_token,
        created_at=now.isoformat(),
        expires_at=expires.isoformat(),
    )
    return StartedSession(token=token, csrf_token=csrf_token, expires_at=expires.isoformat())
