from datetime import date
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.services.ledger import post_journal_entry
from tests.conftest import create_shop, register_and_login


class FakeQuery:
    def __init__(self, accounts):
        self.accounts = accounts

    def filter(self, *args, **kwargs):
        return self

    def all(self):
        return self.accounts

    def first(self):
        return None


class FakeDB:
    def __init__(self, accounts):
        self.accounts = accounts
        self.added = []

    def query(self, model):
        return FakeQuery(self.accounts)

    def add(self, item):
        self.added.append(item)

    def flush(self):
        pass

    def commit(self):
        pass

    def refresh(self, item):
        pass


def test_unbalanced_entry_rejected():
    db = FakeDB([])
    payload = SimpleNamespace(
        lines=[
            SimpleNamespace(account_id="a", debit_minor=100, credit_minor=0),
            SimpleNamespace(account_id="b", debit_minor=0, credit_minor=90),
        ],
        currency="KES",
        reference="T1",
        description="test",
    )
    with pytest.raises(HTTPException) as exc:
        post_journal_entry(db, "biz", "user", payload)
    assert exc.value.status_code == 422


def test_zero_value_line_rejected():
    db = FakeDB([])
    payload = SimpleNamespace(
        lines=[
            SimpleNamespace(account_id="a", debit_minor=100, credit_minor=0),
            SimpleNamespace(account_id="b", debit_minor=0, credit_minor=100),
            SimpleNamespace(account_id="c", debit_minor=0, credit_minor=0),
        ],
        currency="KES",
        reference="T2",
        description="test",
    )
    with pytest.raises(HTTPException):
        post_journal_entry(db, "biz", "user", payload)


