from datetime import date

import pytest

from src.schemas import ExpenseCandidate, CompletedExpense

from src.business import (
    get_clarification_questions,
    build_completed_expense,
)


REFERENCE_DATE = date(2026, 12, 28)


def test_missing_amount_and_date():

    expense = ExpenseCandidate(
        amount=None,
        category="fuel",
        expense_date=None,
        description=None,
        evidence_snippet="دفعت بنزين",
    )

    questions = get_clarification_questions(
        expense,
        REFERENCE_DATE,
    )

    assert "amount" in questions
    assert "expense_date" in questions
    assert "category" not in questions

def test_unverified_amount():

    expense = ExpenseCandidate(
        amount="120",
        category="fuel",
        expense_date=REFERENCE_DATE,
        description=None,
        evidence_snippet="دفعت 120 بنزين",
    )

    questions = get_clarification_questions(
        expense,
        REFERENCE_DATE,
    )

    assert "amount" in questions

def test_complete_verified_expense():

    expense = ExpenseCandidate(
        amount="120",
        category="fuel",
        expense_date=REFERENCE_DATE,
        description=None,
        evidence_snippet="دفعت 120 بنزين",
    )

    completed = build_completed_expense(
        submission_id=1,
        expense=expense,
        reference_date=REFERENCE_DATE,
        amount_verified=True,
    )

    assert isinstance(completed, CompletedExpense)
    assert completed.amount == expense.amount


def test_cannot_complete_unverified_expense():

    expense = ExpenseCandidate(
        amount="120",
        category="fuel",
        expense_date=REFERENCE_DATE,
        description=None,
        evidence_snippet=None,
    )

    with pytest.raises(ValueError, match="amount"):
        build_completed_expense(
            submission_id=1,
            expense=expense,
            reference_date=REFERENCE_DATE,
            amount_verified=False,
        )


def test_future_expense_date():

    expense = ExpenseCandidate(
        amount="120",
        category="fuel",
        expense_date=date(2027, 1, 1),
        description=None,
        evidence_snippet=None,
    )

    questions = get_clarification_questions(
        expense,
        REFERENCE_DATE,
        amount_verified=True,
    )

    assert "expense_date" in questions

@pytest.mark.parametrize("amount", ["-50", "120.555"])
def test_invalid_expense_amount(amount):

    expense = ExpenseCandidate(
        amount=amount,
        category="fuel",
        expense_date=REFERENCE_DATE,
        description=None,
        evidence_snippet=None,
    )

    questions = get_clarification_questions(
        expense,
        REFERENCE_DATE,
        amount_verified=True,
    )

    assert "amount" in questions