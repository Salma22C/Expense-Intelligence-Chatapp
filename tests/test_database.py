from decimal import Decimal
from contextlib import closing

import sqlite3
import pytest

from src.database import (
    get_connection,
    initialize_database,
    create_technician,
    get_technician,
    create_submission,
    create_expense,
    amount_to_piastres,
)

from src.schemas import ExpenseCandidate, CompletedExpense


@pytest.fixture
def db_connection(tmp_path):
    db_path = tmp_path / "test.db"

    initialize_database(db_path)

    connection = get_connection(db_path)

    yield connection

    connection.close()

def test_tables_created(db_connection):
    rows = db_connection.execute("""
        SELECT name
        FROM sqlite_master
        WHERE type = 'table'
    """).fetchall()

    tables = {row["name"] for row in rows}

    assert tables == {
        "technicians",
        "submissions",
        "expenses",
        "clarifications",
    }

def test_foreign_keys_enabled(db_connection):
    result = db_connection.execute(
        "PRAGMA foreign_keys"
    ).fetchone()

    assert result[0] == 1

def test_invalid_technician_foreign_key(db_connection):
    with pytest.raises(sqlite3.IntegrityError):
        db_connection.execute(
            """
            INSERT INTO submissions (
                technician_id,
                original_text
            )
            VALUES (?, ?)
            """,
            ("UNKNOWN", "Fuel purchase"),
        )
def test_duplicate_technician(db_connection):
    query = """
        INSERT INTO technicians (
            technician_id,
            name
        )
        VALUES (?, ?)
    """

    db_connection.execute(
        query,
        ("TECH-001", "Ahmed"),
    )

    with pytest.raises(sqlite3.IntegrityError):
        db_connection.execute(
            query,
            ("TECH-001", "Mohamed"),
        )

def test_create_and_get_technician(tmp_path):
    db_path = tmp_path / "test.db"
    initialize_database(db_path)

    create_technician("TECH-001", "Ahmed", db_path)

    result = get_technician("TECH-001", db_path)

    assert result == {
        "technician_id": "TECH-001",
        "name": "Ahmed",
    }


def test_get_unknown_technician(tmp_path):
    db_path = tmp_path / "test.db"
    initialize_database(db_path)

    assert get_technician("UNKNOWN", db_path) is None


def test_create_submission(tmp_path):
    db_path = tmp_path / "test.db"
    initialize_database(db_path)

    create_technician("TECH-001", "Ahmed", db_path)

    submission_id = create_submission(
        technician_id="TECH-001",
        original_text="دفعت 120 بنزين",
        db_path=db_path,
    )

    assert isinstance(submission_id, int)
    assert submission_id > 0

    connection = get_connection(db_path)

    try:
        row = connection.execute(
            """
            SELECT technician_id, original_text
            FROM submissions
            WHERE submission_id = ?
            """,
            (submission_id,),
        ).fetchone()

        assert row is not None
        assert row["technician_id"] == "TECH-001"
        assert row["original_text"] == "دفعت 120 بنزين"

    finally:
        connection.close()
@pytest.fixture
def persistence_db(tmp_path):
    db_path = tmp_path / "test.db"

    initialize_database(db_path)

    create_technician(
        "TECH-001",
        "Ahmed",
        db_path,
    )

    submission_id = create_submission(
        technician_id="TECH-001",
        original_text="دفعت 120.50 بنزين",
        db_path=db_path,
    )

    return db_path, submission_id

def test_get_saved_technician(persistence_db):
    db_path, _ = persistence_db

    technician = get_technician("TECH-001", db_path)

    assert technician == {
        "technician_id": "TECH-001",
        "name": "Ahmed",
    }


def test_get_unknown_technician(persistence_db):
    db_path, _ = persistence_db

    assert get_technician("UNKNOWN", db_path) is None

def test_completed_expense_persistence(persistence_db):
    db_path, submission_id = persistence_db

    expense = CompletedExpense(
        submission_id=submission_id,
        amount="120.50",
        category="fuel",
        expense_date="2026-12-28",
    )

    expense_id = create_expense(
        submission_id,
        expense,
        db_path,
    )

    with closing(get_connection(db_path)) as connection:
        row = connection.execute(
            """
            SELECT *
            FROM expenses
            WHERE expense_id = ?
            """,
            (expense_id,),
        ).fetchone()

        assert row is not None
        assert row["amount_piastres"] == 12050
        assert row["category"] == "fuel"
        assert row["status"] == "COMPLETED"
        assert row["submission_id"] == submission_id

def test_pending_expense_persistence(persistence_db):
    db_path, submission_id = persistence_db

    expense = ExpenseCandidate(
        amount=None,
        category="fuel",
        expense_date=None,
        description=None,
        evidence_snippet=None,
    )

    expense_id = create_expense(
        submission_id,
        expense,
        db_path,
    )

    with closing(get_connection(db_path)) as connection:
        row = connection.execute(
            """
            SELECT *
            FROM expenses
            WHERE expense_id = ?
            """,
            (expense_id,),
        ).fetchone()

        assert row is not None
        assert row["amount_piastres"] is None
        assert row["status"] == "PENDING"

@pytest.mark.parametrize(
    "amount",
    [
        Decimal("0"),
        Decimal("-50"),
        Decimal("120.555"),
        Decimal("92233720368547758.08"),
    ],
)
def test_invalid_amount_conversion(amount):
    with pytest.raises(ValueError):
        amount_to_piastres(amount)

def test_submission_mismatch(persistence_db):
    db_path, submission_id = persistence_db

    expense = CompletedExpense(
        submission_id=submission_id,
        amount="120",
        category="fuel",
        expense_date="2026-12-28",
    )

    with pytest.raises(ValueError):
        create_expense(
            submission_id + 1,
            expense,
            db_path,
        )


