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


def test_closed_accounting_period_blocks_posting(client):
    _, headers = register_and_login(client, "period@dukapilot.co.ke")
    biz = create_shop(client, headers)
    bid = biz["id"]

    # Create and close a period
    p = client.post(
        f"/api/v1/businesses/{bid}/periods",
        headers=headers,
        json={"name": "2026-11", "start_date": "2026-11-01", "end_date": "2026-11-30"},
    )
    assert p.status_code == 201
    pid = p.json()["id"]
    cl = client.post(f"/api/v1/businesses/{bid}/periods/{pid}/close", headers=headers)
    assert cl.status_code == 200

    # Attempt transaction in closed period -> 422
    bad = client.post(
        f"/api/v1/businesses/{bid}/transactions",
        headers=headers,
        json={"tx_type": "cash_sale", "amount_minor": 50000, "tx_date": "2026-11-15", "payment_method": "cash"},
    )
    assert bad.status_code == 422

    # Reopen period -> succeeds
    op = client.post(f"/api/v1/businesses/{bid}/periods/{pid}/reopen", headers=headers)
    assert op.status_code == 200
    ok = client.post(
        f"/api/v1/businesses/{bid}/transactions",
        headers=headers,
        json={"tx_type": "cash_sale", "amount_minor": 50000, "tx_date": "2026-11-15", "payment_method": "cash"},
    )
    assert ok.status_code == 201


def test_journal_entry_reversal_restores_zero_balance(client):
    _, headers = register_and_login(client, "revje@dukapilot.co.ke")
    biz = create_shop(client, headers)
    bid = biz["id"]
    accts = {a["code"]: a["id"] for a in client.get(f"/api/v1/businesses/{bid}/accounts", headers=headers).json()}

    je = client.post(
        f"/api/v1/businesses/{bid}/journal-entries",
        headers=headers,
        json={
            "reference": "JE-100",
            "description": "Manual adjustment",
            "entry_date": str(date.today()),
            "currency": "KES",
            "lines": [
                {"account_id": accts["1000"], "debit_minor": 250000, "credit_minor": 0},
                {"account_id": accts["3000"], "debit_minor": 0, "credit_minor": 250000},
            ],
        },
    )
    assert je.status_code == 201
    je_id = je.json()["id"]

    rev = client.post(
        f"/api/v1/businesses/{bid}/journal-entries/{je_id}/reverse",
        headers=headers,
        json={"reason": "Entered duplicate capital entry"},
    )
    assert rev.status_code == 200

    # Double reversal blocked
    rev2 = client.post(
        f"/api/v1/businesses/{bid}/journal-entries/{je_id}/reverse",
        headers=headers,
        json={"reason": "Second try"},
    )
    assert rev2.status_code == 409

    # Balance restored to 0
    post_accts = {a["code"]: a["balance_minor"] for a in client.get(f"/api/v1/businesses/{bid}/accounts", headers=headers).json()}
    assert post_accts["1000"] == 0
    assert post_accts["3000"] == 0
