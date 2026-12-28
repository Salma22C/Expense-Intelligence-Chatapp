from decimal import Decimal

import pytest
from pydantic import ValidationError

from src.schemas import (
    ExpenseCategory,
    ExpenseCandidate,
    ExtractionResponse,
    CompletedExpense,
)


def test_valid_expense_candidate():
    expense = ExpenseCandidate(
        amount="120.50",
        category="fuel",
        expense_date="2026-12-28",
        description="Fuel purchase",
        evidence_snippet="دفعت 120.50 بنزين",
    )

    assert expense.amount == Decimal("120.50")
    assert expense.category == ExpenseCategory.FUEL

def test_invalid_candidate_amount():
    with pytest.raises(ValidationError):
        ExpenseCandidate(
            amount="abc",
            category="fuel",
            expense_date=None,
            description=None,
            evidence_snippet=None,
        
        )

@pytest.mark.parametrize(
    "amount",
    ["120.50", "0.01", "500"],
)
def test_valid_completed_amount(amount):
    expense = CompletedExpense(
        submission_id=1,
        amount=amount,
        category="fuel",
        expense_date="2026-12-28",
    )
    assert expense.amount == Decimal(amount)

def test_incomplete_expense_candidate():
    expense = ExpenseCandidate(
        amount=None,
        category="fuel",
        expense_date=None,
        description=None,
        evidence_snippet=None,
    )

    assert expense.amount is None
    assert expense.expense_date is None

def test_invalid_category():
    with pytest.raises(ValidationError):
        ExpenseCandidate(
            amount="120",
            category="banana",
            expense_date=None,
            description=None,
            evidence_snippet=None,
        )
def test_missing_candidate_amount_field():
    with pytest.raises(ValidationError):
        ExpenseCandidate(
            category="fuel",
            expense_date=None,
            description=None,
            evidence_snippet=None,
        )
def test_negative_candidate_amount():
    expense = ExpenseCandidate(
        amount=-50,
        category="fuel",
        expense_date=None,
        description=None,
        evidence_snippet=None,
    )

    assert expense.amount == Decimal("-50")

def test_multiple_expenses():
    response = ExtractionResponse(
        expenses=[
            {
                "amount": "120",
                "category": "fuel",
                "expense_date": None,
                "description": None,
                "evidence_snippet": None,
            },
            {
                "amount": "30",
                "category": "parking",
                "expense_date": None,
                "description": None,
                "evidence_snippet": None,
            },
        ]
    )

    assert len(response.expenses) == 2
    assert isinstance(response.expenses[0], ExpenseCandidate)
    assert response.expenses[1].amount == Decimal("30")

def test_empty_extraction():
    response = ExtractionResponse(expenses=[])

    assert response.expenses == []


@pytest.mark.parametrize("submission_id", [0, -1])
def test_invalid_submission_id(submission_id):
    with pytest.raises(ValidationError):
        CompletedExpense(
            submission_id=submission_id,
            amount="120",
            category="fuel",
            expense_date="2026-12-28",
        )

@pytest.mark.parametrize(
    "amount",
    [None, "abc", -50, 0, "120.555"],
)
def test_invalid_completed_amount(amount):
    with pytest.raises(ValidationError):
        CompletedExpense(
            submission_id=1,
            amount=amount,
            category="fuel",
            expense_date="2026-12-28",
        )