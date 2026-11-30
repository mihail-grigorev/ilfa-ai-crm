from dataclasses import asdict, dataclass
from decimal import Decimal
from typing import Any, Optional


@dataclass
class FinancialEvent:
    operation_type: str
    status: str
    amount: Optional[Decimal]
    source_text: str
    confidence: float
    manual_review: bool

    source_file: Optional[str] = None
    visit_id: Optional[str] = None
    sheet_name: Optional[str] = None
    cell: Optional[str] = None

    matched_rule: Optional[str] = None
    review_reason: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        result = asdict(self)
        if self.amount is not None:
            result["amount"] = str(self.amount)
        return result
