import os
import json
from pathlib import Path
from datetime import date
from decimal import Decimal

from dotenv import load_dotenv

from src.extraction import (
    extract_expenses,
    create_gemini_client,
    ExtractionError,
)


BASE_DIR = Path(__file__).resolve().parent

load_dotenv(BASE_DIR / ".env")

config = json.loads(
    (BASE_DIR / "config.json").read_text(encoding="utf-8")
)

# Available modes: "text", "uncertain", "receipt"
TEST_MODE = "uncertain"

REFERENCE_DATE = date(2026, 12, 28)


def main():

    model = config["smoke_test_model"]

    print("Testing model:", model)
    print("Test mode:", TEST_MODE)

    api_key = os.getenv("GEMINI_API_KEY")

    if not api_key:
        raise SystemExit("GEMINI_API_KEY is missing.")

    client = create_gemini_client(api_key=api_key)

    try:

        # Test 1: Multiple expenses from text
        if TEST_MODE == "text":

            result = extract_expenses(
                client=client,
                model=model,
                reference_date=REFERENCE_DATE,
                text="دفعت 120 بنزين و30 ركنة امبارح",
            )

            print(result.model_dump_json(indent=2))

            assert len(result.expenses) == 2

            actual = {
                (expense.category, expense.amount)
                for expense in result.expenses
            }

            assert actual == {
                ("fuel", Decimal("120")),
                ("parking", Decimal("30")),
            }

            assert all(
                expense.expense_date == date(2026, 12, 27)
                for expense in result.expenses
            )

            print("Text extraction test passed!")

        # Test 2: Uncertain amount
        elif TEST_MODE == "uncertain":

            result = extract_expenses(
                client=client,
                model=model,
                reference_date=REFERENCE_DATE,
                text="دفعت بنزين النهارده بس مش فاكر بكام",
            )

            print(result.model_dump_json(indent=2))

            assert len(result.expenses) == 1

            expense = result.expenses[0]

            assert expense.amount is None
            assert expense.category == "fuel"
            assert expense.expense_date == REFERENCE_DATE

            print("Uncertain amount test passed!")

        # Test 3: Receipt-only extraction
        elif TEST_MODE == "receipt":

            image_path = (
                BASE_DIR
                / "tests"
                / "fixtures"
                / "receipt_demo.png"
            )

            if not image_path.is_file():
                raise SystemExit(
                    f"Receipt image is missing: {image_path}"
                )

            result = extract_expenses(
                client=client,
                model=model,
                reference_date=REFERENCE_DATE,
                image_bytes=image_path.read_bytes(),
                mime_type="image/png",
            )

            print(result.model_dump_json(indent=2))

            assert len(result.expenses) == 1

            expense = result.expenses[0]

            assert expense.amount == Decimal("250.50")
            assert expense.category == "fuel"
            assert expense.expense_date == REFERENCE_DATE

            print("Receipt extraction test passed!")

        else:
            raise ValueError(
                f"Unknown test mode: {TEST_MODE}"
            )

    except ExtractionError as exc:
        print("Extraction failed:", exc)
        raise SystemExit(1) from None

    finally:
        client.close()


if __name__ == "__main__":
    main()