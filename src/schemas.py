from enum import Enum
from datetime import date
from decimal import Decimal
from pydantic import BaseModel, Field

class ExpenseCategory(str, Enum):
    FUEL = "fuel"
    PARKING = "parking"
    SPARE_PARTS = "spare_parts"
    MEALS = "meals"
    OTHER = "other"
# This model represents one expense
class ExpenseCandidate(BaseModel):
    amount: Decimal | None
    category: ExpenseCategory | None
    expense_date: date | None
    description: str | None
    evidence_snippet: str | None
# It represents the complete extraction result for one submission
class ExtractionResponse(BaseModel):
    expenses: list[ExpenseCandidate]
# A separate model that enforces the required data constraints for completed expenses
class CompletedExpense(BaseModel):
    submission_id: int = Field(gt=0)
    amount: Decimal = Field(gt=0, decimal_places=2)
    category: ExpenseCategory
    expense_date: date
    description: str | None = None
    evidence_snippet: str | None = None