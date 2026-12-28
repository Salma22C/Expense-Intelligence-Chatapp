import sqlite3
from pathlib import Path
from decimal import Decimal

from src.schemas import ExpenseCandidate, CompletedExpense


BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "data" / "expenses.db"


def get_connection(db_path: Path = DB_PATH) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(db_path)
    connection.execute("PRAGMA foreign_keys = ON")
    connection.row_factory = sqlite3.Row
    return connection


def initialize_database(db_path: Path = DB_PATH) -> None:
    connection = get_connection(db_path)
    try:
        connection.executescript("""
            BEGIN;

            -- Table 1: Technicians
            CREATE TABLE IF NOT EXISTS technicians (
                technician_id TEXT PRIMARY KEY NOT NULL,
                name TEXT NOT NULL
            );

            -- Table 2: Submissions
            CREATE TABLE IF NOT EXISTS submissions (
                submission_id INTEGER PRIMARY KEY,
                technician_id TEXT NOT NULL,
                original_text TEXT,
                receipt_path TEXT,
                receipt_hash TEXT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (technician_id)
                    REFERENCES technicians(technician_id),
                CHECK (
                    (original_text IS NOT NULL
                     AND length(trim(original_text)) > 0)
                    OR
                    (receipt_path IS NOT NULL
                     AND length(trim(receipt_path)) > 0)
                )
            );

            -- Table 3: Expenses
            CREATE TABLE IF NOT EXISTS expenses (
                expense_id INTEGER PRIMARY KEY,
                submission_id INTEGER NOT NULL,
                category TEXT CHECK (
                    category IN (
                        'fuel', 'parking', 'spare_parts', 'meals', 'other'
                    )
                ),
                amount_piastres INTEGER CHECK (
                    amount_piastres IS NULL OR (
                        typeof(amount_piastres) = 'integer'
                        AND amount_piastres > 0
                    )
                ),
                expense_date TEXT,
                description TEXT,
                evidence_snippet TEXT,
                status TEXT NOT NULL DEFAULT 'PENDING' CHECK (
                    status IN (
                        'PENDING', 'NEEDS_REVIEW', 'COMPLETED', 'CANCELLED'
                    )
                ),
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (submission_id)
                    REFERENCES submissions(submission_id),
                CHECK (
                    status != 'COMPLETED' OR (
                        amount_piastres IS NOT NULL
                        AND category IS NOT NULL
                        AND expense_date IS NOT NULL
                    )
                )
            );

            -- Table 4: Clarifications
            CREATE TABLE IF NOT EXISTS clarifications (
                clarification_id INTEGER PRIMARY KEY,
                expense_id INTEGER NOT NULL,
                field_name TEXT NOT NULL,
                question TEXT NOT NULL,
                answer TEXT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                answered_at TEXT,
                FOREIGN KEY (expense_id)
                    REFERENCES expenses(expense_id)
            );

            COMMIT;
        """)
    except sqlite3.Error:
        connection.rollback()
        raise
    finally:
        connection.close()


def create_technician(
    technician_id: str,
    name: str,
    db_path: Path = DB_PATH,
) -> None:
    connection = get_connection(db_path)
    try:
        connection.execute(
            "INSERT INTO technicians (technician_id, name) VALUES (?, ?)",
            (technician_id, name),
        )
        connection.commit()
    except sqlite3.Error:
        connection.rollback()
        raise
    finally:
        connection.close()


def get_technician(
    technician_id: str,
    db_path: Path = DB_PATH,
) -> dict[str, str] | None:
    connection = get_connection(db_path)
    try:
        row = connection.execute(
            "SELECT technician_id, name FROM technicians WHERE technician_id = ?",
            (technician_id,),
        ).fetchone()
        return dict(row) if row is not None else None
    finally:
        connection.close()


