"""Repositories for the account and settings tables."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from gnosis.models import Account, Setting


class AccountRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get(self) -> Account | None:
        return self.session.scalar(select(Account))

    def create(self, account: Account) -> Account:
        self.session.add(account)
        self.session.flush()
        return account


class SettingsRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get(self, key: str) -> str | None:
        return self.session.scalar(select(Setting.json_value).where(Setting.key == key))

    def set(self, key: str, json_value: str) -> None:
        row = self.session.get(Setting, key)
        if row is None:
            self.session.add(Setting(key=key, json_value=json_value))
        else:
            row.json_value = json_value
        self.session.flush()
