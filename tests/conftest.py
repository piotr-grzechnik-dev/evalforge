import json

import pytest


@pytest.fixture
def invoice():
    return {
        "seller": "Example Studio",
        "invoice_number": "EX-001",
        "currency": "PLN",
        "net": 100.0,
        "tax": 23.0,
        "total": 123.0,
        "due_date": "2026-01-30",
    }


@pytest.fixture
def reply(invoice):
    return {"text": json.dumps(invoice), "finish_reason": "stop"}
