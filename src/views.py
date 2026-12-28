"""Streamlit views for expense clarification and finance review."""

import logging
import sqlite3
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

import streamlit as st

from src.business import build_completed_expense
from src.database import (
    complete_pending_expense,
    get_expenses,
    get_open_clarifications,
)
from src.schemas import ExpenseCandidate, ExpenseCategory


logger = logging.getLogger(__name__)


def format_amount(piastres: int | None) -> str:
    if piastres is None:
        return ""
    return f"{Decimal(piastres).scaleb(-2):.2f}"


def finance_summary(expenses: list[dict]) -> dict:
    completed = [r for r in expenses if r["status"] == "COMPLETED"]
    return {
        "total_piastres": sum(r["amount_piastres"] for r in completed),
        "completed": len(completed),
        "pending": sum(r["status"] == "PENDING" for r in expenses),
        "needs_review": sum(r["status"] == "NEEDS_REVIEW" for r in expenses),
    }


def show_evidence(row: dict) -> None:
    if row.get("original_text"):
        st.caption("Original message")
        st.text(row["original_text"])

    if row.get("evidence_snippet"):
        st.caption("Extracted supporting evidence")
        st.text(row["evidence_snippet"])

    if row.get("receipt_path"):
        receipt = Path(row["receipt_path"])
        if receipt.is_file():
            try:
                st.image(str(receipt), caption="Original receipt", width=320)
            except (OSError, ValueError):
                st.warning("The saved receipt could not be displayed.")
        else:
            st.warning("The saved receipt file is missing.")


def render_clarifications(technician_id: str) -> None:
    st.subheader("Expenses requiring clarification")

    notice_key = f"clarification_notice_{technician_id}"
    notice = st.session_state.pop(notice_key, None)
    if notice:
        if notice == "COMPLETED":
            st.success("Expense completed successfully.")
        else:
            st.warning("Possible duplicate detected. Review the warning below.")

    try:
        expenses = get_expenses(technician_id=technician_id)
    except sqlite3.Error:
        logger.exception("Could not load expenses for clarification")
        st.error("Could not load expenses requiring clarification.")
        return

    pending = [
        row for row in expenses
        if row["status"] in {"PENDING", "NEEDS_REVIEW"}
    ]

    if not pending:
        st.info("No expenses require clarification.")
        return

    categories = [""] + [category.value for category in ExpenseCategory]

    for row in pending:
        expense_id = row["expense_id"]

        with st.expander(
            f"Expense #{expense_id} — {row['status']}",
            expanded=(row["status"] == "NEEDS_REVIEW"),
        ):
            show_evidence(row)

            try:
                questions = get_open_clarifications(expense_id)
            except sqlite3.Error:
                logger.exception("Could not load clarification questions")
                st.error("Could not load questions for this expense.")
                continue

            duplicate_questions = [
                q for q in questions if q["field_name"] == "duplicate"
            ]

            for question in questions:
                if question["field_name"] == "duplicate":
                    st.warning(question["question"])
                else:
                    st.write(question["question"])

            current_category = row["category"] or ""
            category_index = (
                categories.index(current_category)
                if current_category in categories else 0
            )

            # Clear checkboxes after submission, so confirmation is renewed
            # if a user needs to correct values or approve a duplicate.
            with st.form(
                key=f"expense_form_{expense_id}_{row['status']}",
                clear_on_submit=True,
            ):
                amount_text = st.text_input(
                    "Exact amount (EGP)",
                    value=format_amount(row["amount_piastres"]),
                )

                category = st.selectbox(
                    "Category",
                    options=categories,
                    index=category_index,
                    format_func=lambda value: value or "Choose a category",
                )

                date_text = st.text_input(
                    "Expense date (YYYY-MM-DD)",
                    value=row["expense_date"] or "",
                )

                confirmed = st.checkbox(
                    "I confirm that the exact amount is correct and in EGP."
                )

                duplicate_confirmed = False
                if duplicate_questions:
                    duplicate_confirmed = st.checkbox(
                        "I confirm this is a separate expense, "
                        "not another claim for the same payment."
                    )

                submitted = st.form_submit_button("Save clarification")

            if not submitted:
                continue

            if not confirmed:
                st.error("Confirm the exact EGP amount first.")
                continue

            try:
                if not amount_text.strip() or not category or not date_text.strip():
                    raise ValueError("Amount, category and date are required.")

                amount = Decimal(amount_text.strip())
                expense_date = date.fromisoformat(date_text.strip())

                candidate = ExpenseCandidate(
                    amount=amount,
                    category=category,
                    expense_date=expense_date,
                    description=row["description"],
                    evidence_snippet=row["evidence_snippet"],
                )

                # Reuse the existing business layer before any DB update.
                completed = build_completed_expense(
                    row["submission_id"],
                    candidate,
                    date.today(),
                    amount_verified=confirmed,
                )

                status = complete_pending_expense(
                    expense_id=expense_id,
                    technician_id=technician_id,
                    expense=completed,
                    duplicate_confirmed=duplicate_confirmed,
                )

            except (InvalidOperation, ValueError) as exc:
                logger.warning("Invalid clarification: %s", type(exc).__name__)
                st.error(
                    "Could not complete the expense. Enter a positive EGP "
                    "amount with at most two decimal places, a category and "
                    "a valid date that is not in the future."
                )
            except sqlite3.Error:
                logger.exception("Could not persist clarification")
                st.error("Could not save clarification. Please try again.")
            except Exception:
                logger.exception("Unexpected clarification failure")
                st.error("An unexpected error occurred. Please try again.")
            else:
                st.session_state[notice_key] = status
                st.rerun()


def render_finance_dashboard() -> None:
    st.title("Finance dashboard")
    st.caption("Tareeq Field Services | EGP")

    # This is a trusted local prototype, not a role-protected finance portal.
    st.info("Confirmed totals exclude pending and review expenses.")

    try:
        expenses = get_expenses()
    except sqlite3.Error:
        logger.exception("Could not load finance records")
        st.error("Could not load saved expenses.")
        return

    summary = finance_summary(expenses)
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Completed total (EGP)", format_amount(summary["total_piastres"]))
    c2.metric("Completed", summary["completed"])
    c3.metric("Pending", summary["pending"])
    c4.metric("Needs review", summary["needs_review"])

    selected = st.selectbox(
        "Filter by status",
        ["All", "COMPLETED", "PENDING", "NEEDS_REVIEW", "CANCELLED"],
    )

    rows = [
        row for row in expenses
        if selected == "All" or row["status"] == selected
    ]

    if not rows:
        st.info("No expenses match this filter.")
        return

    display_rows = [
        {
            "Expense ID": row["expense_id"],
            "Technician ID": row["technician_id"],
            "Technician": row["technician_name"],
            "Category": row["category"],
            "Amount (EGP)": format_amount(row["amount_piastres"]) or "Unknown",
            "Expense date": row["expense_date"],
            "Status": row["status"],
        }
        for row in rows
    ]

    st.dataframe(display_rows, hide_index=True)

    by_id = {row["expense_id"]: row for row in rows}
    expense_id = st.selectbox("Inspect expense evidence", list(by_id))
    show_evidence(by_id[expense_id])