def create_submission(
    technician_id: str,
    original_text: str | None = None,
    receipt_path: str | None = None,
    receipt_hash: str | None = None,
    db_path: Path = DB_PATH,
) -> int:
    connection = get_connection(db_path)
    try:
        cursor = connection.execute(
            """
            INSERT INTO submissions (
                technician_id, original_text, receipt_path, receipt_hash
            ) VALUES (?, ?, ?, ?)
            """,
            (technician_id, original_text, receipt_path, receipt_hash),
        )
        submission_id = cursor.lastrowid
        if submission_id is None:
            raise RuntimeError("Submission ID was not generated")
        connection.commit()
        return submission_id
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def amount_to_piastres(amount: Decimal) -> int:
    if not amount.is_finite() or amount <= 0:
        raise ValueError("Amount must be finite and positive")
    if amount > Decimal("92233720368547758.07"):
        raise ValueError("Amount exceeds SQLite integer range")
    if amount != amount.quantize(Decimal("0.01")):
        raise ValueError("Amount has excessive decimal precision")
    return int(amount * 100)


def create_expense(
    submission_id: int,
    expense: ExpenseCandidate | CompletedExpense,
    db_path: Path = DB_PATH,
    *,
    questions: dict[str, str] | None = None,
) -> int:
    if questions and isinstance(expense, CompletedExpense):
        raise ValueError("A completed expense cannot have unresolved questions")

    if isinstance(expense, CompletedExpense):
        if expense.submission_id != submission_id:
            raise ValueError("Submission ID mismatch")
        status = "COMPLETED"
        amount_piastres = amount_to_piastres(expense.amount)
    else:
        status = "PENDING"
        amount_piastres = None
        if expense.amount is not None:
            try:
                amount_piastres = amount_to_piastres(expense.amount)
            except ValueError:
                amount_piastres = None

    category = expense.category.value if expense.category is not None else None
    expense_date = (
        expense.expense_date.isoformat() if expense.expense_date is not None else None
    )
    connection = get_connection(db_path)
    try:
        cursor = connection.execute(
            """
            INSERT INTO expenses (
                submission_id, category, amount_piastres, expense_date,
                description, evidence_snippet, status
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (submission_id, category, amount_piastres, expense_date,
             expense.description, expense.evidence_snippet, status),
        )
        expense_id = cursor.lastrowid
        if expense_id is None:
            raise RuntimeError("Expense ID was not generated")

        if questions:
            connection.executemany(
                """
                INSERT INTO clarifications (expense_id, field_name, question)
                VALUES (?, ?, ?)
                """,
                [(expense_id, field, question) for field, question in questions.items()],
            )

        connection.commit()
        return expense_id
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def get_expenses(
    technician_id: str | None = None,
    db_path: Path = DB_PATH,
) -> list[dict]:
    connection = get_connection(db_path)
    try:
        rows = connection.execute(
            """
            SELECT e.*, t.technician_id, t.name AS technician_name,
                   s.original_text, s.receipt_path, s.receipt_hash
            FROM expenses AS e
            JOIN submissions AS s ON e.submission_id = s.submission_id
            JOIN technicians AS t ON s.technician_id = t.technician_id
            WHERE (? IS NULL OR t.technician_id = ?)
            ORDER BY e.expense_id DESC
            """,
            (technician_id, technician_id),
        ).fetchall()
        return [dict(row) for row in rows]
    finally:
        connection.close()


def get_open_clarifications(
    expense_id: int,
    db_path: Path = DB_PATH,
) -> list[dict]:
    connection = get_connection(db_path)
    try:
        rows = connection.execute(
            """
            SELECT * FROM clarifications
            WHERE expense_id = ? AND answered_at IS NULL
            ORDER BY clarification_id
            """,
            (expense_id,),
        ).fetchall()
        return [dict(row) for row in rows]
    finally:
        connection.close()


def complete_pending_expense(
    expense_id: int,
    technician_id: str,
    expense: CompletedExpense,
    db_path: Path = DB_PATH,
    *,
    duplicate_confirmed: bool = False,
) -> str:
    """Persist an already checked, explicitly confirmed expense in place.

    The caller must first run business checks, including amount verification.
    A duplicate confirmation is accepted only for an open, matching warning.
    """
    amount_piastres = amount_to_piastres(expense.amount)
    category = expense.category.value
    expense_date = expense.expense_date.isoformat()
    connection = get_connection(db_path)
    try:
        connection.execute("BEGIN IMMEDIATE")
        existing = connection.execute(
            """
            SELECT e.* FROM expenses AS e
            JOIN submissions AS s ON e.submission_id = s.submission_id
            WHERE e.expense_id = ? AND s.technician_id = ?
            """,
            (expense_id, technician_id),
        ).fetchone()
        if existing is None:
            raise ValueError("Expense not found")
        if existing["status"] not in {"PENDING", "NEEDS_REVIEW"}:
            raise ValueError("Expense cannot be completed again")
        if existing["submission_id"] != expense.submission_id:
            raise ValueError("Submission ID mismatch")

        # Find a possible duplicate; similarity alone is not proof.
        duplicate = connection.execute(
            """
            SELECT e.expense_id FROM expenses AS e
            JOIN submissions AS s ON e.submission_id = s.submission_id
            WHERE s.technician_id = ? AND e.amount_piastres = ?
              AND e.category = ? AND e.expense_date = ?
              AND e.status = 'COMPLETED' AND e.expense_id != ?
            ORDER BY e.expense_id LIMIT 1
            """,
            (technician_id, amount_piastres, category, expense_date, expense_id),
        ).fetchone()

        status = "COMPLETED"
        if duplicate is not None:
            question = (
                f"Possible duplicate of expense {duplicate['expense_id']}: "
                f"{Decimal(amount_piastres).scaleb(-2):.2f} EGP, "
                f"{category}, {expense_date}. Confirm this is a separate expense."
            )
            # Close outdated warnings before checking the current one.
            connection.execute(
                """
                UPDATE clarifications
                SET answer = 'Superseded by a new review', answered_at = CURRENT_TIMESTAMP
                WHERE expense_id = ? AND field_name = 'duplicate'
                  AND answered_at IS NULL AND question != ?
                """,
                (expense_id, question),
            )
            open_question = connection.execute(
                """
                SELECT clarification_id FROM clarifications
                WHERE expense_id = ? AND field_name = 'duplicate'
                  AND question = ? AND answered_at IS NULL
                ORDER BY clarification_id LIMIT 1
                """,
                (expense_id, question),
            ).fetchone()
            if not duplicate_confirmed or open_question is None:
                status = "NEEDS_REVIEW"
                if open_question is None:
                    connection.execute(
                        """
                        INSERT INTO clarifications (expense_id, field_name, question)
                        VALUES (?, 'duplicate', ?)
                        """,
                        (expense_id, question),
                    )
            else:
                connection.execute(
                    """
                    UPDATE clarifications
                    SET answer = 'Confirmed as a separate expense',
                        answered_at = CURRENT_TIMESTAMP
                    WHERE expense_id = ? AND field_name = 'duplicate'
                      AND question = ? AND answered_at IS NULL
                    """,
                    (expense_id, question),
                )
        else:
            connection.execute(
                """
                UPDATE clarifications
                SET answer = 'No matching completed expense found',
                    answered_at = CURRENT_TIMESTAMP
                WHERE expense_id = ? AND field_name = 'duplicate'
                  AND answered_at IS NULL
                """,
                (expense_id,),
            )

        # Update the original expense, not a second expense row.
        connection.execute(
            """
            UPDATE expenses
            SET amount_piastres = ?, category = ?, expense_date = ?,
                description = ?, evidence_snippet = ?, status = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE expense_id = ?
            """,
            (amount_piastres, category, expense_date, expense.description,
             expense.evidence_snippet, status, expense_id),
        )

        # The caller supplies values explicitly confirmed through the form.
        answers = {
            "amount": str(expense.amount),
            "category": category,
            "expense_date": expense_date,
        }
        for field_name, answer in answers.items():
            connection.execute(
                """
                UPDATE clarifications
                SET answer = ?, answered_at = CURRENT_TIMESTAMP
                WHERE expense_id = ? AND field_name = ? AND answered_at IS NULL
                """,
                (answer, expense_id, field_name),
            )

        connection.commit()
        return status
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()
