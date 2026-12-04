"""Safe adapter for the separately deployed Finance Classifier v1.2."""
import hashlib
import importlib
import logging
import sys
from pathlib import Path
from typing import Any, Dict, List
from decimal import Decimal
from app.config import settings

logger = logging.getLogger("ilfa.finance_shadow")

def comment_digest(comment: str) -> str:
    return hashlib.sha256(comment.encode("utf-8")).hexdigest()

def _classifier():
    root = (Path(settings.FINANCE_CLASSIFIER_PATH).expanduser().resolve()
            if settings.FINANCE_CLASSIFIER_PATH else Path(__file__).resolve().parents[2] / "finance_classifier_v1_2")
    if not root.is_dir() or not (root / "classifier.py").is_file():
        raise RuntimeError("classifier_unavailable")
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    return importlib.import_module("classifier")

def classify_comment(comment: str) -> List[Dict[str, Any]]:
    """Return structured fields only: raw comment/PII are neither stored nor logged."""
    try:
        return [{k: e.to_dict().get(k) for k in ("operation_type", "status", "amount", "confidence", "manual_review", "matched_rule", "review_reason")} for e in _classifier().classify_all(comment)]
    except Exception as exc:
        logger.warning("Finance shadow classifier failed: %s", type(exc).__name__)
        raise


def calculate_balance(comment: str) -> tuple[float, List[Dict[str, Any]], bool]:
    """Calculate the authoritative debt balance from v1.2 events only.

    DEBT/INVOICE/REFUND increase amount owed; PAYMENT/ADVANCE/WRITE_OFF/
    DISCOUNT decrease it. Uncertain or amountless events require review.
    """
    events = classify_comment(comment)
    increase = {"DEBT", "INVOICE", "REFUND"}
    decrease = {"PAYMENT", "ADVANCE", "WRITE_OFF", "DISCOUNT"}
    balance = Decimal("0")
    review = False
    for event in events:
        amount = event.get("amount")
        operation = event.get("operation_type")
        if amount is None or event.get("manual_review"):
            review = True
            continue
        value = Decimal(str(amount))
        if operation in increase:
            balance += value
        elif operation in decrease:
            balance -= value
        else:
            review = True
    return float(balance), events, review
