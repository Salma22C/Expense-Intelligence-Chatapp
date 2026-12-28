from datetime import date

from src.schemas import (
    ExpenseCandidate,
    CompletedExpense,
)

from src.database import amount_to_piastres


def get_clarification_questions(
    expense: ExpenseCandidate,
    reference_date: date,
    amount_verified: bool = False,
) -> dict[str, str]:

    questions = {}

    # Check amount
    if expense.amount is None:
        questions["amount"] = (
            "What exact amount did you pay in EGP?"
        )

    else:
        try:
            amount_to_piastres(expense.amount)

        except ValueError:
            questions["amount"] = (
                "Please provide a valid positive amount in EGP."
            )

        else:
            if not amount_verified:
                questions["amount"] = (
                    f"Please confirm that you paid "
                    f"{expense.amount} EGP."
                )

    # Check category
    if expense.category is None:
        questions["category"] = (
            "What type of expense was this: "
            "fuel, parking, spare parts, meals, or other?"
        )

    # Check date
    if expense.expense_date is None:
        questions["expense_date"] = (
            "On what date did you pay this expense?"
        )

    elif expense.expense_date > reference_date:
        questions["expense_date"] = (
            "The expense date is in the future. "
            "Please provide the actual payment date."
        )

    return questions

def build_completed_expense(
    submission_id: int,
    expense: ExpenseCandidate,
    reference_date: date,
    amount_verified: bool,
) -> CompletedExpense:

    questions = get_clarification_questions(
        expense,
        reference_date,
        amount_verified,
    )

    if questions:
        raise ValueError(
            f"Unresolved fields: {', '.join(questions)}"
        )

    return CompletedExpense(
        submission_id=submission_id,
        amount=expense.amount,
        category=expense.category,
        expense_date=expense.expense_date,
        description=expense.description,
        evidence_snippet=expense.evidence_snippet,
    )